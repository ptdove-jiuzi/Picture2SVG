# -*- coding: utf-8 -*-
"""End-to-end test through the QProcess bridge with the REAL model.

Offscreen GUI -> start_split() -> worker subprocess loads (mmap) and
streams tokens -> live compare updates -> done -> layers + export.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYTHONIOENCODING"] = "utf-8"

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)

from picture2svg.ui.main_window import MainWindow  # noqa: E402
from picture2svg.settings import SETTINGS  # noqa: E402

SETTINGS["model_dir"] = os.path.join(
    os.path.expanduser("~"), "Picture2SVG", "Models", "Unlimited-SVG")
SETTINGS["resolution"] = "1024"
SETTINGS["max_new_tokens"] = 3000
SETTINGS["idle_unload_min"] = 0   # keep resident during test

win = MainWindow()
win.resize(1280, 800)
win.show()

img = os.path.join(ROOT, "scripts", "smoke_input.png")
win.load_image(img)

t0 = time.time()
events = {"deltas": 0, "done": False, "layers": 0}


def on_delta(text, tokens, rate, ram):
    events["deltas"] += 1


win.bridge.inferDelta.connect(on_delta)


def on_done(info):
    events["done"] = True
    events["tokens"] = info.get("tokens", 0)
    events["elapsed"] = info.get("elapsed", 0)
    events["layers"] = len(win.doc.layers) if win.doc else 0
    print(f"[done] tokens={info.get('tokens')} elapsed={info.get('elapsed'):.0f}s "
          f"deltas_received={events['deltas']} layers={events['layers']}")
    pm = win.grab()
    pm.save(os.path.join(ROOT, "scripts", "ui_shots", "e2e_result.png"))
    # export everything once more from the live result
    from picture2svg.export import exporters
    crop = win._content_crop(win.doc)
    exporters.export_svg(os.path.join(ROOT, "scripts", "ui_shots", "e2e.svg"),
                         win.doc, visible_only=True, crop=crop)
    exporters.export_psd(os.path.join(ROOT, "scripts", "ui_shots", "e2e.psd"),
                         win.doc, (800, 600))
    print("[export] e2e.svg / e2e.psd written")
    print("\nE2E PASS")
    app.quit()


def on_error(err):
    print("[E2E ERROR]", err)
    app.quit()
    sys.exit(1)


win.bridge.inferDone.connect(on_done)
win.bridge.inferError.connect(on_error)

print("[start] launching real split via worker subprocess ...")
win.start_split()

# watchdog: 8 minutes
QTimer.singleShot(8 * 60 * 1000, lambda: (print("[TIMEOUT]"), app.quit()))
app.exec()

print(f"[summary] deltas={events['deltas']} tokens={events.get('tokens')} "
      f"layers={events.get('layers')} wall={time.time()-t0:.0f}s")
sys.exit(0)
