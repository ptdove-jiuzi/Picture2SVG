# -*- coding: utf-8 -*-
"""A/B compare view: the interactive centerpiece with modern empty dropzone & bilingual HUD."""
from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import QWidget

from picture2svg.i18n import on_lang_changed, tr
from picture2svg.ui.animations import _is_offscreen
from picture2svg.ui.icons import app_logo_pixmap
from picture2svg.ui.theme import on_theme_changed, palette

MODES = ("split", "side", "fade", "diff", "toggle")
MODE_KEYS = {
    "split": "mode_split",
    "side": "mode_side",
    "fade": "mode_fade",
    "diff": "mode_diff",
    "toggle": "mode_toggle",
}

CLIP_A = 14


def _checker(painter: QPainter, rect: QRect, size: int = 12):
    """Subtle theme-aware studio checkerboard for transparency (intersecting existing clip)."""
    pal = palette()
    c0 = QColor(pal["checker_a"])
    c1 = QColor(pal["checker_b"])
    painter.save()
    painter.setClipRect(rect, Qt.IntersectClip)
    painter.fillRect(rect, c0)
    left = rect.left() - ((rect.left() % (2 * size)) + 2 * size) % (2 * size)
    top = rect.top() - ((rect.top() % (2 * size)) + 2 * size) % (2 * size)
    x = left
    while x < rect.right():
        y = top
        while y < rect.bottom():
            painter.fillRect(QRect(x, y, size, size), c1)
            painter.fillRect(QRect(x + size, y + size, size, size), c1)
            y += 2 * size
        x += 2 * size
    painter.restore()


def _draw(painter: QPainter, rect: QRectF, pm: QPixmap):
    if pm is None:
        return
    painter.drawPixmap(rect, pm, QRectF(0, 0, pm.width(), pm.height()))


class CompareView(QWidget):
    imageDropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(460, 340)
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
        self._render_zoom = 1.0
        self._render_pan = QPointF(0.0, 0.0)
        self._render_divider = 0.5
        self._handle_scale = 1.0
        self._drag_hover = 0.0
        self._pulse_phase = 0.0
        self._hold = False
        self._drag_kind = None     # None | "divider" | "pan"
        self._drag_pos = QPointF()
        self._diff_cache: QPixmap = None
        self._diff_key = None
        self._logo = app_logo_pixmap(84)

        self._zoom_anim = QVariantAnimation(self)
        self._zoom_anim.setDuration(180)
        self._zoom_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._zoom_anim.valueChanged.connect(self._on_zoom_anim)

        self._div_anim = QVariantAnimation(self)
        self._div_anim.setDuration(120)
        self._div_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._div_anim.valueChanged.connect(self._on_div_anim)

        self._handle_anim = QVariantAnimation(self)
        self._handle_anim.setDuration(140)
        self._handle_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._handle_anim.valueChanged.connect(self._on_handle_anim)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover_anim)

        self._pulse_anim = QVariantAnimation(self)
        self._pulse_anim.setDuration(1400)
        self._pulse_anim.setStartValue(0.0)
        self._pulse_anim.setEndValue(1.0)
        self._pulse_anim.setLoopCount(-1)
        self._pulse_anim.setEasingCurve(QEasingCurve.InOutSine)
        self._pulse_anim.valueChanged.connect(self._on_pulse_anim)

        on_lang_changed(lambda _lang: self.update())
        on_theme_changed(lambda _theme: self.update())

    def _on_zoom_anim(self, val):
        z, px, py = val
        self._render_zoom = float(z)
        self._render_pan = QPointF(float(px), float(py))
        self.update()

    def _on_div_anim(self, val):
        self._render_divider = float(val)
        self.update()

    def _on_handle_anim(self, val):
        self._handle_scale = float(val)
        self.update()

    def _on_hover_anim(self, val):
        self._drag_hover = float(val)
        self.update()

    def _on_pulse_anim(self, val):
        self._pulse_phase = float(val)
        self.update()

    def _animate_zoom_to(self, target_zoom: float, target_pan: QPointF):
        if _is_offscreen() or not self.isVisible():
            self._zoom_anim.stop()
            self._render_zoom = target_zoom
            self._render_pan = QPointF(target_pan)
            self.update()
            return
        self._zoom_anim.stop()
        self._zoom_anim.setStartValue((self._render_zoom, self._render_pan.x(), self._render_pan.y()))
        self._zoom_anim.setEndValue((target_zoom, target_pan.x(), target_pan.y()))
        self._zoom_anim.start()

    def _animate_divider_to(self, target_div: float):
        if _is_offscreen() or not self.isVisible():
            self._div_anim.stop()
            self._render_divider = target_div
            self.update()
            return
        self._div_anim.stop()
        self._div_anim.setStartValue(self._render_divider)
        self._div_anim.setEndValue(target_div)
        self._div_anim.start()

    def _animate_handle(self, target_scale: float):
        if abs(self._handle_scale - target_scale) < 1e-3:
            return
        if _is_offscreen() or not self.isVisible():
            self._handle_scale = target_scale
            self.update()
            return
        self._handle_anim.stop()
        self._handle_anim.setStartValue(self._handle_scale)
        self._handle_anim.setEndValue(target_scale)
        self._handle_anim.start()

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
        if on and not _is_offscreen() and self.isVisible():
            self._pulse_anim.start()
        else:
            self._pulse_anim.stop()
            self._pulse_phase = 0.0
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
        self._animate_zoom_to(self._zoom, self._pan)

    def zoom_100(self):
        sz = self._base_image_size()
        if not sz:
            return
        iw, ih = sz
        W, H = self.width(), self.height()
        base_s = min(W / iw, H / ih) * 0.94
        if base_s > 0:
            self._zoom = 1.0 / base_s
        self._pan = QPointF(0.0, 0.0)
        self._animate_zoom_to(self._zoom, self._pan)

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
            usable_w = (W - 24) / 2.0
            s = min(usable_w / iw, (H - 28) / ih) * 0.95
        else:
            s = min(W / iw, H / ih) * 0.94
        s *= self._render_zoom
        w, h = iw * s, ih * s
        if self._mode == "side":
            ox = (W / 2.0 - w) / 2.0
            oy = (H - h) / 2.0 + self._render_pan.y()
        else:
            ox = (W - w) / 2.0 + self._render_pan.x()
            oy = (H - h) / 2.0 + self._render_pan.y()
        return ox, oy, w, h

    def _pick(self, src: str) -> QPixmap:
        if self._processing:
            if src == "orig":
                return self._orig
            return self._live if self._live is not None else self._svg
        if src == "orig":
            return self._orig
        return self._svg if self._svg is not None else self._live

    def _chip(self, painter: QPainter, badge: str, text: str, x: float, y: float,
              dot_color: str = "#3B82F6", align_right: bool = False):
        pal = palette()
        f = QFont(self.font())
        f.setPointSizeF(9.5)
        f.setBold(True)
        painter.setFont(f)
        fm = QFontMetrics(f)
        full = f"{badge}  ·  {text}" if badge else text
        pad_x = 12
        dot_space = 14
        wch = fm.horizontalAdvance(full) + 2 * pad_x + dot_space
        hch = fm.height() + 10
        rx = (x - wch) if align_right else x
        rx = max(10.0, min(float(self.width() - wch - 10), rx))
        ry = max(10.0, y)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(QPen(QColor(pal["border"]), 1.0))
        bg = QColor(pal["bg_surface"])
        bg.setAlpha(224)
        painter.setBrush(bg)
        painter.drawRoundedRect(QRectF(rx, ry, wch, hch), 13, 13)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(dot_color))
        painter.drawEllipse(QPointF(rx + pad_x + 3, ry + hch / 2.0), 4.0, 4.0)
        painter.setPen(QColor(pal["text"]))
        painter.drawText(
            QRectF(rx + pad_x + dot_space, ry, wch - 2 * pad_x - dot_space, hch),
            Qt.AlignVCenter | Qt.AlignLeft,
            full,
        )
        painter.restore()

    def _draw_empty_state(self, p: QPainter, W: int, H: int):
        pal = palette()
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        card_w = min(600, W - 48)
        card_h = min(332, H - 48)
        cx = (W - card_w) / 2.0
        cy = (H - card_h) / 2.0
        card_rect = QRectF(cx, cy, card_w, card_h)

        grad = QLinearGradient(cx, cy, cx + card_w, cy + card_h)
        c0 = QColor(pal["bg_surface"])
        c1 = QColor(pal["bg_elevated"])
        c0.setAlpha(242)
        c1.setAlpha(242)
        grad.setColorAt(0.0, c0)
        grad.setColorAt(1.0, c1)
        p.setBrush(grad)
        border_col = QColor(pal["accent"] if self._drag_hover > 0.25 else pal["border"])
        pen = QPen(border_col, 1.4 + 0.8 * self._drag_hover, Qt.DashLine)
        pen.setDashPattern([6, 5])
        p.setPen(pen)
        p.drawRoundedRect(card_rect, 18, 18)

        if not self._logo.isNull():
            lx = W / 2.0 - self._logo.width() / 2.0
            ly = cy + 28
            p.drawPixmap(int(lx), int(ly), self._logo)

        f_title = QFont(self.font())
        f_title.setPointSizeF(14.5)
        f_title.setBold(True)
        p.setFont(f_title)
        p.setPen(QColor(pal["text"]))
        p.drawText(
            QRectF(cx + 20, cy + 122, card_w - 40, 32),
            Qt.AlignCenter,
            tr("empty_title"),
        )

        f_sub = QFont(self.font())
        f_sub.setPointSizeF(10.0)
        p.setFont(f_sub)
        p.setPen(QColor(pal["text_secondary"]))
        p.drawText(
            QRectF(cx + 20, cy + 154, card_w - 40, 26),
            Qt.AlignCenter,
            tr("empty_sub"),
        )

        # Clean unified neutral feature pills
        pills = [
            (tr("empty_pill_1"), pal["accent"]),
            (tr("empty_pill_2"), pal["ai"]),
            (tr("empty_pill_3"), pal["success"]),
            (tr("empty_pill_4"), pal["warn"]),
        ]
        f_pill = QFont(self.font())
        f_pill.setPointSizeF(9.0)
        f_pill.setBold(True)
        p.setFont(f_pill)
        pw = (card_w - 64) / 2.0
        ph = 34
        start_y = cy + 196
        for idx, (txt, col) in enumerate(pills):
            row, col_i = divmod(idx, 2)
            px = cx + 24 + col_i * (pw + 16)
            py = start_y + row * (ph + 12)
            pr = QRectF(px, py, pw, ph)
            p.setPen(QPen(QColor(pal["border_subtle"]), 1.0))
            p.setBrush(QColor(pal["bg_app"]))
            p.drawRoundedRect(pr, 9, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(col))
            p.drawEllipse(QPointF(px + 14, py + ph / 2.0), 3.4, 3.4)
            p.setPen(QColor(pal["text_secondary"]))
            p.drawText(
                QRectF(px + 26, py, pw - 32, ph),
                Qt.AlignVCenter | Qt.AlignLeft,
                txt,
            )
        p.restore()

    # ---------------------------------------------------------------- paint
    def paintEvent(self, event):
        pal = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.Antialiasing, True)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor(pal["bg_canvas"]))

        geom = self._geom()
        if geom is None or self._orig is None:
            self._draw_empty_state(p, W, H)
            return

        ox, oy, w, h = geom
        rect = QRectF(ox, oy, w, h)

        label_a = tr("src_orig_short") if self._side_a == "orig" else tr("src_svg_short")
        label_b = tr("src_svg_short") if self._side_b == "svg" else tr("src_orig_short")
        if self._processing and self._side_b == "svg":
            label_b = tr("src_live")

        if self._mode == "split":
            divider_x = ox + w * self._render_divider
            a = self._pick(self._side_a)
            b = self._pick(self._side_b)

            # Frame border around canvas
            p.setPen(QPen(QColor(pal["border"]), 1.5))
            p.drawRect(rect.adjusted(-1, -1, 1, 1))

            if a:
                p.save()
                p.setClipRect(QRectF(ox, oy, max(0.0, divider_x - ox), h))
                _checker(p, rect.toRect())
                _draw(p, rect, a)
                p.restore()
            if b:
                p.save()
                p.setClipRect(QRectF(divider_x, oy, max(0.0, ox + w - divider_x), h))
                _checker(p, rect.toRect())
                _draw(p, rect, b)
                p.restore()
            elif a:
                p.save()
                p.setClipRect(QRectF(divider_x, oy, max(0.0, ox + w - divider_x), h))
                _checker(p, rect.toRect())
                p.setOpacity(0.55)
                _draw(p, rect, a)
                p.restore()

            # Clean accent divider line + scaled handle
            grad = QLinearGradient(divider_x, oy, divider_x, oy + h)
            grad.setColorAt(0.0, QColor(pal["side_a_dot"]))
            grad.setColorAt(1.0, QColor(pal["side_b_dot"]))
            p.setPen(QPen(grad, 2.2))
            p.drawLine(QPointF(divider_x, oy - 6), QPointF(divider_x, oy + h + 6))

            cy = oy + h / 2.0
            r_handle = 14.0 * self._handle_scale
            if self._handle_scale > 1.02:
                glow = QColor(pal["accent"])
                glow.setAlpha(int(60 * (self._handle_scale - 1.0) / 0.18))
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.drawEllipse(QPointF(divider_x, cy), r_handle + 5.0, r_handle + 5.0)
            p.setPen(QPen(QColor(pal["accent"]), 2.0))
            hbg = QColor(pal["bg_surface"])
            hbg.setAlpha(240)
            p.setBrush(hbg)
            p.drawEllipse(QPointF(divider_x, cy), r_handle, r_handle)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(pal["side_a_dot"]))
            p.drawPolygon(QPolygonF([
                QPointF(divider_x - 3.2, cy - 5.0),
                QPointF(divider_x - 8.8, cy),
                QPointF(divider_x - 3.2, cy + 5.0),
            ]))
            p.setBrush(QColor(pal["side_b_dot"]))
            p.drawPolygon(QPolygonF([
                QPointF(divider_x + 3.2, cy - 5.0),
                QPointF(divider_x + 8.8, cy),
                QPointF(divider_x + 3.2, cy + 5.0),
            ]))

            self._chip(p, "A", label_a, max(ox + 12, 12), max(oy + 12, 12), pal["side_a_dot"], False)
            self._chip(p, "B", label_b, min(ox + w - 12, W - 12), max(oy + 12, 12), pal["side_b_dot"], True)

        elif self._mode == "side":
            a = self._pick(self._side_a)
            b = self._pick(self._side_b)
            ra = QRectF(ox, oy, w, h)
            rb = QRectF(self.width() - ox - w, oy, w, h)
            p.save()
            _checker(p, ra.toRect())
            p.setClipRect(ra)
            if a:
                _draw(p, ra, a)
            p.restore()
            p.save()
            _checker(p, rb.toRect())
            p.setClipRect(rb)
            if b:
                _draw(p, rb, b)
            elif a:
                p.setOpacity(0.55)
                _draw(p, rb, a)
            p.restore()
            p.setPen(QPen(QColor(pal["border"]), 1.5))
            p.drawLine(QPointF(self.width() / 2.0, 8), QPointF(self.width() / 2.0, H - 8))
            self._chip(p, "A", label_a, max(ra.left() + 10, 12), max(oy + 12, 12), pal["side_a_dot"], False)
            self._chip(p, "B", label_b, min(rb.right() - 10, W - 12), max(oy + 12, 12), pal["side_b_dot"], True)

        elif self._mode == "fade":
            a = self._pick(self._side_a)
            b = self._pick(self._side_b)
            _checker(p, rect.toRect())
            if a:
                _draw(p, rect, a)
            if b:
                p.save()
                p.setOpacity(self._fade)
                _draw(p, rect, b)
                p.restore()
            self._chip(p, "", tr("chip_fade", pct=int(self._fade * 100)),
                       max(ox + 12, 12), max(oy + 12, 12), pal["accent"], False)

        elif self._mode == "diff":
            a = self._pick("orig")
            b = self._pick("svg")
            diff = self._diff_pixmap(a, b, (int(w), int(h)))
            p.save()
            p.setClipRect(rect)
            _checker(p, rect.toRect())
            if diff:
                _draw(p, rect, diff)
            elif a:
                _draw(p, rect, a)
            p.restore()
            self._chip(p, "Δ", tr("chip_diff"), max(ox + 12, 12), max(oy + 12, 12), pal["danger"], False)

        elif self._mode == "toggle":
            src = self._side_b if self._hold else self._side_a
            pm = self._pick(src)
            p.save()
            p.setClipRect(rect)
            _checker(p, rect.toRect())
            if pm:
                _draw(p, rect, pm)
            p.restore()
            txt = tr("chip_toggle_b") if self._hold else tr("chip_toggle_a")
            self._chip(p, "", txt, max(ox + 12, 12), max(oy + 12, 12),
                       pal["side_b_dot"] if self._hold else pal["side_a_dot"], False)

        if self._processing and self._live_text:
            import math
            alpha = int(175 + 75 * (0.5 + 0.5 * math.sin(self._pulse_phase * 2.0 * math.pi)))
            f = QFont(self.font())
            f.setBold(True)
            p.setFont(f)
            bcol = QColor(pal["accent"])
            bcol.setAlpha(alpha)
            p.setPen(QPen(bcol, 1.2))
            bg = QColor(pal["bg_surface"])
            bg.setAlpha(232)
            p.setBrush(bg)
            tw = p.fontMetrics().horizontalAdvance(self._live_text) + 28
            p.drawRoundedRect(QRectF(W / 2 - tw / 2, H - 46, tw, 32), 10, 10)
            p.setPen(QColor(pal["text"]))
            p.drawText(QRectF(0, H - 46, W, 32), Qt.AlignCenter, self._live_text)

    # ------------------------------------------------------------------ diff
    def _diff_pixmap(self, a: QPixmap, b: QPixmap, size) -> QPixmap:
        if a is None or b is None or size[0] <= 0:
            return None
        key = (id(a), id(b), size)
        if self._diff_key == key and self._diff_cache is not None:
            return self._diff_cache
        import numpy as np
        try:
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
            divider_x = ox + w * self._render_divider
            if abs(e.position().x() - divider_x) <= CLIP_A:
                self._drag_kind = "divider"
                self._animate_handle(1.18)
                self._apply_divider(e.position().x(), geom)
                return
        self._drag_kind = "pan"
        self._drag_pos = e.position()

    def mouseMoveEvent(self, e):
        geom = self._geom()
        if self._drag_kind is None and geom and self._mode == "split":
            ox, oy, w, h = geom
            divider_x = ox + w * self._render_divider
            near = abs(e.position().x() - divider_x) <= CLIP_A
            self.setCursor(Qt.SizeHorCursor if near else Qt.ArrowCursor)
            self._animate_handle(1.18 if near else 1.0)
            return
        if self._drag_kind == "divider" and geom:
            self._apply_divider(e.position().x(), geom)
        elif self._drag_kind == "pan":
            d = e.position() - self._drag_pos
            self._zoom_anim.stop()
            self._pan += QPointF(d.x(), d.y())
            self._render_pan = QPointF(self._pan)
            self._drag_pos = e.position()
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag_kind = None
        self._animate_handle(1.0)

    def _apply_divider(self, x, geom):
        ox, oy, w, h = geom
        self._div_anim.stop()
        self._divider = max(0.0, min(1.0, (x - ox) / max(w, 1e-6)))
        self._render_divider = self._divider
        self.update()

    def wheelEvent(self, e):
        if self._mode == "fade" and not (e.modifiers() & Qt.ControlModifier):
            self._fade = max(0.0, min(1.0, self._fade - e.angleDelta().y() / 2400.0))
            self.update()
            return
        self._zoom = max(0.05, min(40.0, self._zoom * (1.0 + e.angleDelta().y() / 1200.0)))
        self._animate_zoom_to(self._zoom, self._pan)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space:
            self._hold = True
            self.update()
            return
        step = 0.05 if e.modifiers() & Qt.ShiftModifier else 0.01
        if e.key() == Qt.Key_Left:
            self._divider = max(0.0, self._divider - step)
            self._animate_divider_to(self._divider)
        elif e.key() == Qt.Key_Right:
            self._divider = min(1.0, self._divider + step)
            self._animate_divider_to(self._divider)
        elif e.key() == Qt.Key_F:
            self.fit()
        elif e.key() == Qt.Key_1:
            self.zoom_100()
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
            if not _is_offscreen() and self.isVisible():
                self._hover_anim.stop()
                self._hover_anim.setStartValue(self._drag_hover)
                self._hover_anim.setEndValue(1.0)
                self._hover_anim.start()
            else:
                self._drag_hover = 1.0
                self.update()

    def dragLeaveEvent(self, e):
        if not _is_offscreen() and self.isVisible():
            self._hover_anim.stop()
            self._hover_anim.setStartValue(self._drag_hover)
            self._hover_anim.setEndValue(0.0)
            self._hover_anim.start()
        else:
            self._drag_hover = 0.0
            self.update()

    def dropEvent(self, e):
        self._hover_anim.stop()
        self._drag_hover = 0.0
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self.imageDropped.emit(url.toLocalFile())
                break
