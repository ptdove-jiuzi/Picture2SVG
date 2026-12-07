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
from picture2svg.ui.animations import fade_in_widget
from picture2svg.ui.download_bus import ENV_SCANNER
from picture2svg.ui.icons import app_icon, app_logo_pixmap
from picture2svg.ui.theme import on_theme_changed, palette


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
        self.btn_lang.clicked.connect(self._toggle_language)
        top.addWidget(self.btn_lang, 0, Qt.AlignTop)
        lay.addLayout(top)

        self.intro = QLabel()
        self.intro.setTextFormat(Qt.RichText)
        self.intro.setWordWrap(True)
        lay.addWidget(self.intro)

        self.scan_label = QLabel()
        self.scan_label.setVisible(False)
        lay.addWidget(self.scan_label)

        # ---- action buttons ----
        self._best_cand = None
        self._found_model_dir = ""

        self.btn_reuse = QPushButton()
        self.btn_reuse.setVisible(False)
        self.btn_reuse.clicked.connect(self._reuse_env)
        lay.addWidget(self.btn_reuse)

        self.btn_found_model = QPushButton()
        self.btn_found_model.setVisible(False)
        self.btn_found_model.clicked.connect(self._use_found_model)
        lay.addWidget(self.btn_found_model)

        self.btn_env = QPushButton()
        self.btn_env.clicked.connect(self._open_env)
        lay.addWidget(self.btn_env)

        self.btn_pick = QPushButton()
        self.btn_pick.clicked.connect(self._pick)
        lay.addWidget(self.btn_pick)

        self.btn_auto = QPushButton()
        self.btn_auto.clicked.connect(lambda: self._choose("auto"))
        lay.addWidget(self.btn_auto)

        self.btn_mirror = QPushButton()
        self.btn_mirror.clicked.connect(lambda: self._choose("hf-mirror"))
        lay.addWidget(self.btn_mirror)

        self.btn_hf = QPushButton()
        self.btn_hf.clicked.connect(lambda: self._choose("hf"))
        lay.addWidget(self.btn_hf)

        self.btn_ms = QPushButton()
        self.btn_ms.clicked.connect(lambda: self._choose("modelscope"))
        lay.addWidget(self.btn_ms)

        self.btn_skip = QPushButton()
        self.btn_skip.clicked.connect(self.reject)
        lay.addWidget(self.btn_skip)

        self.link = QLabel()
        self.link.setOpenExternalLinks(True)
        lay.addWidget(self.link)

        self.result_action = None
        self.apply_theme()
        self.retranslate()
        on_lang_changed(lambda _lang: self.retranslate())
        on_theme_changed(lambda _theme: self.apply_theme())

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

    # ------------------------------------------------------------------ theme & i18n
    def showEvent(self, e):
        super().showEvent(e)
        fade_in_widget(self, 160)

    def apply_theme(self):
        pal = palette()
        self.btn_lang.setStyleSheet(
            f"QPushButton {{ background:{pal['bg_elevated']}; color:{pal['accent_text']}; border:1px solid {pal['border']}; "
            f"border-radius:7px; font-weight:700; font-size:12px; }}"
            f"QPushButton:hover {{ background:{pal['bg_hover']}; border-color:{pal['accent']}; }}"
        )
        self.intro.setStyleSheet(f"color:{pal['text_secondary']}; margin-top:4px; margin-bottom:6px;")
        self.scan_label.setStyleSheet(f"color:{pal['accent_text']}; font-size:11.5px; font-weight:600;")

        reuse_qss = (
            f"QPushButton {{ background:{pal['success']}; color:#FFFFFF; border:1px solid {pal['success']}; "
            f"border-radius:7px; padding:9px 14px; font-weight:700; text-align:left; }}"
            f"QPushButton:hover {{ background:{pal['success_hover']}; }}"
        )
        primary_qss = (
            f"QPushButton {{ background:{pal['accent']}; color:#FFFFFF; border:1px solid {pal['accent']}; "
            f"border-radius:7px; padding:8px 14px; font-weight:700; text-align:left; }}"
            f"QPushButton:hover {{ background:{pal['accent_hover']}; }}"
        )
        secondary_qss = (
            f"QPushButton {{ background:{pal['bg_elevated']}; color:{pal['text']}; border:1px solid {pal['border']}; "
            f"border-radius:7px; padding:8px 14px; font-weight:600; text-align:left; }}"
            f"QPushButton:hover {{ background:{pal['bg_hover']}; border-color:{pal['accent']}; }}"
        )
        self.btn_reuse.setStyleSheet(reuse_qss)
        self.btn_found_model.setStyleSheet(reuse_qss)
        self.btn_env.setStyleSheet(primary_qss)
        self.btn_auto.setStyleSheet(primary_qss)
        for b in (self.btn_pick, self.btn_mirror, self.btn_hf, self.btn_ms):
            b.setStyleSheet(secondary_qss)
        self.btn_skip.setStyleSheet(
            f"QPushButton {{ background:transparent; color:{pal['text_muted']}; border:1px dashed {pal['border']}; "
            f"border-radius:7px; padding:7px 14px; font-weight:600; }}"
            f"QPushButton:hover {{ color:{pal['text']}; border-color:{pal['accent']}; }}"
        )
        self.retranslate()

    def _toggle_language(self):
        set_lang("zh" if current_lang() == "en" else "en")

    def retranslate(self):
        pal = palette()
        self.setWindowTitle(tr("wiz_title"))
        self.brand.setText(
            f"<div style='font-size:20px;font-weight:800;color:{pal['text']};'>Picture2SVG</div>"
            f"<div style='color:{pal['accent']};font-size:12px;'>Baidu Unlimited-SVG (3.34B / 0.5B Activated MoE)</div>"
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
            + f"<a style='color:{pal['accent']};' href='https://www.python.org/'>Python.org</a> · "
            + f"<a style='color:{pal['accent']};' href='https://pytorch.org/'>PyTorch.org</a> · "
            + f"<a style='color:{pal['accent']};' href='https://github.com/baidu/Unlimited-SVG'>Baidu Unlimited-SVG (GitHub)</a> · "
            + f"<a style='color:{pal['accent']};' href='https://huggingface.co/baidu/Unlimited-SVG'>Hugging Face</a>"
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
