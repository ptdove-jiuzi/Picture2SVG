# -*- coding: utf-8 -*-
"""E2E test of the new decoupled Runtime-Environment architecture.

GUI process (no torch) -> InferenceBridge -> external runtime python.exe
(resolved from SETTINGS["runtime_dir"]) -> picture2svg.core.worker -> model.
"""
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
from picture2svg.core.env_manager import resolve_python_exe, validate_runtime_dir  # noqa: E402

# Point at the test runtime (env var override or dev .venv)
_rt_override = os.environ.get("P2SVG_TEST_RUNTIME", "").strip()
_ov_override = os.environ.get("P2SVG_TEST_OVERLAY", "").strip()
SETTINGS["runtime_dir"] = _rt_override or os.path.join(os.path.dirname(ROOT), ".venv")
if _ov_override:
    SETTINGS["runtime_overlay_dir"] = _ov_override
    SETTINGS["runtime_overlay_for"] = _rt_override or SETTINGS["runtime_dir"]
else:
    SETTINGS["runtime_overlay_dir"] = ""
    SETTINGS["runtime_overlay_for"] = ""
SETTINGS["model_dir"] = os.path.join(
    os.path.expanduser("~"), "Picture2SVG", "Models", "Unlimited-SVG")
SETTINGS["device"] = "cpu"
SETTINGS["precision"] = "auto"
SETTINGS["idle_unload_min"] = 0

py = resolve_python_exe(SETTINGS["runtime_dir"])
print(f"[env] runtime_dir = {SETTINGS['runtime_dir']}")
print(f"[env] overlay_dir = {SETTINGS['runtime_overlay_dir'] or '(none)'}")
print(f"[env] python.exe  = {py}")
assert py, "runtime python not found"
info = validate_runtime_dir(SETTINGS["runtime_dir"], use_cache=False,
                            overlay_dir=SETTINGS["runtime_overlay_dir"])
print(f"[env] status      = {info['summary']}")
assert info["ok"], info["summary"]

print(f"[gui] torch imported by GUI process? "
      f"{'YES (BAD)' if 'torch' in sys.modules else 'NO (good: lightweight GUI)'}")

app = QApplication(sys.argv)

from picture2svg.ui.inference_bridge import InferenceBridge  # noqa: E402

bridge = InferenceBridge()
state = {"load": None, "deltas": 0, "done": None, "err": None}

bridge.loadStage.connect(lambda s, d: print(f"[load] {s} {d}"))
bridge.loadDone.connect(lambda i: state.__setitem__("load", i))
bridge.loadError.connect(lambda e: (state.__setitem__("err", e), print("[load-error]", e)))
bridge.inferStage.connect(lambda s: print(f"[stage] {s}"))
bridge.inferDelta.connect(lambda *a: state.__setitem__("deltas", state["deltas"] + 1))
bridge.inferDone.connect(lambda i: state.__setitem__("done", i))
bridge.inferError.connect(lambda e: (state.__setitem__("err", e), print("[infer-error]", e)))


def begin():
    img = os.path.join(ROOT, "scripts", "ui_shots", "demo_input.png")
    if not os.path.exists(img):
        img = os.path.join(ROOT, "scripts", "smoke_input.png")
    print(f"[infer] {img}")
    state["img"] = img
    bridge.load(SETTINGS["model_dir"], "cpu", "auto", 0, True)


def watchdog():
    if state["load"] is None and state["err"] is None:
        print("[watchdog] load did not finish in time")
        bridge.quit_worker()
        app.quit()
        return
    if state["done"] is None and state["err"] is None:
        print("[watchdog] inference did not finish in time")
        bridge.abort()


def poll():
    if state["err"]:
        print("[FAIL]", state["err"])
        bridge.quit_worker()
        app.quit()
        return
    if state["load"] is not None and state.get("started_infer") is not True:
        state["started_infer"] = True
        print(f"[load] OK device={state['load'].get('device')} "
              f"load_seconds={state['load'].get('load_seconds')} "
              f"ram={state['load'].get('ram_mb'):.0f}MB")
        bridge.infer(state["img"], resolution=1024, max_new_tokens=250, temperature=0.0)
    if state["done"] is not None:
        d = state["done"]
        print(f"[done] tokens={d.get('tokens')} elapsed={d.get('elapsed'):.1f}s "
              f"deltas={state['deltas']} aborted={d.get('aborted')}")
        txt = (d.get("text") or "")
        print(f"[done] output head: {txt[:120]!r}")
        ok = int(d.get("tokens") or 0) > 0 and state["deltas"] > 0 and ("<svg" in txt.lower() or "svg" in txt.lower())
        state["ok"] = ok
        print("[PASS] external-runtime worker chain works" if ok else "[FAIL] empty output")
        bridge.quit_worker()
        app.quit()


QTimer.singleShot(300, begin)
QTimer.singleShot(30 * 1000, lambda: state["load"] is None and watchdog())
QTimer.singleShot(240 * 1000, watchdog)
timer = QTimer()
timer.timeout.connect(poll)
timer.start(500)
QTimer.singleShot(6 * 60 * 1000, app.quit)
app.exec()
print("[exit] finished")
sys.exit(0 if state.get("ok") else 1)
