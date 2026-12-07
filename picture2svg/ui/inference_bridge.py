# -*- coding: utf-8 -*-
"""QProcess bridge to the inference worker subprocess.

In the lightweight single-file Picture2SVG.exe architecture, the GUI executable
does NOT bundle multi-gigabyte PyTorch/CUDA DLLs. Instead, it launches the
user's configured Runtime Environment python.exe (installed via Settings ->
Runtime Environment from official python.org & pytorch.org links) and injects
the bundled `worker_src` directory directly into `sys.path` via `-c` (which
works even under Windows Embeddable Python where `python312._pth` ignores
the `PYTHONPATH` environment variable).
"""
import json
import os
import sys
import time
from typing import List

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from picture2svg.core.env_manager import effective_overlay, resolve_python_exe
from picture2svg.settings import SETTINGS


def _worker_pythonpath() -> str:
    """Return the root directory containing the `picture2svg` package source for the external worker."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        bundled_src = os.path.join(meipass, "worker_src")
        if os.path.isdir(bundled_src):
            return bundled_src
        return meipass
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class InferenceBridge(QObject):
    loadStage = Signal(str, str)              # stage, detail
    loadDone = Signal(dict)                   # {device, precision, ram_mb, load_seconds}
    loadError = Signal(str)
    inferStage = Signal(str)                  # vision_prefill / decode
    inferDelta = Signal(str, int, float, float)  # text, tokens, rate, ram_mb
    inferDone = Signal(dict)                  # {text, tokens, elapsed, aborted}
    inferError = Signal(str)
    workerGone = Signal(bool)                 # crashed?

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc: QProcess = None
        self._next_id = 1
        self._loaded = False
        self._loading = False
        self._busy = False
        self._device_info = ""
        self._buffer = b""
        self._idle_min = 15
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle)
        self._active_runtime_dir = ""
        self._infer_started_at = 0.0
        self._infer_tokens = 0
        self._infer_text = ""
        self._aborting = False
        self._killing_for_abort = False

        # Diagnostic telemetry buffers (read by Settings -> Diagnostics)
        self.stderr_lines: List[str] = []
        self.event_history: List[str] = []
        self.last_stage: str = "idle"
        self.last_error: str = ""
        self.last_exit_code: int = 0
        self.worker_cmd_used: List[str] = []

    def _record_event(self, text: str):
        ts = time.strftime("%H:%M:%S")
        self.event_history.append(f"[{ts}] {text}")
        if len(self.event_history) > 300:
            self.event_history = self.event_history[-300:]

    # -- process management -------------------------------------------------
    def _worker_cmd(self):
        root = _worker_pythonpath()
        ov = effective_overlay(SETTINGS)
        paths = [root] + ([ov] if ov else [])
        # Use `-c "import sys; sys.path[0:0] = ..."` instead of `-m` so that
        # Windows Embeddable Python (which has python312._pth and ignores PYTHONPATH)
        # always locates `picture2svg.core.worker` and any compatibility overlay reliably.
        boot = (
            f"import sys; sys.path[0:0] = {paths!r}; "
            "from picture2svg.core.worker import main; main()"
        )
        rt_dir = SETTINGS.get("runtime_dir", "")
        py_exe = resolve_python_exe(rt_dir)
        if py_exe:
            return [py_exe, "-u", "-c", boot]
        if not getattr(sys, "frozen", False):
            return [sys.executable, "-u", "-c", boot]
        return []

    def is_running(self) -> bool:
        return (self._proc is not None
                and self._proc.state() != QProcess.NotRunning)

    def is_loaded(self) -> bool:
        return self._loaded

    def is_busy(self) -> bool:
        return self._busy

    def ensure_started(self, idle_min: int = 15) -> bool:
        self._idle_min = idle_min
        self._restart_idle_timer()
        cur_rt = SETTINGS.get("runtime_dir", "") + "|" + effective_overlay(SETTINGS)
        if self.is_running() and self._active_runtime_dir == cur_rt:
            return True
        if self.is_running():
            self.quit_worker()

        cmd = self._worker_cmd()
        self.worker_cmd_used = list(cmd)
        if not cmd:
            err = "Runtime Environment not configured. Please install it in Settings -> Runtime Environment."
            self.last_error = err
            self._record_event(f"ERROR: {err}")
            self.loadError.emit(err)
            return False

        root = _worker_pythonpath()
        env = QProcessEnvironment.systemEnvironment()
        py_path = env.value("PYTHONPATH", "")
        if root not in py_path:
            env.insert("PYTHONPATH", (root + os.pathsep + py_path) if py_path else root)
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("HF_HUB_OFFLINE", "1")
        env.insert("P2SVG_PARENT_PID", str(os.getpid()))

        self.stderr_lines.clear()
        self._buffer = b""
        proc = QProcess(self)
        proc.setProcessEnvironment(env)
        proc.setProcessChannelMode(QProcess.SeparateChannels)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)

        def _on_proc_error(err):
            self._record_event(f"QProcess errorOccurred: {err}")

        proc.errorOccurred.connect(_on_proc_error)
        program = cmd[0]
        args = cmd[1:]
        proc.setWorkingDirectory(root)
        self._record_event(f"Starting worker: {program}")
        proc.start(program, args)
        self._proc = proc
        self._active_runtime_dir = cur_rt
        if not proc.waitForStarted(6000):
            err = f"Failed to start Python worker process:\n{program}"
            self.last_error = err
            self._record_event(f"ERROR: {err}")
            self.loadError.emit(err)
            return False
        self._record_event(f"Worker started (PID={proc.processId()})")
        return True

    def quit_worker(self):
        self._loading = False
        if self.is_running():
            self._send({"cmd": "quit", "id": self._alloc_id()})
        self._kill_tree()

    def _kill_worker(self):
        self._kill_tree()

    def _kill_tree(self):
        """Kill the entire worker process tree (including uv launcher child processes) on Windows."""
        if not self._proc:
            return
        pid = int(self._proc.processId() or 0)
        if pid > 0 and os.name == "nt":
            try:
                import subprocess
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    capture_output=True,
                    timeout=4,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            except Exception:
                pass
        if self.is_running():
            try:
                self._proc.kill()
            except Exception:
                pass

    def _on_idle(self):
        if not self.is_running():
            return
        if self._busy or self._loading:
            self._restart_idle_timer()
            return
        self._loaded = False
        self.quit_worker()

    def _restart_idle_timer(self):
        if self._idle_min and self._idle_min > 0:
            self._idle_timer.start(self._idle_min * 60 * 1000)
        else:
            self._idle_timer.stop()

    def _touch(self):
        self._restart_idle_timer()

    # -- protocol -----------------------------------------------------------
    def _alloc_id(self) -> str:
        i = self._next_id
        self._next_id += 1
        return f"r{i}"

    def _send(self, obj: dict):
        if not self.is_running():
            return
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        self._proc.write(data)
        self._proc.waitForBytesWritten(1000)

    def _on_stdout(self):
        if not self._proc:
            return
        raw = bytes(self._proc.readAllStandardOutput())
        self._buffer += raw
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line.decode("utf-8", "replace"))
            except Exception:
                continue
            self._dispatch(msg)

    def _dispatch(self, msg: dict):
        event = msg.get("event")

        if event == "load_stage":
            st = str(msg.get("stage", ""))
            dt = str(msg.get("detail", ""))
            self.last_stage = f"load:{st} ({dt})"
            self._record_event(f"load_stage: {st} | {dt}")
            self.loadStage.emit(st, dt)
        elif event == "stage":
            st = str(msg.get("stage", ""))
            self.last_stage = f"infer:{st}"
            self._record_event(f"infer_stage: {st}")
            self.inferStage.emit(st)
        elif event == "delta":
            self._infer_tokens = int(msg.get("tokens", 0) or 0)
            self._infer_text = str(msg.get("text", ""))
            self.last_stage = f"decoding ({self._infer_tokens} tokens)"
            self.inferDelta.emit(self._infer_text,
                                 self._infer_tokens,
                                 float(msg.get("rate", 0.0)),
                                 float(msg.get("ram_mb", -1)))
        elif event == "done":
            self._busy = False
            self._aborting = False
            self.last_stage = f"done (tokens={msg.get('tokens')}, aborted={msg.get('aborted')})"
            self._record_event(self.last_stage)
            self._touch()
            payload = {k: msg.get(k) for k in
                       ("text", "tokens", "elapsed", "aborted")}
            self.inferDone.emit(payload)
        elif event == "error":
            self._busy = False
            self._aborting = False
            err = str(msg.get("error", "unknown"))
            self.last_error = err
            self.last_stage = f"infer_error: {err}"
            self._record_event(f"ERROR: {err}")
            self._touch()
            self.inferError.emit(err)
        elif "ok" in msg:
            if msg.get("ok") and ("device" in msg):
                self._loading = False
                self._loaded = True
                self._device_info = f"{msg.get('device')} · {msg.get('ram_mb', 0):.0f}MB"
                self.last_stage = f"model_ready ({self._device_info}, {msg.get('load_seconds', 0)}s)"
                self._record_event(self.last_stage)
                self.loadDone.emit({
                    "device": msg.get("device"),
                    "ram_mb": msg.get("ram_mb"),
                    "load_seconds": msg.get("load_seconds", 0),
                })
            elif not msg.get("ok") and "error" in msg \
                    and msg.get("id") == getattr(self, "_load_id", ""):
                self._loading = False
                err = str(msg["error"])
                self.last_error = err
                self.last_stage = f"load_error: {err}"
                self._record_event(f"LOAD_ERROR: {err}")
                self.loadError.emit(err)

    def _on_stderr(self):
        if not self._proc:
            return
        raw = bytes(self._proc.readAllStandardError()).decode("utf-8", "replace")
        for ln in raw.splitlines():
            ln_s = ln.rstrip()
            if ln_s:
                self.stderr_lines.append(ln_s)
                if len(self.stderr_lines) > 400:
                    self.stderr_lines = self.stderr_lines[-400:]

    def _on_finished(self, exit_code: int = 0, exit_status=None):
        # Drain any remaining stdout/stderr bytes before closing
        self._on_stdout()
        self._on_stderr()
        self.last_exit_code = int(exit_code or 0)
        killed_on_abort = self._killing_for_abort
        was_loading = self._loading
        was_busy = self._busy
        crashed = (was_loading or was_busy or self._loaded) and not killed_on_abort

        self._loading = False
        self._loaded = False
        self._busy = False
        self._proc = None
        self._killing_for_abort = False

        self._record_event(
            f"Worker exited (code={self.last_exit_code}, was_loading={was_loading}, "
            f"was_busy={was_busy}, killed_on_abort={killed_on_abort})"
        )

        if killed_on_abort and was_busy:
            self._aborting = False
            try:
                self.inferDone.emit({
                    "text": self._infer_text,
                    "tokens": self._infer_tokens,
                    "elapsed": max(0.0, time.time() - self._infer_started_at),
                    "aborted": True,
                })
            except RuntimeError:
                pass
            return

        if was_loading:
            tail = "\n".join(self.stderr_lines[-20:]) if self.stderr_lines else f"Worker exited with code {self.last_exit_code}"
            err_msg = f"Worker exited during model load (code {self.last_exit_code}):\n\n{tail}"
            self.last_error = err_msg
            try:
                self.loadError.emit(err_msg)
            except RuntimeError:
                pass
            return

        if was_busy:
            tail = "\n".join(self.stderr_lines[-20:]) if self.stderr_lines else f"Worker exited with code {self.last_exit_code}"
            err_msg = f"Worker exited during inference (code {self.last_exit_code}):\n\n{tail}"
            self.last_error = err_msg
            try:
                self.inferError.emit(err_msg)
            except RuntimeError:
                pass
            return

        try:
            self.workerGone.emit(crashed)
        except RuntimeError:
            pass

    # -- requests -----------------------------------------------------------
    def ping(self):
        if not self.is_running():
            if not self.ensure_started():
                return
        self._send({"cmd": "ping", "id": self._alloc_id()})

    def load(self, model_dir: str, device: str, precision: str,
             threads: int, low_mem: bool):
        if not self.ensure_started():
            return
        self._loading = True
        self._load_id = self._alloc_id()
        self.last_stage = "loading_requested"
        self._record_event(f"Sending load command (device={device}, precision={precision})")
        self._send({
            "cmd": "load",
            "id": self._load_id,
            "model_dir": model_dir,
            "device": device,
            "precision": precision,
            "threads": threads,
            "low_mem": low_mem,
        })

    def infer(self, image_path: str, resolution: int,
              max_new_tokens: int, temperature: float):
        if not self.is_running():
            return
        self._busy = True
        self._aborting = False
        self._killing_for_abort = False
        self._infer_started_at = time.time()
        self._infer_tokens = 0
        self._infer_text = ""
        self.last_stage = f"infer_requested (res={resolution}, max_tokens={max_new_tokens})"
        self._record_event(self.last_stage)
        self._touch()
        self._send({
            "cmd": "infer",
            "id": self._alloc_id(),
            "image": image_path,
            "resolution": int(resolution),
            "max_new_tokens": int(max_new_tokens),
            "temperature": float(temperature),
        })

    def abort(self):
        if not self.is_running():
            return
        self._aborting = True
        self._record_event("Abort requested by user")
        self._send({"cmd": "abort", "id": self._alloc_id()})
        if self._infer_tokens == 0:
            QTimer.singleShot(1500, self._force_stop_if_still_prefilling)

    def _force_stop_if_still_prefilling(self):
        if self._busy and self._aborting and self._infer_tokens == 0 and self.is_running():
            self._killing_for_abort = True
            self._kill_tree()

    def device_info(self) -> str:
        return self._device_info
