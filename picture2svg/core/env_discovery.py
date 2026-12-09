# -*- coding: utf-8 -*-
"""Discover existing Python / PyTorch AI environments (ComfyUI, SD WebUI, Conda, etc.)
and plan non-destructive overlay compatibility packages for Unlimited-SVG.
"""
import concurrent.futures
import ctypes
import glob
import json
import os
import re
import shutil
import subprocess
import time
from collections import deque
from typing import Callable, Dict, List, Optional, Tuple

from picture2svg.core import env_manager, model_manager

_SKIP_DIRS = {
    "windows", "program files", "program files (x86)", "programdata", "appdata",
    "system volume information", "recovery", "perflogs", "node_modules",
    "site-packages", "lib", "library", "scripts", "include", "__pycache__",
    "models", "output", "input", "custom_nodes", "venv", ".venv", "env",
    "python", "python_embeded", "python_embedded",
    "standalone-env", "standalone_env", "python_standalone",
}

_KNOWN_APP_KEYWORDS = (
    ("comfy", "ComfyUI"),
    ("forge", "SD WebUI Forge"),
    ("webui", "SD WebUI"),
    ("stable-diffusion", "SD WebUI"),
    ("fooocus", "Fooocus"),
    ("invoke", "InvokeAI"),
    ("swarm", "SwarmUI"),
    ("kohya", "Kohya_ss"),
    ("text-generation", "text-generation-webui"),
    ("pinokio", "Pinokio"),
    ("stabilitymatrix", "StabilityMatrix"),
)

_PINNED_MAP = {
    "einops": "einops==0.8.2",
    "addict": "addict==2.4.0",
    "easydict": "easydict==1.14",
    "accelerate": "accelerate==1.16.0",
}

_EXTRA_UNPINNED = (
    "regex", "pyyaml", "packaging", "filelock", "requests",
    "urllib3", "certifi", "charset-normalizer", "idna", "psutil",
    "tqdm", "numpy", "pillow", "fsspec", "typing_extensions",
)


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def _ver_tuple(ver_str: str) -> Tuple[int, ...]:
    core = re.split(r"[+a-zA-Z-]", str(ver_str or "").strip(), maxsplit=1)[0]
    nums: List[int] = []
    for p in core.split("."):
        if p.isdigit():
            nums.append(int(p))
        else:
            break
    return tuple(nums)


def _same_file(a: Optional[str], b: Optional[str]) -> bool:
    if not a or not b:
        return False
    try:
        return os.path.realpath(a).lower() == os.path.realpath(b).lower()
    except Exception:
        return os.path.abspath(a).lower() == os.path.abspath(b).lower()


def _resolve_env_dir(python_exe: str) -> str:
    py_abs = os.path.abspath(python_exe)
    parent = os.path.dirname(py_abs)
    grand = os.path.dirname(parent)
    if os.path.basename(parent).lower() == "scripts" and os.path.isfile(os.path.join(grand, "pyvenv.cfg")):
        cand = grand
    else:
        cand = parent
    resolved = env_manager.resolve_python_exe(cand)
    if _same_file(resolved, py_abs):
        return cand
    return py_abs


def _infer_label_and_root(python_exe: str, app_root: str = "") -> Tuple[str, str]:
    py_abs = os.path.abspath(python_exe)
    env_dir = _resolve_env_dir(py_abs)
    root = os.path.abspath(app_root) if app_root else os.path.dirname(env_dir)
    low_full = py_abs.lower()
    for kw, name in _KNOWN_APP_KEYWORDS:
        if kw in os.path.basename(root).lower() or kw in low_full:
            return name, root
    if any(k in low_full for k in ("conda", "miniconda", "anaconda", "miniforge", "mambaforge")):
        cname = os.path.basename(env_dir) or "base"
        return f"Conda ({cname})", root
    base_name = os.path.basename(root) or os.path.basename(env_dir) or "Python"
    return base_name, root


def _fixed_drives() -> List[str]:
    if os.name != "nt":
        return ["/"]
    drives: List[str] = []
    try:
        GetDriveTypeW = ctypes.windll.kernel32.GetDriveTypeW
        for code in range(ord("A"), ord("Z") + 1):
            root = f"{chr(code)}:\\"
            if GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                drives.append(root)
    except Exception:
        pass
    return drives


def discover_candidates(
    extra_roots: Optional[List[str]] = None,
    progress: Optional[Callable[[str], None]] = None,
    time_budget: float = 8.0,
) -> List[Dict[str, str]]:
    """Filesystem-only search for candidate Python interpreters on this PC."""
    seen: set = set()
    candidates: List[Dict[str, str]] = []

    def add_candidate(py_path: str, app_root: str = "", label_hint: str = ""):
        try:
            if not py_path or not os.path.isfile(py_path):
                return
            real = os.path.realpath(py_path).lower()
            if "\\windowsapps\\" in real:
                return
            if real in seen:
                return
            seen.add(real)
            env_dir = _resolve_env_dir(py_path)
            label, root = _infer_label_and_root(py_path, app_root)
            if label_hint and label == os.path.basename(root):
                label = label_hint
            candidates.append({
                "python_exe": os.path.abspath(py_path),
                "env_dir": env_dir,
                "label": label,
                "app_root": root,
            })
        except Exception:
            pass

    home = os.path.expanduser("~")
    appdata = os.environ.get("APPDATA", "")
    progdata = os.environ.get("ProgramData", "")

    # 1. Explicit high-probability AI app & Conda locations
    add_candidate(os.path.join(home, "Picture2SVG", "Runtime", "python.exe"),
                  os.path.join(home, "Picture2SVG"), "Picture2SVG Runtime")
    add_candidate(os.path.join(home, "Documents", "ComfyUI", ".venv", "Scripts", "python.exe"),
                  os.path.join(home, "Documents", "ComfyUI"), "ComfyUI")

    if appdata:
        comfy_cfg = os.path.join(appdata, "ComfyUI", "config.json")
        if os.path.isfile(comfy_cfg):
            try:
                cfg = json.load(open(comfy_cfg, "r", encoding="utf-8"))
                bp = cfg.get("basePath")
                if bp:
                    for rel in (
                        (".venv", "Scripts", "python.exe"),
                        ("standalone-env", "python.exe"),
                        ("standalone-env", "Scripts", "python.exe"),
                        ("python_embeded", "python.exe"),
                        ("venv", "Scripts", "python.exe"),
                    ):
                        add_candidate(os.path.join(bp, *rel), bp, "ComfyUI")
            except Exception:
                pass
        for p in glob.glob(os.path.join(appdata, "StabilityMatrix", "Packages", "*", "venv", "Scripts", "python.exe")):
            pkg_dir = os.path.dirname(os.path.dirname(os.path.dirname(p)))
            add_candidate(p, pkg_dir)

    for pat in (
        os.path.join(home, "pinokio", "api", "*", "app", "env", "Scripts", "python.exe"),
        os.path.join(home, "pinokio", "api", "*", "app", "env", "python.exe"),
        os.path.join(home, "pinokio", "api", "*", "env", "Scripts", "python.exe"),
        os.path.join(home, "pinokio", "api", "*", "env", "python.exe"),
    ):
        for p in glob.glob(pat):
            add_candidate(p, os.path.join(home, "pinokio"))

    for base_parent in [home, progdata]:
        if not base_parent:
            continue
        for cdir in ("miniconda3", "anaconda3", "miniforge3", "mambaforge"):
            croot = os.path.join(base_parent, cdir)
            if os.path.isdir(croot):
                add_candidate(os.path.join(croot, "python.exe"), croot)
                for ep in glob.glob(os.path.join(croot, "envs", "*", "python.exe")):
                    add_candidate(ep, os.path.dirname(ep))

    conda_envs_txt = os.path.join(home, ".conda", "environments.txt")
    if os.path.isfile(conda_envs_txt):
        try:
            for ln in open(conda_envs_txt, "r", encoding="utf-8", errors="replace"):
                ep = ln.strip()
                if ep:
                    add_candidate(os.path.join(ep, "python.exe"), ep)
        except Exception:
            pass

    if shutil.which("py"):
        try:
            r = subprocess.run(["py", "-0p"], capture_output=True, text=True, timeout=5,
                               creationflags=_creation_flags())
            if r.returncode == 0:
                for ln in r.stdout.splitlines():
                    m = re.search(r"([A-Za-z]:\\[^\r\n]+?python\.exe)\s*$", ln.strip(), re.I)
                    if m:
                        add_candidate(m.group(1))
        except Exception:
            pass

    for p_dir in os.environ.get("PATH", "").split(os.pathsep):
        if p_dir:
            add_candidate(os.path.join(p_dir.strip(), "python.exe"))

    # Running NVIDIA compute processes (catches nested standalone ComfyUI instances)
    try:
        r_gpu = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=process_name", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=2, creationflags=_creation_flags(),
        )
        if r_gpu.returncode == 0 and r_gpu.stdout:
            for ln in r_gpu.stdout.splitlines():
                proc_p = ln.strip()
                if proc_p and proc_p.lower().endswith("python.exe") and os.path.isfile(proc_p):
                    add_candidate(proc_p)
    except Exception:
        pass

    # 2. Bounded depth-3 BFS across fixed drives + user folders (+ extra_roots)
    seeds: List[str] = []
    for r in (extra_roots or []):
        if r and os.path.isdir(r):
            seeds.append(os.path.abspath(r))
    for u in (home, os.path.join(home, "Desktop"), os.path.join(home, "Documents"), os.path.join(home, "Downloads")):
        if os.path.isdir(u):
            seeds.append(os.path.abspath(u))
    for drv in _fixed_drives():
        seeds.append(drv)

    marker_rels = (
        ("python_embeded", "python.exe"),
        ("python_embedded", "python.exe"),
        ("standalone-env", "python.exe"),
        ("standalone_env", "python.exe"),
        ("standalone-env", "Scripts", "python.exe"),
        ("python_standalone", "python.exe"),
        ("python_standalone", "Scripts", "python.exe"),
        ("runtime", "python.exe"),
        ("python", "python.exe"),
        ("venv", "Scripts", "python.exe"),
        (".venv", "Scripts", "python.exe"),
        ("env", "Scripts", "python.exe"),
        ("venv", "python.exe"),
        (".venv", "python.exe"),
        ("env", "python.exe"),
        ("system", "python", "python.exe"),
        ("installer_files", "env", "python.exe"),
    )

    visited_dirs: set = set()
    q: "deque[Tuple[str, int]]" = deque()
    for s in seeds:
        sl = os.path.realpath(s).lower()
        if sl not in visited_dirs:
            visited_dirs.add(sl)
            q.append((s, 0))

    t_deadline = time.time() + max(1.0, float(time_budget))
    dir_count = 0

    while q and dir_count < 20000 and time.time() < t_deadline:
        cur, depth = q.popleft()
        dir_count += 1
        if progress and dir_count % 400 == 0:
            progress(f"Scanning folders ({dir_count})…")

        for rel in marker_rels:
            cand_py = os.path.join(cur, *rel)
            if os.path.isfile(cand_py):
                add_candidate(cand_py, cur)

        if "stabilitymatrix" in os.path.basename(cur).lower():
            for p in glob.glob(os.path.join(cur, "Data", "Packages", "*", "venv", "Scripts", "python.exe")):
                pkg_dir = os.path.dirname(os.path.dirname(os.path.dirname(p)))
                add_candidate(p, pkg_dir)

        if depth >= 3:
            continue

        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if not entry.is_dir(follow_symlinks=False):
                            continue
                        name = entry.name
                        low = name.lower()
                        if low.startswith((".", "$")) or low in _SKIP_DIRS:
                            continue
                        sub = entry.path
                        if os.path.isfile(os.path.join(sub, "pyvenv.cfg")):
                            continue
                        sub_real = os.path.realpath(sub).lower()
                        if sub_real not in visited_dirs:
                            visited_dirs.add(sub_real)
                            q.append((sub, depth + 1))
                    except Exception:
                        continue
        except Exception:
            continue

    return candidates


def probe_python(python_exe: str, overlay_dir: str = "", timeout: int = 60) -> Dict[str, object]:
    """Run deep compatibility probe in `python_exe` and return parsed JSON info."""
    code = env_manager.build_probe_code(overlay_dir)
    try:
        r = subprocess.run(
            [python_exe, "-c", code],
            capture_output=True, text=True, timeout=timeout, creationflags=_creation_flags(),
        )
        for ln in (r.stdout or "").splitlines():
            if ln.startswith("PROBE_JSON:"):
                return json.loads(ln[len("PROBE_JSON:"):])
        err_tail = (r.stderr or r.stdout or "").strip()[-200:]
        return {"error": f"No PROBE_JSON (exit={r.returncode}): {err_tail}"}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def plan_overlay(probe: Dict[str, object]) -> Tuple[str, List[str], str]:
    """Determine ('ready'|'overlay'|'unusable', pkgs, reason) from a deep probe dict."""
    if not probe or "error" in probe:
        return "unusable", [], str((probe or {}).get("error", "Probe failed"))

    bits = int(probe.get("bits", 0) or 0)
    if bits != 64:
        return "unusable", [], f"Not 64-bit Python ({bits}-bit)"

    py_ver = str(probe.get("python_version", "") or "")
    pv = _ver_tuple(py_ver)
    if len(pv) < 2 or pv[:2] < (3, 9):
        return "unusable", [], f"Unsupported Python {py_ver} (need 3.9–3.13)"

    versions: Dict[str, str] = dict(probe.get("versions") or {})
    failures: Dict[str, str] = dict(probe.get("failures") or {})

    if "torch" in failures or not probe.get("torch"):
        return "unusable", [], "PyTorch not installed"
    torch_ver = str(probe.get("torch", "") or "")
    tv = _ver_tuple(torch_ver)
    if tv[:2] < (2, 1):
        return "unusable", [], f"PyTorch {torch_ver} < 2.1"

    if "torchvision" in failures or "torchvision" not in versions:
        return "unusable", [], "torchvision not installed"

    # Real CUDA kernel execution check: catches GPU/PyTorch mismatches (e.g. RTX 5060 sm_120 on old CUDA)
    cuda_avail = bool(probe.get("cuda_avail", False))
    if cuda_avail and probe.get("cuda_kernel_ok") is False:
        gn = str(probe.get("gpu_name", "") or "NVIDIA GPU")
        sm = str(probe.get("cuda_sm", "") or "")
        cb = str(probe.get("cuda_built", "") or "")
        sm_txt = f" ({sm})" if sm else ""
        return (
            "unusable",
            [],
            f"CUDA incompatible: {gn}{sm_txt} cannot execute kernels on PyTorch {torch_ver} (CUDA {cb}). "
            "Switch to Picture2SVG's managed CUDA runtime.",
        )

    pkgs: List[str] = []

    tf_ver = versions.get("transformers", "")
    tf_t = _ver_tuple(tf_ver)
    if tf_t[:2] != (4, 46) or any(k.startswith("transformers_") for k in failures):
        pkgs.append("transformers==4.46.3")

    tok_ver = versions.get("tokenizers", "")
    tok_t = _ver_tuple(tok_ver)
    if not ((0, 20) <= tok_t[:2] < (0, 21)):
        pkgs.append("tokenizers==0.20.3")

    hub_ver = versions.get("huggingface_hub", "")
    hub_t = _ver_tuple(hub_ver)
    if not hub_t or hub_t[:3] < (0, 23, 2) or hub_t[0] >= 1:
        pkgs.append("huggingface_hub==0.36.0")

    st_ver = versions.get("safetensors", "")
    st_t = _ver_tuple(st_ver)
    if not st_t or st_t[:3] < (0, 4, 1):
        pkgs.append("safetensors==0.8.0")

    for pkg, pinned in _PINNED_MAP.items():
        if pkg not in versions:
            pkgs.append(pinned)

    for pkg in _EXTRA_UNPINNED:
        if pkg not in versions:
            pkgs.append(pkg)

    if pv[:2] > (3, 13):
        if not pkgs and not failures:
            return "ready", [], ""
        return (
            "unusable",
            [],
            f"Python {py_ver} lacks prebuilt tokenizers==0.20.3 wheel; switch to Picture2SVG's managed CUDA runtime",
        )

    if pkgs:
        return "overlay", pkgs, f"Needs {len(pkgs)} lightweight compatibility packages"

    if failures:
        first_k = next(iter(failures))
        return "unusable", [], f"{first_k}: {failures[first_k]}"

    return "ready", [], ""


def _estimate_overlay_mb(pkgs: List[str]) -> int:
    mb = 0
    for p in pkgs:
        low = p.lower()
        if low.startswith("transformers"):
            mb += 10
        elif low.startswith("tokenizers"):
            mb += 3
        else:
            mb += 1
    return mb


def discover_envs(
    extra_roots: Optional[List[str]] = None,
    progress: Optional[Callable[[str], None]] = None,
) -> List[Dict[str, object]]:
    """Discover and probe candidate Python+PyTorch environments, sorted best-first."""
    if progress:
        progress("Scanning drives for Python & AI environments…")
    cands = discover_candidates(extra_roots=extra_roots, progress=progress)

    def _is_known(c):
        lbl = c.get("label", "").lower()
        return any(name.lower() in lbl for _kw, name in _KNOWN_APP_KEYWORDS) or "conda" in lbl

    cands.sort(key=lambda c: (0 if _is_known(c) else 1, c.get("label", "")))
    cands = cands[:40]
    if not cands:
        return []

    if progress:
        progress(f"Probing {len(cands)} Python environments…")

    results: List[Dict[str, object]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(probe_python, c["python_exe"]): c for c in cands}
        for fut in concurrent.futures.as_completed(futs):
            c = futs[fut]
            try:
                probe = fut.result()
            except Exception as e:
                probe = {"error": str(e)}

            status, pkgs, reason = plan_overlay(probe)
            torch_ver = str(probe.get("torch", "") or "")
            cuda_avail = bool(probe.get("cuda_avail", False))
            cuda_kernel_ok = bool(probe.get("cuda_kernel_ok", False))
            score = 0
            if status == "ready":
                score += 100
            elif status == "overlay":
                score += 50
            if cuda_avail and cuda_kernel_ok:
                score += 40
            if _is_known(c):
                score += 5
            tv = _ver_tuple(torch_ver)
            if len(tv) >= 2:
                score += min(9, tv[1]) * 0.1

            results.append({
                "python_exe": c["python_exe"],
                "env_dir": c["env_dir"],
                "label": c["label"],
                "app_root": c["app_root"],
                "python": str(probe.get("python_version", "") or ""),
                "torch": torch_ver,
                "cuda_built": str(probe.get("cuda_built", "") or ""),
                "cuda_available": cuda_avail,
                "cuda_kernel_ok": cuda_kernel_ok,
                "cuda_sm": str(probe.get("cuda_sm", "") or ""),
                "cuda_error": str(probe.get("cuda_error", "") or ""),
                "bf16_ok": bool(probe.get("bf16_ok", False)),
                "gpu_name": str(probe.get("gpu_name", "") or ""),
                "status": status,
                "overlay_pkgs": pkgs,
                "overlay_mb": _estimate_overlay_mb(pkgs),
                "reason": reason,
                "score": round(score, 2),
            })

    results.sort(key=lambda r: float(r["score"]), reverse=True)
    return results


def discover_model_dirs(app_roots: Optional[List[str]] = None) -> List[str]:
    """Find valid baidu/Unlimited-SVG weight snapshots in HF/ModelScope caches or AI app folders."""
    candidates: List[str] = []
    home = os.path.expanduser("~")

    # HuggingFace Hub cache
    hf_hubs = []
    if os.environ.get("HF_HUB_CACHE"):
        hf_hubs.append(os.environ["HF_HUB_CACHE"])
    if os.environ.get("HF_HOME"):
        hf_hubs.append(os.path.join(os.environ["HF_HOME"], "hub"))
    hf_hubs.append(os.path.join(home, ".cache", "huggingface", "hub"))
    for hub in hf_hubs:
        candidates.extend(glob.glob(os.path.join(hub, "models--baidu--Unlimited-SVG", "snapshots", "*")))

    # ModelScope cache
    ms_bases = []
    if os.environ.get("MODELSCOPE_CACHE"):
        ms_bases.append(os.environ["MODELSCOPE_CACHE"])
    ms_bases.append(os.path.join(home, ".cache", "modelscope", "hub"))
    for mb in ms_bases:
        candidates.append(os.path.join(mb, "models", "baidu", "Unlimited-SVG"))
        candidates.append(os.path.join(mb, "baidu", "Unlimited-SVG"))

    # Default Picture2SVG model dir
    candidates.append(os.path.join(home, "Picture2SVG", "Models", "Unlimited-SVG"))

    # App roots (up to depth 3)
    for root in (app_roots or []):
        if not root or not os.path.isdir(root):
            continue
        for sub in (root, os.path.join(root, "models"), os.path.join(root, "ComfyUI", "models")):
            if not os.path.isdir(sub):
                continue
            q = deque([(sub, 0)])
            while q:
                d, depth = q.popleft()
                b = os.path.basename(d).lower()
                if "unlimited-svg" in b or "unlimited_svg" in b:
                    candidates.append(d)
                if depth >= 3:
                    continue
                try:
                    with os.scandir(d) as it:
                        for e in it:
                            if e.is_dir(follow_symlinks=False):
                                q.append((e.path, depth + 1))
                except Exception:
                    pass

    valid: List[str] = []
    seen: set = set()
    for d in candidates:
        try:
            if not os.path.isdir(d):
                continue
            real = os.path.realpath(d).lower()
            if real in seen:
                continue
            seen.add(real)
            ok, _ = model_manager.validate_model_dir(d)
            if ok:
                valid.append(os.path.abspath(d))
        except Exception:
            pass
    return valid
