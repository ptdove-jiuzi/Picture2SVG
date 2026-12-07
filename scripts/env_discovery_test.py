# -*- coding: utf-8 -*-
"""E2E test for discovering & reusing existing AI/ComfyUI environments via isolated overlay."""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from picture2svg.core import env_discovery, env_manager  # noqa: E402

ENVTEST_ROOT = r"D:\AIUSE\Unlimited-SVG\_envtest"


def _base_pkg_version(py_exe: str, pkg: str) -> str:
    r = subprocess.run(
        [py_exe, "-c", f"import importlib.metadata as m; print(m.version({pkg!r}))"],
        capture_output=True, text=True, timeout=15,
    )
    return r.stdout.strip()


print("1. Discovering Python & AI environments...")
envs = env_discovery.discover_envs(
    extra_roots=[ENVTEST_ROOT],
    progress=lambda m: print("  [scan]", m),
)
for e in envs:
    print(f"  - {e['label']:22s} | py={e['python']:7s} | torch={e['torch']:16s} | "
          f"status={e['status']:8s} | score={e['score']:6.1f} | {e['env_dir']}")
    if e.get("overlay_pkgs"):
        print(f"      overlay ({e['overlay_mb']} MB): {e['overlay_pkgs']}")
    elif e.get("reason"):
        print(f"      reason: {e['reason']}")

comfy = next((e for e in envs if "ComfyUI" in e["label"] and "_envtest" in e["env_dir"]), None)
assert comfy is not None, "Expected mock ComfyUI environment under _envtest to be discovered"
assert comfy["status"] == "overlay", f"Expected status='overlay', got {comfy['status']} ({comfy.get('reason')})"
pkgs = comfy["overlay_pkgs"]
for req in ("transformers==4.46.3", "einops==0.8.2", "addict==2.4.0", "easydict==1.14", "accelerate==1.16.0"):
    assert req in pkgs, f"Expected {req} in overlay_pkgs: {pkgs}"

dev_venv = next((e for e in envs if os.path.realpath(e["env_dir"]).lower() == os.path.realpath(r"D:\AIUSE\Unlimited-SVG\.venv").lower()), None)
assert dev_venv is not None and dev_venv["status"] == "ready", f"Expected dev .venv to be 'ready', got {dev_venv}"

tf_before = _base_pkg_version(comfy["python_exe"], "transformers")
print(f"\n2. Mock ComfyUI transformers version BEFORE overlay: {tf_before}")

print("\n3. Running RuntimeReuser (isolated overlay install)...")
reuser = env_manager.RuntimeReuser(
    candidate=comfy,
    use_pypi_mirror=False,
    on_log=lambda s: print("  [log]", s),
    on_progress=lambda p, m: print(f"  [{p:3d}%] {m}"),
)
ok, summary = reuser.run()
assert ok, f"RuntimeReuser failed: {summary}"
ov_dir = reuser.result["overlay_dir"]
env_dir = reuser.result["env_dir"]
assert ov_dir and os.path.isdir(ov_dir), f"Overlay dir missing: {ov_dir}"
print(f"  [OK] Overlay installed at: {ov_dir}")

print("\n4. Validating with and without overlay, and ensuring base env untouched...")
env_manager.invalidate_runtime_cache()
st_with = env_manager.validate_runtime_dir(env_dir, use_cache=False, overlay_dir=ov_dir)
assert st_with["ok"], f"Expected ok=True with overlay, got {st_with}"

st_without = env_manager.validate_runtime_dir(env_dir, use_cache=False, overlay_dir="")
assert not st_without["ok"], f"Expected ok=False without overlay, got {st_without}"

tf_after = _base_pkg_version(comfy["python_exe"], "transformers")
assert tf_before == tf_after, f"Base venv transformers modified! {tf_before} -> {tf_after}"
print(f"  [OK] Base venv transformers untouched ({tf_after}); overlay check passed.")
print("\n[PASS] env_discovery_test verified!")
