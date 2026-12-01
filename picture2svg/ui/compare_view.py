# -*- coding: utf-8 -*-
"""A/B compare view: the interactive centerpiece.

Modes (hot-switchable, like image-diff tools):
  split  — draggable divider, A left / B right
  side   — side-by-side with one shared zoom/pan
  fade   — mouse wheel crossfade A→B
  diff   — |A-B| difference heatmap
  toggle — hold Space to flip A/B

Either side can show the original image, the current SVG composite, or
(auto, while a split is running) the live partial render.
Zoom: wheel; Pan: drag; Fit: F or double-click; 100%: key 1.
Divider: drag or ←/→ (Shift = ×5).
"""
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

MODES = ("split", "side", "fade", "diff", "toggle")
MODE_LABELS = {"split": "滑块对比", "side": "并排", "fade": "淡入淡出",
               "diff": "差分", "toggle": "按住翻转"}

CLIP_A = 12


def _checker(painter: QPainter, rect: QRect, size: int = 12):
    """Subtle dark checkerboard for transparency."""
    c0 = QColor(38, 38, 44)
    c1 = QColor(46, 46, 52)
    painter.save()
    painter.setClipRect(rect)
    painter.fillRect(rect, c0)
    left = rect.left() - ((rect.left() % (2 * size)) + 2 * size) % (2 * size)
    top = rect.top() - ((rect.top() % (2 * size)) + 2 * size) % (2 * size)
    painter.fillRect(QRect(left, top, size, size), c1)
    x = left
    while x < rect.right():
        y = top
        while y < rect.bottom():
            painter.fillRect(QRect(x + size, y + size, size, size), c1)
            y += 2 * size
        x += 2 * size
    painter.restore()





def _draw(painter, rect, pm):
    if pm is None:
        return
    painter.drawPixmap(rect, pm, QRectF(0, 0, pm.width(), pm.height()))


class CompareView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(400, 300)
        self._orig: QPixmap = None
        self._svg: QPixmap = None
        self._live: QPixmap = None
        self._live_text: str = ""
        self._processing = False
        self._mode = "split"
        self._side_a = "orig"
        self._side_b = "svg"
        self._divider = 0.5
        self._fade = 0.5
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self._hold = False
        self._drag_kind = None     # None | "divider" | "pan"
        self._drag_pos = QPointF()
        self._diff_cache: QPixmap = None
        self._diff_key = None

    # ------------------------------------------------------------------ API
    def set_original(self, pm: QPixmap):
        self._orig = pm
        self.fit()

    def set_composite(self, pm: QPixmap):
        self._svg = pm
        self._diff_cache = None
        self.update()

    def set_live(self, pm: QPixmap, progress_text: str = ""):
        self._live = pm
        self._live_text = progress_text
        self._diff_cache = None
        self.update()

    def set_processing(self, on: bool):
        self._processing = on
        self.update()

    def set_mode(self, mode: str):
        if mode in MODES:
            self._mode = mode
            self.update()

    def set_side_a(self, src: str):
        if src in ("orig", "svg"):
            self._side_a = src
            self._diff_cache = None
            self.update()

    def set_side_b(self, src: str):
        if src in ("orig", "svg"):
            self._side_b = src
            self._diff_cache = None
            self.update()

    def mode(self) -> str:
        return self._mode

    def fit(self):
        self._zoom = 1.0
        self._pan = QPointF(0.0, 0.0)
        self.update()

    # -------------------------------------------------------------- helpers
    def _base_image_size(self):
        if self._orig is not None:
            return self._orig.width(), self._orig.height()
        if self._svg is not None:
            return self._svg.width(), self._svg.height()
        return None

    def _geom(self):
        """Return (ox, oy, w, h) of the full displayed image rect."""
        sz = self._base_image_size()
        if not sz:
            return None
        iw, ih = sz
        W, H = self.width(), self.height()
        if self._mode == "side":
            usable_w = (W - 16) / 2.0
            s = min(usable_w / iw, (H - 20) / ih) * 0.97
        else:
            s = min(W / iw, H / ih) * 0.97
        s *= self._zoom
        w, h = iw * s, ih * s
        if self._mode == "side":
            ox = (W / 2.0 - w) / 2.0
            oy = (H - h) / 2.0 + self._pan.y()
        else:
            ox = (W - w) / 2.0 + self._pan.x()
            oy = (H - h) / 2.0 + self._pan.y()
        return ox, oy, w, h

    def _pick(self, src: str) -> QPixmap:
        if self._processing:
            if src == "orig":
                return self._orig
            return self._live if self._live is not None else self._svg
        if src == "orig":
            return self._orig
        return self._svg if self._svg is not None else self._live

    def _chip(self, painter: QPainter, text: str, x: float, y: float):
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF() - 1.0, 8.0))
        painter.setFont(f)
        fm = QFontMetrics(f)
        pad = 8
        wch = fm.horizontalAdvance(text) + 2 * pad
        hch = fm.height() + 6
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 140))
        painter.drawRoundedRect(QRectF(x, y, wch, hch), 6, 6)
        painter.setPen(QColor(255, 255, 255, 225))
        painter.drawText(QRectF(x + pad, y + 2, wch - 2 * pad, hch - 4),
                         Qt.AlignVCenter, text)
        painter.restore()

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor(30, 30, 35))

        geom = self._geom()
        if geom is None or self._orig is None:
            p.setPen(QColor(150, 150, 160))
            f = QFont(self.font())
            f.setPointSizeF(f.pointSizeF() + 4)
            p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter,
                       "拖入图片，或点击「打开图片」开始\n\n"
                       "图片 → AI 逐笔重绘 → 可编辑的分层 SVG")
            return

        ox, oy, w, h = geom
        rect = QRectF(ox, oy, w, h)

        if self._mode == "split":
            divider_x = ox + w * self._divider
            a = self._pick(self._side_a)
            b = self._pick(self._side_b)
            if a:
                p.save()
                p.setClipRect(QRectF(ox - 2000, oy - 2000, divider_x - ox + 2000, h + 4000))
                _checker(p, self.rect())
                _draw(p, rect, a)
                p.restore()
            if b:
                p.save()
                p.setClipRect(QRectF(divider_x, oy - 2000, ox + w - divider_x + 2000, h + 4000))
                _checker(p, self.rect())
                _draw(p, rect, b)
                p.restore()
            # divider line + handle
            p.setPen(QPen(QColor(90, 170, 255, 230), 2))
            p.drawLine(QPointF(divider_x, oy - 14), QPointF(divider_x, oy + h + 14))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(90, 170, 255, 235))
            p.drawEllipse(QPointF(divider_x, oy + h / 2.0), 9, 9)
            p.setBrush(QColor(255, 255, 255, 240))
            half = 4.5
            p.drawPolygon([QPointF(divider_x - half, oy + h / 2.0 - 6),
                           QPointF(divider_x - half, oy + h / 2.0 + 6),
                           QPointF(divider_x - 10, oy + h / 2.0)])
            p.drawPolygon([QPointF(divider_x + half, oy + h / 2.0 - 6),
                           QPointF(divider_x + half, oy + h / 2.0 + 6),
                           QPointF(divider_x + 10, oy + h / 2.0)])
            self._chip(p, "A · " + ("原图" if self._side_a == "orig" else "SVG"),
                       max(ox, 8), 8)
            label_b = "SVG" if self._side_b == "svg" else "原图"
            if self._processing and self._live is not None:
                label_b = "SVG 生成中"
            self._chip(p, "B · " + label_b, min(ox + w, W - 8) - 260, 8)

        elif self._mode == "side":
            a = self._pick(self._side_a)
            b = self._pick(self._side_b)
            ra = QRectF(ox, oy, w, h)
            rb = QRectF(self.width() - ox - w, oy, w, h)
            p.save()
            _checker(p, QRect(0, 0, int(self.width() / 2), H))
            p.setClipRect(QRectF(0, 0, self.width() / 2.0, H))
            if a:
                _draw(p, ra, a)
            p.restore()
            p.save()
            _checker(p, QRect(int(self.width() / 2), 0, int(self.width() / 2) + 1, H))
            p.setClipRect(QRectF(self.width() / 2.0, 0, self.width() / 2.0, H))
            if b:
                _draw(p, rb, b)
            p.restore()
            p.setPen(QPen(QColor(70, 70, 80), 1))
            p.drawLine(QPointF(self.width() / 2.0, 0), QPointF(self.width() / 2.0, H))
            self._chip(p, "A · " + ("原图" if self._side_a == "orig" else "SVG"), max(ox, 8), 8)
            self._chip(p, "B · " + ("SVG" if self._side_b == "svg" else "原图"),
                       min(self.width() - ox - w, W - 8) - 260, 8)

        elif self._mode == "fade":
            a = self._pick(self._side_a)
            b = self._pick(self._side_b)
            _checker(p, self.rect())
            if a:
                _draw(p, rect, a)
            if b:
                p.save()
                p.setOpacity(self._fade)
                _draw(p, rect, b)
                p.restore()
            self._chip(p, f"淡入 {self._fade * 100:.0f}%（滚轮调节）",
                       max(ox, 8), 8)

        elif self._mode == "diff":
            a = self._pick("orig")
            b = self._pick("svg")
            diff = self._diff_pixmap(a, b, (int(w), int(h)))
            p.save()
            p.setClipRect(rect)
            _checker(p, self.rect())
            if diff:
                _draw(p, rect, diff)
            p.restore()
            self._chip(p, "差分视图（红色 = 差异）", max(ox, 8), 8)

        elif self._mode == "toggle":
            src = self._side_b if self._hold else self._side_a
            pm = self._pick(src)
            p.save()
            p.setClipRect(rect)
            _checker(p, self.rect())
            if pm:
                _draw(p, rect, pm)
            p.restore()
            self._chip(p, ("B · 按住空格中" if self._hold else "A · 松开空格回原图"),
                       max(ox, 8), 8)

        if self._processing and self._live_text:
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(10, 10, 14, 200))
            tw = p.fontMetrics().horizontalAdvance(self._live_text) + 24
            p.drawRoundedRect(QRectF(W / 2 - tw / 2, H - 44, tw, 30), 8, 8)
            p.setPen(QColor(240, 240, 245))
            p.drawText(QRectF(0, H - 44, W, 30), Qt.AlignCenter, self._live_text)

    # ------------------------------------------------------------------ diff
    def _diff_pixmap(self, a: QPixmap, b: QPixmap, size) -> QPixmap:
        if a is None or b is None or size[0] <= 0:
            return None
        key = (id(a), id(b), size)
        if self._diff_key == key and self._diff_cache is not None:
            return self._diff_cache
        import numpy as np
        try:
            wa, ha = size[0] // 1, size[1] // 1
            ia = a.toImage().scaled(min(size[0], 1024), min(size[1], 1024),
                                    Qt.KeepAspectRatioByExpanding).convertToFormat(
                                        QImage.Format_RGBA8888)
            ib = b.toImage().scaled(ia.width(), ia.height(),
                                    Qt.IgnoreAspectRatio).convertToFormat(
                                        QImage.Format_RGBA8888)
            def to_arr(img):
                w, h = img.width(), img.height()
                ptr = img.constBits()
                arr = np.frombuffer(ptr, dtype=np.uint8, count=img.sizeInBytes())
                return arr.reshape(h, img.bytesPerLine() // 4 * 4)[:, :w * 4].reshape(h, w, 4)
            aa = to_arr(ia).astype(np.int16)
            bb = to_arr(ib).astype(np.int16)
            d = np.abs(aa[:, :, :3] - bb[:, :, :3]).max(axis=2)
            out = np.zeros((aa.shape[0], aa.shape[1], 4), np.uint8)
            out[:, :, 0] = np.clip(d * 1.6, 0, 255)
            out[:, :, 1] = np.clip(255 - d * 2, 0, 255) * (d > 8)
            out[:, :, 2] = np.clip(255 - d * 2, 0, 255) * (d > 8)
            out[:, :, 3] = np.where(d > 8, 255, 90)
            img = QImage(out.data, out.shape[1], out.shape[0],
                         QImage.Format_RGBA8888).copy()
            self._diff_cache = QPixmap.fromImage(img)
            self._diff_key = key
            return self._diff_cache
        except Exception:
            return None

    # ---------------------------------------------------------------- input
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        geom = self._geom()
        if geom and self._mode == "split":
            ox, oy, w, h = geom
            divider_x = ox + w * self._divider
            if abs(e.position().x() - divider_x) <= CLIP_A:
                self._drag_kind = "divider"
                self._apply_divider(e.position().x(), geom)
                return
        self._drag_kind = "pan"
        self._drag_pos = e.position()

    def mouseMoveEvent(self, e):
        geom = self._geom()
        if self._drag_kind is None and geom and self._mode == "split":
            ox, oy, w, h = geom
            divider_x = ox + w * self._divider
            near = abs(e.position().x() - divider_x) <= CLIP_A
            self.setCursor(Qt.SizeHorCursor if near else Qt.ArrowCursor)
            return
        if self._drag_kind == "divider" and geom:
            self._apply_divider(e.position().x(), geom)
        elif self._drag_kind == "pan":
            d = e.position() - self._drag_pos
            self._pan += QPointF(d.x(), d.y())
            self._drag_pos = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag_kind = None

    def _apply_divider(self, x, geom):
        ox, oy, w, h = geom
        self._divider = max(0.0, min(1.0, (x - ox) / max(w, 1e-6)))
        self.update()

    def wheelEvent(self, e):
        if self._mode == "fade" and not e.modifiers() & Qt.ControlModifier:
            self._fade = max(0.0, min(1.0,
                self._fade - e.angleDelta().y() / 2400.0))
            self.update()
            return
        old = self._zoom
        self._zoom = max(0.05, min(40.0,
            self._zoom * (1.0 + e.angleDelta().y() / 1200.0)))
        # keep the point under the cursor steady
        c = QPointF(self.width() / 2.0, self.height() / 2.0) + self._pan
        cursor = e.position()
        self._pan = (cursor - c) * 0 + self._pan  # pan unchanged; simple zoom
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space:
            self._hold = True
            self.update()
            return
        step = 0.05 if e.modifiers() & Qt.ShiftModifier else 0.01
        if e.key() == Qt.Key_Left:
            self._divider = max(0.0, self._divider - step)
            self.update()
        elif e.key() == Qt.Key_Right:
            self._divider = min(1.0, self._divider + step)
            self.update()
        elif e.key() == Qt.Key_F:
            self.fit()
        elif e.key() == Qt.Key_1:
            self._zoom = 1.0
            self._pan = QPointF(0, 0)
            self.update()
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space:
            self._hold = False
            self.update()
            return
        super().keyReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        self.fit()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.imageDropped.emit(url.toLocalFile())
                break

    imageDropped = Signal(str)
