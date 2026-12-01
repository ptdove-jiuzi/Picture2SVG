# -*- coding: utf-8 -*-
"""Picture2SVG main window: toolbar + compare view + layer panel + status."""
import os
import time

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                                QMainWindow, QMenu, QMessageBox,
                                QProgressBar, QPushButton, QSizePolicy,
                                QStatusBar, QToolBar, QVBoxLayout, QWidget)

from picture2svg import __version__
from picture2svg.core import model_manager
from picture2svg.settings import SETTINGS
from picture2svg.svg.document import SVGDocument, extract_svg
from picture2svg.svg.render import render_pixmap, rasterize
from picture2svg.ui.compare_view import MODES, MODE_LABELS, CompareView
from picture2svg.ui.inference_bridge import InferenceBridge
from picture2svg.ui.layer_panel import LayerPanel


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
                    self.failed.emit("没有勾选任何图层")
                    return
                n = exporters.export_svg(self.path, self.doc, subset=subset,
                                         visible_only=False, crop=self.crop,
                                         write_names_as_id=True)
            elif self.kind == "png":
                n = exporters.export_png(self.path, self.doc, self.canvas)
            elif self.kind == "psd":
                def prog(name, i, total):
                    self.progress.emit(f"PSD 图层 {i}/{total}: {name}")
                n = exporters.export_psd(self.path, self.doc, self.canvas,
                                         only_selected=self.only_selected,
                                         progress=prog)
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
        self._cancel = False

    def run(self):
        try:
            from picture2svg.core.deepseek import (DeepSeekClient,
                                                   layer_meta_from_document)
            client = DeepSeekClient(
                api_base=self.settings.get("api_base", ""),
                api_key=self.settings.get("api_key", ""),
                model=self.settings.get("api_model", "deepseek-chat"),
            )
            meta = layer_meta_from_document(self.doc)
            self.progress.emit(f"正在分析 {len(meta)} 个图层…")
            result = client.rename_layers(meta, image_name=self.image_name,
                                          progress=self.progress.emit)
            self.done.emit(result)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.failed.emit(str(e))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"Picture2SVG v{__version__}")
        self.resize(1280, 800)
        self.setAcceptDrops(True)

        self.image_path = ""
        self.image_pixmap: QPixmap = None
        self.image_w = self.image_h = 0
        self.doc: SVGDocument = None
        self.live_text = ""
        self.live_doc = None
        self._last_live_render = 0.0
        self._last_layer_refresh = 0.0
        self._pending_infer_after_load = False
        self._export_threads = []
        self._ai_thread = None

        self.bridge = InferenceBridge(self)
        self._wire_bridge()

        self._build_ui()
        self._build_statusbar()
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

        # toolbar
        bar = QToolBar()
        bar.setMovable(False)
        bar.setStyleSheet(
            "QToolBar{background:#232329; spacing:4px; padding:4px;}"
            "QToolButton{color:#dcdce4; padding:5px 10px; border-radius:4px;}"
            "QToolButton:hover{background:#33333c;}"
            "QToolButton:disabled{color:#66666e;}")

        self.act_open = QAction("打开图片", self)
        self.act_open.setShortcut(QKeySequence("Ctrl+O"))
        self.act_open.triggered.connect(self.open_image)
        bar.addAction(self.act_open)

        self.act_start = QAction("开始拆分 ▶", self)
        self.act_start.setShortcut(QKeySequence("Ctrl+R"))
        self.act_start.triggered.connect(self.start_split)
        bar.addAction(self.act_start)

        self.act_stop = QAction("停止 ■", self)
        self.act_stop.setEnabled(False)
        self.act_stop.triggered.connect(self.stop_split)
        bar.addAction(self.act_stop)

        bar.addSeparator()

        self.act_ai = QAction("AI 图层命名 ✨", self)
        self.act_ai.triggered.connect(self.ai_name_layers)
        bar.addAction(self.act_ai)

        self.act_export = QAction("导出 ▾", self)
        self.act_export.triggered.connect(self._export_menu)
        bar.addAction(self.act_export)

        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bar.addWidget(spacer)

        self.act_settings = QAction("设置 ⚙", self)
        self.act_settings.triggered.connect(self.open_settings)
        bar.addAction(self.act_settings)
        self.addToolBar(bar)

        # center widgets first (the mode strip references the view)
        self.view = CompareView()
        self.view.imageDropped.connect(self.load_image)
        self.panel = LayerPanel()
        self.panel.setFixedWidth(320)
        self._wire_panel()

        # compare-mode strip
        strip = QWidget()
        strip.setStyleSheet("background:#1b1b21;")
        sl = QHBoxLayout(strip)
        sl.setContentsMargins(10, 4, 10, 4)
        sl.setSpacing(8)
        sl.addWidget(QLabel("模式"))
        self.mode_combo = QComboBox()
        for m in MODES:
            self.mode_combo.addItem(MODE_LABELS[m], m)
        self.mode_combo.currentIndexChanged.connect(
            lambda _i: self.view.set_mode(self.mode_combo.currentData()))
        sl.addWidget(self.mode_combo)

        sl.addWidget(QLabel("A 侧"))
        self.side_a_combo = QComboBox()
        self.side_a_combo.addItem("原图", "orig")
        self.side_a_combo.addItem("SVG 合成", "svg")
        self.side_a_combo.currentIndexChanged.connect(
            lambda _i: self.view.set_side_a(self.side_a_combo.currentData()))
        sl.addWidget(self.side_a_combo)

        sl.addWidget(QLabel("B 侧"))
        self.side_b_combo = QComboBox()
        self.side_b_combo.addItem("SVG 合成", "svg")
        self.side_b_combo.addItem("原图", "orig")
        self.side_b_combo.currentIndexChanged.connect(
            lambda _i: self.view.set_side_b(self.side_b_combo.currentData()))
        sl.addWidget(self.side_b_combo)

        self.fit_btn = QPushButton("适应窗口 (F)")
        self.fit_btn.clicked.connect(self.view.fit)
        sl.addWidget(self.fit_btn)
        sl.addStretch(1)
        root.addWidget(strip)

        # center: compare view + layer panel
        body = QWidget()
        bl = QHBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)
        bl.addWidget(self.view, 1)
        bl.addWidget(self.panel)
        root.addWidget(body, 1)
        self.setCentralWidget(central)

    def _build_statusbar(self):
        sb = QStatusBar()
        self.status_label = QLabel("就绪")
        sb.addWidget(self.status_label, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.progress.setFixedWidth(140)
        sb.addPermanentWidget(self.progress)
        self.ram_label = QLabel("")
        sb.addPermanentWidget(self.ram_label)
        self.device_label = QLabel("")
        sb.addPermanentWidget(self.device_label)
        self.setStatusBar(sb)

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
        self.panel.layerVisibility.connect(lambda l, v: self.refresh_composite())
        self.panel.layerSolo.connect(lambda l: self.refresh_composite())
        self.panel.layerReordered.connect(lambda order: self.refresh_composite())
        self.panel.layerRename.connect(lambda l, n: self.refresh_composite())
        self.panel.layerExportSet.connect(lambda l, e: None)
        self.panel.layerContextMenu.connect(self._layer_ctx)

    def _layer_ctx(self, layer, pos):
        ret = QMessageBox.question(
            self, "删除图层",
            f"确定要删除图层「{layer.name}」吗？\n"
            "（删除只影响导出结果，原图不受影响）",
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
            QMessageBox.warning(self, "删除失败", str(e))

    # ---------------------------------------------------------------- model
    def _maybe_wizard(self):
        ok, _ = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
        if not ok:
            QTimer.singleShot(200, self._show_wizard)

    def _show_wizard(self):
        from picture2svg.ui.model_wizard import ModelWizard
        w = ModelWizard(SETTINGS, self)
        if w.exec():
            if w.result_action and w.result_action[0] == "download":
                from picture2svg.ui.settings_dialog import (ModelWidget,
                                                            SettingsDialog)
                QMessageBox.information(
                    self, "开始下载",
                    "将在「设置 → 模型」页开始下载（约 6.67 GB，支持断点续传）。\n"
                    "下载完成后即可开始拆分。")
                self.open_settings()
        self._update_start_state()

    # ---------------------------------------------------------------- image
    def open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "打开图片", "",
            "图片 (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.tif *.tiff *.ppm);;所有文件 (*.*)")
        if path:
            self.load_image(path)

    def load_image(self, path: str):
        pm = QPixmap(path)
        if pm.isNull():
            QMessageBox.warning(self, "无法打开", f"不是有效的图片文件:\n{path}")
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
        self.setWindowTitle(f"{os.path.basename(path)} — Picture2SVG")
        self.status_label.setText(f"已载入 {os.path.basename(path)} "
                                  f"({self.image_w}×{self.image_h}) · 点「开始拆分」")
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
        ok, _ = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
        self.act_start.setEnabled(has_image)
        self.act_export.setEnabled(self.doc is not None)
        self.act_ai.setEnabled(self.doc is not None)

    # ---------------------------------------------------------------- split
    def _resolution(self) -> int:
        r = str(SETTINGS.get("resolution", "auto"))
        if r == "auto":
            return 2048 if self.bridge.device_info().startswith("cuda") else 1024
        try:
            return int(r)
        except ValueError:
            return 1024

    def start_split(self):
        if self.image_pixmap is None:
            QMessageBox.information(self, "提示", "请先打开一张图片")
            return
        ok, missing = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
        if not ok:
            self._show_wizard()
            ok, _ = model_manager.validate_model_dir(SETTINGS.get("model_dir", ""))
            if not ok:
                return
        self.act_start.setEnabled(False)
        self.act_stop.setEnabled(True)
        self.progress.setVisible(True)
        self.view.set_processing(True)
        self.doc = None
        self.live_text = ""
        self.status_label.setText("准备推理…")

        if self.bridge.is_running() and self.bridge.is_loaded():
            self._do_infer()
        else:
            self._pending_infer_after_load = True
            self.status_label.setText("加载模型中…（首次约 10~60 秒）")
            self.bridge.ensure_started(SETTINGS.get("idle_unload_min", 15))
            self.bridge.load(
                SETTINGS.get("model_dir", ""),
                SETTINGS.get("device", "auto"),
                SETTINGS.get("precision", "auto"),
                int(SETTINGS.get("cpu_threads", 0) or 0),
                bool(SETTINGS.get("low_mem", True)),
            )

    def _do_infer(self):
        self.status_label.setText("视觉编码与预填充中…")
        self.bridge.infer(
            self.image_path,
            resolution=self._resolution(),
            max_new_tokens=int(SETTINGS.get("max_new_tokens", 30000)),
            temperature=float(SETTINGS.get("temperature", 0.0)),
        )

    def stop_split(self):
        self.bridge.abort()
        self.status_label.setText("正在停止…（保留已生成的部分）")

    # ------------------------------------------------------------- bridge cb
    def _on_load_stage(self, stage, detail):
        if stage == "weights":
            self.status_label.setText(f"加载模型权重… {detail}")
        elif stage == "ready":
            self.device_label.setText(detail)

    def _on_load_done(self, info):
        self.device_label.setText(
            f"{info.get('device')} · {info.get('ram_mb', 0):.0f}MB 常驻")
        if self._pending_infer_after_load:
            self._pending_infer_after_load = False
            self._do_infer()
        else:
            self.act_start.setEnabled(self.image_pixmap is not None)

    def _on_load_error(self, err):
        self.progress.setVisible(False)
        self.act_start.setEnabled(self.image_pixmap is not None)
        self.act_stop.setEnabled(False)
        self.view.set_processing(False)
        self._pending_infer_after_load = False
        QMessageBox.critical(self, "模型加载失败", err)

    def _on_infer_stage(self, stage):
        if stage == "vision_prefill":
            self.status_label.setText("视觉编码与预填充中…（模型正在「看」图）")

    def _on_delta(self, text, tokens, rate, ram_mb):
        self.live_text = text
        self.ram_label.setText(f"{ram_mb:.0f}MB" if ram_mb > 0 else "")
        if rate > 0:
            left = int(SETTINGS.get("max_new_tokens", 30000)) - tokens
            eta = left / rate if rate else 0
            self.status_label.setText(
                f"逐笔重绘中 · {tokens} tokens · {rate:.1f} tok/s · "
                f"预计还需 {int(eta // 60)}分{int(eta % 60)}秒（可随时停止保留半成品）")
        now = time.time()
        if now - self._last_live_render >= 0.8:
            self._last_live_render = now
            self._render_live()
        if now - self._last_layer_refresh >= 2.5:
            self._last_layer_refresh = now
            self._refresh_live_layers()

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

    def _refresh_live_layers(self):
        if self.live_doc is not None:
            self.panel.set_document(self.live_doc)
            self.act_export.setEnabled(True)

    def _on_infer_done(self, info):
        self.progress.setVisible(False)
        self.view.set_processing(False)
        self.act_stop.setEnabled(False)
        self.act_start.setEnabled(self.image_pixmap is not None)
        text = info.get("text", "")
        aborted = bool(info.get("aborted"))
        svg, complete = extract_svg(text)
        if svg:
            try:
                self.doc = SVGDocument(svg, complete, text)
            except Exception as e:
                QMessageBox.warning(self, "SVG 解析失败", str(e))
                self.doc = None
        if self.doc:
            self.panel.set_document(self.doc)
            self._refresh_live_layers_done()
            self.refresh_composite()
            n = len(self.doc.layers)
            self.status_label.setText(
                f"拆分完成 · {n} 个图层 · {info.get('tokens', 0)} tokens · "
                f"用时 {info.get('elapsed', 0):.0f}s"
                + ("（已保留停止前的部分）" if aborted else ""))
        else:
            self.status_label.setText("没有生成有效 SVG" +
                                      ("（已停止）" if aborted else ""))
            QMessageBox.warning(
                self, "未得到 SVG",
                "模型输出中没有可解析的 SVG。可尝试：\n"
                "· 换一张更清晰的图片\n· 提高最大 token 数\n· 调整温度（风景照 0.5~0.8）")
        self._update_start_state()

    def _refresh_live_layers_done(self):
        self.panel.set_document(self.doc)
        QTimer.singleShot(30, self.panel.refresh_thumbnails)

    def _on_infer_error(self, err):
        self.progress.setVisible(False)
        self.view.set_processing(False)
        self.act_stop.setEnabled(False)
        self.act_start.setEnabled(self.image_pixmap is not None)
        QMessageBox.critical(self, "推理失败", err)

    def _on_worker_gone(self, crashed):
        self.progress.setVisible(False)
        if crashed and self.bridge.is_busy():
            QMessageBox.warning(self, "推理进程退出",
                                "推理子进程已退出（可能因内存不足被系统终止）。\n"
                                "建议：关闭其他大型程序后重试，或在设置中调低推理分辨率。")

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
            QMessageBox.information(self, "提示", "请先完成一次拆分")
            return
        if not SETTINGS.get("api_key", ""):
            QMessageBox.information(
                self, "需要 API Key",
                "请在「设置 → DeepSeek API」中填入 API Key（默认 DeepSeek 官方）。\n"
                "填入后即可使用 AI 图层命名与编排。")
            self.open_settings()
            return
        self.act_ai.setEnabled(False)
        self.status_label.setText("AI 正在为图层命名…")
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
            gtxt = "；分组：" + "、".join(
                f"{g}({len(ms)})" for g, ms in list(groups.items())[:6])
        self.status_label.setText(f"AI 命名完成 · 更新 {applied} 个图层{gtxt}")
        self.act_ai.setEnabled(True)

    def _ai_failed(self, err):
        self.act_ai.setEnabled(True)
        self.status_label.setText("AI 命名失败")
        QMessageBox.warning(self, "AI 命名失败", str(err))

    # ---------------------------------------------------------------- export
    def _export_menu(self):
        if self.doc is None:
            QMessageBox.information(self, "提示", "请先完成一次拆分")
            return
        menu = QMenu(self)
        stem = os.path.splitext(self.image_path or "output")[0]

        a1 = menu.addAction("导出 SVG（全部图层，按当前显隐）")
        a1.triggered.connect(lambda: self._export("svg", stem + ".svg"))
        a2 = menu.addAction("导出 SVG（仅勾选导出的图层）")
        a2.triggered.connect(lambda: self._export("svg-selected", stem + "-选中.svg"))
        a3 = menu.addAction("导出 SVG（全部图层，无视显隐）")
        a3.triggered.connect(lambda: self._export("svg-all", stem + "-全部.svg"))
        a4 = menu.addAction("导出分层 PSD…")
        a4.triggered.connect(lambda: self._export("psd", stem + ".psd"))
        a5 = menu.addAction("导出分层 PSD（仅勾选图层）…")
        a5.triggered.connect(lambda: self._export("psd-selected", stem + "-选中.psd"))
        a6 = menu.addAction("导出 PNG（当前合成）")
        a6.triggered.connect(lambda: self._export("png", stem + ".png"))
        from PySide6.QtGui import QCursor
        menu.exec(QCursor.pos())

    def _export(self, kind, default_path):
        from picture2svg.export.exporters import unique_path
        if kind in ("psd", "psd-selected"):
            path, _ = QFileDialog.getSaveFileName(
                self, "导出分层 PSD", unique_path(default_path), "Photoshop PSD (*.psd)")
        elif kind == "png":
            path, _ = QFileDialog.getSaveFileName(
                self, "导出 PNG", unique_path(default_path), "PNG (*.png)")
        else:
            path, _ = QFileDialog.getSaveFileName(
                self, "导出 SVG", unique_path(default_path), "SVG (*.svg)")
        if not path:
            return
        only_selected = kind in ("svg-selected", "psd-selected")
        crop = self._content_crop(self.doc) if SETTINGS.get("crop_to_content", True) else None
        canvas = None
        if kind in ("png", "psd", "psd-selected") and self.image_w:
            # render at original image resolution (capped)
            W = min(self.image_w, 4096)
            H = int(W * self.image_h / max(self.image_w, 1))
            canvas = (W, H)
        self.status_label.setText(f"导出中… {os.path.basename(path)}")
        kind_map = {"svg-all": ("svg", False), "svg": ("svg", False),
                    "svg-selected": ("svg-selected", True)}
        thread_kind = kind if kind in ("svg-selected",) else \
            ("svg" if kind in ("svg", "svg-all") else kind)
        t = ExportThread(thread_kind, path, self.doc, canvas, only_selected,
                         self.image_w, self.image_h, crop, self)
        self._export_threads.append(t)
        t.progress.connect(self.status_label.setText)
        t.done.connect(self._export_done)
        t.failed.connect(self._export_failed)
        t.start()

    def _export_done(self, path, size):
        self.status_label.setText(f"导出完成 · {os.path.basename(path)} "
                                  f"({size/1024:.0f} KB)")
        QMessageBox.information(self, "导出完成",
                                 f"已保存：\n{path}\n\n大小 {size/1024:.0f} KB")

    def _export_failed(self, err):
        self.status_label.setText("导出失败")
        QMessageBox.warning(self, "导出失败", str(err))

    # --------------------------------------------------------------- settings
    def open_settings(self):
        from picture2svg.ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(SETTINGS, self)
        if dlg.exec():
            self._update_start_state()
