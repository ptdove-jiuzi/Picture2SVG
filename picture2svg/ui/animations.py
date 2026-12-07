# -*- coding: utf-8 -*-
"""Lightweight Qt motion helpers: sliding segmented bar, fade-in, and theme crossfade."""
import os
from typing import Callable, Dict, Iterable

from PySide6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QToolButton,
    QWidget,
)


def _is_offscreen() -> bool:
    return os.environ.get("QT_QPA_PLATFORM", "").lower() == "offscreen"


def fade_in_widget(widget: QWidget, duration_ms: int = 170) -> None:
    """Smoothly fade a widget/tab in; always clears QGraphicsEffect on finish."""
    if widget is None or _is_offscreen():
        return
    try:
        eff = QGraphicsOpacityEffect(widget)
        eff.setOpacity(0.0)
        widget.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", widget)
        anim.setDuration(max(50, int(duration_ms)))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)

        def _cleanup():
            try:
                if widget.graphicsEffect() is eff:
                    widget.setGraphicsEffect(None)
            except Exception:
                pass

        anim.finished.connect(_cleanup)
        widget._p2svg_fade_anim = anim
        anim.start(QPropertyAnimation.DeleteWhenStopped)
    except Exception:
        try:
            widget.setGraphicsEffect(None)
        except Exception:
            pass


class ThemeTransitionOverlay(QLabel):
    """Crossfades the previous window snapshot over a newly re-styled window."""

    def __init__(self, target: QWidget, duration_ms: int = 210):
        super().__init__(target)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setScaledContents(False)
        pm: QPixmap = target.grab()
        self.setPixmap(pm)
        self.setGeometry(0, 0, target.width(), target.height())
        if _is_offscreen() or pm.isNull():
            self.deleteLater()
            return
        self.show()
        self.raise_()
        eff = QGraphicsOpacityEffect(self)
        eff.setOpacity(1.0)
        self.setGraphicsEffect(eff)
        anim = QPropertyAnimation(eff, b"opacity", self)
        anim.setDuration(max(60, int(duration_ms)))
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self.deleteLater)
        self._anim = anim
        anim.start(QPropertyAnimation.DeleteWhenStopped)


class AnimatedSegmentedBar(QWidget):
    """Segmented pill bar with a smoothly gliding active indicator."""

    modeSelected = Signal(str)

    def __init__(self, keys: Iterable[str], default_key: str = "split", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("SegWrap")
        self._keys = list(keys)
        self._active = default_key if default_key in self._keys else (self._keys[0] if self._keys else "")
        self.buttons: Dict[str, QToolButton] = {}
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)

        self._pill_rect = QRectF()
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_val)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)

        for k in self._keys:
            b = QToolButton(self)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            if k == self._active:
                b.setChecked(True)
            b.clicked.connect(lambda _checked=False, key=k: self._on_clicked(key))
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[k] = b

        self.apply_theme()

    def apply_theme(self) -> None:
        from picture2svg.ui.theme import palette
        p = palette()
        self.setStyleSheet(
            f"QWidget#SegWrap {{ background:{p['bg_elevated']}; "
            f"border:1px solid {p['border']}; border-radius:8px; }}"
        )
        btn_qss = (
            f"QToolButton {{ background:transparent; color:{p['text_secondary']}; border:none; "
            f"border-radius:6px; padding:4px 11px; font-size:11.5px; font-weight:600; }}"
            f"QToolButton:hover {{ color:{p['text']}; }}"
            f"QToolButton:checked {{ background:transparent; color:#FFFFFF; font-weight:700; }}"
        )
        for b in self.buttons.values():
            b.setStyleSheet(btn_qss)
        self.update()

    def _target_rect_for(self, key: str) -> QRectF:
        b = self.buttons.get(key)
        if b is None or b.width() <= 0:
            return QRectF()
        g = b.geometry()
        return QRectF(float(g.x()), float(g.y()), float(g.width()), float(g.height()))

    def _on_clicked(self, key: str) -> None:
        self.set_active(key, animate=True)
        self.modeSelected.emit(key)

    def set_active(self, key: str, animate: bool = True) -> None:
        if key not in self.buttons:
            return
        self._active = key
        self.buttons[key].setChecked(True)
        target = self._target_rect_for(key)
        if target.isEmpty():
            return
        if not animate or _is_offscreen() or self._pill_rect.isEmpty():
            self._anim.stop()
            self._pill_rect = target
            self.update()
            return
        self._anim.stop()
        self._anim.setStartValue(self._pill_rect)
        self._anim.setEndValue(target)
        self._anim.start()

    def _on_anim_val(self, val) -> None:
        if isinstance(val, QRectF):
            self._pill_rect = val
            self.update()

    def sync_geometry(self) -> None:
        target = self._target_rect_for(self._active)
        if not target.isEmpty():
            self._pill_rect = target
            self.update()

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        QTimer.singleShot(0, self.sync_geometry)

    def showEvent(self, e) -> None:
        super().showEvent(e)
        QTimer.singleShot(0, self.sync_geometry)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        rect = self._pill_rect if not self._pill_rect.isEmpty() else self._target_rect_for(self._active)
        if rect.isEmpty():
            return
        from picture2svg.ui.theme import palette
        p = palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["accent"]))
        painter.drawRoundedRect(rect, 6.0, 6.0)
        painter.end()
