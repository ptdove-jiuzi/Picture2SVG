# -*- coding: utf-8 -*-
"""Crisp programmatic vector icons & app brand icon loader."""
import os
import sys
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtSvg import QSvgRenderer


def assets_dir() -> str:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        cand = os.path.join(base, "picture2svg", "assets")
        if os.path.isdir(cand):
            return cand
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


def app_icon() -> QIcon:
    ico = os.path.join(assets_dir(), "icon.ico")
    png = os.path.join(assets_dir(), "icon.png")
    svg = os.path.join(assets_dir(), "icon.svg")
    if os.path.exists(ico):
        return QIcon(ico)
    if os.path.exists(png):
        return QIcon(png)
    if os.path.exists(svg):
        pm = app_logo_pixmap(128)
        if not pm.isNull():
            return QIcon(pm)
    return QIcon()


def app_logo_pixmap(size: int = 64) -> QPixmap:
    svg = os.path.join(assets_dir(), "icon.svg")
    png = os.path.join(assets_dir(), "icon.png")
    if os.path.exists(svg):
        r = QSvgRenderer(svg)
        if r.isValid():
            pm = QPixmap(size, size)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing, True)
            r.render(p, QRectF(0, 0, size, size))
            p.end()
            return pm
    if os.path.exists(png):
        return QPixmap(png).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm = QPixmap(size, size)
    pm.fill(QColor("#2563EB"))
    return pm


def _canvas(size: int = 20):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    return pm, p


def icon_folder(color: str = "#E2E8F0") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(QColor(color).darker(320))
    path = QPainterPath()
    path.moveTo(2.5, 6.0)
    path.lineTo(8.0, 6.0)
    path.lineTo(10.0, 8.0)
    path.lineTo(17.5, 8.0)
    path.lineTo(17.5, 16.0)
    path.lineTo(2.5, 16.0)
    path.closeSubpath()
    p.drawPath(path)
    p.end()
    return QIcon(pm)


def icon_play(color: str = "#FFFFFF") -> QIcon:
    pm, p = _canvas(20)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    poly = QPolygonF([QPointF(5.5, 3.8), QPointF(16.2, 10.0), QPointF(5.5, 16.2)])
    p.drawPolygon(poly)
    p.end()
    return QIcon(pm)


def icon_stop(color: str = "#FCA5A5") -> QIcon:
    pm, p = _canvas(20)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(4.8, 4.8, 10.4, 10.4), 2.2, 2.2)
    p.end()
    return QIcon(pm)


def icon_sparkle(color: str = "#FDE047") -> QIcon:
    pm, p = _canvas(20)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    path = QPainterPath()
    cx, cy = 10.0, 10.0
    pts = [
        (cx, 2.5), (cx + 2.1, cy - 2.1), (17.5, cy),
        (cx + 2.1, cy + 2.1), (cx, 17.5), (cx - 2.1, cy + 2.1),
        (2.5, cy), (cx - 2.1, cy - 2.1),
    ]
    path.moveTo(*pts[0])
    for x, y in pts[1:]:
        path.lineTo(x, y)
    path.closeSubpath()
    p.drawPath(path)
    p.end()
    return QIcon(pm)


def icon_export(color: str = "#38BDF8") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawLine(QPointF(10.0, 3.2), QPointF(10.0, 12.8))
    p.drawLine(QPointF(6.2, 9.5), QPointF(10.0, 13.2))
    p.drawLine(QPointF(13.8, 9.5), QPointF(10.0, 13.2))
    p.drawLine(QPointF(4.0, 16.2), QPointF(16.0, 16.2))
    p.end()
    return QIcon(pm)


def icon_settings(color: str = "#CBD5E1") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(10.0, 10.0), 3.2, 3.2)
    import math
    for i in range(8):
        ang = i * math.pi / 4.0
        x1 = 10.0 + math.cos(ang) * 5.2
        y1 = 10.0 + math.sin(ang) * 5.2
        x2 = 10.0 + math.cos(ang) * 7.6
        y2 = 10.0 + math.sin(ang) * 7.6
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    p.end()
    return QIcon(pm)


def icon_globe(color: str = "#93C5FD") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(10.0, 10.0), 6.8, 6.8)
    p.drawEllipse(QPointF(10.0, 10.0), 3.2, 6.8)
    p.drawLine(QPointF(3.4, 10.0), QPointF(16.6, 10.0))
    p.end()
    return QIcon(pm)


def icon_sun(color: str = "#F59E0B") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.7, Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(10.0, 10.0), 3.3, 3.3)
    import math
    for i in range(8):
        ang = i * math.pi / 4.0
        p.drawLine(
            QPointF(10.0 + math.cos(ang) * 5.6, 10.0 + math.sin(ang) * 5.6),
            QPointF(10.0 + math.cos(ang) * 7.8, 10.0 + math.sin(ang) * 7.8),
        )
    p.end()
    return QIcon(pm)


def icon_moon(color: str = "#93C5FD") -> QIcon:
    pm, p = _canvas(20)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    outer = QPainterPath()
    outer.addEllipse(QPointF(10.2, 10.0), 6.8, 6.8)
    cut = QPainterPath()
    cut.addEllipse(QPointF(13.2, 7.6), 5.6, 5.6)
    p.drawPath(outer.subtracted(cut))
    p.end()
    return QIcon(pm)


def icon_refresh(color: str = "#3B82F6") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawArc(QRectF(3.5, 3.5, 13.0, 13.0), 30 * 16, 290 * 16)
    p.drawLine(QPointF(15.2, 4.2), QPointF(16.0, 8.0))
    p.drawLine(QPointF(12.2, 7.8), QPointF(16.0, 8.0))
    p.end()
    return QIcon(pm)


def icon_update(color: str = "#10B981") -> QIcon:
    pm, p = _canvas(20)
    pen = QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawEllipse(QPointF(10.0, 10.0), 7.2, 7.2)
    p.drawLine(QPointF(10.0, 13.2), QPointF(10.0, 6.8))
    p.drawLine(QPointF(7.2, 9.6), QPointF(10.0, 6.6))
    p.drawLine(QPointF(12.8, 9.6), QPointF(10.0, 6.6))
    p.end()
    return QIcon(pm)


def pixmap_eye(open_: bool) -> QPixmap:
    from picture2svg.ui.theme import palette
    pal = palette()
    pm = QPixmap(22, 18)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    if open_:
        pen = QPen(QColor(pal["accent"]), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        path = QPainterPath()
        path.moveTo(2.0, 9.0)
        path.quadTo(11.0, 2.2, 20.0, 9.0)
        path.quadTo(11.0, 15.8, 2.0, 9.0)
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(pal["accent_text"]))
        p.drawEllipse(QPointF(11.0, 9.0), 2.7, 2.7)
    else:
        pen = QPen(QColor(pal["text_muted"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        path = QPainterPath()
        path.moveTo(2.5, 9.0)
        path.quadTo(11.0, 14.5, 19.5, 9.0)
        p.drawPath(path)
        p.drawLine(QPointF(4.5, 4.0), QPointF(17.5, 14.0))
    p.end()
    return pm


def pixmap_checkbox(checked: bool) -> QPixmap:
    from picture2svg.ui.theme import palette
    pal = palette()
    pm = QPixmap(18, 18)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    rect = QRectF(1.5, 1.5, 15.0, 15.0)
    if checked:
        p.setPen(QPen(QColor(pal["accent"]), 1.5))
        p.setBrush(QColor(pal["accent"]))
        p.drawRoundedRect(rect, 4.0, 4.0)
        pen = QPen(QColor("#FFFFFF"), 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.drawLine(QPointF(5.0, 9.2), QPointF(8.0, 12.2))
        p.drawLine(QPointF(8.0, 12.2), QPointF(13.2, 6.0))
    else:
        p.setPen(QPen(QColor(pal["border"]), 1.5))
        p.setBrush(QColor(pal["bg_input"]))
        p.drawRoundedRect(rect, 4.0, 4.0)
    p.end()
    return pm
