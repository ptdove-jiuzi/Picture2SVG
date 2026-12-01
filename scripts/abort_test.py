# -*- coding: utf-8 -*-
"""Verify the Stop button: abort must interrupt an in-flight generation quickly
and keep the partial SVG."""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["PYTHONIOENCODING"] = "utf-8"

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from picture2svg.settings import SETTINGS  # noqa: E402
from picture2svg.svg.document import extract_svg  # noqa: E402

SETTINGS["runtime_dir"] = os.path.join(os.path.dirname(ROOT), ".venv")
SETTINGS["model_dir"] = os.path.join(
    os.path.expanduser("~"), "Picture2SVG", "Models", "Unlimited-SVG")
SETTINGS["idle_unload_min"] = 0

app = QApplication(sys.argv)
from picture2svg.ui.inference_bridge import InferenceBridge  # noqa: E402

bridge = InferenceBridge()
st = {"load": None, "done": None, "err": None, "abort_at": 0.0, "deltas": 0}

bridge.loadDone.connect(lambda i: st.__setitem__("load", i))
bridge.loadError.connect(lambda e: st.__setitem__("err", e))
bridge.inferDone.connect(lambda i: st.__setitem__("done", i))
bridge.inferError.connect(lambda e: st.__setitem__("err", e))
bridge.inferDelta.connect(lambda *a: st.__setitem__("deltas", st["deltas"] + 1))


def begin():
    img = os.path.join(ROOT, "scripts", "ui_shots", "demo_input.png")
    st["img"] = img
    bridge.load(SETTINGS["model_dir"], "cpu", "auto", 0, True)


def poll():
    if st["err"]:
        print("[FAIL]", st["err"])
        bridge.quit_worker()
        app.quit()
        return
    if st["load"] is not None and "started" not in st:
        st["started"] = True
        print(f"[load] OK in {st['load'].get('load_seconds')}s")
        # huge token budget so it would never finish on its own quickly
        bridge.infer(st["img"], resolution=1024, max_new_tokens=30000, temperature=0.0)
        QTimer.singleShot(int(os.environ.get("ABORT_DELAY_MS", "9000")), do_abort)
    if st["done"] is not None:
        d = st["done"]
        dt = time.time() - st["abort_at"] if st["abort_at"] else -1
        print(f"[done] aborted={d.get('aborted')} tokens={d.get('tokens')} "
              f"deltas={st['deltas']} elapsed={d.get('elapsed'):.1f}s "
              f"stop_latency={dt:.1f}s")
        svg, complete = extract_svg(d.get("text") or "")
        print(f"[partial] renderable_svg={'YES' if svg else 'NO'} complete={complete} "
              f"bytes={len(svg or '')}")
        ok = (bool(d.get("aborted")) and st["abort_at"] > 0 and dt < 5.0)
        print("[PASS] Stop responds in under 5 s (prefill kill / graceful decode stop)" if ok
              else "[FAIL] abort too slow or not honoured")
        if os.environ.get("EXPECT_PARTIAL") == "1":
            ok2 = bool(svg) and st["aborts_after_tokens"] if False else bool(svg)
            print("[PASS] Partial SVG preserved after Stop" if ok2
                  else "[FAIL] partial SVG missing")
        bridge.quit_worker()
        app.quit()


def do_abort():
    st["abort_at"] = time.time()
    print("[abort] clicking Stop…")
    bridge.abort()


QTimer.singleShot(300, begin)
t = QTimer()
t.timeout.connect(poll)
t.start(400)
QTimer.singleShot(5 * 60 * 1000, app.quit)
app.exec()
