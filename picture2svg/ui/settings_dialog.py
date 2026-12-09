# -*- coding: utf-8 -*-
"""Settings dialog: Language & Inference, Runtime Environment (Official PyTorch), Model Directory, DeepSeek API, About."""
from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from picture2svg.core import env_manager, model_manager, updater
from picture2svg.core.hw_probe import gpu_info, memory_info, recommend_precision
from picture2svg.i18n import current_lang, set_lang, tr
from picture2svg.ui.animations import fade_in_widget
from picture2svg.ui.download_bus import DOWNLOAD_BUS, ENV_SCANNER, UPDATE_MANAGER
from picture2svg.ui.icons import app_icon, app_logo_pixmap, icon_refresh, icon_update
from picture2svg.ui.theme import current_theme, on_theme_changed, palette, set_theme


class _RuntimeProbeThread(QThread):
    resultReady = Signal(str, dict)

    def __init__(self, runtime_dir: str, force_refresh: bool = False, overlay_dir: str = "", parent=None):
        super().__init__(parent)
        self.runtime_dir = runtime_dir
        self.force_refresh = force_refresh
        self.overlay_dir = overlay_dir

    def run(self):
        if self.force_refresh:
            env_manager.invalidate_runtime_cache(self.runtime_dir)
        info = env_manager.validate_runtime_dir(
            self.runtime_dir,
            use_cache=not self.force_refresh,
            overlay_dir=self.overlay_dir,
        )
        self.resultReady.emit(self.runtime_dir, info)


class RuntimeWidget(QWidget):
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._probe_thread: _RuntimeProbeThread = None

        lay = QFormLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self.lbl_dir = QLabel()
        self.dir_edit = QLineEdit(settings.get("runtime_dir", ""))
        self.browse_btn = QPushButton()
        self.browse_btn.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.dir_edit, 1)
        row.addWidget(self.browse_btn)
        wrap = QWidget()
        wrap.setLayout(row)
        lay.addRow(self.lbl_dir, wrap)

        self.lbl_status_title = QLabel()
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        lay.addRow(self.lbl_status_title, self.status_label)

        # Detected local AI environments row (ComfyUI / Conda / SD WebUI)
        self.lbl_detected = QLabel()
        det_row = QHBoxLayout()
        self.found_combo = QComboBox()
        self.found_combo.setMinimumWidth(260)
        self.found_combo.currentIndexChanged.connect(self._on_found_changed)
        self.scan_btn = QPushButton()
        self.scan_btn.clicked.connect(lambda: ENV_SCANNER.scan(force=True))
        self.use_btn = QPushButton()
        self.use_btn.setStyleSheet(
            "QPushButton { background:#059669; color:#FFFFFF; border:1px solid #34D399; "
            "border-radius:6px; padding:4px 12px; font-weight:700; }"
            "QPushButton:hover { background:#047857; }"
            "QPushButton:disabled { background:#131B2E; color:#475569; border-color:#1E293B; }"
        )
        self.use_btn.setEnabled(False)
        self.use_btn.clicked.connect(self._use_selected_env)
        det_row.addWidget(self.found_combo, 1)
        det_row.addWidget(self.scan_btn)
        det_row.addWidget(self.use_btn)
        det_wrap = QWidget()
        det_wrap.setLayout(det_row)
        lay.addRow(self.lbl_detected, det_wrap)

        self.found_hint = QLabel("")
        self.found_hint.setWordWrap(True)
        lay.addRow("", self.found_hint)

        self.cuda_tip_card = QFrame()
        self.cuda_tip_card.setObjectName("CudaTipCard")
        tip_lay = QVBoxLayout(self.cuda_tip_card)
        tip_lay.setContentsMargins(11, 8, 11, 9)
        tip_lay.setSpacing(0)
        self.cuda_tip_label = QLabel()
        self.cuda_tip_label.setWordWrap(True)
        tip_lay.addWidget(self.cuda_tip_label)
        lay.addRow("", self.cuda_tip_card)

        self.lbl_prof = QLabel()
        self.prof_combo = QComboBox()
        for key in ("auto", "cuda128", "cuda130", "cuda126", "cuda124", "cuda118", "cpu"):
            self.prof_combo.addItem("", key)
        saved_prof = settings.get("runtime_profile", "auto")
        p_idx = self.prof_combo.findData(saved_prof)
        if p_idx < 0:
            p_idx = 0
        self.prof_combo.setCurrentIndex(p_idx)
        lay.addRow(self.lbl_prof, self.prof_combo)

        self.lbl_pypi = QLabel()
        self.pypi_combo = QComboBox()
        self.pypi_combo.addItem("", False)
        self.pypi_combo.addItem("", True)
        self.pypi_combo.setCurrentIndex(1 if settings.get("use_pypi_mirror", False) else 0)
        lay.addRow(self.lbl_pypi, self.pypi_combo)

        act_row = QHBoxLayout()
        self.install_btn = QPushButton()
        self.install_btn.clicked.connect(self._install)
        self.switch_managed_btn = QPushButton()
        self.switch_managed_btn.clicked.connect(self._switch_to_managed_runtime)
        self.check_btn = QPushButton()
        self.check_btn.clicked.connect(lambda: self._refresh_status(force=True))
        act_row.addWidget(self.install_btn, 1)
        act_row.addWidget(self.switch_managed_btn)
        act_row.addWidget(self.check_btn)
        w_act = QWidget()
        w_act.setLayout(act_row)
        lay.addRow("", w_act)

        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setFixedHeight(16)
        self.prog_bar.setTextVisible(True)
        self.prog_bar.setFormat("%p%")
        lay.addRow("", self.prog_bar)

        self.prog_label = QLabel("")
        self.prog_label.setStyleSheet("color:#38BDF8; font-size:11.5px;")
        self.prog_label.setWordWrap(True)
        lay.addRow("", self.prog_label)

        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(86)
        lay.addRow("", self.log_box)

        self.note_label = QLabel()
        self.note_label.setStyleSheet("color:#64748B; font-size:11px;")
        self.note_label.setWordWrap(True)
        lay.addRow("", self.note_label)

        # Attach to global DOWNLOAD_BUS & ENV_SCANNER so progress survives closing Settings
        DOWNLOAD_BUS.envLog.connect(self.log_box.appendPlainText)
        DOWNLOAD_BUS.envProgress.connect(self._on_prog)
        DOWNLOAD_BUS.envFinished.connect(self._on_done)
        ENV_SCANNER.scanStarted.connect(self._on_scan_started)
        ENV_SCANNER.scanProgress.connect(self._on_scan_progress)
        ENV_SCANNER.scanFinished.connect(self._on_scan_finished)

        if DOWNLOAD_BUS.env_logs:
            self.log_box.setPlainText("\n".join(DOWNLOAD_BUS.env_logs))
        if DOWNLOAD_BUS.is_env_running():
            self.install_btn.setEnabled(False)
            self.switch_managed_btn.setEnabled(False)
            self.check_btn.setEnabled(False)
            self.use_btn.setEnabled(False)
            self.prog_bar.setValue(DOWNLOAD_BUS.env_pct)
            self.prog_label.setText(DOWNLOAD_BUS.env_text)
        elif DOWNLOAD_BUS.env_text:
            self.prog_bar.setValue(DOWNLOAD_BUS.env_pct)
            self.prog_label.setText(DOWNLOAD_BUS.env_text)

        self.retranslate()
        self.apply_theme()
        if ENV_SCANNER.scanned:
            self._populate_detected(ENV_SCANNER.results)
        elif ENV_SCANNER.is_running():
            self._on_scan_started()
        else:
            cur_dir = self.dir_edit.text().strip()
            ov = self._overlay_for_dir(cur_dir)
            cached = env_manager.get_cached_runtime_status(cur_dir, overlay_dir=ov)
            if not env_manager.resolve_python_exe(cur_dir) or (cached is not None and not cached.get("ok")):
                ENV_SCANNER.scan()

    def apply_theme(self):
        p = palette()
        self.use_btn.setStyleSheet(
            f"QPushButton {{ background:{p['success']}; color:#FFFFFF; border:1px solid {p['success']}; "
            "border-radius:6px; padding:4px 12px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['success_hover']}; }}"
            f"QPushButton:disabled {{ background:{p['bg_elevated']}; color:{p['text_muted']}; border-color:{p['border']}; }}"
        )
        self.install_btn.setStyleSheet(
            f"QPushButton {{ background:{p['accent']}; color:#FFFFFF; border:1px solid {p['accent']}; "
            "border-radius:6px; padding:6px 14px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['accent_hover']}; }}"
            f"QPushButton:disabled {{ background:{p['bg_elevated']}; color:{p['text_muted']}; border-color:{p['border']}; }}"
        )
        self.switch_managed_btn.setStyleSheet(
            f"QPushButton {{ background:{p['warn_soft']}; color:{p['warn_text']}; border:1px solid {p['warn']}; "
            "border-radius:6px; padding:6px 12px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['warn']}; color:#FFFFFF; }}"
            f"QPushButton:disabled {{ background:{p['bg_elevated']}; color:{p['text_muted']}; border-color:{p['border']}; }}"
        )
        self.cuda_tip_card.setStyleSheet(
            f"QFrame#CudaTipCard {{ background:{p['warn_soft']}; border:1px solid {p['warn']}; border-radius:7px; }}"
        )
        self.cuda_tip_label.setStyleSheet(
            f"color:{p['text']}; background:transparent; border:none; font-size:11.5px; line-height:1.35;"
        )
        self.found_hint.setStyleSheet(f"color:{p['text_secondary']}; font-size:11px;")
        self.prog_label.setStyleSheet(f"color:{p['accent_text']}; font-size:11.5px;")
        self.log_box.setStyleSheet(
            f"QPlainTextEdit {{ background:{p['bg_input']}; color:{p['text_secondary']}; border:1px solid {p['border']}; "
            "border-radius:6px; font-family:Consolas, monospace; font-size:11px; }"
        )
        self.note_label.setStyleSheet(f"color:{p['text_muted']}; font-size:11px;")
        self._on_found_changed()

    def _overlay_for_dir(self, d: str) -> str:
        ov_dir = str(self.settings.get("runtime_overlay_dir", "") or "").strip()
        ov_for = str(self.settings.get("runtime_overlay_for", "") or "").strip()
        if ov_dir and ov_for and d and env_manager.normalize_runtime_dir(d) == env_manager.normalize_runtime_dir(ov_for):
            import os
            return ov_dir if os.path.isdir(ov_dir) else ""
        return ""

    def retranslate(self):
        self.lbl_dir.setText(tr("lbl_runtime_dir"))
        self.browse_btn.setText(tr("btn_browse"))
        self.lbl_status_title.setText(tr("lbl_runtime_status"))
        self.lbl_detected.setText(tr("lbl_detected_envs"))
        self.scan_btn.setText(tr("btn_scan_envs"))
        self.use_btn.setText(tr("btn_use_env"))
        self.cuda_tip_label.setText(tr("env_cuda_fallback_tip"))
        self.lbl_prof.setText(tr("lbl_runtime_profile"))
        gi = gpu_info()
        rec_key = str(gi.get("recommended_profile", "cpu") or "cpu")
        rec_spec = env_manager.CUDA_PROFILES.get(rec_key, env_manager.CUDA_PROFILES["cpu"])
        rec_name = f"CUDA {rec_spec['cuda_label']}" if rec_key != "cpu" else "CPU"
        prof_labels = {
            "auto": tr("prof_auto", rec=rec_name),
            "cuda128": tr("prof_cuda128"),
            "cuda130": tr("prof_cuda130"),
            "cuda126": tr("prof_cuda126"),
            "cuda124": tr("prof_cuda124"),
            "cuda118": tr("prof_cuda118"),
            "cpu": tr("prof_cpu"),
        }
        for i in range(self.prof_combo.count()):
            k = self.prof_combo.itemData(i)
            if k in prof_labels:
                self.prof_combo.setItemText(i, prof_labels[k])
        self.lbl_pypi.setText(tr("lbl_pypi_source"))
        self.pypi_combo.setItemText(0, tr("pypi_official"))
        self.pypi_combo.setItemText(1, tr("pypi_mirror"))
        self.install_btn.setText(tr("btn_install_env"))
        self.switch_managed_btn.setText(tr("btn_switch_managed"))
        self.check_btn.setText(tr("btn_recheck_env"))
        self.note_label.setText(tr("env_note"))
        self._refresh_status()
        self._on_found_changed()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(
            self, tr("lbl_runtime_dir"), self.dir_edit.text() or "")
        if d:
            norm = env_manager.normalize_runtime_dir(d)
            self.dir_edit.setText(norm)
            self.settings["runtime_dir"] = norm
            self.settings.save()
            self._refresh_status(force=True)
            self.changed.emit()

    def _apply_status_info(self, info: dict):
        p = palette()
        if info.get("ok"):
            self.status_label.setText(f"● {info['summary']}")
            self.status_label.setStyleSheet(f"color:{p['success_text']}; font-weight:600;")
        else:
            self.status_label.setText(f"● {info['summary']}")
            self.status_label.setStyleSheet(f"color:{p['danger_text']}; font-weight:600;")

    def _refresh_status(self, force: bool = False):
        d = self.dir_edit.text().strip()
        ov = self._overlay_for_dir(d)
        if not force:
            cached = env_manager.get_cached_runtime_status(d, overlay_dir=ov)
            if cached is not None:
                self._apply_status_info(cached)
                return
        py = env_manager.resolve_python_exe(d)
        if not py:
            self._apply_status_info({"ok": False, "summary": "Not installed (python.exe not found)"})
            return
        # Show instant placeholder and probe in background QThread so Settings opens in <0.01s!
        p = palette()
        self.status_label.setText(
            "● 正在后台检测环境依赖…" if current_lang() == "zh" else "● Checking runtime packages in background…"
        )
        self.status_label.setStyleSheet(f"color:{p['accent_text']}; font-weight:600;")
        if self._probe_thread is not None and self._probe_thread.isRunning():
            return
        t = _RuntimeProbeThread(d, force_refresh=force, overlay_dir=ov, parent=DOWNLOAD_BUS)
        t.resultReady.connect(self._on_probe_finished)
        self._probe_thread = t
        t.start()

    def _on_probe_finished(self, probed_dir: str, info: dict):
        if env_manager.normalize_runtime_dir(self.dir_edit.text().strip()) == env_manager.normalize_runtime_dir(probed_dir):
            self._apply_status_info(info)

    def _on_scan_started(self):
        p = palette()
        self.scan_btn.setEnabled(False)
        self.use_btn.setEnabled(False)
        self.found_hint.setText(tr("env_scan_running"))
        self.found_hint.setStyleSheet(f"color:{p['accent_text']}; font-size:11px;")

    def _on_scan_progress(self, msg: str):
        if ENV_SCANNER.is_running():
            self.found_hint.setText(msg)

    def _on_scan_finished(self, envs: list, _models: list):
        self.scan_btn.setEnabled(True)
        self._populate_detected(envs)

    def _populate_detected(self, envs: list):
        p = palette()
        self.found_combo.blockSignals(True)
        self.found_combo.clear()
        usable = 0
        for e in (envs or []):
            st = e.get("status", "unusable")
            if st in ("ready", "overlay"):
                usable += 1
                short = "Ready" if st == "ready" else f"+{e.get('overlay_mb', 0)} MB"
            else:
                short = "N/A"
            cb = str(e.get("cuda_built", "") or "")
            if e.get("cuda_available"):
                if e.get("cuda_kernel_ok", True):
                    gn = e.get("gpu_name") or ""
                    sm = e.get("cuda_sm") or ""
                    tag = f"CUDA {cb}" if cb else "CUDA"
                    extra = " · ".join(x for x in (gn, sm) if x)
                    dev = f"{tag} ({extra})" if extra else tag
                else:
                    dev = f"CUDA {cb} Incompatible"
            else:
                dev = "CPU"
            tv = e.get("torch") or "no torch"
            pv_parts = str(e.get("python") or "?").split(".")
            pv = ".".join(pv_parts[:2]) if len(pv_parts) >= 2 else str(e.get("python") or "?")
            txt = f"{e.get('label', 'Python')} · Py{pv} · Torch {tv} · {dev} ({short})"
            self.found_combo.addItem(txt, e)
        self.found_combo.blockSignals(False)
        if not envs:
            self.found_hint.setText(tr("env_scan_none"))
            self.found_hint.setStyleSheet(f"color:{p['text_secondary']}; font-size:11px;")
            self.use_btn.setEnabled(False)
        else:
            self._on_found_changed()

    def _on_found_changed(self):
        p = palette()
        cand = self.found_combo.currentData()
        if not isinstance(cand, dict):
            self.use_btn.setEnabled(False)
            if not ENV_SCANNER.is_running() and ENV_SCANNER.scanned and not ENV_SCANNER.results:
                self.found_hint.setText(tr("env_scan_none"))
            return
        st = cand.get("status", "unusable")
        running = DOWNLOAD_BUS.is_env_running() or ENV_SCANNER.is_running()
        self.use_btn.setEnabled((st in ("ready", "overlay")) and not running)
        if st == "ready":
            self.found_hint.setText(tr("env_status_ready"))
            self.found_hint.setStyleSheet(f"color:{p['success_text']}; font-size:11px;")
        elif st == "overlay":
            self.found_hint.setText(tr("env_status_overlay", mb=cand.get("overlay_mb", 15)))
            self.found_hint.setStyleSheet(f"color:{p['accent_text']}; font-size:11px;")
        else:
            self.found_hint.setText(tr("env_status_unusable", reason=cand.get("reason", "")))
            self.found_hint.setStyleSheet(f"color:{p['danger_text']}; font-size:11px;")

    def _use_selected_env(self):
        cand = self.found_combo.currentData()
        if not isinstance(cand, dict) or cand.get("status") not in ("ready", "overlay"):
            return
        mirror = bool(self.pypi_combo.currentData())
        self.settings["use_pypi_mirror"] = mirror
        self.settings.save()
        self.log_box.clear()
        self.prog_bar.setValue(0)
        self.install_btn.setEnabled(False)
        self.switch_managed_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        self.use_btn.setEnabled(False)
        DOWNLOAD_BUS.start_env_reuse(cand, mirror)

    def _install(self):
        raw_d = self.dir_edit.text().strip()
        if not raw_d:
            raw_d = env_manager.default_runtime_dir()
        d = env_manager.normalize_runtime_dir(raw_d)
        # Never overwrite an external/ComfyUI directory — redirect to Picture2SVG's managed runtime dir
        if self.settings.get("runtime_source", "installed") not in ("", "installed") or self._overlay_for_dir(d):
            d = env_manager.default_runtime_dir()
            self.settings["runtime_overlay_dir"] = ""
            self.settings["runtime_overlay_for"] = ""
            self.settings["runtime_source"] = "installed"
        self.dir_edit.setText(d)
        prof = self.prof_combo.currentData() or "auto"
        mirror = bool(self.pypi_combo.currentData())
        self.settings["runtime_dir"] = d
        self.settings["runtime_profile"] = prof
        self.settings["use_pypi_mirror"] = mirror
        self.settings.save()

        self.log_box.clear()
        self.prog_bar.setValue(0)
        self.install_btn.setEnabled(False)
        self.switch_managed_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        self.use_btn.setEnabled(False)
        DOWNLOAD_BUS.start_env_download(d, prof, mirror)

    def _switch_to_managed_runtime(self):
        managed_dir = env_manager.default_runtime_dir()
        rec_prof = self.prof_combo.currentData() or "auto"
        mirror = bool(self.pypi_combo.currentData())
        self.dir_edit.setText(managed_dir)
        self.settings["runtime_dir"] = managed_dir
        self.settings["runtime_overlay_dir"] = ""
        self.settings["runtime_overlay_for"] = ""
        self.settings["runtime_source"] = "installed"
        self.settings["runtime_profile"] = rec_prof
        self.settings["use_pypi_mirror"] = mirror
        self.settings.save()
        env_manager.invalidate_runtime_cache()

        # If our own managed runtime already exists and is CUDA-compatible, switch immediately
        if env_manager.resolve_python_exe(managed_dir):
            info = env_manager.validate_runtime_dir(managed_dir, use_cache=False, overlay_dir="")
            if info.get("ok"):
                self._apply_status_info(info)
                self.prog_bar.setValue(100)
                self.prog_label.setText(tr("env_switched_managed_ready", summary=info.get("summary", "Ready")))
                self.changed.emit()
                return

        self.log_box.clear()
        self.prog_bar.setValue(0)
        self.install_btn.setEnabled(False)
        self.switch_managed_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        self.use_btn.setEnabled(False)
        DOWNLOAD_BUS.start_env_download(managed_dir, rec_prof, mirror)

    def _on_prog(self, pct: int, msg: str):
        self.prog_bar.setValue(max(0, min(100, pct)))
        self.prog_label.setText(msg)

    def _on_done(self, ok: bool, summary: str):
        self.install_btn.setEnabled(True)
        self.switch_managed_btn.setEnabled(True)
        self.check_btn.setEnabled(True)
        if ok:
            self.dir_edit.setText(self.settings.get("runtime_dir", self.dir_edit.text()))
        self.prog_bar.setValue(100 if ok else self.prog_bar.value())
        self.prog_label.setText(("● " if not summary.startswith("●") else "") + summary)
        self._refresh_status(force=ok)
        self._on_found_changed()
        self.changed.emit()


class ModelWidget(QWidget):
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        lay = QFormLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(11)

        self.lbl_dir = QLabel()
        self.dir_edit = QLineEdit(settings.get("model_dir", ""))
        self.browse_btn = QPushButton()
        self.browse_btn.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.dir_edit, 1)
        row.addWidget(self.browse_btn)
        wrap = QWidget()
        wrap.setLayout(row)
        lay.addRow(self.lbl_dir, wrap)

        self.lbl_status_title = QLabel()
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        lay.addRow(self.lbl_status_title, self.status_label)

        src_row = QHBoxLayout()
        self.source_combo = QComboBox()
        self.source_combo.addItem("", "auto")
        self.source_combo.addItem("", "hf-mirror")
        self.source_combo.addItem("", "hf")
        self.source_combo.addItem("", "modelscope")
        idx = self.source_combo.findData(settings.get("download_source", "auto"))
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)
        self.dl_btn = QPushButton()
        self.dl_btn.setStyleSheet(
            "QPushButton { background:#0284C7; color:#FFFFFF; border:1px solid #38BDF8; "
            "border-radius:6px; padding:6px 14px; font-weight:700; }"
            "QPushButton:hover { background:#0369A1; }"
            "QPushButton:disabled { background:#131B2E; color:#475569; border-color:#1E293B; }"
        )
        self.dl_btn.clicked.connect(self._download)
        self.open_repo_btn = QPushButton()
        self.open_repo_btn.clicked.connect(self._open_repo)
        src_row.addWidget(self.source_combo, 1)
        src_row.addWidget(self.dl_btn)
        src_row.addWidget(self.open_repo_btn)
        w2 = QWidget()
        w2.setLayout(src_row)
        lay.addRow("", w2)

        # Visual percentage progress bar for Model Download
        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        self.prog_bar.setValue(0)
        self.prog_bar.setFixedHeight(16)
        self.prog_bar.setTextVisible(True)
        self.prog_bar.setFormat("%p%")
        lay.addRow("", self.prog_bar)

        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("color:#38BDF8; font-size:11.5px;")
        self.progress_label.setWordWrap(True)
        lay.addRow("", self.progress_label)

        self.note_label = QLabel()
        self.note_label.setStyleSheet("color:#94A3B8; line-height:1.4;")
        self.note_label.setWordWrap(True)
        lay.addRow("", self.note_label)

        # Attach to global DOWNLOAD_BUS
        DOWNLOAD_BUS.modelProgress.connect(self._on_prog)
        DOWNLOAD_BUS.modelFinished.connect(self._dl_finished)
        if DOWNLOAD_BUS.is_model_running():
            self.dl_btn.setEnabled(False)
            self.prog_bar.setValue(DOWNLOAD_BUS.model_pct)
            self.progress_label.setText(DOWNLOAD_BUS.model_text)
        elif DOWNLOAD_BUS.model_text:
            self.prog_bar.setValue(DOWNLOAD_BUS.model_pct)
            self.progress_label.setText(DOWNLOAD_BUS.model_text)

        self.retranslate()
        self.apply_theme()

    def apply_theme(self):
        p = palette()
        self.dl_btn.setStyleSheet(
            f"QPushButton {{ background:{p['accent']}; color:#FFFFFF; border:1px solid {p['accent']}; "
            "border-radius:6px; padding:6px 14px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['accent_hover']}; }}"
            f"QPushButton:disabled {{ background:{p['bg_elevated']}; color:{p['text_muted']}; border-color:{p['border']}; }}"
        )
        self.progress_label.setStyleSheet(f"color:{p['accent_text']}; font-size:11.5px;")
        self.note_label.setStyleSheet(f"color:{p['text_secondary']}; line-height:1.4;")
        self._refresh_status()

    def retranslate(self):
        self.lbl_dir.setText(tr("lbl_model_dir"))
        self.browse_btn.setText(tr("btn_browse"))
        self.lbl_status_title.setText(tr("lbl_model_status"))
        self.source_combo.setItemText(0, tr("src_auto"))
        self.source_combo.setItemText(1, tr("src_mirror"))
        self.source_combo.setItemText(2, tr("src_hf"))
        self.source_combo.setItemText(3, tr("src_ms"))
        self.dl_btn.setText(tr("btn_download"))
        self.open_repo_btn.setText(tr("btn_open_repo"))
        self.note_label.setText(tr("model_note"))
        self._refresh_status()

    def _browse(self):
        d = QFileDialog.getExistingDirectory(
            self, tr("lbl_model_dir"), self.dir_edit.text() or "")
        if d:
            self.dir_edit.setText(d)
            self.settings["model_dir"] = d
            self.settings.save()
            self._refresh_status()
            self.changed.emit()

    def _refresh_status(self):
        p = palette()
        d = self.dir_edit.text()
        ok, missing = model_manager.validate_model_dir(d)
        if ok:
            self.status_label.setText(tr("model_ok"))
            self.status_label.setStyleSheet(f"color:{p['success_text']}; font-weight:600;")
            if not DOWNLOAD_BUS.is_model_running():
                self.prog_bar.setValue(100)
        else:
            left = model_manager.missing_bytes(d) / 1e9
            total_gb = 6.68
            pct = int(100 * max(0.0, total_gb - left) / total_gb)
            if not DOWNLOAD_BUS.is_model_running():
                self.prog_bar.setValue(pct)
            self.status_label.setText(
                tr("model_missing", n=len(missing), gb=left, files=", ".join(missing[:3])))
            self.status_label.setStyleSheet(f"color:{p['danger_text']}; font-weight:600;")

    def _open_repo(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl("https://huggingface.co/baidu/Unlimited-SVG"))

    def _download(self):
        d = self.dir_edit.text().strip()
        if not d:
            return
        src = self.source_combo.currentData()
        self.settings["model_dir"] = d
        self.settings["download_source"] = src
        self.settings.save()
        self.progress_label.setText(tr("dl_prep"))
        self.dl_btn.setEnabled(False)
        DOWNLOAD_BUS.start_model_download(d, src)

    def _on_prog(self, pct: int, text: str):
        self.prog_bar.setValue(max(0, min(100, pct)))
        self.progress_label.setText(text)

    def _dl_finished(self, ok: bool, summary: str):
        self.dl_btn.setEnabled(True)
        self._refresh_status()
        if ok:
            self.prog_bar.setValue(100)
            self.progress_label.setText(tr("dl_done"))
        else:
            self.progress_label.setText(summary)
        self.changed.emit()


class DiagnosticsWidget(QWidget):
    """One-click diagnostic report generator & viewer tab."""

    def __init__(self, bridge=None, parent=None):
        super().__init__(parent)
        self.bridge = bridge
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        self.hint_label.setStyleSheet("color:#94A3B8; font-size:12px;")
        lay.addWidget(self.hint_label)

        btn_row = QHBoxLayout()
        self.btn_gen = QPushButton()
        self.btn_gen.setStyleSheet(
            "QPushButton { background:#0284C7; color:#FFFFFF; border:1px solid #38BDF8; "
            "border-radius:6px; padding:6px 14px; font-weight:700; }"
            "QPushButton:hover { background:#0369A1; }"
        )
        self.btn_gen.clicked.connect(self.generate)

        self.btn_copy = QPushButton()
        self.btn_copy.clicked.connect(self.copy_report)

        self.btn_save = QPushButton()
        self.btn_save.clicked.connect(self.save_report)

        btn_row.addWidget(self.btn_gen, 1)
        btn_row.addWidget(self.btn_copy)
        btn_row.addWidget(self.btn_save)
        lay.addLayout(btn_row)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("color:#34D399; font-size:11.5px; font-weight:600;")
        lay.addWidget(self.status_label)

        self.text_box = QPlainTextEdit()
        self.text_box.setReadOnly(True)
        self.text_box.setStyleSheet(
            "QPlainTextEdit { background:#0B0F19; color:#E2E8F0; border:1px solid #1E293B; "
            "border-radius:6px; font-family:Consolas, 'Courier New', monospace; font-size:11.5px; padding:8px; }"
        )
        lay.addWidget(self.text_box, 1)

        self.retranslate()
        self.apply_theme()

    def apply_theme(self):
        p = palette()
        self.hint_label.setStyleSheet(f"color:{p['text_secondary']}; font-size:12px;")
        self.btn_gen.setStyleSheet(
            f"QPushButton {{ background:{p['accent']}; color:#FFFFFF; border:1px solid {p['accent']}; "
            "border-radius:6px; padding:6px 14px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['accent_hover']}; }}"
        )
        self.status_label.setStyleSheet(f"color:{p['success_text']}; font-size:11.5px; font-weight:600;")
        self.text_box.setStyleSheet(
            f"QPlainTextEdit {{ background:{p['bg_input']}; color:{p['text']}; border:1px solid {p['border']}; "
            "border-radius:6px; font-family:Consolas, 'Courier New', monospace; font-size:11.5px; padding:8px; }"
        )

    def retranslate(self):
        self.hint_label.setText(tr("diag_hint"))
        self.btn_gen.setText(tr("btn_gen_diag"))
        self.btn_copy.setText(tr("btn_copy_diag"))
        self.btn_save.setText(tr("btn_save_diag"))

    def generate(self):
        from picture2svg.core.diagnostics import generate_diagnostic_report
        self.status_label.setText("Generating diagnostic report…")
        QApplication_instance = None
        try:
            from PySide6.QtWidgets import QApplication as _QA
            QApplication_instance = _QA.instance()
            if QApplication_instance:
                QApplication_instance.processEvents()
        except Exception:
            pass
        report = generate_diagnostic_report(bridge=self.bridge, download_bus=DOWNLOAD_BUS)
        self.text_box.setPlainText(report)
        self.copy_report()

    def copy_report(self):
        txt = self.text_box.toPlainText().strip()
        if not txt:
            from picture2svg.core.diagnostics import generate_diagnostic_report
            txt = generate_diagnostic_report(bridge=self.bridge, download_bus=DOWNLOAD_BUS)
            self.text_box.setPlainText(txt)
        try:
            from PySide6.QtGui import QGuiApplication
            cb = QGuiApplication.clipboard()
            if cb is not None:
                cb.setText(txt)
                self.status_label.setText(tr("diag_copied"))
        except Exception as e:
            self.status_label.setText(str(e))

    def save_report(self):
        txt = self.text_box.toPlainText().strip()
        if not txt:
            self.generate()
            txt = self.text_box.toPlainText().strip()
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Diagnostic Report", "Picture2SVG_Diagnostic_Report.txt", "Text Files (*.txt)"
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(txt)
            self.status_label.setText(f"● Saved: {path}")


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None, initial_tab: int = 0, bridge=None):
        super().__init__(parent)
        self.settings = settings
        self.bridge = bridge if bridge is not None else getattr(parent, "bridge", None)
        self.setWindowIcon(app_icon())
        self.resize(880, 640)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._inference_tab(), "")
        self.runtime_widget = RuntimeWidget(settings)
        self.tabs.addTab(self.runtime_widget, "")
        self.model_widget = ModelWidget(settings)
        self.tabs.addTab(self.model_widget, "")
        self.tabs.addTab(self._api_tab(), "")
        self.diag_widget = DiagnosticsWidget(bridge=self.bridge)
        self.tabs.addTab(self.diag_widget, "")
        self.tabs.addTab(self._about_tab(), "")
        self.tabs.currentChanged.connect(self._on_tab_changed)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.close_btn = QPushButton()
        self.close_btn.clicked.connect(self.accept)
        btns.addWidget(self.close_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        lay.addWidget(self.tabs)
        lay.addLayout(btns)

        self.retranslate()
        self.apply_theme()
        on_theme_changed(self._on_theme_changed)
        if 0 <= initial_tab < self.tabs.count():
            self.tabs.setCurrentIndex(initial_tab)
        self._did_fade_in = False

    def showEvent(self, ev):
        super().showEvent(ev)
        if not self._did_fade_in:
            self._did_fade_in = True
            fade_in_widget(self, duration_ms=150)

    def _on_tab_changed(self, idx: int):
        w = self.tabs.widget(idx)
        if w is not None:
            fade_in_widget(w, duration_ms=140)

    def _on_theme_changed(self, _name: str):
        try:
            self.apply_theme()
        except RuntimeError:
            pass

    def _inference_tab(self):
        w = QWidget()
        lay = QFormLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(11)
        s = self.settings

        self.lbl_lang = QLabel()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English (Default)", "en")
        self.lang_combo.addItem("简体中文 (Simplified Chinese)", "zh")
        l_idx = self.lang_combo.findData(current_lang())
        self.lang_combo.setCurrentIndex(max(l_idx, 0))
        self.lang_combo.currentIndexChanged.connect(self._on_lang_combo_changed)
        lay.addRow(self.lbl_lang, self.lang_combo)

        self.lbl_theme = QLabel()
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("", "dark")
        self.theme_combo.addItem("", "light")
        t_idx = self.theme_combo.findData(current_theme())
        self.theme_combo.setCurrentIndex(max(t_idx, 0))
        self.theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)
        lay.addRow(self.lbl_theme, self.theme_combo)

        self.lbl_dev = QLabel()
        self.device_combo = QComboBox()
        self.device_combo.addItem("", "auto")
        self.device_combo.addItem("", "cpu")
        self.device_combo.addItem("", "cuda")
        idx = self.device_combo.findData(s.get("device", "auto"))
        self.device_combo.setCurrentIndex(max(idx, 0))
        lay.addRow(self.lbl_dev, self.device_combo)

        self.gpu_label = QLabel()
        self.gpu_label.setWordWrap(True)
        lay.addRow("", self.gpu_label)

        self.lbl_prec = QLabel()
        self.prec_combo = QComboBox()
        self.prec_combo.addItem("", "auto")
        self.prec_combo.addItem("", "mmap")
        self.prec_combo.addItem("", "bf16")
        self.prec_combo.addItem("", "int8")
        idx = self.prec_combo.findData(s.get("precision", "auto"))
        self.prec_combo.setCurrentIndex(max(idx, 0))
        lay.addRow(self.lbl_prec, self.prec_combo)

        self.mem_label = QLabel()
        self.mem_label.setStyleSheet("color:#64748B; font-size:11px;")
        lay.addRow("", self.mem_label)

        self.lbl_res = QLabel()
        self.res_combo = QComboBox()
        self.res_combo.addItem("", "auto")
        self.res_combo.addItem("", "2048")
        self.res_combo.addItem("", "1280")
        self.res_combo.addItem("", "1024")
        idx = self.res_combo.findData(str(s.get("resolution", "auto")))
        self.res_combo.setCurrentIndex(max(idx, 0))
        lay.addRow(self.lbl_res, self.res_combo)

        self.lbl_tokens = QLabel()
        self.tokens_spin = QSpinBox()
        self.tokens_spin.setRange(512, 40000)
        self.tokens_spin.setSingleStep(512)
        self.tokens_spin.setValue(int(s.get("max_new_tokens", 30000)))
        lay.addRow(self.lbl_tokens, self.tokens_spin)

        self.lbl_temp = QLabel()
        self.temp_spin = QDoubleSpinBox()
        self.temp_spin.setRange(0.0, 1.0)
        self.temp_spin.setSingleStep(0.05)
        self.temp_spin.setValue(float(s.get("temperature", 0.0)))
        lay.addRow(self.lbl_temp, self.temp_spin)

        self.temp_hint_label = QLabel()
        self.temp_hint_label.setStyleSheet("color:#64748B; font-size:11px;")
        self.temp_hint_label.setWordWrap(True)
        lay.addRow("", self.temp_hint_label)

        self.lbl_threads = QLabel()
        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(0, 64)
        self.threads_spin.setValue(int(s.get("cpu_threads", 0)))
        lay.addRow(self.lbl_threads, self.threads_spin)

        self.lbl_lowmem = QLabel()
        self.lowmem_check = QComboBox()
        self.lowmem_check.addItem("", True)
        self.lowmem_check.addItem("", False)
        self.lowmem_check.setCurrentIndex(0 if s.get("low_mem", True) else 1)
        lay.addRow(self.lbl_lowmem, self.lowmem_check)

        self.lbl_idle = QLabel()
        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(0, 240)
        self.idle_spin.setValue(int(s.get("idle_unload_min", 15)))
        lay.addRow(self.lbl_idle, self.idle_spin)
        return w

    def _api_tab(self):
        w = QWidget()
        lay = QFormLayout(w)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        s = self.settings

        self.lbl_api_base = QLabel()
        self.base_edit = QLineEdit(s.get("api_base", "https://api.deepseek.com"))
        lay.addRow(self.lbl_api_base, self.base_edit)

        self.lbl_api_key = QLabel()
        self.key_edit = QLineEdit(s.get("api_key", ""))
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("sk-...")
        lay.addRow(self.lbl_api_key, self.key_edit)

        self.lbl_api_model = QLabel()
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        preset_models = ["deepseek-chat", "DeepSeek-V4.1-flash", "deepseek-reasoner"]
        self.model_combo.addItems(preset_models)
        self.model_combo.setCurrentText(s.get("api_model", "deepseek-chat"))
        self.model_combo.setMinimumWidth(220)
        self.btn_refresh_models = QPushButton()
        self.btn_refresh_models.clicked.connect(self._refresh_models)
        self.btn_test_api = QPushButton()
        self.btn_test_api.clicked.connect(self._test_api)
        row = QHBoxLayout()
        row.addWidget(self.model_combo, 1)
        row.addWidget(self.btn_refresh_models)
        row.addWidget(self.btn_test_api)
        wrap = QWidget()
        wrap.setLayout(row)
        lay.addRow(self.lbl_api_model, wrap)

        self.api_status = QLabel("")
        self.api_status.setWordWrap(True)
        lay.addRow("", self.api_status)

        self.api_note_label = QLabel()
        self.api_note_label.setStyleSheet("color:#94A3B8;")
        self.api_note_label.setWordWrap(True)
        lay.addRow("", self.api_note_label)
        return w

    def _about_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)

        top = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(app_logo_pixmap(54))
        top.addWidget(logo)
        self.about_title_label = QLabel()
        self.about_title_label.setTextFormat(Qt.RichText)
        top.addWidget(self.about_title_label, 1)
        lay.addLayout(top)

        # GitHub Auto-Update Card
        self.upd_card = QFrame()
        self.upd_card.setObjectName("UpdateCard")
        u_lay = QVBoxLayout(self.upd_card)
        u_lay.setContentsMargins(14, 12, 14, 12)
        u_lay.setSpacing(8)

        u_head = QHBoxLayout()
        self.upd_section_label = QLabel()
        self.upd_section_label.setStyleSheet("font-weight:700; font-size:13px;")
        u_head.addWidget(self.upd_section_label)
        u_head.addStretch(1)
        self.upd_auto_chk = QCheckBox()
        self.upd_auto_chk.setChecked(bool(self.settings.get("auto_check_updates", True)))
        self.upd_auto_chk.toggled.connect(self._on_auto_check_toggled)
        u_head.addWidget(self.upd_auto_chk)
        u_lay.addLayout(u_head)

        u_meta = QHBoxLayout()
        u_meta.setSpacing(18)
        self.upd_cur_lbl = QLabel()
        self.upd_cur_val = QLabel()
        self.upd_latest_lbl = QLabel()
        self.upd_latest_val = QLabel("—")
        u_meta.addWidget(self.upd_cur_lbl)
        u_meta.addWidget(self.upd_cur_val)
        u_meta.addWidget(self.upd_latest_lbl)
        u_meta.addWidget(self.upd_latest_val)
        u_meta.addStretch(1)
        u_lay.addLayout(u_meta)

        u_btns = QHBoxLayout()
        u_btns.setSpacing(8)
        self.upd_check_btn = QPushButton()
        self.upd_check_btn.clicked.connect(lambda: UPDATE_MANAGER.check_updates(silent=False))
        self.upd_install_btn = QPushButton()
        self.upd_install_btn.setEnabled(False)
        self.upd_install_btn.clicked.connect(self._start_github_update)
        self.upd_open_btn = QPushButton()
        self.upd_open_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(updater.RELEASES_PAGE))
        )
        u_btns.addWidget(self.upd_check_btn)
        u_btns.addWidget(self.upd_install_btn, 1)
        u_btns.addWidget(self.upd_open_btn)
        u_lay.addLayout(u_btns)

        self.upd_prog_bar = QProgressBar()
        self.upd_prog_bar.setRange(0, 100)
        self.upd_prog_bar.setValue(0)
        self.upd_prog_bar.setFixedHeight(14)
        self.upd_prog_bar.setTextVisible(True)
        self.upd_prog_bar.setFormat("%p%")
        u_lay.addWidget(self.upd_prog_bar)

        self.upd_status_label = QLabel()
        self.upd_status_label.setWordWrap(True)
        u_lay.addWidget(self.upd_status_label)

        self.upd_notes_box = QPlainTextEdit()
        self.upd_notes_box.setReadOnly(True)
        self.upd_notes_box.setMaximumHeight(82)
        self.upd_notes_box.setVisible(False)
        u_lay.addWidget(self.upd_notes_box)

        lay.addWidget(self.upd_card)

        self.about_body_label = QLabel()
        self.about_body_label.setTextFormat(Qt.RichText)
        self.about_body_label.setOpenExternalLinks(True)
        self.about_body_label.setWordWrap(True)
        lay.addWidget(self.about_body_label)
        lay.addStretch(1)

        # Wire UPDATE_MANAGER
        UPDATE_MANAGER.checkStarted.connect(self._on_upd_check_started)
        UPDATE_MANAGER.checkFinished.connect(self._on_upd_check_finished)
        UPDATE_MANAGER.downloadStarted.connect(self._on_upd_dl_started)
        UPDATE_MANAGER.downloadProgress.connect(self._on_upd_dl_prog)
        UPDATE_MANAGER.downloadFinished.connect(self._on_upd_dl_finished)
        if UPDATE_MANAGER.last_release:
            self._apply_release_info(UPDATE_MANAGER.last_release)
        if UPDATE_MANAGER.is_checking():
            self._on_upd_check_started()
        if UPDATE_MANAGER.is_downloading():
            self._on_upd_dl_started()
            self._on_upd_dl_prog(UPDATE_MANAGER.dl_pct, UPDATE_MANAGER.dl_text)

        return w

    def _on_auto_check_toggled(self, checked: bool):
        self.settings["auto_check_updates"] = bool(checked)
        self.settings.save()

    def _on_theme_combo_changed(self, _index: int):
        name = self.theme_combo.currentData()
        if name and name != current_theme():
            set_theme(name)
            self.apply_theme()

    def apply_theme(self):
        p = palette()
        self.close_btn.setStyleSheet(
            f"QPushButton {{ background:{p['accent']}; color:#FFFFFF; border:1px solid {p['accent']}; "
            "border-radius:6px; padding:7px 20px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['accent_hover']}; }}"
        )
        self.api_note_label.setStyleSheet(f"color:{p['text_secondary']};")
        self.upd_card.setStyleSheet(
            f"QFrame#UpdateCard {{ background:{p['bg_elevated']}; border:1px solid {p['border']}; "
            "border-radius:10px; }}"
        )
        self.upd_cur_val.setStyleSheet(f"color:{p['text']}; font-weight:700;")
        self.upd_latest_val.setStyleSheet(f"color:{p['accent_text']}; font-weight:700;")
        self.upd_check_btn.setIcon(icon_refresh(p["text"]))
        self.upd_install_btn.setIcon(icon_update("#FFFFFF"))
        self.upd_install_btn.setStyleSheet(
            f"QPushButton {{ background:{p['success']}; color:#FFFFFF; border:1px solid {p['success']}; "
            "border-radius:6px; padding:6px 14px; font-weight:700; }"
            f"QPushButton:hover {{ background:{p['success_hover']}; }}"
            f"QPushButton:disabled {{ background:{p['bg_surface']}; color:{p['text_muted']}; border-color:{p['border']}; }}"
        )
        self.upd_notes_box.setStyleSheet(
            f"QPlainTextEdit {{ background:{p['bg_input']}; color:{p['text_secondary']}; border:1px solid {p['border']}; "
            "border-radius:6px; font-size:11.5px; padding:6px; }"
        )
        self.runtime_widget.apply_theme()
        self.model_widget.apply_theme()
        self.diag_widget.apply_theme()
        self._refresh_about_rich_text()
        if UPDATE_MANAGER.last_release:
            self._apply_release_info(UPDATE_MANAGER.last_release)
        else:
            self.upd_status_label.setStyleSheet(f"color:{p['text_secondary']}; font-size:12px;")

    def _on_upd_check_started(self):
        p = palette()
        self.upd_check_btn.setEnabled(False)
        self.upd_status_label.setText(tr("upd_status_checking"))
        self.upd_status_label.setStyleSheet(f"color:{p['accent_text']}; font-size:12px;")

    def _on_upd_check_finished(self, info: dict):
        self.upd_check_btn.setEnabled(True)
        self._apply_release_info(info or {})

    def _apply_release_info(self, info: dict):
        p = palette()
        if not info:
            return
        if not info.get("ok"):
            self.upd_latest_val.setText("—")
            self.upd_install_btn.setEnabled(False)
            self.upd_status_label.setText(tr("upd_status_err", err=info.get("error", "Unknown error")))
            self.upd_status_label.setStyleSheet(f"color:{p['danger_text']}; font-size:12px; font-weight:600;")
            self.upd_notes_box.setVisible(False)
            return
        latest = info.get("latest_version") or "0.0.0"
        self.upd_latest_val.setText(f"v{latest}")
        notes = (info.get("notes") or "").strip()
        if notes:
            self.upd_notes_box.setPlainText(notes)
            self.upd_notes_box.setVisible(True)
        else:
            self.upd_notes_box.setVisible(False)
        if info.get("has_update"):
            self.upd_install_btn.setEnabled(not UPDATE_MANAGER.is_downloading())
            self.upd_status_label.setText(tr("upd_status_available", ver=latest))
            self.upd_status_label.setStyleSheet(f"color:{p['success_text']}; font-size:12px; font-weight:700;")
        else:
            self.upd_install_btn.setEnabled(False)
            self.upd_status_label.setText(tr("upd_status_up_to_date", ver=latest))
            self.upd_status_label.setStyleSheet(f"color:{p['accent_text']}; font-size:12px; font-weight:600;")

    def _start_github_update(self):
        rel = UPDATE_MANAGER.last_release
        if not rel or not rel.get("ok"):
            return
        UPDATE_MANAGER.start_update(rel)

    def _on_upd_dl_started(self):
        p = palette()
        self.upd_install_btn.setEnabled(False)
        self.upd_check_btn.setEnabled(False)
        self.upd_prog_bar.setValue(0)
        self.upd_status_label.setText(tr("upd_downloading"))
        self.upd_status_label.setStyleSheet(f"color:{p['accent_text']}; font-size:12px;")

    def _on_upd_dl_prog(self, pct: int, msg: str):
        self.upd_prog_bar.setValue(max(0, min(100, int(pct))))
        if msg:
            self.upd_status_label.setText(msg)

    def _on_upd_dl_finished(self, ok: bool, mode: str, detail: str):
        p = palette()
        self.upd_check_btn.setEnabled(True)
        rel = UPDATE_MANAGER.last_release or {}
        ver = rel.get("latest_version") or ""
        if not ok:
            self.upd_install_btn.setEnabled(bool(rel.get("has_update")))
            self.upd_status_label.setText(detail)
            self.upd_status_label.setStyleSheet(f"color:{p['danger_text']}; font-size:12px; font-weight:600;")
            QMessageBox.warning(self, tr("upd_fail_title"), detail)
            return

        self.upd_prog_bar.setValue(100)
        self.upd_status_label.setStyleSheet(f"color:{p['success_text']}; font-size:12px; font-weight:700;")
        if mode == "replace_exe":
            reply = QMessageBox.question(
                self,
                tr("upd_done_restart_title"),
                tr("upd_done_restart_msg", ver=ver),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply == QMessageBox.Yes:
                ok_apply, err = updater.apply_downloaded_update(mode, detail)
                if ok_apply:
                    app = QApplication.instance()
                    if app is not None:
                        app.quit()
                else:
                    QMessageBox.warning(self, tr("upd_fail_title"), err)
        elif mode == "run_installer":
            reply = QMessageBox.question(
                self,
                tr("upd_done_restart_title"),
                tr("upd_done_setup_msg", ver=ver),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if reply == QMessageBox.Yes:
                ok_apply, err = updater.apply_downloaded_update(mode, detail)
                if ok_apply:
                    app = QApplication.instance()
                    if app is not None:
                        app.quit()
                else:
                    QMessageBox.warning(self, tr("upd_fail_title"), err)
        else:
            QMessageBox.information(
                self,
                tr("upd_done_restart_title"),
                tr("upd_done_dev_msg", path=detail),
            )

    def _refresh_about_rich_text(self):
        import picture2svg
        p = palette()
        self.about_title_label.setText(
            f"<div style='font-size:18px;font-weight:800;color:{p['text']};'>Picture2SVG</div>"
            f"<div style='color:{p['accent_text']};font-size:12px;'>Version {picture2svg.__version__} · MIT Open Source</div>"
        )
        link_c = p["accent_text"]
        if current_lang() == "zh":
            body = (
                "把位图变成<b>可编辑的分层矢量 SVG</b>：模型逐笔重绘，像 Photoshop 一样管理图层，"
                "支持 A/B 滑动对比、直接导出 SVG / 分层 PSD / PNG，并支持 DeepSeek AI 智能命名。<br><br>"
                "<b>模型来源声明 (Attribution)</b><br>"
                f"• 推理模型：<a style='color:{link_c};' href='https://huggingface.co/baidu/Unlimited-SVG'>"
                "baidu/Unlimited-SVG</a> (Baidu Inc., MIT License, 3.34B / 0.5B activated)<br>"
                f"• 官方代码：<a style='color:{link_c};' href='https://github.com/baidu/Unlimited-SVG'>"
                "github.com/baidu/Unlimited-SVG</a>（架构基于 DeepSeek-OCR）<br>"
                "• 运行环境与模型权重均不由本软件内置，由用户在设置中通过官方仓库直链下载配置。"
            )
        else:
            body = (
                "Turn any raster image into <b>structured, editable, layered SVG</b>: "
                "stroke-by-stroke vector redraw, Photoshop-style layer management, interactive A/B comparison, "
                "direct Layered PSD / SVG / PNG export, and DeepSeek AI smart layer naming.<br><br>"
                "<b>Model Attribution</b><br>"
                f"• Inference Model: <a style='color:{link_c};' href='https://huggingface.co/baidu/Unlimited-SVG'>"
                "baidu/Unlimited-SVG</a> (Baidu Inc., MIT License, 3.34B / 0.5B activated)<br>"
                f"• Official Repository: <a style='color:{link_c};' href='https://github.com/baidu/Unlimited-SVG'>"
                "github.com/baidu/Unlimited-SVG</a> (Built on DeepSeek-OCR)<br>"
                "• Runtime environments and model weights are NOT bundled; users configure and download them directly from official repositories."
            )
        self.about_body_label.setText(body)

    def _on_lang_combo_changed(self, _index: int):
        set_lang(self.lang_combo.currentData())
        self.retranslate()

    def retranslate(self):
        import picture2svg
        self.setWindowTitle(tr("settings_title"))
        self.tabs.setTabText(0, tr("tab_general"))
        self.tabs.setTabText(1, tr("tab_env"))
        self.tabs.setTabText(2, tr("tab_model"))
        self.tabs.setTabText(3, tr("tab_api"))
        self.tabs.setTabText(4, tr("tab_diag"))
        self.tabs.setTabText(5, tr("tab_about"))
        self.close_btn.setText(tr("btn_close"))

        self.lbl_lang.setText(tr("lbl_language"))
        self.lbl_theme.setText(tr("lbl_theme"))
        self.theme_combo.setItemText(0, tr("theme_opt_dark"))
        self.theme_combo.setItemText(1, tr("theme_opt_light"))
        self.lbl_dev.setText(tr("lbl_device"))
        self.device_combo.setItemText(0, tr("dev_auto"))
        self.device_combo.setItemText(1, tr("dev_cpu"))
        self.device_combo.setItemText(2, tr("dev_cuda"))

        gi = gpu_info()
        p = palette()
        rec_key = str(gi.get("recommended_profile", "cpu") or "cpu")
        rec_spec = env_manager.CUDA_PROFILES.get(rec_key, env_manager.CUDA_PROFILES["cpu"])
        cuda_lbl = gi.get("driver_cuda") or (rec_spec["cuda_label"] if rec_key != "cpu" else "12.8")
        if gi["cuda_available"]:
            self.gpu_label.setText(
                tr("gpu_probe_ok", name=gi["name"], vram=gi["vram_gb"], cuda=cuda_lbl))
            self.gpu_label.setStyleSheet(f"color:{p['success_text']}; font-size:11px; font-weight:600;")
        else:
            self.gpu_label.setText(tr("gpu_probe_none", cuda="11.8–13.0"))
            self.gpu_label.setStyleSheet(f"color:{p['accent_text']}; font-size:11px;")

        self.lbl_prec.setText(tr("lbl_precision"))
        self.prec_combo.setItemText(0, tr("prec_auto"))
        self.prec_combo.setItemText(1, tr("prec_mmap"))
        self.prec_combo.setItemText(2, tr("prec_bf16"))
        self.prec_combo.setItemText(3, tr("prec_int8"))

        mem = memory_info()
        rec = recommend_precision()
        self.mem_label.setText(
            tr("lbl_mem_probe", phys=mem["avail_phys_gb"],
               page=mem["avail_page_gb"], rec=rec))

        self.lbl_res.setText(tr("lbl_resolution"))
        self.res_combo.setItemText(0, tr("res_auto"))
        self.res_combo.setItemText(1, tr("res_2048"))
        self.res_combo.setItemText(2, tr("res_1280"))
        self.res_combo.setItemText(3, tr("res_1024"))

        self.lbl_tokens.setText(tr("lbl_max_tokens"))
        self.lbl_temp.setText(tr("lbl_temp"))
        self.temp_hint_label.setText(tr("lbl_temp_hint"))
        self.lbl_threads.setText(tr("lbl_threads"))
        self.lbl_lowmem.setText(tr("lbl_lowmem"))
        self.lowmem_check.setItemText(0, tr("opt_on"))
        self.lowmem_check.setItemText(1, tr("opt_off"))
        self.lbl_idle.setText(tr("lbl_idle"))

        self.runtime_widget.retranslate()
        self.model_widget.retranslate()
        self.diag_widget.retranslate()

        self.lbl_api_base.setText(tr("lbl_api_base"))
        self.lbl_api_key.setText(tr("lbl_api_key"))
        self.lbl_api_model.setText(tr("lbl_api_model"))
        self.btn_refresh_models.setText(tr("btn_refresh_models"))
        self.btn_test_api.setText(tr("btn_test_api"))
        self.api_note_label.setText(tr("api_note"))

        self.upd_section_label.setText(tr("upd_section"))
        self.upd_auto_chk.setText(tr("upd_auto_check"))
        self.upd_cur_lbl.setText(tr("upd_cur_ver"))
        self.upd_cur_val.setText(f"v{picture2svg.__version__}")
        self.upd_latest_lbl.setText(tr("upd_latest_ver"))
        self.upd_check_btn.setText(tr("upd_btn_check"))
        self.upd_install_btn.setText(tr("upd_btn_install"))
        self.upd_open_btn.setText(tr("upd_btn_open"))
        if UPDATE_MANAGER.last_release:
            self._apply_release_info(UPDATE_MANAGER.last_release)
        elif not UPDATE_MANAGER.is_checking():
            self.upd_status_label.setText(tr("upd_status_idle"))
        self._refresh_about_rich_text()

    def _refresh_models(self):
        from picture2svg.core.deepseek import DeepSeekClient
        client = DeepSeekClient(self.base_edit.text().strip(),
                                self.key_edit.text().strip(),
                                self.model_combo.currentText())
        try:
            models = client.list_models()
            cur = self.model_combo.currentText()
            self.model_combo.clear()
            self.model_combo.addItems(models)
            if cur in models:
                self.model_combo.setCurrentText(cur)
            self.api_status.setText(f"● {len(models)} models: " + ", ".join(models[:6]))
            self.api_status.setStyleSheet("color:#34D399;")
        except Exception as e:
            self.api_status.setText(f"● {e}")
            self.api_status.setStyleSheet("color:#F87171;")

    def _test_api(self):
        from picture2svg.core.deepseek import DeepSeekClient
        client = DeepSeekClient(self.base_edit.text().strip(),
                                self.key_edit.text().strip(),
                                self.model_combo.currentText())
        msg = client.test_connection()
        self.api_status.setText(msg)
        self.api_status.setStyleSheet(
            "color:#34D399;" if msg.startswith("OK") else "color:#F87171;")

    def accept(self):
        s = self.settings
        set_lang(self.lang_combo.currentData())
        t_name = self.theme_combo.currentData()
        if t_name:
            set_theme(t_name)
        s["auto_check_updates"] = bool(self.upd_auto_chk.isChecked())
        s["device"] = self.device_combo.currentData()
        s["precision"] = self.prec_combo.currentData()
        s["resolution"] = self.res_combo.currentData()
        s["max_new_tokens"] = self.tokens_spin.value()
        s["temperature"] = self.temp_spin.value()
        s["cpu_threads"] = self.threads_spin.value()
        s["low_mem"] = self.lowmem_check.currentData()
        s["idle_unload_min"] = self.idle_spin.value()
        raw_rt = self.runtime_widget.dir_edit.text().strip()
        s["runtime_dir"] = env_manager.normalize_runtime_dir(raw_rt) if raw_rt else raw_rt
        s["runtime_profile"] = self.runtime_widget.prof_combo.currentData()
        s["use_pypi_mirror"] = bool(self.runtime_widget.pypi_combo.currentData())
        s["model_dir"] = self.dir_edit_for_save()
        s["download_source"] = self.model_widget.source_combo.currentData()
        s["api_base"] = self.base_edit.text().strip()
        s["api_key"] = self.key_edit.text().strip()
        s["api_model"] = self.model_combo.currentText().strip()
        s.save()
        super().accept()

    def dir_edit_for_save(self):
        return self.model_widget.dir_edit.text().strip()
