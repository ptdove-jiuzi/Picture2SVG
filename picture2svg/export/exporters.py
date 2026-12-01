# -*- coding: utf-8 -*-
"""Export orchestration: SVG / layered PSD / PNG. Heavy work in QThread."""
import os
import traceback
from typing import Callable, List, Optional, Tuple

import numpy as np


# ---------------------------------------------------------------------------
# SVG
# ---------------------------------------------------------------------------
def export_svg(path: str, doc, subset=None, visible_only: bool = True,
               crop: Optional[Tuple[float, float, float, float]] = None,
               write_names_as_id: bool = True) -> int:
    data = doc.serialize(subset=subset, visible_only=visible_only,
                         crop=crop, write_names_as_id=write_names_as_id)
    with open(path, "wb") as f:
        f.write(data)
    return len(data)


# ---------------------------------------------------------------------------
# PNG (composite)
# ---------------------------------------------------------------------------
def export_png(path: str, doc, size: Tuple[int, int], visible_only: bool = True) -> int:
    from picture2svg.svg.render import rasterize
    from PySide6.QtGui import QImage
    svg_bytes = doc.serialize(visible_only=visible_only)
    img = rasterize(svg_bytes, size[0], size[1])
    if img is None:
        raise RuntimeError("SVG 渲染失败")
    ok = img.save(path)
    return os.path.getsize(path) if ok else 0


# ---------------------------------------------------------------------------
# layered PSD
# ---------------------------------------------------------------------------
def _iter_psd_layer_specs(doc, render_size: Tuple[int, int],
                          progress: Optional[Callable[[str, int, int], None]] = None,
                          only_selected: bool = False) -> Tuple[List[dict], Tuple[int, int]]:
    """Rasterize each layer at canvas scale, trim to its alpha bounds, and
    produce bottom-first specs for write_psd."""
    from picture2svg.svg.render import rasterize, qimage_to_numpy, trim_alpha

    W, H = render_size
    vx, vy, vw, vh = doc.view_box
    sx = W / vw if vw else 1.0
    sy = H / vh if vh else 1.0
    s = min(sx, sy)

    specs: List[dict] = []
    layers = [l for l in doc.layers if (l.export or not only_selected)]
    n = len(layers)
    for i, layer in enumerate(layers):
        svg_bytes = doc.serialize(subset=[layer])
        img = rasterize(svg_bytes, W, H)
        if img is None:
            continue
        arr = qimage_to_numpy(img)
        cropped, (x0, y0, x1, y1) = trim_alpha(arr)
        if cropped.shape[0] == 0 or cropped.shape[1] == 0:
            continue
        # map pixel coords back to canvas coords -> PSD canvas coords
        cx = vx + x0 / s
        cy = vy + y0 / s
        cw = (x1 - x0) / s
        chh = (y1 - y0) / s
        specs.append({
            "name": layer.name,
            "visible": layer.visible,
            "rgba": cropped,
            "left": int(round(cx)),
            "top": int(round(cy)),
            "bbox": (cx, cy, cw, chh),
        })
        if progress:
            progress(layer.name, i + 1, n)
    # PSD wants bottom-most first: SVG paints top-most last -> reverse
    specs.reverse()
    return specs, (W, H)


def export_psd(path: str, doc, canvas_size: Optional[Tuple[int, int]] = None,
               only_selected: bool = False,
               progress: Optional[Callable[[str, int, int], None]] = None) -> int:
    from picture2svg.export.psd import write_psd
    from picture2svg.svg.render import rasterize, qimage_to_numpy

    vx, vy, vw, vh = doc.view_box
    if canvas_size is None:
        # keep SVG units ≈ pixels, cap at 4096
        W = min(int(round(vw)), 4096)
        H = min(int(round(vh)), 4096)
        if W <= 0 or H <= 0:
            W, H = 2048, 2048
    else:
        W, H = canvas_size

    specs, _ = _iter_psd_layer_specs(doc, (W, H), progress, only_selected)
    if not specs:
        raise RuntimeError("没有可导出的图层")

    comp_img = rasterize(doc.serialize(visible_only=True), W, H)
    comp = None
    if comp_img is not None:
        comp = qimage_to_numpy(comp_img)

    return write_psd(path, W, H, specs, composite_rgba=comp)


# ---------------------------------------------------------------------------
def default_export_stem(image_path: str) -> str:
    base = os.path.basename(image_path or "image")
    stem = os.path.splitext(base)[0] or "image"
    return os.path.join(os.path.dirname(image_path) or ".", stem)


def unique_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    i = 1
    while os.path.exists(f"{root} ({i}){ext}"):
        i += 1
    return f"{root} ({i}){ext}"
