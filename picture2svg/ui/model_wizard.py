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

from picture2svg.core import model_manager
from picture2svg.i18n import current_lang, on_lang_changed, set_lang, tr
from picture2svg.ui.icons import app_icon, app_logo_pixmap


class ModelWizard(QDialog):
    """Shown on first run when either the Runtime Environment or Model Directory is not yet configured."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.setMinimumWidth(640)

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

        # ---- action buttons ----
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

        self.btn_env = QPushButton()
        self.btn_env.setStyleSheet(primary_qss)
        self.btn_env.clicked.connect(self._open_env)
        lay.addWidget(self.btn_env)

        self.btn_pick = QPushButton()
        self.btn_pick.setStyleSheet(secondary_qss)
        self.btn_pick.clicked.connect(self._pick)
        lay.addWidget(self.btn_pick)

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
        self.btn_mirror.setText(tr("wiz_btn_mirror"))
        self.btn_hf.setText(tr("wiz_btn_hf"))
        self.btn_ms.setText(tr("wiz_btn_ms"))
        self.btn_skip.setText(tr("wiz_btn_skip"))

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
