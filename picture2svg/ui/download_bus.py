# -*- coding: utf-8 -*-
"""Global background download manager for Runtime Environment & Model weights.

Lives across the application lifetime so that when the user clicks 'Save & Close'
on SettingsDialog while downloads are active:
  1. Both downloads continue uninterrupted in the background;
  2. MainWindow's bottom StatusBar automatically shows dedicated progress bars
     for 'Runtime Environment' and 'Model Download';
  3. Re-opening SettingsDialog seamlessly re-attaches to the live progress & logs.
"""
from typing import List, Optional
from PySide6.QtCore import QObject, QThread, Signal

from picture2svg.core import env_manager, model_manager

TOTAL_MODEL_BYTES = sum(model_manager.REQUIRED_FILES.values())


class _EnvWorkerThread(QThread):
    logLine = Signal(str)
    progress = Signal(int, str)
    finishedResult = Signal(bool, str)

    def __init__(self, runtime_dir: str, profile: str, use_mirror: bool):
        super().__init__()
        self.runtime_dir = runtime_dir
        self.profile = profile
        self.use_mirror = use_mirror
        self._cancel = False
        self._installer = None

    def cancel(self):
        self._cancel = True
        if self._installer:
            self._installer.cancel()

    def run(self):
        self._installer = env_manager.RuntimeInstaller(
            runtime_dir=self.runtime_dir,
            profile=self.profile,
            use_pypi_mirror=self.use_mirror,
            on_log=self.logLine.emit,
            on_progress=self.progress.emit,
            should_cancel=lambda: self._cancel,
        )
        ok, summary = self._installer.run()
        self.finishedResult.emit(ok, summary)


class _ModelWorkerThread(QThread):
    progress = Signal(int, str)
    finishedResult = Signal(bool, str)

    def __init__(self, model_dir: str, source: str):
        super().__init__()
        self.model_dir = model_dir
        self.source = source
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _completed_bytes_before(self, active_name: str, active_done: int) -> int:
        done_sum = 0
        for name, expected in model_manager.REQUIRED_FILES.items():
            if name == active_name:
                done_sum += min(active_done, expected)
            else:
                import os
                p = os.path.join(self.model_dir, name)
                if model_manager._file_ok(p, expected):
                    done_sum += expected
                elif os.path.exists(p + ".part"):
                    done_sum += min(os.path.getsize(p + ".part"), expected)
        return done_sum

    def run(self):
        def cb(info):
            kind = info.get("kind", "")
            name = info.get("name", "")
            if kind == "start":
                miss = info.get("total_missing", 0)
                have_all = max(0, TOTAL_MODEL_BYTES - miss)
                pct = int(100 * have_all / max(TOTAL_MODEL_BYTES, 1))
                self.progress.emit(
                    pct,
                    f"Starting model download ({have_all/1e6:.0f} / {TOTAL_MODEL_BYTES/1e6:.0f} MB)…",
                )
            elif kind == "progress":
                done = int(info.get("done", 0))
                total = int(info.get("total", 0))
                spd = float(info.get("speed", 0.0)) / 1e6
                overall_done = self._completed_bytes_before(name, done)
                pct = max(1, min(99, int(100 * overall_done / max(TOTAL_MODEL_BYTES, 1))))
                self.progress.emit(
                    pct,
                    f"{name}: {done/1e6:.0f}/{total/1e6:.0f} MB ({spd:.1f} MB/s)",
                )
            elif kind == "file_done":
                overall_done = self._completed_bytes_before("", 0)
                pct = min(99, int(100 * overall_done / max(TOTAL_MODEL_BYTES, 1)))
                self.progress.emit(pct, f"● Completed {name}")
            elif kind in ("retry", "err"):
                overall_done = self._completed_bytes_before("", 0)
                pct = int(100 * overall_done / max(TOTAL_MODEL_BYTES, 1))
                self.progress.emit(
                    pct, f"Retrying {name}… {info.get('error', '')[:60]}"
                )
            elif kind == "finished":
                ok = bool(info.get("ok"))
                self.progress.emit(
                    100 if ok else 0,
                    "● Model ready (6,684 MB verified)" if ok else "● Verification failed",
                )

        try:
            dl = model_manager.ModelDownloader(
                self.model_dir,
                self.source,
                progress=cb,
                should_cancel=lambda: self._cancel,
            )
            ok = dl.run()
            self.finishedResult.emit(
                ok,
                "● Model ready (all 13 files verified)" if ok else "● Model download incomplete",
            )
        except Exception as e:
            self.finishedResult.emit(False, f"Error: {e}")


class DownloadBus(QObject):
    # Environment download signals
    envStarted = Signal()
    envLog = Signal(str)
    envProgress = Signal(int, str)
    envFinished = Signal(bool, str)

    # Model download signals
    modelStarted = Signal()
    modelProgress = Signal(int, str)
    modelFinished = Signal(bool, str)

    def __init__(self):
        super().__init__()
        self._env_thread: Optional[_EnvWorkerThread] = None
        self.env_pct: int = 0
        self.env_text: str = ""
        self.env_logs: List[str] = []

        self._model_thread: Optional[_ModelWorkerThread] = None
        self.model_pct: int = 0
        self.model_text: str = ""

    # ---- Runtime Environment Download ----
    def is_env_running(self) -> bool:
        return self._env_thread is not None and self._env_thread.isRunning()

    def start_env_download(self, runtime_dir: str, profile: str, use_mirror: bool):
        if self.is_env_running():
            return
        self.env_pct = 0
        self.env_text = "Initializing runtime installer…"
        self.env_logs.clear()

        t = _EnvWorkerThread(runtime_dir, profile, use_mirror)
        t.logLine.connect(self._on_env_log)
        t.progress.connect(self._on_env_prog)
        t.finishedResult.connect(self._on_env_done)
        self._env_thread = t
        self.envStarted.emit()
        t.start()

    def _on_env_log(self, line: str):
        self.env_logs.append(line)
        if len(self.env_logs) > 400:
            self.env_logs = self.env_logs[-400:]
        self.envLog.emit(line)

    def _on_env_prog(self, pct: int, text: str):
        self.env_pct = max(0, min(100, pct))
        self.env_text = text
        self.envProgress.emit(self.env_pct, text)

    def _on_env_done(self, ok: bool, summary: str):
        self.env_pct = 100 if ok else self.env_pct
        self.env_text = summary
        self.envFinished.emit(ok, summary)

    # ---- Model Weights Download ----
    def is_model_running(self) -> bool:
        return self._model_thread is not None and self._model_thread.isRunning()

    def start_model_download(self, model_dir: str, source: str):
        if self.is_model_running():
            return
        self.model_pct = 0
        self.model_text = "Connecting to model repository…"

        t = _ModelWorkerThread(model_dir, source)
        t.progress.connect(self._on_model_prog)
        t.finishedResult.connect(self._on_model_done)
        self._model_thread = t
        self.modelStarted.emit()
        t.start()

    def _on_model_prog(self, pct: int, text: str):
        self.model_pct = max(0, min(100, pct))
        self.model_text = text
        self.modelProgress.emit(self.model_pct, text)

    def _on_model_done(self, ok: bool, summary: str):
        self.model_pct = 100 if ok else self.model_pct
        self.model_text = summary
        self.modelFinished.emit(ok, summary)


DOWNLOAD_BUS = DownloadBus()
