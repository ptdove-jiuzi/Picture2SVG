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


def _raster_geometry(doc, canvas_size: Optional[Tuple[int, int]],
                     crop: Optional[Tuple[float, float, float, float]]) -> Tuple[Tuple[float, float, float, float], int, int]:
    """Compute the SVG viewBox region and proportional pixel dimensions (W, H)."""
    vb = doc.view_box
    region = crop if (crop is not None and crop[2] > 0 and crop[3] > 0) else vb
    rw, rh = float(region[2]), float(region[3])
    if rw <= 0 or rh <= 0:
        region = vb
        rw = float(vb[2]) if vb[2] > 0 else 2048.0
        rh = float(vb[3]) if vb[3] > 0 else 2048.0

    if canvas_size and canvas_size[0] > 0:
        W = int(round(canvas_size[0]))
    else:
        W = int(round(rw))
    W = max(1, min(W, 4096))
    H = max(1, int(round(W * rh / rw)))
    if H > 4096:
        H = 4096
        W = max(1, int(round(H * rw / rh)))
    return region, W, H


# ---------------------------------------------------------------------------
# PNG (composite)
# ---------------------------------------------------------------------------
def export_png(path: str, doc, size: Optional[Tuple[int, int]],
               visible_only: bool = True,
               crop: Optional[Tuple[float, float, float, float]] = None) -> int:
    from picture2svg.svg.render import rasterize
    region, W, H = _raster_geometry(doc, size, crop)
    svg_bytes = doc.serialize(visible_only=visible_only, crop=region)
    img = rasterize(svg_bytes, W, H)
    if img is None:
        raise RuntimeError("SVG 渲染失败")
    ok = img.save(path)
    return os.path.getsize(path) if ok else 0


# ---------------------------------------------------------------------------
# layered PSD
# ---------------------------------------------------------------------------
def _iter_psd_layer_specs(doc, region: Tuple[float, float, float, float],
                          W: int, H: int,
                          progress: Optional[Callable[[str, int, int], None]] = None,
                          only_selected: bool = False) -> Tuple[List[dict], Tuple[int, int]]:
    """Rasterize each visual layer into the cropped canvas, trim to its alpha
    bounds, and produce bottom-first specs for write_psd."""
    from picture2svg.svg.render import rasterize, qimage_to_numpy, trim_alpha

    specs: List[dict] = []
    layers = [l for l in doc.layers if not l.is_resource and (l.export or not only_selected)]
    n = len(layers)
    for i, layer in enumerate(layers):
        svg_bytes = doc.serialize(subset=[layer], crop=region)
        img = rasterize(svg_bytes, W, H)
        if img is None:
            continue
        arr = qimage_to_numpy(img)
        if arr[:, :, 3].max() == 0:
            continue
        cropped, (x0, y0, x1, y1) = trim_alpha(arr)
        if cropped.shape[0] == 0 or cropped.shape[1] == 0:
            continue
        specs.append({
            "name": layer.name,
            "visible": layer.visible,
            "rgba": cropped,
            "left": int(x0),
            "top": int(y0),
        })
        if progress:
            progress(layer.name, i + 1, n)
    return specs, (W, H)


def export_psd(path: str, doc, canvas_size: Optional[Tuple[int, int]] = None,
               only_selected: bool = False,
               progress: Optional[Callable[[str, int, int], None]] = None,
               crop: Optional[Tuple[float, float, float, float]] = None) -> int:
    from picture2svg.export.psd import write_psd
    from picture2svg.svg.render import rasterize, qimage_to_numpy

    region, W, H = _raster_geometry(doc, canvas_size, crop)
    specs, _ = _iter_psd_layer_specs(doc, region, W, H, progress, only_selected)
    if not specs:
        raise RuntimeError("没有可导出的图层")

    comp_img = rasterize(doc.serialize(visible_only=True, crop=region), W, H)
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
