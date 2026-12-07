# -*- coding: utf-8 -*-
"""First-run onboarding tutorial wizard: guides users to configure official Runtime Environment & Model.

Has its own EN / 中文 language switch (top-right) so the very first screen the user
sees honours their language, regardless of what is configured elsewhere.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from picture2svg.core import env_discovery, env_manager, model_manager
from picture2svg.i18n import current_lang, on_lang_changed, set_lang, tr
from picture2svg.ui.download_bus import ENV_SCANNER
from picture2svg.ui.icons import app_icon, app_logo_pixmap


class ModelWizard(QDialog):
    """Shown on first run when either the Runtime Environment or Model Directory is not yet configured."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setMinimumWidth(690)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 22, 22, 22)
        lay.setSpacing(10)

        # ---- header row: logo + product info + language pill ----
        top = QHBoxLayout()
        self.logo = QLabel()
        self.logo.setPixmap(app_logo_pixmap(54))
        top.addWidget(self.logo)

        self.brand = QLabel()
        self.brand.setTextFormat(Qt.RichText)
        top.addWidget(self.brand, 1)

        self.btn_lang = QPushButton()
        self.btn_lang.setFixedSize(96, 30)
        self.btn_lang.setCursor(Qt.PointingHandCursor)
        self.btn_lang.setStyleSheet(
            "QPushButton { background:#172033; color:#93C5FD; border:1px solid #263554; "
            "border-radius:6px; font-weight:700; font-size:12px; }"
            "QPushButton:hover { background:#1E293B; border-color:#38BDF8; color:#FFFFFF; }"
        )
        self.btn_lang.clicked.connect(self._toggle_language)
        top.addWidget(self.btn_lang, 0, Qt.AlignTop)
        lay.addLayout(top)

        self.intro = QLabel()
        self.intro.setTextFormat(Qt.RichText)
        self.intro.setWordWrap(True)
        self.intro.setStyleSheet("color:#CBD5E1; margin-top:4px; margin-bottom:6px;")
        lay.addWidget(self.intro)

        self.scan_label = QLabel()
        self.scan_label.setStyleSheet("color:#38BDF8; font-size:11.5px; font-weight:600;")
        self.scan_label.setVisible(False)
        lay.addWidget(self.scan_label)

        # ---- action buttons ----
        reuse_qss = (
            "QPushButton { background:#059669; color:#FFFFFF; border:1px solid #34D399; "
            "border-radius:6px; padding:9px 14px; font-weight:700; text-align:left; }"
            "QPushButton:hover { background:#047857; }"
        )
        primary_qss = (
            "QPushButton { background:#0284C7; color:#FFFFFF; border:1px solid #38BDF8; "
            "border-radius:6px; padding:8px 14px; font-weight:700; text-align:left; }"
            "QPushButton:hover { background:#0369A1; }"
        )
        secondary_qss = (
            "QPushButton { background:#1E293B; color:#E2E8F0; border:1px solid #334155; "
            "border-radius:6px; padding:8px 14px; font-weight:600; text-align:left; }"
            "QPushButton:hover { background:#28354C; border-color:#38BDF8; }"
        )

        self._best_cand = None
        self._found_model_dir = ""

        self.btn_reuse = QPushButton()
        self.btn_reuse.setStyleSheet(reuse_qss)
        self.btn_reuse.setVisible(False)
        self.btn_reuse.clicked.connect(self._reuse_env)
        lay.addWidget(self.btn_reuse)

        self.btn_found_model = QPushButton()
        self.btn_found_model.setStyleSheet(reuse_qss)
        self.btn_found_model.setVisible(False)
        self.btn_found_model.clicked.connect(self._use_found_model)
        lay.addWidget(self.btn_found_model)

        self.btn_env = QPushButton()
        self.btn_env.setStyleSheet(primary_qss)
        self.btn_env.clicked.connect(self._open_env)
        lay.addWidget(self.btn_env)

        self.btn_pick = QPushButton()
        self.btn_pick.setStyleSheet(secondary_qss)
        self.btn_pick.clicked.connect(self._pick)
        lay.addWidget(self.btn_pick)

        self.btn_auto = QPushButton()
        self.btn_auto.setStyleSheet(primary_qss)
        self.btn_auto.clicked.connect(lambda: self._choose("auto"))
        lay.addWidget(self.btn_auto)

        self.btn_mirror = QPushButton()
        self.btn_mirror.setStyleSheet(secondary_qss)
        self.btn_mirror.clicked.connect(lambda: self._choose("hf-mirror"))
        lay.addWidget(self.btn_mirror)

        self.btn_hf = QPushButton()
        self.btn_hf.setStyleSheet(secondary_qss)
        self.btn_hf.clicked.connect(lambda: self._choose("hf"))
        lay.addWidget(self.btn_hf)

        self.btn_ms = QPushButton()
        self.btn_ms.setStyleSheet(secondary_qss)
        self.btn_ms.clicked.connect(lambda: self._choose("modelscope"))
        lay.addWidget(self.btn_ms)

        self.btn_skip = QPushButton()
        self.btn_skip.setStyleSheet(
            "QPushButton { background:transparent; color:#94A3B8; border:1px dashed #334155; "
            "border-radius:6px; padding:7px 14px; font-weight:600; }"
            "QPushButton:hover { color:#E2E8F0; border-color:#64748B; }"
        )
        self.btn_skip.clicked.connect(self.reject)
        lay.addWidget(self.btn_skip)

        self.link = QLabel()
        self.link.setOpenExternalLinks(True)
        lay.addWidget(self.link)

        self.result_action = None
        self.retranslate()
        on_lang_changed(lambda _lang: self.retranslate())

        self._need_env = env_manager.resolve_python_exe(self.settings.get("runtime_dir", "")) is None
        self._need_model = not model_manager.validate_model_dir(self.settings.get("model_dir", ""))[0]

        if self._need_model:
            found = env_discovery.discover_model_dirs([])
            if found:
                self._apply_found_model(found[0])

        if self._need_env or self._need_model:
            ENV_SCANNER.scanFinished.connect(self._on_scan_done)
            if ENV_SCANNER.scanned:
                self._on_scan_done(ENV_SCANNER.results, ENV_SCANNER.model_dirs)
            else:
                self.scan_label.setText(tr("wiz_scanning"))
                self.scan_label.setVisible(True)
                ENV_SCANNER.scan()

    # ------------------------------------------------------------------ i18n
    def _toggle_language(self):
        set_lang("zh" if current_lang() == "en" else "en")

    def retranslate(self):
        self.setWindowTitle(tr("wiz_title"))
        self.brand.setText(
            "<div style='font-size:20px;font-weight:800;color:#F8FAFC;'>Picture2SVG</div>"
            "<div style='color:#38BDF8;font-size:12px;'>Baidu Unlimited-SVG (3.34B / 0.5B Activated MoE)</div>"
        )
        self.btn_lang.setText("EN / 中文" if current_lang() == "en" else "中文 / EN")

        self.intro.setText(tr("wiz_intro"))
        # let the rich-text block size itself so no step gets clipped
        self.intro.setMinimumHeight(0)
        self.intro.adjustSize()
        avail_w = max(560, (self.width() or 660) - 60)
        self.intro.setMinimumHeight(max(130, self.intro.heightForWidth(avail_w) + 10))
        self.adjustSize()

        self.btn_env.setText(tr("wiz_btn_open_env"))
        self.btn_pick.setText(tr("wiz_btn_pick"))
        self.btn_auto.setText(tr("wiz_btn_auto"))
        self.btn_mirror.setText(tr("wiz_btn_mirror"))
        self.btn_hf.setText(tr("wiz_btn_hf"))
        self.btn_ms.setText(tr("wiz_btn_ms"))
        self.btn_skip.setText(tr("wiz_btn_skip"))
        if self.scan_label.isVisible():
            self.scan_label.setText(tr("wiz_scanning"))
        if self._best_cand is not None:
            dev = self._best_cand.get("gpu_name") or ("CUDA" if self._best_cand.get("cuda_available") else "CPU")
            self.btn_reuse.setText(tr("wiz_btn_reuse",
                                      label=self._best_cand.get("label", "Python"),
                                      torch=self._best_cand.get("torch", ""),
                                      dev=dev))
        if self._found_model_dir:
            self.btn_found_model.setText(tr("wiz_btn_found_model", path=self._found_model_dir))

        if current_lang() == "zh":
            links = ("官方上游链接：")
        else:
            links = ("Official Upstream Links: ")
        self.link.setText(
            links
            + "<a style='color:#38BDF8;' href='https://www.python.org/'>Python.org</a> · "
            + "<a style='color:#38BDF8;' href='https://pytorch.org/'>PyTorch.org</a> · "
            + "<a style='color:#38BDF8;' href='https://github.com/baidu/Unlimited-SVG'>Baidu Unlimited-SVG (GitHub)</a> · "
            + "<a style='color:#38BDF8;' href='https://huggingface.co/baidu/Unlimited-SVG'>Hugging Face</a>"
        )

    def _on_scan_done(self, envs: list, models: list):
        self.scan_label.setVisible(False)
        if self._need_env:
            best = next((e for e in (envs or []) if e.get("status") in ("ready", "overlay")), None)
            if best is not None:
                self._best_cand = best
                dev = best.get("gpu_name") or ("CUDA" if best.get("cuda_available") else "CPU")
                self.btn_reuse.setText(tr("wiz_btn_reuse",
                                          label=best.get("label", "Python"),
                                          torch=best.get("torch", ""),
                                          dev=dev))
                self.btn_reuse.setVisible(True)
        if self._need_model and not self._found_model_dir and models:
            self._apply_found_model(models[0])
        self.adjustSize()

    def _apply_found_model(self, path: str):
        self._found_model_dir = path
        self.btn_found_model.setText(tr("wiz_btn_found_model", path=path))
        self.btn_found_model.setVisible(True)
        self.adjustSize()

    def _reuse_env(self):
        if self._best_cand is not None:
            self.result_action = ("reuse_env", self._best_cand)
            self.accept()

    def _use_found_model(self):
        if not self._found_model_dir:
            return
        self.settings["model_dir"] = self._found_model_dir
        self.settings.save()
        self.btn_found_model.setEnabled(False)
        self.btn_found_model.setText("● " + self.btn_found_model.text())
        if not self._need_env:
            self.accept()

    # --------------------------------------------------------------- actions
    def _open_env(self):
        self.result_action = ("env", None)
        self.accept()

    def _pick(self):
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        d = QFileDialog.getExistingDirectory(
            self, tr("lbl_model_dir"), self.settings.get("model_dir", ""))
        if not d:
            return
        self.settings["model_dir"] = d
        self.settings.save()
        ok, missing = model_manager.validate_model_dir(d)
        if ok:
            self.accept()
        else:
            QMessageBox.warning(
                self, tr("msg_info"),
                ("缺少必需文件：\n" if current_lang() == "zh" else "Missing required files:\n")
                + "\n".join(missing[:8]))

    def _choose(self, source):
        self.settings["download_source"] = source
        self.settings.save()
        self.result_action = ("download", source)
        self.accept()
