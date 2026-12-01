# -*- coding: utf-8 -*-
"""Offscreen UI + bilingual + export integration test."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from picture2svg.app import DARK_QSS, ensure_system_fonts  # noqa: E402
from picture2svg.i18n import set_lang  # noqa: E402
from picture2svg.settings import SETTINGS  # noqa: E402
from picture2svg.svg.document import SVGDocument, extract_svg  # noqa: E402
from picture2svg.ui.icons import app_icon  # noqa: E402
from picture2svg.ui.main_window import MainWindow  # noqa: E402

app = QApplication(sys.argv)
ensure_system_fonts()
app.setStyle("Fusion")
app.setStyleSheet(DARK_QSS)
app.setWindowIcon(app_icon())
f = QFont("Segoe UI", 10)
f.setFamilies(["Segoe UI", "Microsoft YaHei UI"])
app.setFont(f)

# Ensure default language is English ("en")
set_lang("en")
SETTINGS["window_geometry"] = None

out_dir = os.path.join(ROOT, "scripts", "ui_shots")
os.makedirs(out_dir, exist_ok=True)

win = MainWindow()
win.resize(1340, 820)
win.show()
app.processEvents()

# 0. Grab empty dropzone state in English
win.grab().save(os.path.join(out_dir, "ui_empty_en.png"))
print("[0] saved ui_empty_en.png")

# 1. Create a rich test raster image & matching multi-layer SVG
test_img_path = os.path.join(out_dir, "demo_input.png")
im = Image.new("RGB", (800, 600), (248, 250, 252))
d = ImageDraw.Draw(im)
d.rectangle([70, 70, 370, 260], fill=(37, 99, 235))
d.ellipse([420, 95, 710, 310], fill=(225, 29, 72))
d.polygon([(220, 340), (420, 340), (320, 510)], fill=(16, 185, 129))
d.rectangle([470, 360, 700, 500], fill=(245, 158, 11))
im.save(test_img_path)

sample_svg = """<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">
  <g id="background">
    <path fill="#f8fafc" d="M0 128H1024V896H0Z"/>
  </g>
  <g id="rectangle">
    <path fill="#2563eb" d="M90 218H474V461H90Z"/>
  </g>
  <g id="ellipse">
    <path fill="#e11d48" d="M909 426C909 502 826 563 723 563 620 563 538 502 538 426 538 350 620 289 723 289 826 289 909 350 909 426Z"/>
  </g>
  <g id="downward-triangle">
    <path fill="#10b981" d="M282 563H538L410 781Z"/>
  </g>
  <g id="star">
    <path fill="#f59e0b" d="M602 589H896V768H602Z"/>
  </g>
</svg>"""

win.load_image(test_img_path)
svg, complete = extract_svg(sample_svg)
win.doc = SVGDocument(svg, complete, sample_svg)
win.panel.set_document(win.doc)
win.panel.refresh_thumbnails()
win.refresh_composite()
win.status_label.setText("Complete · 5 layers · 235 tokens · 65s")
win.device_label.setText("CPU · 410 MB")
win.ram_label.setText("RAM 6450 MB")
win.ram_label.setVisible(True)
app.processEvents()

# 2. Grab English Split view (default)
win.grab().save(os.path.join(out_dir, "mode_split.png"))
win.grab().save(os.path.join(out_dir, "ui_en_split.png"))
print("[1] saved ui_en_split.png (English default)")

# 3. Switch live to Simplified Chinese ("zh") and grab
set_lang("zh")
win.status_label.setText("拆分完成 · 5 个图层 · 235 tokens · 用时 65s")
app.processEvents()
win.grab().save(os.path.join(out_dir, "ui_zh_split.png"))
print("[2] saved ui_zh_split.png (Simplified Chinese)")

# Restore default language to English ("en")
set_lang("en")
app.processEvents()

# 4. Verify exports still pass
from picture2svg.export import exporters  # noqa: E402
crop = win._content_crop(win.doc)
exporters.export_svg(os.path.join(out_dir, "export.svg"), win.doc, visible_only=True, crop=crop)
exporters.export_png(os.path.join(out_dir, "export.png"), win.doc, (800, 600))
exporters.export_psd(os.path.join(out_dir, "export.psd"), win.doc, (800, 600))
print("[3] SVG / PNG / PSD exports verified OK")
