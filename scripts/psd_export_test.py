# -*- coding: utf-8 -*-
"""Verification suite for PSD & PNG export alignment, layer order, <defs>, and Unicode names."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

import numpy as np  # noqa: E402
from psd_tools import PSDImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from picture2svg.export import exporters  # noqa: E402
from picture2svg.svg.document import SVGDocument, extract_svg  # noqa: E402
from picture2svg.svg.render import qimage_to_numpy, rasterize, trim_alpha  # noqa: E402

app = QApplication(sys.argv)
out_dir = os.path.join(ROOT, "scripts", "ui_shots")
os.makedirs(out_dir, exist_ok=True)


def _load_example_as_model_output(rel_path: str) -> SVGDocument:
    path = os.path.join(ROOT, rel_path)
    raw = open(path, "r", encoding="utf-8").read()
    # Normalize v0.9.1 ns0: prefix from older example exports so extract_svg matches
    raw = raw.replace("ns0:", "").replace("xmlns:ns0", "xmlns")
    svg, ok = extract_svg(raw)
    assert svg and ok, f"Failed to parse {rel_path}"
    return SVGDocument(svg, ok, raw)


def _verify_psd(doc: SVGDocument, crop, canvas_w: int, out_psd: str, tag: str):
    region, exp_w, exp_h = exporters._raster_geometry(doc, (canvas_w, 0), crop)
    exporters.export_psd(out_psd, doc, (canvas_w, 0), only_selected=False, crop=crop)

    psd = PSDImage.open(out_psd)
    assert psd.width == exp_w and psd.height == exp_h, (
        f"[{tag}] PSD size {psd.width}x{psd.height} != expected {exp_w}x{exp_h}"
    )

    psd_layers = list(psd)
    expected_layers = []
    for l in doc.layers:
        if l.is_resource:
            continue
        img = rasterize(doc.serialize(subset=[l], crop=region), exp_w, exp_h)
        if img is None:
            continue
        arr = qimage_to_numpy(img)
        if arr[:, :, 3].max() == 0:
            continue
        _, bbox = trim_alpha(arr)
        expected_layers.append((l, bbox))

    assert len(psd_layers) == len(expected_layers), (
        f"[{tag}] Layer count {len(psd_layers)} != {len(expected_layers)}"
    )

    # Bottom-most layer in list(psd) must be the first visual SVG layer (background)
    assert psd_layers[0].name.rstrip("\x00") == expected_layers[0][0].name, (
        f"[{tag}] Bottom layer {psd_layers[0].name!r} != {expected_layers[0][0].name!r}"
    )
    assert psd_layers[-1].name.rstrip("\x00") == expected_layers[-1][0].name, (
        f"[{tag}] Top layer {psd_layers[-1].name!r} != {expected_layers[-1][0].name!r}"
    )

    # Check exact placement (left, top, width, height) for every layer
    for pl, (sl, (x0, y0, x1, y1)) in zip(psd_layers, expected_layers):
        ew, eh = x1 - x0, y1 - y0
        assert abs(pl.left - x0) <= 1 and abs(pl.top - y0) <= 1, (
            f"[{tag}] Layer {pl.name!r} offset ({pl.left},{pl.top}) != ({x0},{y0})"
        )
        assert abs(pl.width - ew) <= 1 and abs(pl.height - eh) <= 1, (
            f"[{tag}] Layer {pl.name!r} size {pl.width}x{pl.height} != {ew}x{eh}"
        )

    # Composite layers in psd-tools (force=True re-composites from layers, ignoring pre-baked image_data)
    psd_comp = np.array(psd.composite(force=True).convert("RGB"), dtype=np.float32)
    qt_img = rasterize(doc.serialize(visible_only=True, crop=region), exp_w, exp_h)
    qt_rgba = qimage_to_numpy(qt_img)
    # Composite Qt straight RGBA over white background to match PSD RGB composite
    a = qt_rgba[:, :, 3:4].astype(np.float32) / 255.0
    qt_rgb = qt_rgba[:, :, :3].astype(np.float32) * a + 255.0 * (1.0 - a)

    mae = float(np.mean(np.abs(psd_comp - qt_rgb)))
    print(f"  [{tag}] {exp_w}x{exp_h}, {len(psd_layers)} layers, bottom={psd_layers[0].name!r}, MAE={mae:.2f}/255")
    assert mae < 4.0, f"[{tag}] Composite MAE {mae:.2f}/255 >= 4.0!"


# Case A: golden-retriever-all.svg (square 1024x1024 with <defs> gradients)
doc_a = _load_example_as_model_output(os.path.join("docs", "examples", "golden-retriever-all.svg"))
# Rename first visual layer to Chinese to verify UnicodeLayerName preservation
first_vis = next(l for l in doc_a.layers if not l.is_resource)
first_vis.name = "背景天空_测试层"
_verify_psd(doc_a, None, 1200, os.path.join(out_dir, "verify_case_a.psd"), "CaseA-GoldenRetriever")

# Case B: ai-park-bench-all.svg — simulate raw 1024x1024 model output for a 1500x1000 photo
doc_b_orig = _load_example_as_model_output(os.path.join("docs", "examples", "ai-park-bench-all.svg"))
# Reset root viewBox to 0 0 1024 1024 like raw model output before export crop
doc_b_orig.root.set("viewBox", "0 0 1024 1024")
doc_b_orig.root.set("width", "1024")
doc_b_orig.root.set("height", "1024")
crop_b = doc_b_orig.content_rect(1500, 1000)
_verify_psd(doc_b_orig, crop_b, 1200, os.path.join(out_dir, "verify_case_b.psd"), "CaseB-ParkBench-Crop")

# Also test PNG export uses crop geometry proportionally
png_b = os.path.join(out_dir, "verify_case_b.png")
exporters.export_png(png_b, doc_b_orig, (1200, 9999), visible_only=True, crop=crop_b)
from PIL import Image  # noqa: E402
with Image.open(png_b) as im:
    assert im.size == (1200, 800), f"Expected 1200x800 PNG, got {im.size}"

print("[PASS] PSD & PNG export verification passed!")
