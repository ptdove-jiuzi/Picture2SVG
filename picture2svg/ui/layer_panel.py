# -*- coding: utf-8 -*-
"""Photoshop / Figma-style layer panel with crisp custom checkboxes, eye toggles, and bilingual support."""
from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from picture2svg.i18n import on_lang_changed, tr
from picture2svg.ui.icons import pixmap_checkbox, pixmap_eye
from picture2svg.ui.theme import on_theme_changed, palette


class LayerRowWidget(QWidget):
    visibilityChanged = Signal(object, bool)
    soloRequested = Signal(object)
    renameRequested = Signal(object, str)
    exportChanged = Signal(object, bool)
    rowClicked = Signal(object)

    def __init__(self, layer, thumb: QPixmap, parent=None):
        super().__init__(parent)
        self.layer = layer
        self.setObjectName("LayerRow")
        self.setAttribute(Qt.WA_StyledBackground, True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 10, 5)
        lay.setSpacing(8)

        # 1. Custom crisp checkbox button
        self.export_box = QToolButton()
        self.export_box.setCheckable(True)
        self.export_box.setChecked(layer.export)
        self.export_box.setFixedSize(22, 22)
        self.export_box.setIconSize(QSize(18, 18))
        self.export_box.setStyleSheet("QToolButton { background: transparent; border: none; padding: 0px; }")
        self._update_checkbox_icon()
        self.export_box.clicked.connect(self._on_export_toggled)
        lay.addWidget(self.export_box)

        # 2. Custom crisp eye button
        self.eye_btn = QToolButton()
        self.eye_btn.setFixedSize(26, 22)
        self.eye_btn.setIconSize(QSize(22, 18))
        self.eye_btn.setStyleSheet("QToolButton { background: transparent; border: none; padding: 0px; }")
        self.eye_btn.clicked.connect(self._on_eye_clicked)
        self.eye_btn.setContextMenuPolicy(Qt.CustomContextMenu)
        self.eye_btn.customContextMenuRequested.connect(
            lambda _pos: self.soloRequested.emit(self.layer))
        lay.addWidget(self.eye_btn)

        # 3. Thumbnail card (36x36)
        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(36, 36)
        self.thumb_label.setAlignment(Qt.AlignCenter)
        if thumb is not None:
            self.set_thumb(thumb)
        lay.addWidget(self.thumb_label)

        # 4. Two-line info column (Name on top, Color dot + Meta below)
        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(2)

        self.name_label = QLabel(layer.name)
        f_name = QFont(self.name_label.font())
        f_name.setPointSizeF(9.5)
        f_name.setBold(True)
        self.name_label.setFont(f_name)
        info_col.addWidget(self.name_label)

        sub_row = QHBoxLayout()
        sub_row.setContentsMargins(0, 0, 0, 0)
        sub_row.setSpacing(5)

        # Color swatch dot
        self.swatch_label = QLabel()
        self.swatch_label.setFixedSize(10, 10)
        col = self._primary_color()
        if col:
            self.swatch_label.setStyleSheet(
                f"background:{col}; border:1px solid rgba(255,255,255,0.35); border-radius:5px;")
        else:
            self.swatch_label.setVisible(False)
        sub_row.addWidget(self.swatch_label)

        self.meta_label = QLabel()
        f_meta = QFont(self.meta_label.font())
        f_meta.setPointSizeF(8.2)
        self.meta_label.setFont(f_meta)
        sub_row.addWidget(self.meta_label, 1)
        info_col.addLayout(sub_row)

        lay.addLayout(info_col, 1)
        self.info_col = info_col

        self._editing = False
        self._edit: QLineEdit = None
        self.retranslate()
        self.apply_theme()

    def rebind(self, layer):
        """Rebind this existing row widget to a refreshed Layer object without recreating the widget."""
        self.layer = layer
        if not self._editing:
            self.name_label.setText(layer.name)
        self.meta_label.setText(self._meta_text())
        col = self._primary_color()
        if col:
            self.swatch_label.setStyleSheet(
                f"background:{col}; border:1px solid rgba(255,255,255,0.35); border-radius:5px;")
            self.swatch_label.setVisible(True)
        else:
            self.swatch_label.setVisible(False)
        self.set_visible(layer.visible)
        self.set_export_checked(layer.export)

    def _primary_color(self) -> str:
        cols = self.layer.meta.get("colors", [])
        for c in cols:
            if c and c not in ("none", "transparent"):
                return c
        return ""

    def _meta_text(self) -> str:
        m = self.layer.meta
        bits = [f"<{self.layer.tag}>"]
        if self.layer.tag == "g":
            bits.append(tr("elements_unit", n=m.get("children", 0)))
        if m.get("colors"):
            bits.append(m["colors"][0])
        if getattr(self.layer, "group", ""):
            bits.append(f"[{self.layer.group}]")
        return " · ".join(bits[:3])

    def retranslate(self):
        self.export_box.setToolTip(tr("layer_export_tip"))
        self.eye_btn.setToolTip(tr("layer_eye_tip"))
        self.layer.refresh_default_name()
        self.name_label.setText(self.layer.name)
        self.meta_label.setText(self._meta_text())

    def _update_checkbox_icon(self):
        self.export_box.setIcon(QIcon(pixmap_checkbox(self.export_box.isChecked())))

    def _on_export_toggled(self):
        self._update_checkbox_icon()
        self.exportChanged.emit(self.layer, self.export_box.isChecked())

    def _set_eye(self, visible: bool):
        pal = palette()
        self.eye_btn.setIcon(QIcon(pixmap_eye(visible)))
        if visible:
            self.setStyleSheet(
                f"QWidget#LayerRow {{ background: {pal['bg_elevated']}; border: 1px solid {pal['border_subtle']}; border-radius: 8px; }}"
                f"QWidget#LayerRow:hover {{ background: {pal['bg_hover']}; border-color: {pal['accent']}; }}"
            )
            self.name_label.setStyleSheet(f"color: {pal['text']}; background: transparent; border: none;")
        else:
            self.setStyleSheet(
                f"QWidget#LayerRow {{ background: {pal['bg_surface']}; border: 1px solid {pal['border_subtle']}; border-radius: 8px; }}"
                f"QWidget#LayerRow:hover {{ background: {pal['bg_elevated']}; border-color: {pal['border']}; }}"
            )
            self.name_label.setStyleSheet(f"color: {pal['text_muted']}; background: transparent; border: none;")

    def apply_theme(self):
        pal = palette()
        self.thumb_label.setStyleSheet(
            f"background:{pal['bg_input']}; border:1px solid {pal['border_subtle']}; border-radius:6px;"
        )
        self.meta_label.setStyleSheet(f"color:{pal['text_muted']};")
        self._update_checkbox_icon()
        self._set_eye(self.layer.visible)
        if self._edit is not None:
            self._edit.setStyleSheet(
                f"background:{pal['bg_input']}; color:{pal['text']}; border:1px solid {pal['accent']}; border-radius:4px; padding:1px 4px;"
            )

    def set_visible(self, visible: bool):
        self.layer.visible = visible
        self._set_eye(visible)

    def set_export_checked(self, checked: bool):
        self.layer.export = checked
        self.export_box.setChecked(checked)
        self._update_checkbox_icon()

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
        self._edit.setStyleSheet(
            "background:#0F172A; color:#F8FAFC; border:1px solid #38BDF8; border-radius:4px; padding:1px 4px;")
        self.info_col.replaceWidget(self.name_label, self._edit)
        self.name_label.hide()
        self._edit.setFocus()
        self._edit.selectAll()
        self._edit.editingFinished.connect(self._commit_edit)

    def _commit_edit(self):
        if not self._editing:
            return
        text = self._edit.text().strip()
        self._editing = False
        self.info_col.replaceWidget(self._edit, self.name_label)
        self._edit.deleteLater()
        self._edit = None
        self.name_label.show()
        if text and text != self.layer.name:
            self.layer.custom_named = True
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
        self._live = False
        self._live_rows = []     # ordered list[(item, widget)] while streaming live
        self.setObjectName("LayerPanelRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Panel Header Bar
        self.head = QWidget()
        self.head.setObjectName("LayerPanelHead")
        self.head.setAttribute(Qt.WA_StyledBackground, True)
        hl = QHBoxLayout(self.head)
        hl.setContentsMargins(12, 8, 10, 8)
        hl.setSpacing(6)

        self.title_label = QLabel()
        hl.addWidget(self.title_label)

        self.count_label = QLabel("0")
        self.count_label.setAlignment(Qt.AlignCenter)
        self.count_label.setMinimumWidth(24)
        hl.addWidget(self.count_label)
        hl.addStretch(1)

        self.btn_all_on = QPushButton()
        self.btn_all_on.clicked.connect(lambda: self._set_all_visible(True))
        hl.addWidget(self.btn_all_on)

        self.btn_all_off = QPushButton()
        self.btn_all_off.clicked.connect(lambda: self._set_all_visible(False))
        hl.addWidget(self.btn_all_off)

        self.btn_sel_all = QPushButton()
        self.btn_sel_all.clicked.connect(lambda: self._set_all_export(True))
        hl.addWidget(self.btn_sel_all)

        self.btn_sel_none = QPushButton()
        self.btn_sel_none.clicked.connect(lambda: self._set_all_export(False))
        hl.addWidget(self.btn_sel_none)
        lay.addWidget(self.head)

        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SingleSelection)
        self.list.setDragDropMode(QListWidget.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._ctx_menu)
        self.list.setSpacing(4)
        self.list.model().rowsMoved.connect(self._on_rows_moved)
        lay.addWidget(self.list, 1)

        self._hint_wrap = QWidget()
        hw_lay = QVBoxLayout(self._hint_wrap)
        hw_lay.setContentsMargins(16, 20, 16, 20)
        hw_lay.addStretch(1)
        self._hint = QLabel()
        self._hint.setWordWrap(True)
        hw_lay.addWidget(self._hint)
        hw_lay.addStretch(2)
        lay.addWidget(self._hint_wrap, 1)

        self.apply_theme()
        self.retranslate()
        on_lang_changed(lambda _lang: self.retranslate())
        on_theme_changed(lambda _theme: self.apply_theme())

    def apply_theme(self):
        pal = palette()
        self.setStyleSheet(
            f"QWidget#LayerPanelRoot {{ background: {pal['bg_surface']}; border-left: 1px solid {pal['border_subtle']}; }}"
        )
        self.head.setStyleSheet(
            f"QWidget#LayerPanelHead {{ background:{pal['bg_surface']}; border-bottom:1px solid {pal['border_subtle']}; }}"
        )
        self.title_label.setStyleSheet(
            f"color:{pal['text_secondary']}; font-weight:800; font-size:11px; letter-spacing:1px;"
        )
        self.count_label.setStyleSheet(
            f"background:{pal['accent_soft']}; color:{pal['accent_text']}; font-weight:700; font-size:11px; "
            f"border-radius:9px; padding:1px 7px;"
        )
        pill_qss = (
            f"QPushButton {{ background:{pal['bg_elevated']}; color:{pal['text_secondary']}; border:1px solid {pal['border']}; "
            f"border-radius:6px; padding:3px 9px; font-size:11px; font-weight:600; }}"
            f"QPushButton:hover {{ background:{pal['accent']}; color:#FFFFFF; border-color:{pal['accent']}; }}"
        )
        for b in (self.btn_all_on, self.btn_all_off, self.btn_sel_all, self.btn_sel_none):
            b.setStyleSheet(pill_qss)
        self.list.setStyleSheet(
            f"QListWidget {{ background:{pal['bg_surface']}; border:none; outline:0; padding:6px; }}"
            "QListWidget::item { background:transparent; border:none; margin:0px; }"
            "QListWidget::item:selected { background:transparent; }"
        )
        self._hint.setStyleSheet(
            f"color:{pal['text_secondary']}; background:{pal['bg_elevated']}; border:1px dashed {pal['border']}; "
            f"border-radius:12px; padding:18px; font-size:12px; line-height:1.5;"
        )
        for _uid, (_item, row) in self._rows.items():
            row.apply_theme()

    def retranslate(self):
        self.title_label.setText(tr("layers_title"))
        self.btn_all_on.setText(tr("show_all"))
        self.btn_all_on.setToolTip(tr("show_all_tip"))
        self.btn_all_off.setText(tr("hide_all"))
        self.btn_all_off.setToolTip(tr("hide_all_tip"))
        self.btn_sel_all.setText(tr("select_all"))
        self.btn_sel_all.setToolTip(tr("select_all_tip"))
        self.btn_sel_none.setText(tr("select_none"))
        self.btn_sel_none.setToolTip(tr("select_none_tip"))
        self._hint.setText(tr("layer_live_wait") if self._live else tr("layer_empty_hint"))
        for _uid, (_item, row) in self._rows.items():
            row.retranslate()

    # ------------------------------------------------------------------ API
    def _make_row(self, layer):
        item = QListWidgetItem()
        item.setSizeHint(QSize(0, 52))
        row = LayerRowWidget(layer, None)
        row.visibilityChanged.connect(self._on_visibility)
        row.soloRequested.connect(self._on_solo)
        row.renameRequested.connect(self._on_rename)
        row.exportChanged.connect(self._on_export)
        row.rowClicked.connect(self._on_row_click)
        return item, row

    @staticmethod
    def _carry_over_state(old_layers, new_layers):
        for i, new_l in enumerate(new_layers):
            if i < len(old_layers):
                old_l = old_layers[i]
                new_l.visible = old_l.visible
                new_l.export = old_l.export
                if old_l.custom_named:
                    new_l.name = old_l.name
                    new_l.custom_named = True

    def begin_live(self):
        self._live = True
        self.list.setDragDropMode(QListWidget.NoDragDrop)
        self.list.blockSignals(True)
        self.list.clear()
        self._rows.clear()
        self._live_rows.clear()
        self._doc = None
        self.count_label.setText("0")
        self._hint.setText(tr("layer_live_wait"))
        self._hint_wrap.setVisible(True)
        self.list.setVisible(False)
        self.list.blockSignals(False)

    def update_live(self, doc):
        if not self._live:
            self.begin_live()
        old_layers = list(self._doc.layers) if self._doc else []
        if doc and old_layers:
            self._carry_over_state(old_layers, doc.layers)
        self._doc = doc

        sb = self.list.verticalScrollBar()
        at_bottom = (sb.value() >= sb.maximum() - 4) if sb else True

        new_layers = list(doc.layers) if doc else []
        n_old = len(self._live_rows)
        n_new = len(new_layers)
        thumbs_to_render = []

        self.list.blockSignals(True)
        for i in range(min(n_old, n_new)):
            _item, row = self._live_rows[i]
            layer = new_layers[i]
            prev_nodes = old_layers[i].meta.get("nodes", 0) if i < len(old_layers) else -1
            row.rebind(layer)
            if i >= n_new - 2 or layer.meta.get("nodes", 0) != prev_nodes:
                thumbs_to_render.append(layer)

        for i in range(n_old, n_new):
            layer = new_layers[i]
            item, row = self._make_row(layer)
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
            self._live_rows.append((item, row))
            thumbs_to_render.append(layer)

        if n_old > n_new:
            for _ in range(n_old - n_new):
                item, _row = self._live_rows.pop()
                r = self.list.row(item)
                if r >= 0:
                    self.list.takeItem(r)

        self._rows = {row.layer.uid: (item, row) for item, row in self._live_rows}
        has_layers = bool(new_layers)
        self._hint_wrap.setVisible(not has_layers)
        self.list.setVisible(has_layers)
        self.count_label.setText(str(n_new))
        self.list.blockSignals(False)

        if self._doc and thumbs_to_render:
            self._render_layer_thumbs(thumbs_to_render)

        if at_bottom and has_layers:
            self.list.scrollToBottom()

    def end_live(self, final_doc):
        old_layers = list(self._doc.layers) if self._doc else []
        if final_doc is not None and old_layers:
            self._carry_over_state(old_layers, final_doc.layers)
        self._live = False
        self._live_rows.clear()
        self.list.setDragDropMode(QListWidget.InternalMove)
        self._hint.setText(tr("layer_empty_hint"))
        self.set_document(final_doc)
        if final_doc is not None:
            self.refresh_thumbnails()

    def set_document(self, doc):
        if self._live:
            self._live = False
            self._live_rows.clear()
            self.list.setDragDropMode(QListWidget.InternalMove)
            self._hint.setText(tr("layer_empty_hint"))
        self._doc = doc
        self.rebuild(thumbs=False)

    def rebuild(self, thumbs: bool = True):
        self.list.blockSignals(True)
        self.list.clear()
        self._rows.clear()
        has_layers = bool(self._doc and self._doc.layers)
        self._hint_wrap.setVisible(not has_layers)
        self.list.setVisible(has_layers)
        if self._doc:
            self.count_label.setText(str(len(self._doc.layers)))
            for layer in self._doc.layers:
                item, row = self._make_row(layer)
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
            row.set_export_checked(layer.export)
            row.name_label.setText(layer.name)
            row.meta_label.setText(row._meta_text())

    def set_thumbnail(self, layer, pm: QPixmap):
        entry = self._rows.get(layer.uid)
        if entry and pm is not None:
            entry[1].set_thumb(pm)

    def layers_in_visual_order(self) -> list:
        out = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            for _uid, (it, row) in self._rows.items():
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
        for other in (self._doc.layers if self._doc else []):
            other.visible = (other is layer)
            self.update_row(other)
        self.layerSolo.emit(layer)

    def _on_rename(self, layer, name):
        layer.name = name
        self.layerRename.emit(layer, name)

    def _on_export(self, layer, export):
        layer.export = export
        self.layerExportSet.emit(layer, export)

    def _on_row_click(self, layer):
        for _uid, (it, row) in self._rows.items():
            if row.layer is layer:
                self.list.setCurrentItem(it)
                break
        self.selectionChanged.emit(layer)

    def _on_rows_moved(self, *args):
        order = self.layers_in_visual_order()
        if self._doc:
            self._doc.reorder(order)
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
            for _uid, (it, row) in self._rows.items():
                if it is item:
                    layer = row.layer
                    break
        if layer is None:
            return
        menu = QMenu(self)
        act_solo = menu.addAction(tr("ctx_solo"))
        act_vis = menu.addAction(tr("ctx_hide") if layer.visible else tr("ctx_show"))
        act_up = act_down = act_del = None
        if not self._live:
            menu.addSeparator()
            act_up = menu.addAction(tr("ctx_up"))
            act_down = menu.addAction(tr("ctx_down"))
            menu.addSeparator()
            act_del = menu.addAction(tr("ctx_delete"))
        chosen = menu.exec(self.list.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == act_solo:
            self._on_solo(layer)
        elif chosen == act_vis:
            self._on_visibility(layer, not layer.visible)
        elif act_up is not None and chosen == act_up:
            self.move_layer(layer, -1)
        elif act_down is not None and chosen == act_down:
            self.move_layer(layer, +1)
        elif act_del is not None and chosen == act_del:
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
        self.rebuild(thumbs=True)
        self.layerReordered.emit(order)

    def _render_layer_thumbs(self, layers):
        if not self._doc:
            return
        from picture2svg.svg.render import rasterize
        for layer in layers:
            entry = self._rows.get(layer.uid)
            if not entry:
                continue
            try:
                svg_bytes = self._doc.serialize(subset=[layer])
                img = rasterize(svg_bytes, 64, 64)
                if img is None:
                    continue
                pm = QPixmap.fromImage(img)
                self.set_thumbnail(layer, pm)
            except Exception:
                continue

    def refresh_thumbnails(self):
        if not self._doc:
            return
        self._render_layer_thumbs(self._doc.layers)
