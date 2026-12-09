# -*- coding: utf-8 -*-
"""Comprehensive automated functional test suite for Picture2SVG (excluding model inference)."""
import os
import sys
import xml.etree.ElementTree as ET
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import numpy as np  # noqa: E402
import pytoshop  # noqa: E402
from pytoshop.user import nested_layers as nl  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QFont, QKeyEvent, QMouseEvent, QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from picture2svg.app import DARK_QSS, ensure_system_fonts  # noqa: E402
from picture2svg.core.deepseek import DeepSeekClient, layer_meta_from_document  # noqa: E402
from picture2svg.export import exporters  # noqa: E402
from picture2svg.i18n import current_lang, set_lang, tr  # noqa: E402
from picture2svg.settings import SETTINGS, Settings  # noqa: E402
from picture2svg.svg.document import SVGDocument, extract_svg  # noqa: E402
from picture2svg.ui.icons import app_icon  # noqa: E402
from picture2svg.ui.main_window import MainWindow  # noqa: E402
from picture2svg.ui.model_wizard import ModelWizard  # noqa: E402
from picture2svg.ui.settings_dialog import SettingsDialog  # noqa: E402

app = QApplication(sys.argv)
ensure_system_fonts()
app.setStyle("Fusion")
app.setStyleSheet(DARK_QSS)
app.setWindowIcon(app_icon())
f = QFont("Segoe UI", 10)
f.setFamilies(["Segoe UI", "Microsoft YaHei UI"])
app.setFont(f)

out_dir = os.path.join(ROOT, "scripts", "ui_shots")
os.makedirs(out_dir, exist_ok=True)

# Backup user settings so we restore them cleanly at the end
orig_settings_copy = dict(SETTINGS)

print("==========================================================")
print("1. TESTING SETTINGS DIALOG (4 TABS, LIVE I18N, PERSISTENCE)")
print("==========================================================")
set_lang("en")
dlg = SettingsDialog(SETTINGS)
dlg.show()
app.processEvents()

assert dlg.windowTitle() == "Settings — Picture2SVG", dlg.windowTitle()
assert dlg.tabs.count() == 6
assert dlg.tabs.tabText(0) == "Inference && Language"
assert dlg.tabs.tabText(1) == "Runtime Environment"
assert dlg.tabs.tabText(2) == "Model Directory"
assert dlg.tabs.tabText(3) == "DeepSeek API"
assert dlg.tabs.tabText(4) == "Diagnostics"
assert dlg.tabs.tabText(5) == "Updates && About"

# Grab screenshots of each Settings tab in English
for idx, tname in enumerate(["general", "runtime", "model", "api", "diag", "about"]):
    dlg.tabs.setCurrentIndex(idx)
    app.processEvents()
    dlg.grab().save(os.path.join(out_dir, f"settings_en_{tname}.png"))

# Test live language switching inside SettingsDialog (en -> zh)
dlg.tabs.setCurrentIndex(0)
dlg.lang_combo.setCurrentIndex(1)  # "zh"
app.processEvents()
assert current_lang() == "zh"
assert dlg.windowTitle() == "设置 — Picture2SVG", dlg.windowTitle()
assert dlg.tabs.tabText(0) == "推理与语言"
assert dlg.tabs.tabText(1) == "运行环境 (PyTorch)"
assert dlg.tabs.tabText(2) == "模型目录"
assert dlg.tabs.tabText(3) == "DeepSeek API"
assert dlg.tabs.tabText(4) == "故障诊断"
assert dlg.tabs.tabText(5) == "更新与关于"
dlg.grab().save(os.path.join(out_dir, "settings_zh_general.png"))

# Switch back to English in dialog
dlg.lang_combo.setCurrentIndex(0)  # "en"
app.processEvents()
assert current_lang() == "en"
assert dlg.windowTitle() == "Settings — Picture2SVG"

# Modify inference & API settings and test accept() persistence
dlg.device_combo.setCurrentIndex(dlg.device_combo.findData("cpu"))
dlg.prec_combo.setCurrentIndex(dlg.prec_combo.findData("mmap"))
dlg.res_combo.setCurrentIndex(dlg.res_combo.findData("1280"))
dlg.tokens_spin.setValue(16384)
dlg.temp_spin.setValue(0.35)
dlg.threads_spin.setValue(8)
dlg.idle_spin.setValue(20)
dlg.base_edit.setText("https://api.deepseek.com")
dlg.key_edit.setText("sk-test-dummy-key-12345")
dlg.model_combo.setCurrentText("DeepSeek-V4.1-flash")
dlg.runtime_widget.prof_combo.setCurrentIndex(dlg.runtime_widget.prof_combo.findData("cpu"))   # CPU profile
dlg.runtime_widget.pypi_combo.setCurrentIndex(0)   # official PyPI
dlg.accept()

reloaded = Settings()
assert reloaded["language"] == "en"
assert reloaded["device"] == "cpu"
assert reloaded["precision"] == "mmap"
assert reloaded["resolution"] == "1280"
assert reloaded["max_new_tokens"] == 16384
assert abs(reloaded["temperature"] - 0.35) < 1e-6
assert reloaded["cpu_threads"] == 8
assert reloaded["idle_unload_min"] == 20
assert reloaded["api_key"] == "sk-test-dummy-key-12345"
assert reloaded["api_model"] == "DeepSeek-V4.1-flash"
assert reloaded["runtime_profile"] == "cpu"
assert reloaded["use_pypi_mirror"] is False
from picture2svg.core.env_manager import resolve_python_exe, detect_host_gpu
assert resolve_python_exe(reloaded["runtime_dir"]), "runtime python.exe must resolve"
_host = detect_host_gpu()
print(f"  [host] gpu={_host['gpu_name']!r} has_nvidia={_host['has_nvidia']} "
      f"recommended={_host['recommended_profile']}")
print("  [PASS] SettingsDialog 4 tabs, live en<->zh retranslation, and JSON persistence verified.")

print("\n==========================================================")
print("2. TESTING MODEL WIZARD & MODEL DIRECTORY VALIDATOR")
print("==========================================================")
wiz = ModelWizard(SETTINGS)
wiz.show()
app.processEvents()
assert "Welcome to Picture2SVG" in wiz.windowTitle()
wiz.grab().save(os.path.join(out_dir, "wizard_en.png"))
wiz.close()

from picture2svg.core.model_manager import validate_model_dir, missing_bytes
ok, missing = validate_model_dir(SETTINGS["model_dir"])
assert ok and missing == [], f"Expected valid model dir, got {ok} {missing}"
assert missing_bytes(SETTINGS["model_dir"]) == 0
ok_bad, missing_bad = validate_model_dir(os.path.join(out_dir, "nonexistent_dir"))
assert not ok_bad and len(missing_bad) == 13
print("  [PASS] ModelWizard UI & model directory validator verified.")

print("\n==========================================================")
print("3. TESTING MAIN WINDOW, COMPARE VIEW (5 MODES + A/B + INPUT)")
print("==========================================================")
win = MainWindow()
win.resize(1340, 820)
win.show()
app.processEvents()

# Prepare test image & multi-layer SVG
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
  <g id="text" font-size="28">
    <text x="110" y="835" fill="#0f172a" font-family="Segoe UI, Arial">Hello Picture2SVG</text>
  </g>
</svg>"""

win.load_image(test_img_path)
svg_str, is_complete = extract_svg(sample_svg)
assert svg_str and is_complete
win.doc = SVGDocument(svg_str, is_complete, sample_svg)
win.panel.set_document(win.doc)
win.panel.refresh_thumbnails()
win.refresh_composite()
win._update_start_state()
app.processEvents()

assert len(win.doc.layers) == 6

# Test all 5 compare modes via segmented buttons
for m in ("split", "side", "fade", "diff", "toggle"):
    win.mode_buttons[m].click()
    app.processEvents()
    assert win.view.mode() == m, f"Expected mode {m}, got {win.view.mode()}"

# Test Side A / Side B source combinations
win._select_mode("split")
win.side_a_combo.setCurrentIndex(1)  # SVG on Side A
win.side_b_combo.setCurrentIndex(1)  # Original on Side B
app.processEvents()
assert win.view._side_a == "svg" and win.view._side_b == "orig"
win.side_a_combo.setCurrentIndex(0)  # Restore Original on Side A
win.side_b_combo.setCurrentIndex(0)  # Restore SVG on Side B
app.processEvents()

# Test keyboard divider nudging (Left / Right / Shift+Left)
d0 = win.view._divider
win.view.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Right, Qt.NoModifier))
assert abs(win.view._divider - (d0 + 0.01)) < 1e-6
win.view.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Left, Qt.ShiftModifier))
assert abs(win.view._divider - (d0 + 0.01 - 0.05)) < 1e-6

# Test Space hold in toggle mode
win._select_mode("toggle")
assert not win.view._hold
win.view.keyPressEvent(QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Space, Qt.NoModifier))
assert win.view._hold
win.view.keyReleaseEvent(QKeyEvent(QKeyEvent.KeyRelease, Qt.Key_Space, Qt.NoModifier))
assert not win.view._hold

# Test 1:1 zoom and Fit View (F)
win._select_mode("split")
win.btn_100.click()
app.processEvents()
assert win.view._zoom != 1.0
win.fit_btn.click()
app.processEvents()
assert win.view._zoom == 1.0 and win.view._pan == QPointF(0.0, 0.0)
print("  [PASS] CompareView 5 modes, Side A/B combos, divider keys, space toggle, 1:1 & Fit verified.")

print("\n==========================================================")
print("4. TESTING LAYER PANEL (VISIBILITY, SOLO, RENAME, REORDER)")
print("==========================================================")
# 4a. Hide All / Show All
win.panel.btn_all_off.click()
app.processEvents()
assert all(not l.visible for l in win.doc.layers)

win.panel.btn_all_on.click()
app.processEvents()
assert all(l.visible for l in win.doc.layers)

# 4b. Solo a single layer (Alt+Click Eye equivalent)
target_layer = win.doc.layers[2]  # 003 · Ellipse
win.panel._on_solo(target_layer)
app.processEvents()
assert target_layer.visible
assert sum(1 for l in win.doc.layers if l.visible) == 1
# Restore all visible
win.panel.btn_all_on.click()
app.processEvents()

# 4c. Check All / Uncheck All for export
win.panel.btn_sel_none.click()
app.processEvents()
assert all(not l.export for l in win.doc.layers)
win.panel.btn_sel_all.click()
app.processEvents()
assert all(l.export for l in win.doc.layers)

# 4d. Inline double-click rename & custom_named persistence across language switches
row_widget = win.panel._rows[target_layer.uid][1]
row_widget._start_edit()
assert row_widget._editing
row_widget._edit.setText("Hero Crimson Circle")
row_widget._commit_edit()
app.processEvents()
assert target_layer.name == "Hero Crimson Circle"
assert target_layer.custom_named

# Switch language en -> zh -> en: custom_named layer must keep its custom name, while default layers translate!
win.btn_lang.click()  # en -> zh
app.processEvents()
assert current_lang() == "zh"
assert win.doc.layers[0].name == "001 · 背景", win.doc.layers[0].name
assert target_layer.name == "Hero Crimson Circle", target_layer.name
win.btn_lang.click()  # zh -> en
app.processEvents()
assert current_lang() == "en"
assert win.doc.layers[0].name == "001 · Background", win.doc.layers[0].name
assert target_layer.name == "Hero Crimson Circle"

# 4e. Layer move up / move down & XML order verification
first_uid = win.doc.layers[0].uid
second_uid = win.doc.layers[1].uid
win.panel.move_layer(win.doc.layers[1], -1)  # move layer 1 above layer 0
app.processEvents()
assert win.doc.layers[0].uid == second_uid
assert win.doc.layers[1].uid == first_uid
assert id(list(win.doc.root)[0]) == second_uid
# Move back
win.panel.move_layer(win.doc.layers[0], +1)
app.processEvents()
assert win.doc.layers[0].uid == first_uid
print("  [PASS] LayerPanel visibility, Solo, Check/Uncheck, Inline Rename, Bilingual sync & Reorder verified.")

print("\n==========================================================")
print("5. TESTING DEEPSEEK AI NAMING & GROUPING PIPELINE")
print("==========================================================")
meta = layer_meta_from_document(win.doc)
assert len(meta) == 6
assert meta[1]["colors"] == ["#2563eb"]
assert meta[5]["text"] == "Hello Picture2SVG"

mock_ai_response = {
    "layers": [
        {"index": 0, "name": "Canvas Backdrop", "group": "Background", "tag": "bg"},
        {"index": 1, "name": "Primary Blue Card", "group": "Shapes", "tag": "rect"},
        {"index": 2, "name": "Crimson Sun Disc", "group": "Shapes", "tag": "circle"},
        {"index": 3, "name": "Emerald Peak", "group": "Shapes", "tag": "poly"},
        {"index": 4, "name": "Amber Accent Box", "group": "Shapes", "tag": "rect"},
        {"index": 5, "name": "Headline Typography", "group": "Typography", "tag": "text"},
    ]
}
win._ai_done(mock_ai_response)
app.processEvents()
assert win.doc.layers[1].name == "Primary Blue Card"
assert win.doc.layers[1].group == "Shapes"
assert win.doc.layers[5].name == "Headline Typography"
assert win.doc.layers[5].group == "Typography"
assert "AI Naming Complete" in win.status_label.text()
print("  [PASS] DeepSeek AI naming & grouping pipeline verified.")

print("\n==========================================================")
print("6. TESTING ALL 6 EXPORT MODES + PSD READ-BACK VERIFICATION")
print("==========================================================")
# Uncheck layer 4 so we can test "Checked Only" vs "All Layers"
win.doc.layers[4].export = False
# Hide layer 3 so we can test "Visible Layers" vs "All Layers"
win.doc.layers[3].visible = False

crop = win._content_crop(win.doc)

# 6a. SVG (Visible Only) -> should have 5 layers (all except hidden layer 3)
p_svg_vis = os.path.join(out_dir, "test_vis.svg")
exporters.export_svg(p_svg_vis, win.doc, visible_only=True, crop=crop)
root_vis = ET.parse(p_svg_vis).getroot()
assert len(list(root_vis)) == 5, f"Expected 5 visible layers, got {len(list(root_vis))}"

# 6b. SVG (Checked Only) -> should have 5 layers (all except unchecked layer 4)
p_svg_sel = os.path.join(out_dir, "test_sel.svg")
checked_subset = [l for l in win.doc.layers if l.export]
exporters.export_svg(p_svg_sel, win.doc, subset=checked_subset, visible_only=False, crop=crop)
root_sel = ET.parse(p_svg_sel).getroot()
assert len(list(root_sel)) == 5

# 6c. SVG (All Layers) -> should have all 6 layers
p_svg_all = os.path.join(out_dir, "test_all.svg")
exporters.export_svg(p_svg_all, win.doc, visible_only=False, crop=crop)
root_all = ET.parse(p_svg_all).getroot()
assert len(list(root_all)) == 6

# 6d. PNG Composite
_, exp_w, exp_h = exporters._raster_geometry(win.doc, (800, 600), crop)
p_png = os.path.join(out_dir, "test_comp.png")
sz_png = exporters.export_png(p_png, win.doc, (800, 600), visible_only=True, crop=crop)
assert sz_png > 2000 and Image.open(p_png).size == (exp_w, exp_h)

# 6e. Layered PSD (All 6 layers) + read-back verification with pytoshop
p_psd_all = os.path.join(out_dir, "test_all.psd")
sz_psd_all = exporters.export_psd(p_psd_all, win.doc, (800, 600), only_selected=False, crop=crop)
with open(p_psd_all, "rb") as f_psd:
    psd_back = pytoshop.core.PsdFile.read(f_psd)
nested_all = nl.psd_to_nested_layers(psd_back)
assert len(nested_all) == 6, f"Expected 6 PSD layers, got {len(nested_all)}"
assert psd_back.width == exp_w and psd_back.height == exp_h

# 6f. Layered PSD (Checked Only -> 5 layers)
p_psd_sel = os.path.join(out_dir, "test_sel.psd")
sz_psd_sel = exporters.export_psd(p_psd_sel, win.doc, (800, 600), only_selected=True, crop=crop)
with open(p_psd_sel, "rb") as f_psd:
    psd_sel_back = pytoshop.core.PsdFile.read(f_psd)
nested_sel = nl.psd_to_nested_layers(psd_sel_back)
assert len(nested_sel) == 5, f"Expected 5 checked PSD layers, got {len(nested_sel)}"
print("  [PASS] All 6 export modes (SVG visible/checked/all, PSD all/checked with read-back, PNG) verified.")

# Restore original user settings
SETTINGS.clear()
SETTINGS.update(orig_settings_copy)
SETTINGS["language"] = "en"
SETTINGS.save()

from picture2svg.ui.download_bus import ENV_SCANNER, UPDATE_MANAGER  # noqa: E402
if dlg.runtime_widget._probe_thread and dlg.runtime_widget._probe_thread.isRunning():
    dlg.runtime_widget._probe_thread.wait(10000)
if ENV_SCANNER._thread and ENV_SCANNER._thread.isRunning():
    ENV_SCANNER._thread.wait(15000)
UPDATE_MANAGER.wait_all(10000)
dlg.close()
wiz.close()
win.close()
app.processEvents()

print("\n==========================================================")
print("ALL 6 FUNCTIONAL SUITES PASSED 100% WITHOUT ERRORS!")
print("==========================================================")
