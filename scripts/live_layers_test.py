# -*- coding: utf-8 -*-
"""Offscreen verification test for live incremental layer panel updates during streaming."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QListWidget  # noqa: E402

from picture2svg.app import DARK_QSS, ensure_system_fonts  # noqa: E402
from picture2svg.ui.main_window import MainWindow  # noqa: E402

app = QApplication(sys.argv)
ensure_system_fonts()
app.setStyle("Fusion")
app.setStyleSheet(DARK_QSS)

win = MainWindow()
win.resize(1280, 780)
win.show()
app.processEvents()

img_path = os.path.join(ROOT, "scripts", "ui_shots", "demo_input.png")
assert os.path.exists(img_path), f"Missing {img_path}"
win.load_image(img_path)

raw = open(os.path.join(ROOT, "docs", "examples", "anime-maid-all.svg"), "r", encoding="utf-8").read()
full = raw[raw.find("<ns0:svg"):].replace("ns0:", "").replace("xmlns:ns0", "xmlns")
full = re.sub(r">\s+<", "><", full)

# 1. Verify QTimer debounce/trailing path works on _on_delta
win.live_doc = None
win.live_text = ""
win.panel.begin_live()
half_text = full[: int(len(full) * 0.45)]
win._on_delta(half_text, 400, 18.0, 512.0)
assert win._live_timer.isActive(), "Live timer should be active after _on_delta"
QTest.qWait(700)
app.processEvents()
assert win.live_doc is not None, "Timer should have triggered _render_live"
assert win.panel.list.count() == len(win.live_doc.layers) and win.panel.list.count() > 0, (
    f"Timer path panel count {win.panel.list.count()} != {len(win.live_doc.layers)}"
)

# 2. Verify monotonic growth, thumbnails, and visibility carry-over across 5%..100%
win.live_doc = None
win.live_text = ""
win.panel.begin_live()
assert win.panel.list.dragDropMode() == QListWidget.NoDragDrop

prev_count = 0
toggled_hidden = False
for step in range(5, 101, 5):
    prefix = full[: int(len(full) * step / 100.0)]
    win._on_delta(prefix, step * 10, 15.0, 500.0)
    win._render_live()
    app.processEvents()
    if win.live_doc is None:
        continue
    cnt = win.panel.list.count()
    assert cnt == len(win.live_doc.layers), f"step {step}%: panel {cnt} != doc {len(win.live_doc.layers)}"
    assert cnt >= prev_count, f"step {step}%: count shrank {cnt} < {prev_count}"
    prev_count = cnt
    if cnt > 0:
        for _item, row in win.panel._live_rows:
            if not row.layer.is_resource:
                pm = row.thumb_label.pixmap()
                assert pm is not None and not pm.isNull(), f"Missing thumb on layer {row.layer.index}"
    if toggled_hidden:
        assert win.live_doc.layers[1].visible is False, f"step {step}%: layer 1 visibility lost!"
        assert win.panel._live_rows[1][1].layer.visible is False
    if not toggled_hidden and step >= 50 and cnt > 1:
        win.panel._on_visibility(win.live_doc.layers[1], False)
        toggled_hidden = True
        assert win.live_doc.layers[1].visible is False

assert toggled_hidden, "Never reached step >= 50 with >1 layers"

# 3. Finalize via _on_infer_done and verify state carry-over + InternalMove restored
win._on_infer_done({"text": full, "tokens": 1000, "elapsed": 10.0, "aborted": False})
app.processEvents()
assert win.doc is not None
assert win.doc.layers[1].visible is False, "Final doc did not inherit hidden state from live panel"
assert win.panel.list.dragDropMode() == QListWidget.InternalMove
assert win.panel.list.count() == len(win.doc.layers)

print(f"[PASS] Live layer panel verified: grew smoothly to {len(win.doc.layers)} layers, thumbnails & visibility preserved.")
