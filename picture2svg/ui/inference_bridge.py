# -*- coding: utf-8 -*-
"""QProcess bridge to the inference worker subprocess.

Lifecycle:
  ensure_started() spawns `python -u -m picture2svg.core.worker` (dev) or
  `<exe> --worker` (packaged). Requests get incrementing ids; events are
  dispatched through Qt signals. Idle timer sends `quit` after N minutes.
"""
import json
import os
import sys
import time

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal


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
        self._last_active = 0.0

    # -- process management -------------------------------------------------
    def _worker_cmd(self):
        if getattr(sys, "frozen", False):
            return [sys.executable, "--worker"]
        return [sys.executable, "-u", "-m", "picture2svg.core.worker"]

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
        if self.is_running():
            return
        app_dir = os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))   # repo root (picture2svg/..)
        env = QProcessEnvironment.systemEnvironment()
        py_path = env.value("PYTHONPATH", "")
        root = app_dir
        if root not in py_path:
            env.insert("PYTHONPATH", (py_path + os.pathsep + root) if py_path else root)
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
                pass  # app tearing down

        proc.errorOccurred.connect(_on_proc_error)
        cmd = self._worker_cmd()
        program = cmd[0]
        args = cmd[1:]
        if not getattr(sys, "frozen", False):
            proc.setWorkingDirectory(root)
        proc.start(program, args)
        self._proc = proc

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
            self.inferDelta.emit(str(msg.get("text", "")),
                                 int(msg.get("tokens", 0)),
                                 float(msg.get("rate", 0.0)),
                                 float(msg.get("ram_mb", -1)))
        elif event == "done":
            self._busy = False
            self._touch()
            payload = {k: msg.get(k) for k in
                       ("text", "tokens", "elapsed", "aborted")}
            self.inferDone.emit(payload)
        elif event == "error":
            self._busy = False
            self._touch()
            self.inferError.emit(str(msg.get("error", "unknown")))
        elif "ok" in msg:  # terminal response to load/ping/unload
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
            # worker logs / model prints -> keep for debugging console only
            _ = bytes(self._proc.readAllStandardError())

    def _on_finished(self):
        crashed = self._loaded  # if it died while loaded, that's a crash
        self._loaded = False
        self._busy = False
        self._proc = None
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
        self._send({"cmd": "abort", "id": self._alloc_id()})

    def device_info(self) -> str:
        return self._device_info
