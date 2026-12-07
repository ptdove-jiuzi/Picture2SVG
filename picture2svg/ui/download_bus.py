# -*- coding: utf-8 -*-
"""Global background download manager for Runtime Environment & Model weights.

Lives across the application lifetime so that when the user clicks 'Save & Close'
on SettingsDialog while downloads are active:
  1. Both downloads continue uninterrupted in the background;
  2. MainWindow's bottom StatusBar automatically shows dedicated progress bars
     for 'Runtime Environment' and 'Model Download';
  3. Re-opening SettingsDialog seamlessly re-attaches to the live progress & logs.
"""
from typing import Callable, Dict, List, Optional
from PySide6.QtCore import QObject, QThread, Signal

from picture2svg.core import env_discovery, env_manager, model_manager, updater
from picture2svg.settings import SETTINGS

TOTAL_MODEL_BYTES = sum(model_manager.REQUIRED_FILES.values())


class _EnvWorkerThread(QThread):
    logLine = Signal(str)
    progress = Signal(int, str)
    finishedResult = Signal(bool, str)

    def __init__(self, job_factory: Callable, is_reuse: bool = False):
        super().__init__()
        self.job_factory = job_factory
        self.is_reuse = is_reuse
        self.result = {}
        self._cancel = False
        self._job = None

    def cancel(self):
        self._cancel = True
        if self._job:
            self._job.cancel()

    def run(self):
        self._job = self.job_factory(
            on_log=self.logLine.emit,
            on_progress=self.progress.emit,
            should_cancel=lambda: self._cancel,
        )
        ok, summary = self._job.run()
        self.result = getattr(self._job, "result", {}) or {}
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
            elif kind == "probe":
                res = info.get("results") or []
                parts = [f"{s} {sp:.1f}" for s, sp in res if sp > 0]
                best = res[0][0] if res else self.source
                msg = f"Speed test: {' · '.join(parts)} MB/s -> using {best}" if parts else f"Using source {best}"
                self.progress.emit(1, msg)
            elif kind == "progress":
                done = int(info.get("done", 0))
                total = int(info.get("total", 0))
                ov_done = info.get("overall_done")
                ov_total = info.get("overall_total") or TOTAL_MODEL_BYTES
                spd = float(info.get("speed", 0.0)) / 1e6
                conns = int(info.get("conns", 1) or 1)
                src = str(info.get("source", "") or self.source)
                if ov_done is None:
                    ov_done = self._completed_bytes_before(name, done)
                pct = max(1, min(99, int(100 * int(ov_done) / max(int(ov_total), 1))))
                rem_bytes = max(0, int(ov_total) - int(ov_done))
                eta_s = (rem_bytes / float(info.get("speed", 0.0))) if float(info.get("speed", 0.0)) > 1e4 else 0
                eta_txt = f" · ETA {int(eta_s // 60)}m{int(eta_s % 60):02d}s" if eta_s > 0 else ""
                conn_txt = f" · {conns} conn" if conns > 1 else ""
                self.progress.emit(
                    pct,
                    f"{name}: {done/1e6:.0f}/{total/1e6:.0f} MB{conn_txt} · {spd:.1f} MB/s{eta_txt} · {src}",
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
            conns = int(SETTINGS.get("download_connections", 8) or 8)
            dl = model_manager.ModelDownloader(
                self.model_dir,
                self.source,
                progress=cb,
                should_cancel=lambda: self._cancel,
                connections=conns,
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

        def _make(**kw):
            return env_manager.RuntimeInstaller(
                runtime_dir=runtime_dir,
                profile=profile,
                use_pypi_mirror=use_mirror,
                **kw,
            )

        t = _EnvWorkerThread(_make, is_reuse=False)
        t.logLine.connect(self._on_env_log)
        t.progress.connect(self._on_env_prog)
        t.finishedResult.connect(self._on_env_done)
        self._env_thread = t
        self.envStarted.emit()
        t.start()

    def start_env_reuse(self, candidate: dict, use_mirror: bool):
        if self.is_env_running():
            return
        self.env_pct = 0
        self.env_text = f"Configuring {candidate.get('label', 'environment')}…"
        self.env_logs.clear()

        def _make(**kw):
            return env_manager.RuntimeReuser(
                candidate=candidate,
                use_pypi_mirror=use_mirror,
                **kw,
            )

        t = _EnvWorkerThread(_make, is_reuse=True)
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
        if ok and self._env_thread is not None:
            if self._env_thread.is_reuse:
                res = self._env_thread.result or {}
                env_dir = res.get("env_dir", "")
                if env_dir:
                    SETTINGS["runtime_dir"] = env_dir
                    SETTINGS["runtime_overlay_dir"] = res.get("overlay_dir", "")
                    SETTINGS["runtime_overlay_for"] = env_manager.normalize_runtime_dir(env_dir)
                    SETTINGS["runtime_source"] = res.get("label", "reused")
                    SETTINGS.save()
                    env_manager.invalidate_runtime_cache()
            else:
                SETTINGS["runtime_overlay_dir"] = ""
                SETTINGS["runtime_overlay_for"] = ""
                SETTINGS["runtime_source"] = "installed"
                SETTINGS.save()
                env_manager.invalidate_runtime_cache()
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


class _EnvScanThread(QThread):
    progressText = Signal(str)
    finishedScan = Signal(list, list)

    def run(self):
        envs = env_discovery.discover_envs(progress=self.progressText.emit)
        roots = [str(e.get("app_root", "")) for e in envs if e.get("app_root")]
        models = env_discovery.discover_model_dirs(roots)
        self.finishedScan.emit(envs, models)


class EnvScanner(QObject):
    """App-lifetime background scanner for existing ComfyUI/Conda/AI environments & models."""
    scanStarted = Signal()
    scanProgress = Signal(str)
    scanFinished = Signal(list, list)

    def __init__(self):
        super().__init__()
        self._thread: Optional[_EnvScanThread] = None
        self.results: List[dict] = []
        self.model_dirs: List[str] = []
        self.scanned: bool = False

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def scan(self, force: bool = False):
        if self.is_running():
            return
        if self.scanned and not force:
            self.scanFinished.emit(self.results, self.model_dirs)
            return
        t = _EnvScanThread(self)
        t.progressText.connect(self.scanProgress)
        t.finishedScan.connect(self._on_done)
        self._thread = t
        self.scanStarted.emit()
        t.start()

    def _on_done(self, envs: list, models: list):
        self.results = list(envs or [])
        self.model_dirs = list(models or [])
        self.scanned = True
        self.scanFinished.emit(self.results, self.model_dirs)

    def wait(self, ms: int = 5000) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.wait(ms)


ENV_SCANNER = EnvScanner()


class _UpdateCheckThread(QThread):
    finishedCheck = Signal(dict)

    def run(self):
        res = updater.check_latest_release()
        self.finishedCheck.emit(res)


class _UpdateDownloadThread(QThread):
    progress = Signal(int, str)
    finishedDownload = Signal(bool, str, str)

    def __init__(self, release_info: dict):
        super().__init__()
        self.release_info = dict(release_info)
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        ok, mode_or_err, dest = updater.download_update(
            self.release_info,
            progress=self.progress.emit,
            should_cancel=lambda: self._cancel,
        )
        self.finishedDownload.emit(ok, mode_or_err, dest)


class UpdateManager(QObject):
    """App-lifetime manager for GitHub update checking and one-click downloading."""
    checkStarted = Signal()
    checkFinished = Signal(dict)
    downloadStarted = Signal()
    downloadProgress = Signal(int, str)
    downloadFinished = Signal(bool, str, str)

    def __init__(self):
        super().__init__()
        self._check_thread: Optional[_UpdateCheckThread] = None
        self._dl_thread: Optional[_UpdateDownloadThread] = None
        self.last_release: Optional[Dict[str, object]] = None
        self.checking: bool = False
        self.downloading: bool = False
        self.last_silent: bool = False
        self.dl_pct: int = 0
        self.dl_text: str = ""

    def is_checking(self) -> bool:
        return bool(self.checking)

    def is_downloading(self) -> bool:
        return bool(self.downloading)

    def check_updates(self, silent: bool = False) -> None:
        if self._check_thread is not None and self._check_thread.isRunning():
            return
        self.checking = True
        self.last_silent = silent
        t = _UpdateCheckThread(self)
        t.finishedCheck.connect(self._on_checked)
        self._check_thread = t
        self.checkStarted.emit()
        t.start()

    def _on_checked(self, info: dict) -> None:
        self.checking = False
        self.last_release = dict(info or {})
        self.checkFinished.emit(self.last_release)

    def start_update(self, release_info: Optional[dict] = None) -> None:
        if self._dl_thread is not None and self._dl_thread.isRunning():
            return
        rel = release_info or self.last_release
        if not rel or not rel.get("ok"):
            return
        self.downloading = True
        self.dl_pct = 0
        self.dl_text = ""
        t = _UpdateDownloadThread(rel)
        t.progress.connect(self._on_dl_prog)
        t.finishedDownload.connect(self._on_downloaded)
        self._dl_thread = t
        self.downloadStarted.emit()
        t.start()

    def _on_dl_prog(self, pct: int, text: str) -> None:
        self.dl_pct = max(0, min(100, int(pct)))
        self.dl_text = text or ""
        self.downloadProgress.emit(self.dl_pct, self.dl_text)

    def cancel_update(self) -> None:
        if self._dl_thread is not None:
            self._dl_thread.cancel()

    def _on_downloaded(self, ok: bool, mode_or_err: str, dest: str) -> None:
        self.downloading = False
        self.downloadFinished.emit(ok, mode_or_err, dest)

    def wait_all(self, ms: int = 5000) -> None:
        for t in (self._check_thread, self._dl_thread):
            if t is not None and t.isRunning():
                t.wait(ms)


UPDATE_MANAGER = UpdateManager()
