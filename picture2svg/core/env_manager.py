# -*- coding: utf-8 -*-
"""Official Runtime Environment Manager for Picture2SVG.

Allows the lightweight single-file Picture2SVG.exe (~65 MB, no bundled torch)
to download and configure an isolated Python 3.12 + PyTorch (CPU or NVIDIA
CUDA 12.4) inference environment directly from official upstream repositories:

  • Python 3.12 Embeddable: https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip
  • PyPA get-pip:           https://bootstrap.pypa.io/get-pip.py
  • PyTorch Official CUDA:  https://download.pytorch.org/whl/cu124
  • PyTorch Official CPU:   https://download.pytorch.org/whl/cpu
  • PyPI Official:          https://pypi.org/simple

Features direct resumable HTTP Range streaming for the multi-GB PyTorch wheel
with sub-second MB/s & percentage progress callbacks so the UI never freezes.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import zipfile
from typing import Callable, Dict, List, Optional, Tuple

import requests

PYTHON_EMBED_URL = "https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip"
GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py"

PYTORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"
PYTORCH_CUDA124_INDEX = "https://download.pytorch.org/whl/cu124"
PYPI_OFFICIAL_INDEX = "https://pypi.org/simple"
PYPI_MIRROR_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"

CUDA_PROFILES: Dict[str, Dict[str, str]] = {
    "cuda130": {
        "index": "https://download.pytorch.org/whl/cu130",
        "torch": "2.9.1+cu130",
        "torchvision": "0.24.1+cu130",
        "cuda_label": "13.0",
        "title": "Official PyTorch 2.9.1 (NVIDIA CUDA 13.0)",
    },
    "cuda128": {
        "index": "https://download.pytorch.org/whl/cu128",
        "torch": "2.7.1+cu128",
        "torchvision": "0.22.1+cu128",
        "cuda_label": "12.8",
        "title": "Official PyTorch 2.7.1 (NVIDIA CUDA 12.8)",
    },
    "cuda126": {
        "index": "https://download.pytorch.org/whl/cu126",
        "torch": "2.7.1+cu126",
        "torchvision": "0.22.1+cu126",
        "cuda_label": "12.6",
        "title": "Official PyTorch 2.7.1 (NVIDIA CUDA 12.6)",
    },
    "cuda124": {
        "index": "https://download.pytorch.org/whl/cu124",
        "torch": "2.6.0+cu124",
        "torchvision": "0.21.0+cu124",
        "cuda_label": "12.4",
        "title": "Official PyTorch 2.6.0 (NVIDIA CUDA 12.4)",
    },
    "cuda118": {
        "index": "https://download.pytorch.org/whl/cu118",
        "torch": "2.7.1+cu118",
        "torchvision": "0.22.1+cu118",
        "cuda_label": "11.8",
        "title": "Official PyTorch 2.7.1 (NVIDIA CUDA 11.8)",
    },
    "cpu": {
        "index": PYTORCH_CPU_INDEX,
        "torch": "2.7.1+cpu",
        "torchvision": "0.22.1+cpu",
        "cuda_label": "CPU",
        "title": "Official PyTorch 2.7.1 (CPU)",
    },
}


def default_runtime_dir() -> str:
    return os.path.join(os.path.expanduser("~"), "Picture2SVG", "Runtime")

CORE_PACKAGES = [
    "transformers==4.46.3",
    "tokenizers==0.20.3",
    "safetensors==0.8.0",
    "pillow==13.0.0",
    "einops==0.8.2",
    "addict==2.4.0",
    "easydict==1.14",
    "accelerate==1.16.0",
    "requests>=2.31.0",
    "huggingface_hub==0.36.0",
    "tqdm",
    "numpy>=1.26.0",
]

REQUIRED_IMPORTS = (
    "torch",
    "torchvision",
    "transformers",
    "tokenizers",
    "safetensors",
    "PIL",
    "einops",
    "addict",
    "easydict",
    "accelerate",
)


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def normalize_runtime_dir(path: str) -> str:
    """If the user selects a bare drive root like 'Z:/' or 'D:\\', place the
    runtime inside 'Z:\\Picture2SVG_Runtime' unless python.exe is already at the root."""
    if not path:
        return path
    p = os.path.abspath(path.strip())
    drive, tail = os.path.splitdrive(p)
    if drive and tail in ("\\", "/"):
        if not os.path.isfile(os.path.join(p, "python.exe")):
            return os.path.join(drive + os.sep, "Picture2SVG_Runtime")
    return p


def _parse_ver_pair(s: str) -> Tuple[int, int]:
    m = re.search(r"(\d+)\.(\d+)", str(s or ""))
    if m:
        return int(m.group(1)), int(m.group(2))
    m1 = re.search(r"(\d+)", str(s or ""))
    return (int(m1.group(1)), 0) if m1 else (0, 0)


def infer_compute_cap(gpu_name: str) -> Tuple[int, int]:
    """Infer NVIDIA compute capability from GPU model name when nvidia-smi lacks compute_cap."""
    u = str(gpu_name or "").upper()
    if any(k in u for k in ("RTX 50", "RTX50", "B100", "B200", "GB200", "BLACKWELL", "RTX PRO 6000", "RTX PRO 5000", "RTX PRO 4000 BLACKWELL")):
        return (12, 0)
    if any(k in u for k in ("H100", "H200", "GH200", "HOPPER")):
        return (9, 0)
    if any(k in u for k in ("RTX 40", "RTX40", "L40", "L4 ", "L4,", "ADA")):
        return (8, 9)
    if any(k in u for k in ("RTX 30", "RTX30", "A100", "A40", "A10", "A30", "A2000", "A4000", "A4500", "A5000", "A5500", "A6000")):
        return (8, 6)
    if any(k in u for k in ("RTX 20", "RTX20", "GTX 16", "GTX16", "T4", "QUADRO RTX", "TITAN RTX")):
        return (7, 5)
    if any(k in u for k in ("V100", "TITAN V")):
        return (7, 0)
    if any(k in u for k in ("GTX 10", "GTX10", "P100", "P40", "P4", "TITAN X (PASCAL)", "TITAN XP", "MX1", "MX2", "MX3", "MX4")):
        return (6, 1)
    if any(k in u for k in ("GTX 9", "GTX9", "GTX 750", "M40", "M60", "QUADRO M")):
        return (5, 2)
    return (0, 0)


def parse_driver_cuda(driver: str = "", smi_text: str = "") -> Tuple[int, int]:
    """Extract driver-supported CUDA version from nvidia-smi header or driver major version."""
    if smi_text:
        m = re.search(r"CUDA(?:\s+UMD)?\s+Version\s*:\s*(\d+)\.(\d+)", smi_text, re.I)
        if m:
            return int(m.group(1)), int(m.group(2))
    drv_maj = _parse_ver_pair(driver)[0]
    if drv_maj >= 580:
        return (13, 0)
    if drv_maj >= 570:
        return (12, 8)
    if drv_maj >= 560:
        return (12, 6)
    if drv_maj >= 550:
        return (12, 4)
    if drv_maj >= 525:
        return (12, 1)
    if drv_maj >= 452:
        return (11, 8)
    return (0, 0)


def recommend_cuda_profile(
    gpu_name: str = "",
    driver: str = "",
    compute_cap: str = "",
    driver_cuda: str = "",
    has_nvidia: bool = True,
) -> str:
    """Choose the best PyTorch profile across GTX 9xx/10xx through RTX 50xx & CUDA 11.8–13.x."""
    if not has_nvidia:
        return "cpu"
    cap = _parse_ver_pair(compute_cap) if compute_cap else (0, 0)
    if cap == (0, 0):
        cap = infer_compute_cap(gpu_name)
    dc = _parse_ver_pair(driver_cuda) if driver_cuda else (0, 0)
    if dc == (0, 0):
        dc = parse_driver_cuda(driver=driver)

    # Blackwell (sm_100 / sm_120, e.g. RTX 5060/5070/5080/5090):
    # Requires >= CUDA 12.8 kernels; cuda128 uses PyTorch 2.7.1+cu128 (proven compatible with transformers 4.46.3)
    if cap >= (10, 0):
        return "cuda128"

    # Maxwell / Pascal (sm_50–sm_62, e.g. GTX 1080): dropped in cu128/cu130!
    if (5, 0) <= cap < (7, 0):
        return "cuda124" if dc >= (12, 4) else "cuda118"

    # Volta / Turing / Ampere / Ada / Hopper (sm_70–sm_90):
    if (7, 0) <= cap < (10, 0):
        if dc >= (12, 8):
            return "cuda128"
        if dc >= (12, 6):
            return "cuda126"
        if dc >= (12, 4):
            return "cuda124"
        return "cuda118"

    # Unknown NVIDIA compute cap — pick by driver CUDA
    if dc >= (12, 8):
        return "cuda128"
    if dc >= (12, 4):
        return "cuda124"
    if dc >= (11, 8):
        return "cuda118"
    return "cuda124"


def resolve_profile(profile: str, host_gpu: Optional[dict] = None) -> str:
    """Resolve 'auto' or validate an explicit CUDA/CPU profile key."""
    if profile in CUDA_PROFILES:
        return profile
    hg = host_gpu if host_gpu is not None else detect_host_gpu()
    rec = str(hg.get("recommended_profile", "") or "")
    if rec in CUDA_PROFILES:
        return rec
    return "cuda128" if hg.get("has_nvidia") else "cpu"


def detect_host_gpu() -> Dict[str, object]:
    """Detect NVIDIA / AMD / Intel GPU, driver CUDA support, and compute capability without importing torch."""
    smi_text = ""
    driver_cuda_str = ""
    try:
        r_hdr = subprocess.run(
            ["nvidia-smi"],
            capture_output=True, text=True, timeout=3, creationflags=_creation_flags()
        )
        if r_hdr.returncode == 0 and r_hdr.stdout:
            smi_text = r_hdr.stdout
            dc_t = parse_driver_cuda(smi_text=smi_text)
            if dc_t != (0, 0):
                driver_cuda_str = f"{dc_t[0]}.{dc_t[1]}"
    except Exception:
        pass

    for qfields in ("name,memory.total,driver_version,compute_cap", "name,memory.total,driver_version"):
        try:
            r = subprocess.run(
                ["nvidia-smi", f"--query-gpu={qfields}", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=4, creationflags=_creation_flags()
            )
            if r.returncode == 0 and r.stdout.strip():
                line = r.stdout.strip().splitlines()[0]
                parts = [p.strip() for p in line.split(",")]
                name = parts[0]
                vram_mb = float(parts[1]) if len(parts) > 1 and parts[1].replace(".", "").isdigit() else 0.0
                driver = parts[2] if len(parts) > 2 else ""
                comp_cap = parts[3] if len(parts) > 3 and re.match(r"^\d+\.\d+$", parts[3]) else ""
                if not comp_cap:
                    c_t = infer_compute_cap(name)
                    if c_t != (0, 0):
                        comp_cap = f"{c_t[0]}.{c_t[1]}"
                if not driver_cuda_str:
                    dc_t = parse_driver_cuda(driver=driver, smi_text=smi_text)
                    if dc_t != (0, 0):
                        driver_cuda_str = f"{dc_t[0]}.{dc_t[1]}"
                rec = recommend_cuda_profile(
                    gpu_name=name, driver=driver, compute_cap=comp_cap, driver_cuda=driver_cuda_str, has_nvidia=True
                )
                return {
                    "has_nvidia": True,
                    "gpu_name": name,
                    "vram_gb": round(vram_mb / 1024.0, 1),
                    "driver": driver,
                    "compute_cap": comp_cap,
                    "driver_cuda": driver_cuda_str,
                    "recommended_profile": rec,
                }
        except Exception:
            pass

    gpu_names: List[str] = []
    if os.name == "nt":
        # Fast 0.1ms Windows Registry lookup for Display Adapters (no PowerShell spawn needed!)
        try:
            import winreg
            cls_key = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cls_key) as root_k:
                for i in range(16):
                    try:
                        sub_name = f"{i:04d}"
                        with winreg.OpenKey(root_k, sub_name) as sk:
                            desc, _ = winreg.QueryValueEx(sk, "DriverDesc")
                            desc = str(desc).strip()
                            if desc and "Parsec" not in desc and "Remote" not in desc and "Basic" not in desc:
                                gpu_names.append(desc)
                    except OSError:
                        continue
        except Exception:
            pass

    for g in gpu_names:
        if any(k in g.upper() for k in ("NVIDIA", "GEFORCE", "RTX", "GTX", "QUADRO", "TESLA")):
            c_t = infer_compute_cap(g)
            comp_cap = f"{c_t[0]}.{c_t[1]}" if c_t != (0, 0) else ""
            rec = recommend_cuda_profile(gpu_name=g, compute_cap=comp_cap, driver_cuda=driver_cuda_str, has_nvidia=True)
            return {
                "has_nvidia": True,
                "gpu_name": g,
                "vram_gb": 0.0,
                "driver": "",
                "compute_cap": comp_cap,
                "driver_cuda": driver_cuda_str,
                "recommended_profile": rec,
            }

    return {
        "has_nvidia": False,
        "gpu_name": gpu_names[0] if gpu_names else "CPU",
        "vram_gb": 0.0,
        "driver": "",
        "compute_cap": "",
        "driver_cuda": "",
        "recommended_profile": "cpu",
    }


def overlays_root() -> str:
    return os.path.join(os.path.expanduser("~"), "Picture2SVG", "Overlays")


def effective_overlay(settings: dict) -> str:
    """Return active overlay_dir only if it exists and matches current runtime_dir."""
    ov = str(settings.get("runtime_overlay_dir", "") or "").strip()
    ov_for = str(settings.get("runtime_overlay_for", "") or "").strip()
    rt = str(settings.get("runtime_dir", "") or "").strip()
    if not ov or not ov_for or not rt:
        return ""
    if normalize_runtime_dir(rt) != normalize_runtime_dir(ov_for):
        return ""
    return ov if os.path.isdir(ov) else ""


def resolve_python_exe(runtime_dir: str) -> Optional[str]:
    """Find python.exe inside a runtime folder (supports embeddable root, venv Scripts/, or drive root sub-folder)."""
    if not runtime_dir:
        return None
    for base in (os.path.abspath(runtime_dir), normalize_runtime_dir(runtime_dir)):
        if os.path.isfile(base) and base.lower().endswith("python.exe"):
            return base
        for c in (
            os.path.join(base, "python.exe"),
            os.path.join(base, "Scripts", "python.exe"),
            os.path.join(base, "bin", "python"),
        ):
            if os.path.isfile(c):
                return c
    return None


_RUNTIME_PROBE_CACHE: Dict[Tuple[str, str], Dict[str, object]] = {}


def _cache_key(runtime_dir: str, overlay_dir: str = "") -> Tuple[str, str]:
    rt = normalize_runtime_dir(runtime_dir) if runtime_dir else ""
    ov = os.path.abspath(overlay_dir) if overlay_dir else ""
    return (rt, ov)


def get_cached_runtime_status(runtime_dir: str, overlay_dir: str = "") -> Optional[Dict[str, object]]:
    if not runtime_dir:
        return None
    return _RUNTIME_PROBE_CACHE.get(_cache_key(runtime_dir, overlay_dir))


def invalidate_runtime_cache(runtime_dir: str = "", overlay_dir: Optional[str] = None) -> None:
    if not runtime_dir:
        _RUNTIME_PROBE_CACHE.clear()
        return
    rt = normalize_runtime_dir(runtime_dir)
    if overlay_dir is None:
        for k in [k for k in _RUNTIME_PROBE_CACHE if k[0] == rt]:
            _RUNTIME_PROBE_CACHE.pop(k, None)
    else:
        _RUNTIME_PROBE_CACHE.pop(_cache_key(runtime_dir, overlay_dir), None)


def build_probe_code(overlay_dir: str = "") -> str:
    """Build self-contained Python snippet for deep compatibility probing."""
    ov_line = f"sys.path.insert(0, {os.path.abspath(overlay_dir)!r})\n" if overlay_dir else ""
    dist_pkgs = [
        "torch", "torchvision", "transformers", "tokenizers", "safetensors",
        "huggingface_hub", "accelerate", "einops", "addict", "easydict",
        "pillow", "numpy", "requests", "urllib3", "certifi",
        "charset-normalizer", "idna", "psutil", "tqdm", "regex", "pyyaml",
        "packaging", "filelock", "fsspec", "typing_extensions",
    ]
    return (
        "import sys, json, platform, struct, importlib, importlib.util, importlib.metadata\n"
        + ov_line +
        "info = {\n"
        "  'python_version': platform.python_version(),\n"
        "  'bits': struct.calcsize('P') * 8,\n"
        "  'pip_ok': importlib.util.find_spec('pip') is not None,\n"
        "  'versions': {},\n"
        "  'failures': {},\n"
        "  'torch': '', 'cuda_built': '', 'cuda_avail': False, 'gpu_name': '',\n"
        "  'compute_cap': '', 'cuda_sm': '', 'vram_gb': 0.0, 'arch_list': [],\n"
        "  'cuda_kernel_ok': False, 'cuda_error': '', 'bf16_ok': False\n"
        "}\n"
        f"for pkg in {dist_pkgs!r}:\n"
        "  try:\n"
        "    info['versions'][pkg] = importlib.metadata.version(pkg)\n"
        "  except Exception:\n"
        "    pass\n"
        "checks = [\n"
        "  ('torch', 'import torch'),\n"
        "  ('torchvision', 'import torchvision'),\n"
        "  ('transformers_llama', 'from transformers.models.llama.modeling_llama import LlamaAttention'),\n"
        "  ('transformers_pytorch_utils', 'from transformers.pytorch_utils import ALL_LAYERNORM_LAYERS, is_torch_greater_or_equal_than_1_13'),\n"
        "  ('transformers_fx', 'from transformers.utils.import_utils import is_torch_fx_available'),\n"
        "  ('transformers_cache', 'from transformers.cache_utils import Cache, DynamicCache'),\n"
        "  ('transformers_attn_mask', 'from transformers.modeling_attn_mask_utils import _prepare_4d_causal_attention_mask'),\n"
        "  ('transformers_core', 'from transformers import AutoTokenizer, AutoConfig, TextStreamer, StoppingCriteria'),\n"
        "  ('transformers_dyn', 'from transformers.dynamic_module_utils import get_class_from_dynamic_module'),\n"
        "  ('accelerate', 'from accelerate import init_empty_weights'),\n"
        "  ('einops', 'import einops'),\n"
        "  ('addict', 'import addict'),\n"
        "  ('easydict', 'import easydict'),\n"
        "  ('safetensors', 'import safetensors'),\n"
        "  ('PIL', 'import PIL.Image'),\n"
        "  ('tokenizers', 'import tokenizers'),\n"
        "]\n"
        "for name, stmt in checks:\n"
        "  try:\n"
        "    exec(stmt, {})\n"
        "  except Exception as e:\n"
        "    info['failures'][name] = f'{type(e).__name__}: {e}'\n"
        "if 'torch' not in info['failures']:\n"
        "  import torch\n"
        "  info['torch'] = torch.__version__\n"
        "  info['cuda_built'] = getattr(torch.version, 'cuda', '') or ''\n"
        "  info['cuda_avail'] = bool(torch.cuda.is_available())\n"
        "  try:\n"
        "    info['arch_list'] = list(getattr(torch.cuda, 'get_arch_list', lambda: [])() or [])\n"
        "  except Exception:\n"
        "    pass\n"
        "  if info['cuda_avail']:\n"
        "    try:\n"
        "      info['gpu_name'] = torch.cuda.get_device_name(0)\n"
        "      cap = torch.cuda.get_device_capability(0)\n"
        "      info['compute_cap'] = f'{cap[0]}.{cap[1]}'\n"
        "      info['cuda_sm'] = f'sm_{cap[0]}{cap[1]}'\n"
        "      props = torch.cuda.get_device_properties(0)\n"
        "      info['vram_gb'] = round(getattr(props, 'total_memory', 0) / (1024 ** 3), 1)\n"
        "    except Exception:\n"
        "      pass\n"
        "    try:\n"
        "      _a = torch.ones((4, 4), dtype=torch.float16, device='cuda')\n"
        "      _ = (_a @ _a).sum().item()\n"
        "      torch.cuda.synchronize()\n"
        "      info['cuda_kernel_ok'] = True\n"
        "    except Exception as _ce:\n"
        "      info['cuda_kernel_ok'] = False\n"
        "      info['cuda_error'] = f'{type(_ce).__name__}: {_ce}'\n"
        "    if info['cuda_kernel_ok']:\n"
        "      try:\n"
        "        if getattr(torch.cuda, 'is_bf16_supported', lambda: False)():\n"
        "          _b = torch.ones((4, 4), dtype=torch.bfloat16, device='cuda')\n"
        "          _ = (_b @ _b).sum().item()\n"
        "          torch.cuda.synchronize()\n"
        "          info['bf16_ok'] = True\n"
        "      except Exception:\n"
        "        info['bf16_ok'] = False\n"
        "print('PROBE_JSON:' + json.dumps(info))\n"
    )


def validate_runtime_dir(runtime_dir: str, use_cache: bool = True, overlay_dir: str = "") -> Dict[str, object]:
    """Validate whether runtime_dir (+ optional overlay_dir) is ready for Unlimited-SVG inference."""
    key = _cache_key(runtime_dir, overlay_dir) if runtime_dir else ("", "")
    if use_cache and key[0] and key in _RUNTIME_PROBE_CACHE:
        return _RUNTIME_PROBE_CACHE[key]

    py = resolve_python_exe(runtime_dir)
    if not py:
        if not getattr(sys, "frozen", False) and os.path.isfile(sys.executable):
            dev_dir = os.path.dirname(os.path.dirname(sys.executable))
            if os.path.abspath(runtime_dir) == os.path.abspath(dev_dir):
                py = sys.executable
    if not py:
        res = {
            "ok": False,
            "python_exe": None,
            "python_version": "",
            "torch_version": "",
            "cuda_built": "",
            "cuda_available": False,
            "gpu_name": "",
            "missing": ["python.exe"],
            "failures": {"python": "python.exe not found"},
            "overlay_dir": overlay_dir,
            "summary": "Not installed",
        }
        if key[0]:
            _RUNTIME_PROBE_CACHE[key] = res
        return res

    probe_code = build_probe_code(overlay_dir)
    try:
        r = subprocess.run(
            [py, "-c", probe_code],
            capture_output=True, text=True, timeout=60, creationflags=_creation_flags()
        )
        out = r.stdout or ""
        for ln in out.splitlines():
            if ln.startswith("PROBE_JSON:"):
                data = json.loads(ln[len("PROBE_JSON:"):])
                failures = dict(data.get("failures", {}) or {})
                tv = data.get("torch", "")
                cb = data.get("cuda_built", "")
                ca = bool(data.get("cuda_avail", False))
                gn = data.get("gpu_name", "")
                pv = data.get("python_version", "")
                cuda_sm = str(data.get("cuda_sm", "") or "")
                cuda_kernel_ok = bool(data.get("cuda_kernel_ok", False))
                cuda_error = str(data.get("cuda_error", "") or "")
                bf16_ok = bool(data.get("bf16_ok", False))
                arch_list = list(data.get("arch_list") or [])
                cuda_compatible = (not ca) or cuda_kernel_ok
                if ca and not cuda_kernel_ok:
                    failures["cuda_kernel"] = (
                        cuda_error
                        or f"GPU {gn} ({cuda_sm}) incompatible with PyTorch {tv} (CUDA {cb})"
                    )
                missing = list(failures.keys())
                ok = len(failures) == 0
                if ok:
                    if ca and cuda_kernel_ok:
                        sm_txt = f" {cuda_sm}" if cuda_sm else ""
                        summary = f"Ready · PyTorch {tv} (CUDA {cb} · {gn}{sm_txt} Verified)"
                    elif cb:
                        summary = f"Ready · PyTorch {tv} (CUDA {cb} + CPU Dual Engine)"
                    else:
                        summary = f"Ready · PyTorch {tv} (CPU Engine)"
                elif ca and not cuda_kernel_ok:
                    sm_txt = f" ({cuda_sm})" if cuda_sm else ""
                    summary = (
                        f"CUDA Incompatible · {gn}{sm_txt} cannot run on PyTorch {tv} (CUDA {cb}) "
                        "— switch to managed CUDA runtime"
                    )
                else:
                    summary = f"Incomplete · Missing/Incompatible: {', '.join(missing[:4])}"
                res = {
                    "ok": ok,
                    "python_exe": py,
                    "python_version": pv,
                    "torch_version": tv,
                    "cuda_built": cb,
                    "cuda_available": ca,
                    "cuda_kernel_ok": cuda_kernel_ok,
                    "cuda_compatible": cuda_compatible,
                    "cuda_sm": cuda_sm,
                    "cuda_error": cuda_error,
                    "bf16_ok": bf16_ok,
                    "arch_list": arch_list,
                    "gpu_name": gn,
                    "missing": missing,
                    "failures": failures,
                    "overlay_dir": overlay_dir,
                    "summary": summary,
                }
                if key[0]:
                    _RUNTIME_PROBE_CACHE[key] = res
                return res
    except Exception as e:
        return {
            "ok": False,
            "python_exe": py,
            "python_version": "",
            "torch_version": "",
            "cuda_built": "",
            "cuda_available": False,
            "gpu_name": "",
            "missing": [str(e)],
            "failures": {"probe": str(e)},
            "overlay_dir": overlay_dir,
            "summary": f"Probe error: {e}",
        }

    return {
        "ok": False,
        "python_exe": py,
        "python_version": "",
        "torch_version": "",
        "cuda_built": "",
        "cuda_available": False,
        "gpu_name": "",
        "missing": list(REQUIRED_IMPORTS),
        "failures": {"probe": "Environment uninitialized"},
        "overlay_dir": overlay_dir,
        "summary": "Environment uninitialized",
    }


def _resolve_pytorch_wheel_url(index_base: str, pkg: str, ver: str) -> Tuple[Optional[str], str]:
    """Resolve (wheel_url, sha256) for cp312-win_amd64 from download.pytorch.org."""
    try:
        idx_url = f"{index_base.rstrip('/')}/{pkg}/"
        r = requests.get(idx_url, timeout=15)
        r.raise_for_status()
        v_esc = re.escape(ver).replace(r"\+", r"(?:\+|%2B)")
        pat = rf'href=["\']([^"\']*{pkg}-{v_esc}-cp312-cp312-win_amd64\.whl[^"\']*)["\']'
        m = re.search(pat, r.text, re.I)
        if m:
            raw_href = urllib.parse.urljoin(idx_url, m.group(1))
            sha = ""
            m_sha = re.search(r"#sha256=([0-9a-fA-F]{64})", raw_href)
            if m_sha:
                sha = m_sha.group(1).lower()
            return raw_href.split("#")[0], sha
    except Exception:
        pass
    return None, ""


class RuntimeInstaller:
    """Downloads official Python 3.12 Embeddable + pip + official PyTorch (CPU or matched CUDA 11.8–13.0) & HF packages."""

    def __init__(
        self,
        runtime_dir: str,
        profile: str = "auto",  # "auto" | "cpu" | "cuda118" | "cuda124" | "cuda126" | "cuda128" | "cuda130"
        use_pypi_mirror: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
    ):
        self.runtime_dir = normalize_runtime_dir(runtime_dir)
        self.profile = resolve_profile(profile)
        self.use_pypi_mirror = use_pypi_mirror
        self.on_log = on_log or (lambda s: None)
        self.on_progress = on_progress or (lambda pct, msg: None)
        self.should_cancel = should_cancel or (lambda: False)
        self._proc: Optional[subprocess.Popen] = None

    def cancel(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass

    def _log(self, msg: str):
        self.on_log(msg)

    def _prog(self, pct: int, msg: str):
        self.on_progress(pct, msg)
        self.on_log(f"[{pct}%] {msg}")

    def _download_file(self, url: str, dest: str, label: str, pct_start: int, pct_end: int,
                       resumable: bool = True, sha256: str = "") -> bool:
        """Stream download with HTTP Range resume; uses multi-connection SegmentedDownloader for >=32 MB."""
        from picture2svg.core.fast_download import SegmentedDownloader, compute_sha256

        if os.path.exists(dest) and os.path.getsize(dest) > 1024:
            if sha256 and compute_sha256(dest) != sha256.lower():
                self._log(f"Cached {os.path.basename(dest)} failed SHA-256; re-downloading")
                try:
                    os.remove(dest)
                except Exception:
                    pass
            else:
                self.on_progress(pct_end, f"{label}: cached ({os.path.getsize(dest)/1e6:.1f} MB)")
                return True

        # Check size & Range support; use multi-connection downloader for >=32 MB files
        if resumable:
            try:
                with requests.get(url, headers={"Range": "bytes=0-0", "User-Agent": "Picture2SVG/0.9.2.2"},
                                  stream=True, timeout=(15, 30), allow_redirects=True) as pr:
                    if pr.status_code == 206:
                        m_tot = re.search(r"/(\d+)\s*$", pr.headers.get("Content-Range", ""))
                        tot = int(m_tot.group(1)) if m_sha_ok(m_tot) else 0
                        if tot >= (32 << 20):
                            from picture2svg.settings import SETTINGS
                            conns = int(SETTINGS.get("download_connections", 8) or 8)
                            last_log = [time.time()]

                            def _seg_prog(done, total, spd_bps, active_conns):
                                spd = spd_bps / 1e6
                                pct = pct_start + int((pct_end - pct_start) * min(1.0, done / max(total, 1)))
                                status = f"{label}: {done / 1e6:.1f} / {total / 1e6:.1f} MB · {active_conns} conn ({spd:.1f} MB/s)"
                                self.on_progress(pct, status)
                                now = time.time()
                                if now - last_log[0] >= 2.5:
                                    last_log[0] = now
                                    self._log(f"  -> [{pct}%] {status}")

                            self._log(f"GET ({conns} conn) {url}")
                            dl = SegmentedDownloader(
                                url, dest, expected_size=tot, connections=conns,
                                progress=_seg_prog, should_cancel=self.should_cancel,
                                log=self._log, sha256=sha256,
                            )
                            ok = dl.run()
                            if ok:
                                self.on_progress(pct_end, f"{label}: {os.path.getsize(dest)/1e6:.1f} MB complete")
                            return ok
            except Exception:
                pass

        part_path = dest + ".part" if resumable else dest
        self._log(f"GET {url}")
        for attempt in range(15):
            if self.should_cancel():
                return False
            try:
                have = os.path.getsize(part_path) if (resumable and os.path.exists(part_path)) else 0
                headers = {"User-Agent": "Picture2SVG-OfficialRuntimeInstaller/1.0"}
                mode = "wb"
                if have > 0:
                    headers["Range"] = f"bytes={have}-"
                    mode = "ab"
                with requests.get(url, headers=headers, stream=True, timeout=(20, 90)) as r:
                    if have > 0 and r.status_code == 200:
                        have, mode = 0, "wb"
                    r.raise_for_status()
                    clen = int(r.headers.get("Content-Length", 0) or 0)
                    total = (have + clen) if clen > 0 else 0
                    done = have
                    t0 = time.time()
                    last_ui = 0.0
                    last_log = time.time()
                    with open(part_path, mode) as f:
                        for chunk in r.iter_content(chunk_size=1 << 19):  # 512 KB chunks
                            if self.should_cancel():
                                return False
                            if not chunk:
                                continue
                            f.write(chunk)
                            done += len(chunk)
                            now = time.time()
                            if now - last_ui >= 0.2:
                                last_ui = now
                                dt = max(now - t0, 0.05)
                                spd = (done - have) / dt / 1e6
                                if total > 0:
                                    pct = pct_start + int((pct_end - pct_start) * min(1.0, done / total))
                                    status = f"{label}: {done / 1e6:.1f} / {total / 1e6:.1f} MB ({spd:.1f} MB/s)"
                                else:
                                    pct = pct_start
                                    status = f"{label}: {done / 1e6:.1f} MB ({spd:.1f} MB/s)"
                                self.on_progress(pct, status)
                                if now - last_log >= 2.5:
                                    last_log = now
                                    self._log(f"  ↳ [{pct}%] {status}")
                if total == 0 or os.path.getsize(part_path) >= total:
                    if sha256 and compute_sha256(part_path) != sha256.lower():
                        self._log(f"SHA-256 mismatch for {label}; retrying")
                        try:
                            os.remove(part_path)
                        except Exception:
                            pass
                        continue
                    if part_path != dest:
                        os.replace(part_path, dest)
                    self.on_progress(pct_end, f"{label}: {os.path.getsize(dest)/1e6:.1f} MB complete")
                    return True
            except Exception as e:
                self._log(f"Download retry ({attempt + 1}): {e}")
                time.sleep(min(2 + attempt, 10))
        return False

    def _enable_site_packages(self):
        """Enable `import site` in python312._pth so pip and installed packages work."""
        for fname in os.listdir(self.runtime_dir):
            if fname.endswith("._pth"):
                pth_file = os.path.join(self.runtime_dir, fname)
                txt = open(pth_file, "r", encoding="utf-8").read()
                txt = txt.replace("#import site", "import site")
                if "Lib\\site-packages" not in txt:
                    txt = txt.rstrip() + "\nLib\\site-packages\n"
                with open(pth_file, "w", encoding="utf-8") as f:
                    f.write(txt)
                self._log(f"Enabled site-packages in {fname}")

    def _run_cmd_stream(self, cmd: List[str], pct_start: int, pct_end: int, stage_title: str) -> bool:
        """Run a subprocess reading raw bytes split on BOTH \\r and \\n so pip progress bars never stall."""
        self._log("EXEC: " + " ".join(cmd))
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"
        env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            cwd=self.runtime_dir,
            env=env,
            creationflags=_creation_flags(),
        )
        step = 0
        buf = bytearray()
        last_cr_emit = 0.0
        assert self._proc.stdout is not None
        while True:
            if self.should_cancel():
                self.cancel()
                return False
            ch = self._proc.stdout.read(1)
            if not ch:
                break
            if ch in (b"\n", b"\r"):
                if not buf:
                    continue
                ln = buf.decode("utf-8", "replace").strip()
                buf.clear()
                if not ln:
                    continue
                now = time.time()
                if ch == b"\r":
                    # Throttle rapid carriage-return progress lines to 4 Hz
                    if now - last_cr_emit < 0.25:
                        continue
                    last_cr_emit = now
                    self.on_progress(
                        pct_start + int((pct_end - pct_start) * min(step, 25) / 26),
                        f"{stage_title}: {ln[:72]}"
                    )
                else:
                    self._log(ln)
                    if any(k in ln for k in ("Collecting", "Downloading", "Installing", "Unpacking", "Successfully")):
                        step = min(step + 1, 25)
                        pct = pct_start + int((pct_end - pct_start) * step / 26)
                        self.on_progress(pct, f"{stage_title}: {ln[:72]}")
            else:
                buf.extend(ch)
        ret = self._proc.wait()
        self._proc = None
        if ret != 0:
            self._log(f"Command exited with code {ret}")
            return False
        return True

    def run(self) -> Tuple[bool, str]:
        try:
            os.makedirs(self.runtime_dir, exist_ok=True)
            self._log(f"Target runtime directory: {self.runtime_dir}")
            py_exe = resolve_python_exe(self.runtime_dir)

            # Step 1: Bootstrap official Python 3.12 Embeddable if not present
            if not py_exe:
                self._prog(2, "Downloading official Python 3.12.9 runtime from python.org…")
                zip_path = os.path.join(self.runtime_dir, "python-embed.zip")
                if not self._download_file(PYTHON_EMBED_URL, zip_path, "Python 3.12.9", 2, 10):
                    return False, "Cancelled"
                self._prog(11, "Extracting Python 3.12.9 runtime…")
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(self.runtime_dir)
                try:
                    os.remove(zip_path)
                except Exception:
                    pass
                self._enable_site_packages()
                py_exe = resolve_python_exe(self.runtime_dir)
                if not py_exe:
                    return False, "python.exe not found after extraction"
            else:
                self._enable_site_packages()
                self._prog(10, f"Using Python executable: {py_exe}")

            # Step 2: Bootstrap official pip if not present
            r_pip = subprocess.run(
                [py_exe, "-m", "pip", "--version"],
                capture_output=True, text=True, creationflags=_creation_flags()
            )
            if r_pip.returncode != 0:
                self._prog(12, "Downloading official get-pip.py from bootstrap.pypa.io…")
                get_pip_path = os.path.join(self.runtime_dir, "get-pip.py")
                if not self._download_file(GET_PIP_URL, get_pip_path, "get-pip.py", 12, 16):
                    return False, "Cancelled"
                if not self._run_cmd_stream([py_exe, get_pip_path, "--no-warn-script-location"], 16, 22, "Bootstrapping pip"):
                    return False, "Failed to bootstrap pip"
                try:
                    os.remove(get_pip_path)
                except Exception:
                    pass

            # Step 3: Download official PyTorch & Torchvision wheels directly with real-time MB/s progress
            spec = CUDA_PROFILES.get(self.profile) or CUDA_PROFILES["cpu"]
            torch_idx = spec["index"]
            torch_ver = spec["torch"]
            tv_ver = spec["torchvision"]
            title = spec["title"]
            self._log(f"Selected PyTorch profile: {self.profile} -> {title}")

            pypi_idx = PYPI_MIRROR_INDEX if self.use_pypi_mirror else PYPI_OFFICIAL_INDEX
            wheel_dir = os.path.join(self.runtime_dir, "wheel_cache")
            os.makedirs(wheel_dir, exist_ok=True)

            local_wheels: List[str] = []
            for pkg_name, pkg_ver, p0, p1 in [
                ("torch", torch_ver, 23, 60),
                ("torchvision", tv_ver, 60, 64),
            ]:
                w_url, w_sha = _resolve_pytorch_wheel_url(torch_idx, pkg_name, pkg_ver)
                if w_url:
                    fname = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(w_url).path))
                    dest_whl = os.path.join(wheel_dir, fname)
                    if not self._download_file(w_url, dest_whl, f"Downloading {fname}", p0, p1,
                                               resumable=True, sha256=w_sha):
                        return False, f"Cancelled or failed downloading {fname}"
                    local_wheels.append(dest_whl)

            self._prog(65, f"Installing {title}…")
            if local_wheels:
                torch_cmd = [
                    py_exe, "-m", "pip", "install",
                    "--upgrade", "--force-reinstall", "--no-deps",
                    "--no-warn-script-location",
                ] + local_wheels
                if not self._run_cmd_stream(torch_cmd, 65, 74, f"Installing {title}"):
                    return False, f"Failed installing {title}"
                # Ensure PyTorch dependencies (cuda runtime wheels / typing-extensions / sympy / filelock / jinja2) are installed
                dep_cmd = [
                    py_exe, "-m", "pip", "install",
                    "--no-warn-script-location",
                    "--index-url", pypi_idx,
                    "--extra-index-url", torch_idx,
                    f"torch=={torch_ver}",
                    f"torchvision=={tv_ver}",
                ]
                if not self._run_cmd_stream(dep_cmd, 74, 76, f"Resolving {title} dependencies"):
                    return False, f"Failed resolving dependencies for {title}"
            else:
                torch_cmd = [
                    py_exe, "-m", "pip", "install",
                    "--upgrade",
                    "--no-warn-script-location",
                    "--index-url", torch_idx,
                    "--extra-index-url", pypi_idx,
                    f"torch=={torch_ver}",
                    f"torchvision=={tv_ver}",
                ]
                if not self._run_cmd_stream(torch_cmd, 65, 76, f"Installing {title}"):
                    return False, f"Failed installing {title}"

            # Clean wheel cache after successful torch install to save disk space
            for w in local_wheels:
                try:
                    os.remove(w)
                except Exception:
                    pass

            # Step 4: Install official Transformers & Unlimited-SVG runtime packages
            self._prog(77, f"Installing official Transformers & SVG packages from {pypi_idx}…")
            core_cmd = [
                py_exe, "-m", "pip", "install",
                "--no-warn-script-location",
                "--index-url", pypi_idx,
            ] + CORE_PACKAGES
            if not self._run_cmd_stream(core_cmd, 77, 96, "Installing Transformers & dependencies"):
                return False, "Failed installing Transformers dependencies"

            # Step 5: Verify environment
            self._prog(98, "Verifying installed runtime environment…")
            invalidate_runtime_cache(self.runtime_dir)
            status = validate_runtime_dir(self.runtime_dir, use_cache=False)
            if not status["ok"]:
                return False, f"Verification failed: {status['summary']}"
            self._prog(100, status["summary"])
            return True, str(status["summary"])
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"


def m_sha_ok(m) -> bool:
    return m is not None


def overlay_dir_for_candidate(candidate: dict) -> str:
    label = str(candidate.get("label", "env") or "env")
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", label).strip("_")[:24] or "env"
    pv = str(candidate.get("python", "") or "")
    parts = pv.split(".")
    py_tag = f"py{parts[0]}{parts[1]}" if len(parts) >= 2 else "py3"
    py_exe = str(candidate.get("python_exe", "") or "").lower()
    h8 = hashlib.sha1(py_exe.encode("utf-8")).hexdigest()[:8]
    return os.path.join(overlays_root(), f"{slug}-{py_tag}-{h8}")


class RuntimeReuser(RuntimeInstaller):
    """Reuse an existing Python+PyTorch environment (e.g. ComfyUI) with an isolated overlay dir."""

    def __init__(
        self,
        candidate: dict,
        use_pypi_mirror: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
    ):
        self.candidate = dict(candidate)
        self.python_exe = str(candidate["python_exe"])
        self.env_dir = str(candidate["env_dir"])
        self.label = str(candidate.get("label", "Python"))
        self.overlay_pkgs = list(candidate.get("overlay_pkgs") or [])
        self.overlay_dir = overlay_dir_for_candidate(candidate) if self.overlay_pkgs else ""
        parent_rt = overlays_root()
        os.makedirs(parent_rt, exist_ok=True)
        super().__init__(
            runtime_dir=parent_rt,
            profile="cpu",
            use_pypi_mirror=use_pypi_mirror,
            on_log=on_log,
            on_progress=on_progress,
            should_cancel=should_cancel,
        )
        self.result: Dict[str, str] = {}

    def _detect_user_pip_index(self) -> Optional[str]:
        try:
            r = subprocess.run(
                [self.python_exe, "-m", "pip", "config", "list"],
                capture_output=True, text=True, timeout=10, creationflags=_creation_flags(),
            )
            if r.returncode == 0 and r.stdout:
                for ln in r.stdout.splitlines():
                    m = re.match(r"^\s*[^=]*\.index-url\s*=\s*['\"]?([^'\"]+)['\"]?\s*$", ln, re.I)
                    if m:
                        return m.group(1).strip()
        except Exception:
            pass
        return None

    def _has_pip(self) -> bool:
        try:
            r = subprocess.run(
                [self.python_exe, "-m", "pip", "--version"],
                capture_output=True, text=True, timeout=10, creationflags=_creation_flags(),
            )
            return r.returncode == 0
        except Exception:
            return False

    def _find_uv(self) -> Optional[str]:
        py_dir = os.path.dirname(os.path.abspath(self.python_exe))
        parent = os.path.dirname(py_dir)
        app_root = str(self.candidate.get("app_root", "") or "")
        for c in (
            os.path.join(py_dir, "uv.exe"),
            os.path.join(parent, "uv.exe"),
            os.path.join(app_root, "uv.exe") if app_root else "",
            shutil.which("uv") or "",
        ):
            if c and os.path.isfile(c):
                return c
        return None

    def _ensure_isolated_pip_tool(self) -> Optional[str]:
        """Extract pure-Python pip wheel into Overlays/_pip_tool when user venv lacks pip & uv."""
        tool_dir = os.path.join(overlays_root(), "_pip_tool")
        if os.path.isdir(os.path.join(tool_dir, "pip")):
            return tool_dir
        try:
            r = requests.get("https://pypi.org/pypi/pip/json", timeout=15)
            r.raise_for_status()
            data = r.json() or {}
            whl_url = ""
            for u in data.get("urls") or []:
                fn = str(u.get("filename", ""))
                if fn.endswith("-py3-none-any.whl"):
                    whl_url = str(u.get("url", ""))
                    break
            if not whl_url:
                return None
            whl_path = os.path.join(overlays_root(), "pip_tool.whl")
            if not self._download_file(whl_url, whl_path, "pip tool", 10, 17, resumable=False):
                return None
            tmp_tool = tool_dir + ".tmp"
            shutil.rmtree(tmp_tool, ignore_errors=True)
            with zipfile.ZipFile(whl_path, "r") as zf:
                zf.extractall(tmp_tool)
            try:
                os.remove(whl_path)
            except Exception:
                pass
            shutil.rmtree(tool_dir, ignore_errors=True)
            os.replace(tmp_tool, tool_dir)
            return tool_dir
        except Exception as e:
            self._log(f"Isolated pip tool bootstrap failed: {e}")
            return None

    def run(self) -> Tuple[bool, str]:
        try:
            self._log(f"Reusing existing environment: {self.label} ({self.python_exe})")
            self._log("Original environment packages will NOT be modified.")
            self._prog(8, f"Preparing {self.label}…")

            if self.overlay_pkgs:
                user_idx = self._detect_user_pip_index()
                if user_idx:
                    idx = user_idx
                    self._log(f"Using your pip config index-url: {idx}")
                else:
                    idx = PYPI_MIRROR_INDEX if self.use_pypi_mirror else PYPI_OFFICIAL_INDEX

                tmp_dir = self.overlay_dir + ".tmp"
                if os.path.exists(tmp_dir):
                    shutil.rmtree(tmp_dir, ignore_errors=True)
                os.makedirs(tmp_dir, exist_ok=True)

                self._prog(18, f"Installing {len(self.overlay_pkgs)} compatibility packages into isolated overlay…")
                common_flags = [
                    "--target", tmp_dir,
                    "--no-deps",
                    "--index-url", idx,
                ]
                if self._has_pip():
                    cmd = [
                        self.python_exe, "-m", "pip", "install",
                        "--only-binary=:all:", "--prefer-binary",
                        "--no-warn-script-location", "--disable-pip-version-check",
                    ] + common_flags + self.overlay_pkgs
                else:
                    uv_exe = self._find_uv()
                    if uv_exe:
                        self._log(f"Using uv to populate isolated overlay: {uv_exe}")
                        cmd = [
                            uv_exe, "pip", "install",
                            "--python", self.python_exe,
                        ] + common_flags + self.overlay_pkgs
                    else:
                        tool_dir = self._ensure_isolated_pip_tool()
                        if not tool_dir:
                            shutil.rmtree(tmp_dir, ignore_errors=True)
                            return False, "No pip or uv found in target Python environment"
                        boot_pip = (
                            f"import sys; sys.path.insert(0, {tool_dir!r}); "
                            "from pip._internal.cli.main import main; sys.exit(main(sys.argv[1:]))"
                        )
                        cmd = [
                            self.python_exe, "-c", boot_pip, "install",
                            "--only-binary=:all:", "--prefer-binary",
                            "--no-warn-script-location", "--disable-pip-version-check",
                        ] + common_flags + self.overlay_pkgs

                if not self._run_cmd_stream(cmd, 18, 85, "Installing overlay packages"):
                    shutil.rmtree(tmp_dir, ignore_errors=True)
                    return False, "Failed installing overlay compatibility packages"

                ov_root = os.path.abspath(overlays_root())
                ov_abs = os.path.abspath(self.overlay_dir)
                if os.path.exists(ov_abs) and os.path.commonpath([ov_root, ov_abs]) == ov_root and ov_abs != ov_root:
                    shutil.rmtree(ov_abs, ignore_errors=True)
                os.replace(tmp_dir, ov_abs)

            self._prog(90, "Verifying reused environment compatibility…")
            invalidate_runtime_cache(self.env_dir)
            status = validate_runtime_dir(self.env_dir, use_cache=False, overlay_dir=self.overlay_dir)
            if not status["ok"]:
                fails = status.get("failures", {})
                self._log(f"Compatibility verification failures: {fails}")
                return False, f"Verification failed: {status['summary']}"

            self.result = {
                "env_dir": self.env_dir,
                "overlay_dir": self.overlay_dir,
                "label": self.label,
            }
            self._prog(100, status["summary"])
            return True, str(status["summary"])
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
