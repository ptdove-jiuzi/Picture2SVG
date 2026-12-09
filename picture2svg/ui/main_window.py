# -*- coding: utf-8 -*-
"""Picture2SVG main window: modern dark studio header, segmented mode bar, compare canvas, PS layer panel."""
import os
import time

from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QCursor, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStatusBar,
    QToolButton,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from picture2svg import __version__
from picture2svg.core import model_manager
from picture2svg.i18n import current_lang, on_lang_changed, set_lang, tr
from picture2svg.settings import SETTINGS
from picture2svg.svg.document import SVGDocument, extract_svg
from picture2svg.svg.render import render_pixmap
from picture2svg.ui.animations import (
    AnimatedSegmentedBar,
    ThemeTransitionOverlay,
    _is_offscreen,
    fade_in_widget,
)
from picture2svg.ui.compare_view import MODE_KEYS, MODES, CompareView
from picture2svg.ui.download_bus import DOWNLOAD_BUS, UPDATE_MANAGER
from picture2svg.ui.icons import (
    app_icon,
    app_logo_pixmap,
    icon_export,
    icon_folder,
    icon_globe,
    icon_moon,
    icon_play,
    icon_settings,
    icon_sparkle,
    icon_stop,
    icon_sun,
    icon_update,
)
from picture2svg.ui.inference_bridge import InferenceBridge
from picture2svg.ui.layer_panel import LayerPanel
from picture2svg.ui.theme import current_theme, on_theme_changed, palette, set_theme


class ExportThread(QThread):
    progress = Signal(str)
    done = Signal(str, int)
    failed = Signal(str)

    def __init__(self, kind, path, doc, canvas, only_selected, image_w, image_h,
                 crop, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.path = path
        self.doc = doc
        self.canvas = canvas
        self.only_selected = only_selected
        self.image_w = image_w
        self.image_h = image_h
        self.crop = crop

    def run(self):
        try:
            from picture2svg.export import exporters
            if self.kind == "svg":
                n = exporters.export_svg(self.path, self.doc,
                                         visible_only=not self.only_selected,
                                         crop=self.crop,
                                         write_names_as_id=True)
            elif self.kind == "svg-selected":
                subset = [l for l in self.doc.layers if l.export]
                if not subset:
                    self.failed.emit(tr("exp_no_checked"))
                    return
                n = exporters.export_svg(self.path, self.doc, subset=subset,
                                         visible_only=False, crop=self.crop,
                                         write_names_as_id=True)
            elif self.kind == "png":
                n = exporters.export_png(self.path, self.doc, self.canvas,
                                         crop=self.crop)
            elif self.kind == "psd":
                def prog(name, i, total):
                    self.progress.emit(tr("exp_psd_layer", i=i, total=total, name=name))
                n = exporters.export_psd(self.path, self.doc, self.canvas,
                                         only_selected=self.only_selected,
                                         progress=prog,
                                         crop=self.crop)
            else:
                raise ValueError(self.kind)
            self.done.emit(self.path, n)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.failed.emit(str(e))


class AiNameThread(QThread):
    progress = Signal(str)
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, doc, image_name, settings, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.image_name = image_name
        self.settings = settings

    def run(self):
        try:
            from picture2svg.core.deepseek import (
                DeepSeekClient,
                layer_meta_from_document,
            )
            client = DeepSeekClient(
                api_base=self.settings.get("api_base", ""),
                api_key=self.settings.get("api_key", ""),
                model=self.settings.get("api_model", "deepseek-chat"),
            )
            meta = layer_meta_from_document(self.doc)
            self.progress.emit(tr("status_ai_naming"))
            result = client.rename_layers(meta, image_name=self.image_name,
                                          progress=self.progress.emit)
            self.done.emit(result)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.failed.emit(str(e))


class TempHelpButton(QToolButton):
    """Circular '!' badge that pops up the temperature recommendation tooltip immediately on mouse hover."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("!")
        self.setFixedSize(22, 22)
        self.setCursor(Qt.WhatsThisCursor)
        self.apply_theme()
        self.clicked.connect(self._show_instant_tip)

    def apply_theme(self):
        pal = palette()
        self.setStyleSheet(
            f"QToolButton {{ background:{pal['warn_soft']}; color:{pal['warn']}; border:1.5px solid {pal['warn']}; "
            f"border-radius:11px; font-weight:900; font-size:12.5px; padding:0px; }}"
            f"QToolButton:hover {{ background:{pal['warn']}; color:#FFFFFF; border-color:{pal['warn']}; }}"
        )

    def _show_instant_tip(self):
        tip = tr("temp_guide_tooltip")
        self.setToolTip(tip)
        QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()), tip, self)

    def enterEvent(self, event):
        self._show_instant_tip()
        super().enterEvent(event)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Picture2SVG v{__version__}")
        self.setWindowIcon(app_icon())
        self.resize(1340, 820)
        self.setAcceptDrops(True)

        self.image_path = ""
        self.image_pixmap: QPixmap = None
        self.image_w = self.image_h = 0
        self.doc: SVGDocument = None
        self.live_text = ""
        self.live_doc = None
        self._live_timer = QTimer(self)
        self._live_timer.setSingleShot(True)
        self._live_timer.setInterval(500)
        self._live_timer.timeout.connect(self._render_live)
        self._pending_infer_after_load = False
        self._export_threads = []
        self._ai_thread = None

        self.bridge = InferenceBridge(self)
        self._wire_bridge()

        self._build_ui()
        self._build_statusbar()
        self.apply_theme()
        self.retranslate()
        on_lang_changed(lambda _lang: self.retranslate())
        on_theme_changed(lambda _theme: self.apply_theme())

        UPDATE_MANAGER.checkFinished.connect(self._on_update_checked)
        if UPDATE_MANAGER.last_release and UPDATE_MANAGER.last_release.get("has_update"):
            self._on_update_checked(UPDATE_MANAGER.last_release)
        elif not _is_offscreen() and SETTINGS.get("auto_check_updates", True):
            QTimer.singleShot(3500, lambda: UPDATE_MANAGER.check_updates(silent=True))

        self._restore_geometry()
        self._maybe_wizard()

    def _restore_geometry(self):
        geo = SETTINGS.get("window_geometry")
        if geo:
            try:
                self.restoreGeometry(bytes.fromhex(geo))
            except Exception:
                pass

    def closeEvent(self, e):
        try:
            SETTINGS["window_geometry"] = self.saveGeometry().toHex().data().decode()
            SETTINGS.save()
            self.bridge.quit_worker()
        except Exception:
            pass
        super().closeEvent(e)

    # ---------------------------------------------------------------- UI build
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Create central widgets first so control strip signals can bind to them
        self.view = CompareView()
        self.view.imageDropped.connect(self.load_image)
        self.panel = LayerPanel()
        self.panel.setFixedWidth(366)
        self._wire_panel()

        # ================= 1. TOP STUDIO HEADER BAR =================
        self.header = QWidget()
        self.header.setObjectName("StudioHeader")
        self.header.setAttribute(Qt.WA_StyledBackground, True)
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(14, 9, 14, 9)
        hl.setSpacing(8)

        # Brand Logo + App Name & Subtitle
        logo_lbl = QLabel()
        logo_lbl.setPixmap(app_logo_pixmap(32))
        hl.addWidget(logo_lbl)

        brand_col = QVBoxLayout()
        brand_col.setContentsMargins(0, 0, 6, 0)
        brand_col.setSpacing(0)
        self.brand_title = QLabel("Picture2SVG")
        self.brand_sub = QLabel()
        brand_col.addWidget(self.brand_title)
        brand_col.addWidget(self.brand_sub)
        hl.addLayout(brand_col)

        self.sep1 = QFrame()
        self.sep1.setFrameShape(QFrame.VLine)
        hl.addWidget(self.sep1)

        self.btn_open = QPushButton()
        self.btn_open.setIconSize(QSize(16, 16))
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.clicked.connect(self.open_image)
        hl.addWidget(self.btn_open)

        self.btn_start = QPushButton()
        self.btn_start.setIconSize(QSize(15, 15))
        self.btn_start.setCursor(Qt.PointingHandCursor)
        self.btn_start.clicked.connect(self.start_split)
        hl.addWidget(self.btn_start)

        self.btn_stop = QPushButton()
        self.btn_stop.setIconSize(QSize(15, 15))
        self.btn_stop.setCursor(Qt.PointingHandCursor)
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self.stop_split)
        hl.addWidget(self.btn_stop)

        # ---- Quick Temperature Control + '!' Hover Guide Badge ----
        self.temp_wrap = QWidget()
        self.temp_wrap.setObjectName("TempWrap")
        self.temp_wrap.setAttribute(Qt.WA_StyledBackground, True)
        tl = QHBoxLayout(self.temp_wrap)
        tl.setContentsMargins(8, 3, 6, 3)
        tl.setSpacing(5)

        self.lbl_toolbar_temp = QLabel()
        tl.addWidget(self.lbl_toolbar_temp)

        self.main_temp_spin = QDoubleSpinBox()
        self.main_temp_spin.setRange(0.0, 1.0)
        self.main_temp_spin.setSingleStep(0.05)
        self.main_temp_spin.setDecimals(2)
        self.main_temp_spin.setFixedWidth(62)
        self.main_temp_spin.setValue(float(SETTINGS.get("temperature", 0.0)))
        self.main_temp_spin.valueChanged.connect(self._on_main_temp_changed)
        tl.addWidget(self.main_temp_spin)

        self.btn_temp_help = TempHelpButton(self.temp_wrap)
        tl.addWidget(self.btn_temp_help)
        hl.addWidget(self.temp_wrap)

        self.sep2 = QFrame()
        self.sep2.setFrameShape(QFrame.VLine)
        hl.addWidget(self.sep2)

        self.btn_ai = QPushButton()
        self.btn_ai.setIconSize(QSize(15, 15))
        self.btn_ai.setCursor(Qt.PointingHandCursor)
        self.btn_ai.clicked.connect(self.ai_name_layers)
        hl.addWidget(self.btn_ai)

        self.btn_export = QPushButton()
        self.btn_export.setIconSize(QSize(16, 16))
        self.btn_export.setCursor(Qt.PointingHandCursor)
        self.btn_export.clicked.connect(self._export_menu)
        hl.addWidget(self.btn_export)

        hl.addStretch(1)

        self.btn_update_badge = QPushButton()
        self.btn_update_badge.setIconSize(QSize(15, 15))
        self.btn_update_badge.setCursor(Qt.PointingHandCursor)
        self.btn_update_badge.setVisible(False)
        self.btn_update_badge.clicked.connect(lambda: self.open_settings(initial_tab=5))
        hl.addWidget(self.btn_update_badge)

        # Quick Theme Switch Pill (Dark / Light)
        self.btn_theme = QPushButton()
        self.btn_theme.setIconSize(QSize(15, 15))
        self.btn_theme.setCursor(Qt.PointingHandCursor)
        self.btn_theme.clicked.connect(self._toggle_theme)
        hl.addWidget(self.btn_theme)

        # Quick Bilingual Toggle Pill (EN / 中文)
        self.btn_lang = QPushButton()
        self.btn_lang.setIconSize(QSize(15, 15))
        self.btn_lang.setCursor(Qt.PointingHandCursor)
        self.btn_lang.clicked.connect(self._toggle_language)
        hl.addWidget(self.btn_lang)

        self.btn_settings = QPushButton()
        self.btn_settings.setIconSize(QSize(15, 15))
        self.btn_settings.setCursor(Qt.PointingHandCursor)
        self.btn_settings.clicked.connect(self.open_settings)
        hl.addWidget(self.btn_settings)

        root.addWidget(self.header)

        # Keyboard shortcuts
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self.open_image)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.start_split)

        # ================= 2. COMPARE CONTROL STRIP =================
        self.strip = QWidget()
        self.strip.setObjectName("CompareStrip")
        self.strip.setAttribute(Qt.WA_StyledBackground, True)
        sl = QHBoxLayout(self.strip)
        sl.setContentsMargins(14, 6, 14, 6)
        sl.setSpacing(8)

        self.lbl_mode = QLabel()
        sl.addWidget(self.lbl_mode)

        # Animated Sliding Segmented Pill Bar for the 5 Compare Modes
        self.mode_bar = AnimatedSegmentedBar(MODES, default_key="split", parent=self.strip)
        self.mode_buttons = self.mode_bar.buttons
        self.mode_bar.modeSelected.connect(self._select_mode)
        sl.addWidget(self.mode_bar)

        sl.addSpacing(10)

        self.lbl_side_a = QLabel()
        sl.addWidget(self.lbl_side_a)
        self.side_a_combo = QComboBox()
        self.side_a_combo.addItem("", "orig")
        self.side_a_combo.addItem("", "svg")
        self.side_a_combo.currentIndexChanged.connect(
            lambda _i: self.view.set_side_a(self.side_a_combo.currentData()))
        sl.addWidget(self.side_a_combo)

        self.lbl_side_b = QLabel()
        sl.addWidget(self.lbl_side_b)
        self.side_b_combo = QComboBox()
        self.side_b_combo.addItem("", "svg")
        self.side_b_combo.addItem("", "orig")
        self.side_b_combo.currentIndexChanged.connect(
            lambda _i: self.view.set_side_b(self.side_b_combo.currentData()))
        sl.addWidget(self.side_b_combo)

        sl.addStretch(1)

        self.btn_100 = QPushButton()
        self.btn_100.setCursor(Qt.PointingHandCursor)
        self.btn_100.clicked.connect(self.view.zoom_100)
        sl.addWidget(self.btn_100)

        self.fit_btn = QPushButton()
        self.fit_btn.setCursor(Qt.PointingHandCursor)
        self.fit_btn.clicked.connect(self.view.fit)
        sl.addWidget(self.fit_btn)

        root.addWidget(self.strip)

        # ================= 3. CENTER WORKSPACE =================
        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        bl.addWidget(self.view, 1)
        bl.addWidget(self.panel)
        root.addWidget(body, 1)
        self.setCentralWidget(central)

    def _build_statusbar(self):
        self.sb = QStatusBar()
        self.sb.setObjectName("StudioStatusBar")
        self.status_dot = QLabel("●")
        self.sb.addWidget(self.status_dot)

        self.status_label = QLabel()
        self.sb.addWidget(self.status_label, 1)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.progress.setFixedWidth(150)
        self.progress.setFixedHeight(10)
        self.sb.addPermanentWidget(self.progress)

        # ---- Background Runtime Environment download progress bar ----
        self.env_dl_box = QWidget()
        env_lay = QHBoxLayout(self.env_dl_box)
        env_lay.setContentsMargins(6, 0, 6, 0)
        env_lay.setSpacing(6)
        self.env_dl_label = QLabel("Env 0%")
        self.env_dl_bar = QProgressBar()
        self.env_dl_bar.setRange(0, 100)
        self.env_dl_bar.setValue(0)
        self.env_dl_bar.setFixedWidth(120)
        self.env_dl_bar.setFixedHeight(12)
        self.env_dl_bar.setTextVisible(True)
        self.env_dl_bar.setFormat("%p%")
        env_lay.addWidget(self.env_dl_label)
        env_lay.addWidget(self.env_dl_bar)
        self.env_dl_box.setVisible(DOWNLOAD_BUS.is_env_running())
        self.sb.addPermanentWidget(self.env_dl_box)

        # ---- Background Model download progress bar ----
        self.model_dl_box = QWidget()
        mdl_lay = QHBoxLayout(self.model_dl_box)
        mdl_lay.setContentsMargins(6, 0, 6, 0)
        mdl_lay.setSpacing(6)
        self.model_dl_label = QLabel("Model 0%")
        self.model_dl_bar = QProgressBar()
        self.model_dl_bar.setRange(0, 100)
        self.model_dl_bar.setValue(0)
        self.model_dl_bar.setFixedWidth(120)
        self.model_dl_bar.setFixedHeight(12)
        self.model_dl_bar.setTextVisible(True)
        self.model_dl_bar.setFormat("%p%")
        mdl_lay.addWidget(self.model_dl_label)
        mdl_lay.addWidget(self.model_dl_bar)
        self.model_dl_box.setVisible(DOWNLOAD_BUS.is_model_running())
        self.sb.addPermanentWidget(self.model_dl_box)

        # Wire DOWNLOAD_BUS signals to the bottom status bar
        DOWNLOAD_BUS.envStarted.connect(lambda: self.env_dl_box.setVisible(True))
        DOWNLOAD_BUS.envProgress.connect(self._on_sb_env_prog)
        DOWNLOAD_BUS.envFinished.connect(self._on_sb_env_done)
        DOWNLOAD_BUS.modelStarted.connect(lambda: self.model_dl_box.setVisible(True))
        DOWNLOAD_BUS.modelProgress.connect(self._on_sb_model_prog)
        DOWNLOAD_BUS.modelFinished.connect(self._on_sb_model_done)

        self.ram_label = QLabel("")
        self.ram_label.setVisible(False)
        self.sb.addPermanentWidget(self.ram_label)

        from picture2svg.core.hw_probe import gpu_info
        gi = gpu_info()
        if gi["cuda_available"]:
            vram_txt = f" ({gi['vram_gb']:.0f}GB)" if gi["vram_gb"] > 0 else ""
            dev_badge = f"CUDA · {gi['name']}{vram_txt}"
        else:
            dev_badge = f"CPU · {gi['name']}" if gi.get("name") else "CPU Mode"
        self.device_label = QLabel(dev_badge)
        self.sb.addPermanentWidget(self.device_label)
        self.setStatusBar(self.sb)

    def apply_theme(self):
        pal = palette()
        is_dark = (current_theme() == "dark")

        self.header.setStyleSheet(
            f"QWidget#StudioHeader {{ background:{pal['bg_surface']}; border-bottom:1px solid {pal['border_subtle']}; }}"
        )
        self.brand_title.setStyleSheet(f"color:{pal['text']}; font-size:15px; font-weight:800;")
        self.brand_sub.setStyleSheet(f"color:{pal['text_muted']}; font-size:10px; font-weight:600;")
        for sep in (self.sep1, self.sep2):
            sep.setStyleSheet(f"color:{pal['border_subtle']};")

        btn_std_qss = (
            f"QPushButton {{ background:{pal['bg_elevated']}; color:{pal['text']}; border:1px solid {pal['border']}; "
            f"border-radius:7px; padding:6px 12px; font-weight:600; font-size:12.5px; }}"
            f"QPushButton:hover {{ background:{pal['bg_hover']}; border-color:{pal['accent']}; }}"
            f"QPushButton:disabled {{ background:{pal['bg_surface']}; color:{pal['text_muted']}; border-color:{pal['border_subtle']}; }}"
        )
        btn_primary_qss = (
            f"QPushButton {{ background:{pal['accent']}; color:#FFFFFF; border:1px solid {pal['accent']}; "
            f"border-radius:7px; padding:6px 16px; font-weight:700; font-size:12.5px; }}"
            f"QPushButton:hover {{ background:{pal['accent_hover']}; border-color:{pal['accent_hover']}; }}"
            f"QPushButton:disabled {{ background:{pal['bg_elevated']}; color:{pal['text_muted']}; border-color:{pal['border_subtle']}; }}"
        )
        btn_stop_qss = (
            f"QPushButton {{ background:{pal['danger_soft']}; color:{pal['danger_text']}; border:1px solid {pal['danger_border']}; "
            f"border-radius:7px; padding:6px 12px; font-weight:700; font-size:12.5px; }}"
            f"QPushButton:hover {{ background:{pal['danger']}; color:#FFFFFF; border-color:{pal['danger']}; }}"
            f"QPushButton:disabled {{ background:{pal['bg_surface']}; color:{pal['text_muted']}; border-color:{pal['border_subtle']}; }}"
        )
        btn_ai_qss = (
            f"QPushButton {{ background:{pal['ai_soft']}; color:{pal['ai_text']}; border:1px solid {pal['ai_border']}; "
            f"border-radius:7px; padding:6px 13px; font-weight:700; font-size:12.5px; }}"
            f"QPushButton:hover {{ background:{pal['ai']}; color:#FFFFFF; border-color:{pal['ai']}; }}"
            f"QPushButton:disabled {{ background:{pal['bg_surface']}; color:{pal['text_muted']}; border-color:{pal['border_subtle']}; }}"
        )
        btn_upd_qss = (
            f"QPushButton {{ background:{pal['success_soft']}; color:{pal['success_text']}; border:1px solid {pal['success_border']}; "
            f"border-radius:7px; padding:5px 11px; font-weight:700; font-size:12px; }}"
            f"QPushButton:hover {{ background:{pal['success']}; color:#FFFFFF; border-color:{pal['success']}; }}"
        )

        self.btn_open.setStyleSheet(btn_std_qss)
        self.btn_export.setStyleSheet(btn_std_qss)
        self.btn_settings.setStyleSheet(btn_std_qss)
        self.btn_lang.setStyleSheet(btn_std_qss)
        self.btn_theme.setStyleSheet(btn_std_qss)
        self.btn_start.setStyleSheet(btn_primary_qss)
        self.btn_stop.setStyleSheet(btn_stop_qss)
        self.btn_ai.setStyleSheet(btn_ai_qss)
        self.btn_update_badge.setStyleSheet(btn_upd_qss)

        self.btn_open.setIcon(icon_folder(pal["accent"]))
        self.btn_start.setIcon(icon_play("#FFFFFF"))
        self.btn_stop.setIcon(icon_stop(pal["danger_text"]))
        self.btn_ai.setIcon(icon_sparkle(pal["ai"]))
        self.btn_export.setIcon(icon_export(pal["accent"]))
        self.btn_globe_col = pal["text_secondary"]
        self.btn_lang.setIcon(icon_globe(pal["accent"]))
        self.btn_settings.setIcon(icon_settings(pal["text_secondary"]))
        self.btn_update_badge.setIcon(icon_update(pal["success"]))
        self.btn_theme.setIcon(icon_sun(pal["warn"]) if is_dark else icon_moon(pal["accent"]))
        self.btn_theme.setText(tr("theme_light") if is_dark else tr("theme_dark"))

        self.temp_wrap.setStyleSheet(
            f"QWidget#TempWrap {{ background:{pal['bg_elevated']}; border:1px solid {pal['border']}; border-radius:7px; }}"
        )
        self.lbl_toolbar_temp.setStyleSheet(
            f"color:{pal['text_secondary']}; font-size:11.5px; font-weight:700; border:none;"
        )
        self.main_temp_spin.setStyleSheet(
            f"QDoubleSpinBox {{ background:{pal['bg_input']}; color:{pal['text']}; border:1px solid {pal['border']}; "
            f"border-radius:5px; padding:2px 4px; font-weight:700; font-size:12px; }}"
            f"QDoubleSpinBox:focus {{ border-color:{pal['accent']}; }}"
        )
        self.btn_temp_help.apply_theme()

        self.strip.setStyleSheet(
            f"QWidget#CompareStrip {{ background:{pal['bg_app']}; border-bottom:1px solid {pal['border_subtle']}; }}"
        )
        self.lbl_mode.setStyleSheet(
            f"color:{pal['text_muted']}; font-size:10.5px; font-weight:800; letter-spacing:0.8px;"
        )
        self.mode_bar.apply_theme()
        self.lbl_side_a.setStyleSheet(f"color:{pal['side_a_dot']}; font-size:10.5px; font-weight:800;")
        self.lbl_side_b.setStyleSheet(f"color:{pal['side_b_dot']}; font-size:10.5px; font-weight:800;")

        zoom_qss = (
            f"QPushButton {{ background:{pal['bg_elevated']}; color:{pal['text_secondary']}; border:1px solid {pal['border']}; "
            f"border-radius:6px; padding:4px 10px; font-size:11.5px; font-weight:600; }}"
            f"QPushButton:hover {{ background:{pal['accent']}; color:#FFFFFF; border-color:{pal['accent']}; }}"
        )
        self.btn_100.setStyleSheet(zoom_qss)
        self.fit_btn.setStyleSheet(zoom_qss)

        self.sb.setStyleSheet(
            f"QStatusBar {{ background:{pal['bg_surface']}; color:{pal['text_secondary']}; "
            f"border-top:1px solid {pal['border_subtle']}; min-height:26px; }}"
            "QStatusBar::item { border:none; }"
        )
        self.status_dot.setStyleSheet(f"color:{pal['accent']}; font-size:11px; padding-left:10px;")
        self.status_label.setStyleSheet(f"color:{pal['text']}; font-size:12px; padding-left:4px;")
        self.env_dl_label.setStyleSheet(f"color:{pal['accent_text']}; font-size:11px; font-weight:700;")
        self.model_dl_label.setStyleSheet(f"color:{pal['ai_text']}; font-size:11px; font-weight:700;")
        self.model_dl_bar.setStyleSheet(
            f"QProgressBar::chunk {{ background:{pal['ai']}; border-radius:4px; }}"
        )
        self.ram_label.setStyleSheet(
            f"color:{pal['accent_text']}; background:{pal['accent_soft']}; border:1px solid {pal['border']}; "
            f"border-radius:5px; padding:1px 8px; font-size:11px; font-weight:600; margin-right:4px;"
        )
        self.device_label.setStyleSheet(
            f"color:{pal['success_text']}; background:{pal['success_soft']}; border:1px solid {pal['success_border']}; "
            f"border-radius:5px; padding:1px 9px; font-size:11px; font-weight:700; margin-right:10px;"
        )

    def _select_mode(self, mode: str):
        self.mode_bar.set_active(mode, animate=True)
        self.view.set_mode(mode)

    def _toggle_language(self):
        new_lang = "zh" if current_lang() == "en" else "en"
        set_lang(new_lang)

    def _toggle_theme(self):
        new_theme = "light" if current_theme() == "dark" else "dark"
        ThemeTransitionOverlay(self)
        set_theme(new_theme)

    def _on_update_checked(self, info: dict):
        if info and info.get("has_update") and info.get("latest_version"):
            ver = str(info["latest_version"])
            self.btn_update_badge.setText(tr("update_badge", ver=ver))
            self.btn_update_badge.setToolTip(tr("update_badge_tip"))
            if not self.btn_update_badge.isVisible():
                self.btn_update_badge.setVisible(True)
                fade_in_widget(self.btn_update_badge, 220)
        else:
            self.btn_update_badge.setVisible(False)

    def _on_sb_env_prog(self, pct: int, text: str):
        self.env_dl_box.setVisible(True)
        self.env_dl_bar.setValue(pct)
        self.env_dl_label.setText(tr("sb_env_dl", pct=pct))
        self.env_dl_box.setToolTip(text)
        if not self.bridge.is_busy():
            self.status_label.setText(f"[{tr('sb_env_dl', pct=pct)}] {text}")

    def _on_sb_env_done(self, ok: bool, summary: str):
        self.env_dl_box.setVisible(False)
        if not self.bridge.is_busy():
            self.status_label.setText(tr("sb_env_done", msg=summary))
        self._update_start_state()

    def _on_sb_model_prog(self, pct: int, text: str):
        self.model_dl_box.setVisible(True)
        self.model_dl_bar.setValue(pct)
        self.model_dl_label.setText(tr("sb_model_dl", pct=pct))
        self.model_dl_box.setToolTip(text)
        if not self.bridge.is_busy():
            self.status_label.setText(f"[{tr('sb_model_dl', pct=pct)}] {text}")

    def _on_sb_model_done(self, ok: bool, summary: str):
        self.model_dl_box.setVisible(False)
        if not self.bridge.is_busy():
            self.status_label.setText(tr("sb_model_done", msg=summary))
        self._update_start_state()

    def retranslate(self):
        self.brand_sub.setText(tr("app_subtitle"))
        self.btn_open.setText(tr("open_image"))
        self.btn_open.setToolTip(tr("open_image_tip"))
        self.btn_start.setText(tr("start_split"))
        self.btn_start.setToolTip(tr("start_split_tip"))
        self.btn_stop.setText(tr("stop_split"))
        self.btn_stop.setToolTip(tr("stop_split_tip"))
        self.lbl_toolbar_temp.setText(tr("toolbar_temp"))
        self.main_temp_spin.setToolTip(tr("temp_guide_tooltip"))
        self.btn_temp_help.setToolTip(tr("temp_guide_tooltip"))
        self.btn_ai.setText(tr("ai_naming"))
        self.btn_ai.setToolTip(tr("ai_naming_tip"))
        self.btn_export.setText(tr("export"))
        self.btn_export.setToolTip(tr("export_tip"))
        self.btn_settings.setText(tr("settings"))
        self.btn_settings.setToolTip(tr("settings_tip"))
        self.btn_lang.setText("EN / 中文" if current_lang() == "en" else "中文 / EN")
        self.btn_lang.setToolTip("Switch Interface Language (English / 简体中文)")
        self.btn_theme.setText(tr("theme_light") if current_theme() == "dark" else tr("theme_dark"))
        self.btn_theme.setToolTip(tr("theme_tip"))
        if UPDATE_MANAGER.last_release and UPDATE_MANAGER.last_release.get("has_update"):
            self.btn_update_badge.setText(
                tr("update_badge", ver=UPDATE_MANAGER.last_release.get("latest_version", ""))
            )
            self.btn_update_badge.setToolTip(tr("update_badge_tip"))

        self.lbl_mode.setText(tr("compare_mode"))
        for m, btn in self.mode_buttons.items():
            btn.setText(tr(MODE_KEYS[m]))

        self.lbl_side_a.setText(tr("side_a"))
        self.side_a_combo.setItemText(0, tr("src_orig"))
        self.side_a_combo.setItemText(1, tr("src_svg"))

        self.lbl_side_b.setText(tr("side_b"))
        self.side_b_combo.setItemText(0, tr("src_svg"))
        self.side_b_combo.setItemText(1, tr("src_orig"))

        self.btn_100.setText(tr("zoom_100"))
        self.fit_btn.setText(tr("fit_view"))

        if not self.image_path:
            self.status_label.setText(tr("status_ready"))
        elif self.doc is None and not self.bridge.is_busy():
            self.status_label.setText(
                tr("status_loaded_img",
                   name=os.path.basename(self.image_path),
                   w=self.image_w, h=self.image_h)
            )
        self._update_start_state()

    # ---------------------------------------------------------------- wiring
    def _wire_bridge(self):
        self.bridge.loadStage.connect(self._on_load_stage)
        self.bridge.loadDone.connect(self._on_load_done)
        self.bridge.loadError.connect(self._on_load_error)
        self.bridge.inferStage.connect(self._on_infer_stage)
        self.bridge.inferDelta.connect(self._on_delta)
        self.bridge.inferDone.connect(self._on_infer_done)
        self.bridge.inferError.connect(self._on_infer_error)
        self.bridge.workerGone.connect(self._on_worker_gone)

    def _wire_panel(self):
        self.panel.layerVisibility.connect(lambda _l, _v: self._on_panel_changed())
        self.panel.layerSolo.connect(lambda _l: self._on_panel_changed())
        self.panel.layerReordered.connect(lambda _order: self._on_panel_changed())
        self.panel.layerRename.connect(lambda _l, _n: self._on_panel_changed())
        self.panel.layerExportSet.connect(lambda l, e: None)
        self.panel.layerContextMenu.connect(self._layer_ctx)

    def _on_panel_changed(self):
        if self.doc is not None:
            self.refresh_composite()
        elif self.live_doc is not None:
            crop = self._content_crop(self.live_doc)
            size = self.view.size()
            pm = render_pixmap(self.live_doc.serialize(visible_only=True, crop=crop),
                               max(size.width(), 64), max(size.height(), 64))
            if pm is not None:
                self.view.set_composite(pm)

    def _layer_ctx(self, layer, pos):
        if self.doc is None:
            return
        ret = QMessageBox.question(
            self, tr("msg_del_title"),
            tr("msg_del_confirm", name=layer.name),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret != QMessageBox.Yes:
            return
        try:
            self.doc.root.remove(layer.elem)
            self.doc.layers = [x for x in self.doc.layers if x is not layer]
            for i, l in enumerate(self.doc.layers):
                l.index = i
            self.panel.set_document(self.doc)
            self.refresh_composite()
        except Exception as e:
            QMessageBox.warning(self, tr("msg_del_fail"), str(e))

    # ---------------------------------------------------------------- model & env
    def _maybe_wizard(self):
        from picture2svg.core.env_manager import resolve_python_exe
        ok_model, _ = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
        ok_env = resolve_python_exe(SETTINGS.get("runtime_dir", "")) is not None
        if not ok_model or not ok_env:
            QTimer.singleShot(200, self._show_wizard)

    def _show_wizard(self):
        from picture2svg.ui.model_wizard import ModelWizard
        w = ModelWizard(SETTINGS, self)
        if w.exec():
            if w.result_action:
                act = w.result_action[0]
                if act == "env":
                    self.open_settings(initial_tab=1)
                elif act == "reuse_env":
                    DOWNLOAD_BUS.start_env_reuse(
                        w.result_action[1], bool(SETTINGS.get("use_pypi_mirror", False)))
                    self.open_settings(initial_tab=1)
                elif act == "download":
                    src = w.result_action[1] or SETTINGS.get("download_source", "hf-mirror")
                    DOWNLOAD_BUS.start_model_download(SETTINGS.get("model_dir", ""), src)
                    self.open_settings(initial_tab=2)
        self._update_start_state()

    # ---------------------------------------------------------------- image
    def open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("open_image"), "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff *.ppm);;All Files (*.*)")
        if path:
            self.load_image(path)

    def load_image(self, path: str):
        pm = QPixmap(path)
        if pm.isNull():
            QMessageBox.warning(self, tr("msg_bad_img_title"), tr("msg_bad_img", path=path))
            return
        self.image_path = path
        self.image_pixmap = pm
        self.image_w, self.image_h = pm.width(), pm.height()
        self.view.set_original(pm)
        self.doc = None
        self.live_doc = None
        self.live_text = ""
        self.panel.set_document(None)
        self.view.set_composite(None)
        self.setWindowTitle(f"{os.path.basename(path)} — Picture2SVG v{__version__}")
        self.status_label.setText(
            tr("status_loaded_img",
               name=os.path.basename(path), w=self.image_w, h=self.image_h))
        self._update_start_state()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.load_image(url.toLocalFile())
                break

    def _update_start_state(self):
        has_image = self.image_pixmap is not None
        busy = self.bridge.is_busy()
        self.btn_start.setEnabled(has_image and not busy)
        self.btn_stop.setEnabled(busy)
        self.btn_export.setEnabled(self.doc is not None)
        self.btn_ai.setEnabled(self.doc is not None)

    # ---------------------------------------------------------------- split
    def _resolution(self) -> int:
        r = str(SETTINGS.get("resolution", "auto"))
        if r == "auto":
            from picture2svg.core.hw_probe import gpu_info
            gi = gpu_info()
            use_cuda = (
                self.bridge.device_info().startswith("cuda")
                or (SETTINGS.get("device", "auto") != "cpu" and gi["cuda_available"])
            )
            if use_cuda:
                vram = float(gi.get("vram_gb", 0.0) or 0.0)
                return 1280 if (0.0 < vram <= 9.0) else 2048
            return 1024
        try:
            return int(r)
        except ValueError:
            return 1024

    def start_split(self):
        if self.image_pixmap is None:
            QMessageBox.information(self, tr("msg_info"), tr("msg_open_first"))
            return
        from picture2svg.core.env_manager import resolve_python_exe
        if resolve_python_exe(SETTINGS.get("runtime_dir", "")) is None:
            self.open_settings(initial_tab=1)
            if resolve_python_exe(SETTINGS.get("runtime_dir", "")) is None:
                return
        ok, _ = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
        if not ok:
            self._show_wizard()
            ok, _ = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
            if not ok:
                return
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress.setVisible(True)
        self.status_dot.setStyleSheet("color:#FBBF24; font-size:11px; padding-left:10px;")
        self.view.set_processing(True)
        self.doc = None
        self.live_doc = None
        self.live_text = ""
        self.panel.begin_live()
        self.status_label.setText(tr("status_prep"))

        if self.bridge.is_running() and self.bridge.is_loaded():
            self._do_infer()
        else:
            self._pending_infer_after_load = True
            self.status_label.setText(tr("status_loading_model"))
            self.bridge.ensure_started(SETTINGS.get("idle_unload_min", 15))
            self.bridge.load(
                SETTINGS.get("model_dir", ""),
                SETTINGS.get("device", "auto"),
                SETTINGS.get("precision", "auto"),
                int(SETTINGS.get("cpu_threads", 0) or 0),
                bool(SETTINGS.get("low_mem", True)),
            )

    def _do_infer(self):
        self.status_label.setText(tr("status_vision"))
        self.bridge.infer(
            self.image_path,
            resolution=self._resolution(),
            max_new_tokens=int(SETTINGS.get("max_new_tokens", 30000)),
            temperature=float(SETTINGS.get("temperature", 0.0)),
        )

    def stop_split(self):
        self.bridge.abort()
        self.status_label.setText(tr("status_stopping"))

    # ------------------------------------------------------------- bridge cb
    def _on_load_stage(self, stage, detail):
        if stage == "weights":
            self.status_label.setText(tr("status_loading_weights", detail=detail))
        elif stage == "ready":
            self.device_label.setText(detail)

    def _on_load_done(self, info):
        self.device_label.setText(
            tr("device_resident",
               device=str(info.get("device", "cpu")).upper(),
               ram=float(info.get("ram_mb", 0))))
        if self._pending_infer_after_load:
            self._pending_infer_after_load = False
            self._do_infer()
        else:
            self._update_start_state()

    def _format_cuda_err(self, err: str) -> str:
        msg = str(err or "")
        low = msg.lower()
        if any(k in low for k in (
            "no kernel image", "sm_", "not compatible with the current pytorch",
            "cuda error", "cuda incompatible", "cuda kernel",
        )):
            return msg + "\n\n" + tr("cuda_err_switch_hint")
        return msg

    def _on_load_error(self, err):
        self._live_timer.stop()
        self.panel.end_live(None)
        self.progress.setVisible(False)
        self.status_dot.setStyleSheet("color:#F87171; font-size:11px; padding-left:10px;")
        self.view.set_processing(False)
        self._pending_infer_after_load = False
        self._update_start_state()
        QMessageBox.critical(self, tr("msg_load_err_title"), self._format_cuda_err(err))

    def _on_infer_stage(self, stage):
        if stage == "vision_prefill":
            self.status_label.setText(tr("status_vision"))

    def _on_delta(self, text, tokens, rate, ram_mb):
        self.live_text = text
        if ram_mb > 0:
            self.ram_label.setText(f"RAM {ram_mb:.0f} MB")
            self.ram_label.setVisible(True)
        if rate > 0:
            left = max(0, int(SETTINGS.get("max_new_tokens", 30000)) - tokens)
            eta = left / rate if rate else 0
            self.status_label.setText(
                tr("status_streaming",
                   tokens=tokens, rate=rate,
                   min=int(eta // 60), sec=int(eta % 60)))
        if not self._live_timer.isActive():
            self._live_timer.start()

    def _render_live(self):
        if not self.live_text:
            return
        svg, complete = extract_svg(self.live_text)
        if not svg:
            return
        try:
            doc = SVGDocument(svg, complete, self.live_text)
        except Exception:
            return
        self.panel.update_live(doc)
        self.live_doc = doc
        crop = self._content_crop(doc)
        size = self.view.size()
        pm = render_pixmap(doc.serialize(visible_only=True, crop=crop),
                           max(size.width(), 64), max(size.height(), 64))
        if pm is not None:
            self.view.set_composite(pm)

    def _content_crop(self, doc):
        if not self.image_w:
            return None
        if not SETTINGS.get("crop_to_content", True):
            return None
        try:
            return doc.content_rect(self.image_w, self.image_h)
        except Exception:
            return None

    def _on_infer_done(self, info):
        self._live_timer.stop()
        self.progress.setVisible(False)
        self.status_dot.setStyleSheet("color:#34D399; font-size:11px; padding-left:10px;")
        self.view.set_processing(False)
        text = info.get("text", "")
        aborted = bool(info.get("aborted"))
        svg, complete = extract_svg(text)
        if svg:
            try:
                self.doc = SVGDocument(svg, complete, text)
            except Exception as e:
                QMessageBox.warning(self, tr("msg_no_svg_title"), str(e))
                self.doc = None
        if self.doc:
            self._refresh_live_layers_done()
            self.refresh_composite()
            n = len(self.doc.layers)
            key = "status_done_aborted" if aborted else "status_done"
            self.status_label.setText(
                tr(key, n=n, tokens=info.get("tokens", 0), elapsed=info.get("elapsed", 0)))
        else:
            self.panel.end_live(None)
            if aborted:
                self.status_label.setText(tr("status_aborted_empty"))
            else:
                self.status_label.setText(tr("status_no_svg"))
                QMessageBox.warning(self, tr("msg_no_svg_title"), tr("msg_no_svg_body"))
        self._update_start_state()

    def _refresh_live_layers_done(self):
        self.panel.end_live(self.doc)

    def _on_infer_error(self, err):
        self._live_timer.stop()
        self.panel.end_live(None)
        self.progress.setVisible(False)
        self.status_dot.setStyleSheet("color:#F87171; font-size:11px; padding-left:10px;")
        self.view.set_processing(False)
        self._update_start_state()
        QMessageBox.critical(self, tr("msg_infer_err_title"), self._format_cuda_err(err))

    def _on_worker_gone(self, crashed):
        self._live_timer.stop()
        if self.panel._live:
            self.panel.end_live(None)
        self.progress.setVisible(False)
        self._update_start_state()
        if crashed and self.bridge.is_busy():
            QMessageBox.warning(self, tr("msg_worker_exit_title"), tr("msg_worker_exit_body"))

    # ------------------------------------------------------------ composite
    def refresh_composite(self):
        if self.doc is None:
            return
        crop = self._content_crop(self.doc)
        size = self.view.size()
        target_w = min(max(size.width() * 2, 512), 2048)
        target_h = int(target_w * self.image_h / max(self.image_w, 1))
        pm = render_pixmap(self.doc.serialize(visible_only=True, crop=crop),
                           target_w, target_h)
        self.view.set_composite(pm)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.doc is not None:
            QTimer.singleShot(80, self.refresh_composite)

    # ------------------------------------------------------------- AI naming
    def ai_name_layers(self):
        if self.doc is None or not self.doc.layers:
            QMessageBox.information(self, tr("msg_info"), tr("msg_need_split_first"))
            return
        if not SETTINGS.get("api_key", ""):
            QMessageBox.information(
                self, tr("msg_need_apikey_title"), tr("msg_need_apikey_body"))
            self.open_settings()
            return
        self.btn_ai.setEnabled(False)
        self.status_label.setText(tr("status_ai_naming"))
        self._ai_thread = AiNameThread(self.doc,
                                       os.path.basename(self.image_path),
                                       SETTINGS, self)
        self._ai_thread.progress.connect(self.status_label.setText)
        self._ai_thread.done.connect(self._ai_done)
        self._ai_thread.failed.connect(self._ai_failed)
        self._ai_thread.start()

    def _ai_done(self, result):
        layers = result.get("layers", [])
        by_index = {item["index"]: item for item in layers}
        applied = 0
        groups = {}
        for layer in self.doc.layers:
            item = by_index.get(layer.index)
            if not item:
                continue
            if item.get("name"):
                layer.name = item["name"]
                layer.ai_named = True
                applied += 1
            if item.get("group"):
                layer.group = item["group"]
                groups.setdefault(item["group"], []).append(layer)
        self.panel.set_document(self.doc)
        QTimer.singleShot(30, self.panel.refresh_thumbnails)
        self.refresh_composite()
        gtxt = ""
        if groups:
            gtxt = " · " + ", ".join(
                f"{g}({len(ms)})" for g, ms in list(groups.items())[:6])
        self.status_label.setText(tr("status_ai_done", n=applied, groups=gtxt))
        self.btn_ai.setEnabled(True)

    def _ai_failed(self, err):
        self.btn_ai.setEnabled(True)
        self.status_label.setText(tr("status_ai_fail"))
        QMessageBox.warning(self, tr("status_ai_fail"), str(err))

    # ---------------------------------------------------------------- export
    def _export_menu(self):
        if self.doc is None:
            QMessageBox.information(self, tr("msg_info"), tr("msg_need_split_first"))
            return
        menu = QMenu(self)
        stem = os.path.splitext(self.image_path or "output")[0]

        a1 = menu.addAction(tr("exp_svg_vis"))
        a1.triggered.connect(lambda: self._export("svg", stem + ".svg"))
        a2 = menu.addAction(tr("exp_svg_sel"))
        a2.triggered.connect(lambda: self._export("svg-selected", stem + "-selected.svg"))
        a3 = menu.addAction(tr("exp_svg_all"))
        a3.triggered.connect(lambda: self._export("svg-all", stem + "-all.svg"))
        menu.addSeparator()
        a4 = menu.addAction(tr("exp_psd_all"))
        a4.triggered.connect(lambda: self._export("psd", stem + ".psd"))
        a5 = menu.addAction(tr("exp_psd_sel"))
        a5.triggered.connect(lambda: self._export("psd-selected", stem + "-selected.psd"))
        menu.addSeparator()
        a6 = menu.addAction(tr("exp_png"))
        a6.triggered.connect(lambda: self._export("png", stem + ".png"))
        menu.exec(QCursor.pos())

    def _export(self, kind, default_path):
        from picture2svg.export.exporters import unique_path
        if kind in ("psd", "psd-selected"):
            path, _ = QFileDialog.getSaveFileName(
                self, tr("dlg_exp_psd"), unique_path(default_path), "Photoshop PSD (*.psd)")
        elif kind == "png":
            path, _ = QFileDialog.getSaveFileName(
                self, tr("dlg_exp_png"), unique_path(default_path), "PNG (*.png)")
        else:
            path, _ = QFileDialog.getSaveFileName(
                self, tr("dlg_exp_svg"), unique_path(default_path), "SVG (*.svg)")
        if not path:
            return
        only_selected = kind in ("svg-selected", "psd-selected")
        crop = self._content_crop(self.doc) if SETTINGS.get("crop_to_content", True) else None
        canvas = None
        if kind in ("png", "psd", "psd-selected") and self.image_w:
            W = min(self.image_w, 4096)
            H = int(W * self.image_h / max(self.image_w, 1))
            canvas = (W, H)
        self.status_label.setText(tr("exp_progress", name=os.path.basename(path)))
        thread_kind = kind if kind in ("svg-selected",) else \
            ("svg" if kind in ("svg", "svg-all") else ("psd" if kind == "psd-selected" else kind))
        t = ExportThread(thread_kind, path, self.doc, canvas, only_selected,
                         self.image_w, self.image_h, crop, self)
        self._export_threads.append(t)
        t.progress.connect(self.status_label.setText)
        t.done.connect(self._export_done)
        t.failed.connect(self._export_failed)
        t.start()

    def _export_done(self, path, size):
        self.status_label.setText(
            tr("exp_done_status", name=os.path.basename(path), kb=size / 1024))
        QMessageBox.information(
            self, tr("exp_done_title"),
            tr("exp_done_msg", path=path, kb=size / 1024))

    def _export_failed(self, err):
        self.status_label.setText(tr("exp_fail_title"))
        QMessageBox.warning(self, tr("exp_fail_title"), str(err))

    def _on_main_temp_changed(self, val: float):
        SETTINGS["temperature"] = round(float(val), 2)
        SETTINGS.save()

    # --------------------------------------------------------------- settings
    def open_settings(self, initial_tab: int = 0):
        from picture2svg.ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(SETTINGS, self, initial_tab=initial_tab, bridge=self.bridge)
        if dlg.exec():
            # Sync external temperature spinbox if user changed temperature inside Settings
            self.main_temp_spin.blockSignals(True)
            self.main_temp_spin.setValue(float(SETTINGS.get("temperature", 0.0)))
            self.main_temp_spin.blockSignals(False)
            self._update_start_state()
