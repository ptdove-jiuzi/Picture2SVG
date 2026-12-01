# -*- coding: utf-8 -*-
"""Rasterize SVG strings/layers via Qt's QSvgRenderer (no cairo/resvg needed).

Runs in the GUI process. Straight-alpha RGBA output as numpy arrays.
"""
from typing import Optional, Tuple

import numpy as np
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


def rasterize(svg_bytes: bytes, out_w: int, out_h: int) -> Optional[QImage]:
    if not svg_bytes:
        return None
    r = QSvgRenderer(QByteArray(svg_bytes))
    if not r.isValid():
        return None
    img = QImage(int(out_w), int(out_h), QImage.Format_RGBA8888)
    if img.isNull():
        return None
    img.fill(Qt.transparent)
    p = QPainter(img)
    try:
        r.render(p, QRectF(0.0, 0.0, float(out_w), float(out_h)))
    finally:
        p.end()
    return img


def qimage_to_numpy(img: QImage) -> np.ndarray:
    h, w = img.height(), img.width()
    bpl = img.bytesPerLine()
    try:
        buf = img.constBits().tobytes()
    except Exception:
        buf = bytes(img.constBits())
    arr = np.frombuffer(buf, dtype=np.uint8, count=bpl * h)
    arr = arr.reshape(h, bpl)
    if bpl != w * 4:
        arr = arr[:, : w * 4]
    return np.ascontiguousarray(arr.reshape(h, w, 4))  # straight RGBA


def trim_alpha(arr: np.ndarray, threshold: int = 0) -> Tuple[np.ndarray, Tuple[int, int, int, int]]:
    """Crop to the non-transparent region. Returns (cropped, (x0, y0, x1, y1))."""
    if arr.shape[2] == 4:
        alpha = arr[:, :, 3]
    else:
        alpha = arr.max(axis=2)
    ys, xs = np.where(alpha > threshold)
    if len(xs) == 0:
        return arr, (0, 0, arr.shape[1], arr.shape[0])
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    return arr[y0:y1, x0:x1], (x0, y0, x1, y1)


def render_numpy(svg_bytes: bytes, out_w: int, out_h: int) -> Optional[np.ndarray]:
    img = rasterize(svg_bytes, out_w, out_h)
    return None if img is None else qimage_to_numpy(img)


def render_pixmap(svg_bytes: bytes, out_w: int, out_h: int) -> Optional[QPixmap]:
    img = rasterize(svg_bytes, out_w, out_h)
    return None if img is None else QPixmap.fromImage(img)
