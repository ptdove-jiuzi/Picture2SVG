# -*- coding: utf-8 -*-
"""Photoshop-style layer panel.

Rows: [export ✓][eye][thumbnail][name · meta]  — Alt/右键 eye = solo,
double-click name = inline rename, drag rows to reorder (paint order).
"""
from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit,
                                QListWidget, QListWidgetItem, QMenu,
                                QToolButton, QVBoxLayout, QWidget)


def _eye_icon(open_: bool) -> QPixmap:
    pm = QPixmap(18, 14)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor(220, 220, 228))
    p.setBrush(Qt.NoBrush)
    if open_:
        p.drawEllipse(QRect(1, 1, 7, 12))
        p.drawEllipse(QRect(10, 1, 7, 12))
        p.setBrush(QColor(220, 220, 228))
        p.drawEllipse(QRect(5, 4, 3, 6))
        p.drawEllipse(QRect(14, 4, 3, 6))
    else:
        p.drawLine(QPoint(2, 2), QPoint(16, 12))
        p.drawLine(QPoint(16, 2), QPoint(2, 12))
    p.end()
    return pm


class LayerRowWidget(QWidget):
    visibilityChanged = Signal(object, bool)
    soloRequested = Signal(object)
    renameRequested = Signal(object, str)
    exportChanged = Signal(object, bool)
    rowClicked = Signal(object)

    def __init__(self, layer, thumb: QPixmap, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.setAutoFillBackground(True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(6)

        self.export_box = QToolButton()
        self.export_box.setCheckable(True)
        self.export_box.setChecked(layer.export)
        self.export_box.setFixedSize(18, 18)
        self.export_box.setToolTip("勾选后包含在「导出选中图层」中")
        self.export_box.clicked.connect(
            lambda: self.exportChanged.emit(self.layer, self.export_box.isChecked()))
        lay.addWidget(self.export_box)

        self.eye_btn = QToolButton()
        self.eye_btn.setFixedSize(26, 18)
        self.eye_btn.setIconSize(QSize(18, 14))
        self.eye_btn.setToolTip("显示/隐藏（Alt+点击 = 仅显示此层）")
        self.eye_btn.clicked.connect(self._on_eye_clicked)
        self.eye_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.eye_btn.customContextMenuRequested.connect(
            lambda _pos: self.soloRequested.emit(self.layer))
        lay.addWidget(self.eye_btn)

        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(34, 34)
        self.thumb_label.setAlignment(Qt.AlignCenter)
        self.thumb_label.setStyleSheet(
            "background:#26262c; border-radius:3px;")
        if thumb is not None:
            self.thumb_label.setPixmap(
                thumb.scaled(32, 32, Qt.KeepAspectRatio,
                             Qt.SmoothTransformation))
        lay.addWidget(self.thumb_label)

        self.name_label = QLabel(layer.name)
        self.name_label.setStyleSheet("color:#e8e8ee;")
        lay.addWidget(self.name_label, 1)

        self.meta_label = QLabel(self._meta_text())
        self.meta_label.setStyleSheet("color:#8a8a95; font-size:11px;")
        f = QFont(self.meta_label.font())
        f.setPointSizeF(max(f.pointSizeF() - 1.0, 8.0))
        self.meta_label.setFont(f)
        lay.addWidget(self.meta_label)

        self._editing = False
        self._edit: QLineEdit = None
        self._solo_armed = False
        self.setMouseTracking(True)
        self._set_eye(layer.visible)

    def _meta_text(self):
        m = self.layer.meta
        if self.layer.tag == "text" and m.get("text"):
            return "text"
        bits = [self.layer.tag]
        if m.get("colors"):
            bits.append(m["colors"][0])
        if self.layer.tag == "g":
            bits.append(f"{m['children']}元素")
        return " · ".join(bits[:3])

    def _set_eye(self, visible: bool):
        self.eye_btn.setIcon(QIcon(_eye_icon(visible)))
        self.eye_btn.setChecked(visible)
        bg = "#1e1e24" if visible else "#141419"
        self.setStyleSheet(f"QWidget#LayerRow {{ background: {bg}; }}")
        self.name_label.setStyleSheet(
            "color:#e8e8ee;" if visible else "color:#5a5a64;")

    def set_visible(self, visible: bool):
        self.layer.visible = visible
        self._set_eye(visible)

    def _on_eye_clicked(self):
        mods = QGuiApplication.queryKeyboardModifiers()
        if mods & Qt.AltModifier:
            self.soloRequested.emit(self.layer)
            return
        self.visibilityChanged.emit(self.layer, not self.layer.visible)

    def set_thumb(self, pm: QPixmap):
        if pm is not None:
            self.thumb_label.setPixmap(
                pm.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def set_selected_highlight(self, on: bool):
        self.setStyleSheet(
            "QWidget#LayerRow { background: #31425e; }" if on
            else "QWidget#LayerRow { background: #1e1e24; }")

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start_edit()
        else:
            super().mouseDoubleClickEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self.rowClicked.emit(self.layer)
            e.accept()
            return
        super().mousePressEvent(e)

    def _start_edit(self):
        if self._editing:
            return
        self._editing = True
        self._edit = QLineEdit(self.name_label.text())
        self._edit.setStyleSheet("background:#26262c; color:#fff; padding:2px;")
        self.layout().replaceWidget(self.name_label, self._edit)
        self.name_label.hide()
        self._edit.setFocus()
        self._edit.selectAll()
        self._edit.editingFinished.connect(self._commit_edit)
        self._edit.escapePressed = False

    def _commit_edit(self):
        if not self._editing:
            return
        text = self._edit.text().strip()
        self._editing = False
        self.layout().replaceWidget(self._edit, self.name_label)
        self._edit.deleteLater()
        self._edit = None
        self.name_label.show()
        if text and text != self.layer.name:
            self.renameRequested.emit(self.layer, text)
            self.name_label.setText(text)


class LayerPanel(QWidget):
    layerVisibility = Signal(object, bool)     # layer, visible
    layerSolo = Signal(object)                 # layer
    layerRename = Signal(object, str)          # layer, new_name
    layerExportSet = Signal(object, bool)      # layer, export?
    layerReordered = Signal(list)              # new order (list[Layer])
    layerContextMenu = Signal(object, QPoint)
    selectionChanged = Signal(object)         # layer | None

    def __init__(self, parent=None):
        super().__init__(parent)
        self._doc = None
        self._rows = {}          # layer.uid -> (item, widget)
        self._selected_uid = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QWidget()
        head.setStyleSheet("background:#232329;")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(8, 6, 8, 6)
        title = QLabel("图层")
        title.setStyleSheet("color:#cfcfd8; font-weight:bold;")
        hl.addWidget(title)
        self.count_label = QLabel("0")
        self.count_label.setStyleSheet("color:#8a8a95;")
        hl.addWidget(self.count_label)
        hl.addStretch(1)
        self.btn_all_on = QToolButton()
        self.btn_all_on.setText("全显")
        self.btn_all_on.setToolTip("显示全部图层")
        self.btn_all_on.clicked.connect(lambda: self._set_all_visible(True))
        hl.addWidget(self.btn_all_on)
        self.btn_all_off = QToolButton()
        self.btn_all_off.setText("全隐")
        self.btn_all_off.setToolTip("隐藏全部图层")
        self.btn_all_off.clicked.connect(lambda: self._set_all_visible(False))
        hl.addWidget(self.btn_all_off)
        self.btn_sel_all = QToolButton()
        self.btn_sel_all.setText("全选")
        self.btn_sel_all.setToolTip("全部勾选导出")
        self.btn_sel_all.clicked.connect(lambda: self._set_all_export(True))
        hl.addWidget(self.btn_sel_all)
        self.btn_sel_none = QToolButton()
        self.btn_sel_none.setText("全不选")
        self.btn_sel_none.setToolTip("全部取消导出勾选")
        self.btn_sel_none.clicked.connect(lambda: self._set_all_export(False))
        hl.addWidget(self.btn_sel_none)
        lay.addWidget(head)

        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SingleSelection)
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._ctx_menu)
        self.list.setStyleSheet(
            "QListWidget{background:#191920; border:none; outline:0;}"
            "QListWidget::item{margin:1px 2px;}")
        self.list.model().rowsMoved.connect(self._on_rows_moved)
        lay.addWidget(self.list, 1)

        self._hint = QLabel("开始拆分后，图层会出现在这里\n可像 Photoshop 一样显隐 / 改名 / 排序")
        self._hint.setStyleSheet("color:#7c7c88; padding:18px;")
        self._hint.setWordWrap(True)
        lay.addWidget(self._hint)

    # ------------------------------------------------------------------ API
    def set_document(self, doc):
        self._doc = doc
        self.rebuild(thumbs=False)

    def rebuild(self, thumbs: bool = True):
        self.list.blockSignals(True)
        self.list.clear()
        self._rows.clear()
        self._hint.setVisible(self._doc is None or not self._doc.layers)
        if self._doc:
            self.count_label.setText(str(len(self._doc.layers)))
            for layer in self._doc.layers:
                item = QListWidgetItem()
                item.setSizeHint(QSize(0, 44))
                row = LayerRowWidget(layer, None)
                row.setObjectName("LayerRow")
                row.visibilityChanged.connect(self._on_visibility)
                row.soloRequested.connect(self._on_solo)
                row.renameRequested.connect(self._on_rename)
                row.exportChanged.connect(self._on_export)
                row.rowClicked.connect(self._on_row_click)
                self.list.addItem(item)
                self.list.setItemWidget(item, row)
                self._rows[layer.uid] = (item, row)
        else:
            self.count_label.setText("0")
        self.list.blockSignals(False)
        if thumbs:
            self.refresh_thumbnails()

    def update_row(self, layer):
        entry = self._rows.get(layer.uid)
        if entry:
            _item, row = entry
            row.set_visible(layer.visible)
            row.name_label.setText(layer.name)

    def set_thumbnail(self, layer, pm: QPixmap):
        entry = self._rows.get(layer.uid)
        if entry and pm is not None:
            entry[1].set_thumb(pm)

    def layers_in_visual_order(self) -> list:
        """Current row order (top row paints first)."""
        out = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            entry = None
            for uid, (it, row) in self._rows.items():
                if it is item:
                    out.append(row.layer)
                    break
        return out

    # ------------------------------------------------------------- handlers
    def _on_visibility(self, layer, visible):
        layer.visible = visible
        self.update_row(layer)
        self.layerVisibility.emit(layer, visible)

    def _on_solo(self, layer):
        for other in self._doc.layers if self._doc else []:
            other.visible = (other is layer)
            self.update_row(other)
        if self._doc:
            for _uid, (it, row) in self._rows.items():
                row.set_visible(row.layer.visible)
        self.layerSolo.emit(layer)

    def _on_rename(self, layer, name):
        layer.name = name
        self.layerRename.emit(layer, name)

    def _on_export(self, layer, export):
        layer.export = export
        self.layerExportSet.emit(layer, export)

    def _on_row_click(self, layer):
        # select the row and treat as selection change
        for uid, (it, row) in self._rows.items():
            if row.layer is layer:
                self.list.setCurrentItem(it)
                break
        self.selectionChanged.emit(layer)

    def _on_rows_moved(self, *args):
        order = self.layers_in_visual_order()
        self.layerReordered.emit(order)

    def _set_all_visible(self, on: bool):
        if not self._doc:
            return
        for layer in self._doc.layers:
            layer.visible = on
            self.update_row(layer)
        self.layerVisibility.emit(None, on)

    def _set_all_export(self, on: bool):
        if not self._doc:
            return
        for layer in self._doc.layers:
            layer.export = on
            self.update_row(layer)
        self.layerExportSet.emit(None, on)

    def _ctx_menu(self, pos: QPoint):
        item = self.list.itemAt(pos)
        layer = None
        if item:
            for uid, (it, row) in self._rows.items():
                if it is item:
                    layer = row.layer
                    break
        menu = QMenu(self)
        act_solo = menu.addAction("仅显示此图层 (Solo)")
        act_hide = menu.addAction("隐藏此图层")
        act_up = menu.addAction("上移一层")
        act_down = menu.addAction("下移一层")
        act_none = menu.addAction("—")
        act_none.setEnabled(False)
        act_del = menu.addAction("删除此图层…")
        chosen = menu.exec(self.list.mapToGlobal(pos))
        if chosen is None or layer is None:
            return
        if chosen == act_solo:
            self._on_solo(layer)
        elif chosen == act_hide:
            self._on_visibility(layer, False)
        elif chosen == act_up:
            self.move_layer(layer, -1)
        elif chosen == act_down:
            self.move_layer(layer, +1)
        elif chosen == act_del:
            self.layerContextMenu.emit(layer, pos)

    def move_layer(self, layer, delta: int):
        order = self.layers_in_visual_order()
        try:
            i = order.index(layer)
        except ValueError:
            return
        j = max(0, min(len(order) - 1, i + delta))
        if i == j:
            return
        order.insert(j, order.pop(i))
        self.reorder_to(order)

    def reorder_to(self, order):
        self._doc.reorder(order)
        self.rebuild(thumbs=False)
        self.layerReordered.emit(order)

    def refresh_thumbnails(self):
        if not self._doc:
            return
        from picture2svg.svg.render import rasterize, qimage_to_numpy
        from PySide6.QtGui import QImage
        import copy as _copy
        for layer in self._doc.layers:
            entry = self._rows.get(layer.uid)
            if not entry:
                continue
            try:
                svg_bytes = self._doc.serialize(subset=[layer])
                img = rasterize(svg_bytes, 64, 64)
                if img is None:
                    continue
                # keep aspect: render on square then crop by doc aspect
                pm = QPixmap.fromImage(img)
                self.set_thumbnail(layer, pm)
            except Exception:
                continue
