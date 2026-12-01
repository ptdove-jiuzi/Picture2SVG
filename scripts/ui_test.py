# -*- coding: utf-8 -*-
"""Offscreen UI + export integration test (no model needed).

Feeds the REAL model output (scripts/smoke_input.svg) through:
document parsing -> layer panel -> compare view -> SVG/PNG/PSD export.
Saves screenshots for review.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv)

from picture2svg.ui.main_window import MainWindow  # noqa: E402
from picture2svg.svg.document import SVGDocument, extract_svg  # noqa: E402

win = MainWindow()
win.resize(1280, 800)
win.show()

# 1. load the original test image
img = os.path.join(ROOT, "scripts", "smoke_input.png")
win.load_image(img)
assert win.image_pixmap is not None, "image load failed"
print("[1] image loaded:", win.image_w, "x", win.image_h)

# 2. inject the real model output as if inference had finished
svg_text = open(os.path.join(ROOT, "scripts", "smoke_input.svg"),
                encoding="utf-8").read()
svg, complete = extract_svg(svg_text)
assert svg and complete, "extract failed on complete svg"
win.doc = SVGDocument(svg, complete, svg_text)
win.panel.set_document(win.doc)
win._refresh_live_layers_done()
win.refresh_composite()
app.processEvents()
print("[2] layers:", len(win.doc.layers),
      [l.name for l in win.doc.layers])

# 3. thumbnails
win.panel.refresh_thumbnails()
app.processEvents()
print("[3] thumbnails refreshed")

# 4. toggle visibility of layer 2 -> composite must update
layer2 = win.doc.layers[2]
win.panel._on_visibility(layer2, False)
app.processEvents()
win.panel._on_visibility(layer2, True)
app.processEvents()
print("[4] visibility toggles OK")

# 5. screenshots of each compare mode
out_dir = os.path.join(ROOT, "scripts", "ui_shots")
os.makedirs(out_dir, exist_ok=True)
for mode in ("split", "side", "fade", "diff", "toggle"):
    win.mode_combo.setCurrentIndex(
        [i for i in range(win.mode_combo.count())
         if win.mode_combo.itemData(i) == mode][0])
    app.processEvents()
    pm = win.grab()
    pm.save(os.path.join(out_dir, f"mode_{mode}.png"))
print("[5] screenshots saved to", out_dir)

# 6. exports (SVG / PNG / PSD) with the real document
from picture2svg.export import exporters  # noqa: E402

crop = win._content_crop(win.doc)
svg_path = os.path.join(out_dir, "export.svg")
n = exporters.export_svg(svg_path, win.doc, visible_only=True, crop=crop)
print("[6a] svg export:", n, "bytes ->", svg_path)

png_path = os.path.join(out_dir, "export.png")
n = exporters.export_png(png_path, win.doc, (800, 600))
print("[6b] png export:", n, "bytes")

psd_path = os.path.join(out_dir, "export.psd")
n = exporters.export_psd(psd_path, win.doc, (800, 600),
                         progress=lambda name, i, t: None)
print("[6c] psd export:", n, "bytes,", len(win.doc.layers), "layers")

# 7. partial SVG auto-close (simulating a stop mid-generation)
half = svg_text[: int(len(svg_text) * 0.55)]
part_svg, complete_flag = extract_svg(half)
assert part_svg, "auto-close failed"
part_doc = SVGDocument(part_svg, complete_flag, half)
print("[7] partial auto-close OK: complete =", complete_flag,
      "layers:", len(part_doc.layers))
pm2 = exporters.export_png(os.path.join(out_dir, "partial.png"),
                           part_doc, (400, 300))
print("[7b] partial render:", pm2, "bytes")

# 8. rename + reorder through the panel API
win.doc.layers[1].name = "测试重命名层"
order = list(win.doc.layers)
order[0], order[1] = order[1], order[0]
win.panel.reorder_to(order)
app.processEvents()
print("[8] rename+reorder OK, first layer now:", win.doc.layers[0].name)

print("\nALL UI TESTS PASSED")
