# -*- coding: utf-8 -*-
"""QProcess bridge to the inference worker subprocess.

In the lightweight single-file Picture2SVG.exe architecture, the GUI executable
does NOT bundle multi-gigabyte PyTorch/CUDA DLLs. Instead, it launches the
user's configured Runtime Environment python.exe (installed via Settings ->
Runtime Environment from official python.org & pytorch.org links) and passes
the bundled `worker_src` directory on PYTHONPATH.
"""
import json
import os
import sys
import time

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from picture2svg.core.env_manager import resolve_python_exe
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

    # -- process management -------------------------------------------------
    def _worker_cmd(self):
        rt_dir = SETTINGS.get("runtime_dir", "")
        py_exe = resolve_python_exe(rt_dir)
        if py_exe:
            return [py_exe, "-u", "-m", "picture2svg.core.worker"]
        if not getattr(sys, "frozen", False):
            return [sys.executable, "-u", "-m", "picture2svg.core.worker"]
        return []

    def is_running(self) -> bool:
        return (self._proc is not None
                and self._proc.state() != QProcess.NotRunning)

    def is_loaded(self) -> bool:
        return self._loaded

    def is_busy(self) -> bool:
        return self._busy

    def ensure_started(self, idle_min: int = 15):
        self._idle_min = idle_min
        self._restart_idle_timer()
        cur_rt = SETTINGS.get("runtime_dir", "")
        if self.is_running() and self._active_runtime_dir == cur_rt:
            return
        if self.is_running():
            self.quit_worker()

        cmd = self._worker_cmd()
        if not cmd:
            self.loadError.emit("Runtime Environment not configured. Please install it in Settings -> Runtime Environment.")
            return

        root = _worker_pythonpath()
        env = QProcessEnvironment.systemEnvironment()
        py_path = env.value("PYTHONPATH", "")
        if root not in py_path:
            env.insert("PYTHONPATH", (root + os.pathsep + py_path) if py_path else root)
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("HF_HUB_OFFLINE", "1")

        proc = QProcess(self)
        proc.setProcessEnvironment(env)
        proc.setProcessChannelMode(QProcess.SeparateChannels)
        proc.readyReadStandardOutput.connect(self._on_stdout)
        proc.readyReadStandardError.connect(self._on_stderr)
        proc.finished.connect(self._on_finished)

        def _on_proc_error(err):
            try:
                self.workerGone.emit(True)
            except RuntimeError:
                pass

        proc.errorOccurred.connect(_on_proc_error)
        program = cmd[0]
        args = cmd[1:]
        proc.setWorkingDirectory(root)
        proc.start(program, args)
        self._proc = proc
        self._active_runtime_dir = cur_rt

    def quit_worker(self):
        if self.is_running():
            self._send({"cmd": "quit", "id": self._alloc_id()})
        QTimer.singleShot(300, self._kill_worker)

    def _kill_worker(self):
        if self.is_running():
            self._proc.kill()

    def _on_idle(self):
        if not self.is_running():
            return
        if self._busy:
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
            self.loadStage.emit(str(msg.get("stage", "")), str(msg.get("detail", "")))
        elif event == "stage":
            self.inferStage.emit(str(msg.get("stage", "")))
        elif event == "delta":
            self._infer_tokens = int(msg.get("tokens", 0) or 0)
            self._infer_text = str(msg.get("text", ""))
            self.inferDelta.emit(self._infer_text,
                                 self._infer_tokens,
                                 float(msg.get("rate", 0.0)),
                                 float(msg.get("ram_mb", -1)))
        elif event == "done":
            self._busy = False
            self._aborting = False
            self._touch()
            payload = {k: msg.get(k) for k in
                       ("text", "tokens", "elapsed", "aborted")}
            self.inferDone.emit(payload)
        elif event == "error":
            self._busy = False
            self._aborting = False
            self._touch()
            self.inferError.emit(str(msg.get("error", "unknown")))
        elif "ok" in msg:
            if msg.get("ok") and ("device" in msg):
                self._loaded = True
                self._device_info = f"{msg.get('device')} · {msg.get('ram_mb', 0):.0f}MB"
                self.loadDone.emit({
                    "device": msg.get("device"),
                    "ram_mb": msg.get("ram_mb"),
                    "load_seconds": msg.get("load_seconds", 0),
                })
            elif not msg.get("ok") and "error" in msg \
                    and msg.get("id") == getattr(self, "_load_id", ""):
                self.loadError.emit(str(msg["error"]))

    def _on_stderr(self):
        if self._proc:
            _ = bytes(self._proc.readAllStandardError())

    def _on_finished(self):
        killed_on_abort = self._killing_for_abort
        was_busy = self._busy
        crashed = self._loaded and not killed_on_abort
        self._loaded = False
        self._busy = False
        self._proc = None
        self._killing_for_abort = False
        if killed_on_abort and was_busy:
            # Stopped during vision prefill: nothing was produced yet, so report
            # an immediate, clean abort instead of an empty completion.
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
        try:
            self.workerGone.emit(crashed)
        except RuntimeError:
            pass

    # -- requests -----------------------------------------------------------
    def ping(self):
        if not self.is_running():
            self.ensure_started()
        self._send({"cmd": "ping", "id": self._alloc_id()})

    def load(self, model_dir: str, device: str, precision: str,
             threads: int, low_mem: bool):
        self.ensure_started()
        self._load_id = self._alloc_id()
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
        """Stop the current generation.

        During decoding the worker honours this within one token. During the
        vision prefill phase (which can take ~60 s on CPU) no stopping check can
        run, so if no token has been produced after a short grace period we
        terminate the worker process; nothing has been generated yet, so this
        loses no work and the next run reloads the model in ~2 s.
        """
        if not self.is_running():
            return
        self._aborting = True
        self._send({"cmd": "abort", "id": self._alloc_id()})
        if self._infer_tokens == 0:
            QTimer.singleShot(1500, self._force_stop_if_still_prefilling)

    def _force_stop_if_still_prefilling(self):
        if self._busy and self._aborting and self._infer_tokens == 0 and self.is_running():
            self._killing_for_abort = True
            self._proc.kill()

    def device_info(self) -> str:
        return self._device_info
