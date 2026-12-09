# -*- coding: utf-8 -*-
"""One-click comprehensive diagnostic report generator for Picture2SVG.

Collects software state, host OS/CPU/RAM/GPU, nvidia-smi output, active Settings,
deep inspection of the configured Python Runtime Environment (torch, CUDA,
python312._pth, package versions), Model Directory byte-level file verification,
active download progress, and the inference worker's full event history & stderr.
"""
import json
import os
import platform
import subprocess
import sys
import time
from typing import Optional

import picture2svg
from picture2svg.core import env_manager, model_manager
from picture2svg.core.hw_probe import gpu_info, memory_info
from picture2svg.settings import SETTINGS


def _creation_flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def generate_diagnostic_report(bridge=None, download_bus=None) -> str:
    lines = []
    sep = "=" * 72

    def section(title: str):
        lines.append("")
        lines.append(sep)
        lines.append(f"  {title}")
        lines.append(sep)

    # 1. Header & App Info
    lines.append(sep)
    lines.append(f"  Picture2SVG Diagnostic Report (v{picture2svg.__version__})")
    lines.append(f"  Generated at: {time.strftime('%Y-%m-%d %H:%M:%S %z')}")
    lines.append(sep)
    lines.append(f"Frozen EXE      : {getattr(sys, 'frozen', False)}")
    lines.append(f"Executable      : {sys.executable}")
    lines.append(f"_MEIPASS        : {getattr(sys, '_MEIPASS', 'N/A')}")
    try:
        from picture2svg.ui.inference_bridge import _worker_pythonpath
        w_root = _worker_pythonpath()
        lines.append(f"worker_src root : {w_root} (exists={os.path.isdir(w_root)})")
        if os.path.isdir(w_root):
            found = []
            for r, _d, fs in os.walk(w_root):
                for fn in fs:
                    if fn.endswith(".py"):
                        found.append(os.path.relpath(os.path.join(r, fn), w_root))
            lines.append(f"worker_src files: {found}")
    except Exception as e:
        lines.append(f"worker_src check: ERROR {e}")

    # 2. Host OS, CPU, Memory & GPU
    section("1. HOST OS, MEMORY & GPU HARDWARE")
    lines.append(f"OS              : {platform.platform()} ({platform.machine()})")
    lines.append(f"Logical CPUs    : {os.cpu_count()}")
    mem = memory_info()
    lines.append(f"Free Phys RAM   : {mem.get('avail_phys_gb', 0):.2f} GB")
    lines.append(f"Free Commit RAM : {mem.get('avail_page_gb', 0):.2f} GB")
    gi = gpu_info()
    lines.append(f"Host GPU Probe  : {json.dumps(gi, ensure_ascii=False)}")

    try:
        r = subprocess.run(
            ["nvidia-smi"],
            capture_output=True, text=True, timeout=4, creationflags=_creation_flags()
        )
        if r.returncode == 0 and r.stdout.strip():
            lines.append("--- nvidia-smi output ---")
            for ln in r.stdout.strip().splitlines()[:22]:
                lines.append("  " + ln)
        else:
            lines.append(f"nvidia-smi      : exit={r.returncode} stderr={(r.stderr or '').strip()[:120]}")
    except Exception as e:
        lines.append(f"nvidia-smi      : not available ({e})")

    # 3. Settings (config.json)
    section("2. CURRENT SETTINGS (config.json)")
    safe_cfg = dict(SETTINGS)
    if safe_cfg.get("api_key"):
        k = str(safe_cfg["api_key"])
        safe_cfg["api_key"] = (k[:5] + "***" + k[-2:]) if len(k) > 7 else "***"
    for k in sorted(safe_cfg.keys()):
        lines.append(f"  {k:20s} = {safe_cfg[k]!r}")

    # 4. Runtime Environment Deep Inspection
    section("3. PYTHON & PYTORCH RUNTIME ENVIRONMENT")
    rt_dir = SETTINGS.get("runtime_dir", "")
    norm_rt = env_manager.normalize_runtime_dir(rt_dir)
    py_exe = env_manager.resolve_python_exe(rt_dir)
    ov_dir = env_manager.effective_overlay(SETTINGS)
    lines.append(f"Configured Dir  : {rt_dir}")
    lines.append(f"Normalized Dir  : {norm_rt} (exists={os.path.isdir(norm_rt)})")
    lines.append(f"Resolved Python : {py_exe}")
    lines.append(f"Runtime Source  : {SETTINGS.get('runtime_source', '') or '(default)'}")
    lines.append(f"Overlay Dir     : {ov_dir or '(none)'}")

    if os.path.isdir(norm_rt):
        for fn in os.listdir(norm_rt):
            if fn.endswith("._pth"):
                pth_p = os.path.join(norm_rt, fn)
                try:
                    c = open(pth_p, "r", encoding="utf-8", errors="replace").read().strip()
                    lines.append(f"Found {fn}    : {c.splitlines()}")
                except Exception as e:
                    lines.append(f"Found {fn}    : error reading ({e})")

    if py_exe and os.path.isfile(py_exe):
        ov_insert = f"import sys; sys.path.insert(0, {ov_dir!r})\n" if ov_dir else ""
        deep_code = (
            ov_insert +
            "import sys, json, importlib\n"
            "out = {'python_version': sys.version, 'sys_path': sys.path[:8], 'packages': {}, 'cuda': {}}\n"
            "pkgs = ['torch','torchvision','transformers','tokenizers','safetensors','PIL','einops','addict','easydict','accelerate','huggingface_hub','requests']\n"
            "for p in pkgs:\n"
            "    try:\n"
            "        m = importlib.import_module(p)\n"
            "        out['packages'][p] = getattr(m, '__version__', 'OK')\n"
            "    except Exception as e:\n"
            "        out['packages'][p] = f'FAIL ({type(e).__name__}: {e})'\n"
            "if 'torch' in out['packages'] and not str(out['packages']['torch']).startswith('FAIL'):\n"
            "    import torch\n"
            "    c = {'is_available': torch.cuda.is_available(), 'version_cuda': getattr(torch.version, 'cuda', None), 'device_count': torch.cuda.device_count() if torch.cuda.is_available() else 0, 'arch_list': list(getattr(torch.cuda, 'get_arch_list', lambda: [])() or [])}\n"
            "    if c['is_available']:\n"
            "        try:\n"
            "            p = torch.cuda.get_device_properties(0)\n"
            "            cap = torch.cuda.get_device_capability(0)\n"
            "            c['device_name'] = p.name\n"
            "            c['compute_cap'] = f'{cap[0]}.{cap[1]}'\n"
            "            c['cuda_sm'] = f'sm_{cap[0]}{cap[1]}'\n"
            "            c['total_vram_mb'] = round(p.total_memory / (1024*1024), 1)\n"
            "            c['allocated_vram_mb'] = round(torch.cuda.memory_allocated(0) / (1024*1024), 1)\n"
            "            c['bf16_supported'] = bool(torch.cuda.is_bf16_supported())\n"
            "            _a = torch.ones((4, 4), dtype=torch.float16, device='cuda'); _ = (_a @ _a).sum().item(); torch.cuda.synchronize()\n"
            "            c['cuda_kernel_ok'] = True\n"
            "            if c['bf16_supported']:\n"
            "                _b = torch.ones((4, 4), dtype=torch.bfloat16, device='cuda'); _ = (_b @ _b).sum().item(); torch.cuda.synchronize()\n"
            "                c['bf16_ok'] = True\n"
            "            else:\n"
            "                c['bf16_ok'] = False\n"
            "        except Exception as e:\n"
            "            c['cuda_kernel_ok'] = False\n"
            "            c['cuda_error'] = f'{type(e).__name__}: {e}'\n"
            "    out['cuda'] = c\n"
            "print('DIAG_JSON:' + json.dumps(out))\n"
        )
        try:
            r = subprocess.run(
                [py_exe, "-c", deep_code],
                capture_output=True, text=True, timeout=30, creationflags=_creation_flags()
            )
            lines.append(f"Probe Exit Code : {r.returncode}")
            parsed = None
            for ln in (r.stdout or "").splitlines():
                if ln.startswith("DIAG_JSON:"):
                    parsed = json.loads(ln[len("DIAG_JSON:"):])
            if parsed:
                lines.append(f"Python Version  : {parsed.get('python_version')}")
                lines.append(f"sys.path (head) : {parsed.get('sys_path')}")
                lines.append("Packages        :")
                for pk, pv in parsed.get("packages", {}).items():
                    lines.append(f"  - {pk:16s} : {pv}")
                lines.append(f"CUDA Details    : {json.dumps(parsed.get('cuda', {}), ensure_ascii=False)}")
            else:
                lines.append(f"Probe Raw Out   : {(r.stdout or '')[:500]}")
            if (r.stderr or "").strip():
                lines.append(f"Probe Stderr    : {(r.stderr or '').strip()[:600]}")
        except Exception as e:
            lines.append(f"Runtime Probe   : EXCEPTION {type(e).__name__}: {e}")
    else:
        lines.append("Runtime Probe   : SKIPPED (python.exe not found)")

    # 5. Model Directory Verification
    section("4. MODEL DIRECTORY VERIFICATION (baidu/Unlimited-SVG)")
    m_dir = SETTINGS.get("model_dir", "")
    lines.append(f"Model Dir       : {m_dir} (exists={os.path.isdir(m_dir)})")
    ok_m, missing_m = model_manager.validate_model_dir(m_dir)
    lines.append(f"Overall Valid   : {ok_m} (missing={missing_m})")
    if os.path.isdir(m_dir):
        for fname, exp_sz in model_manager.REQUIRED_FILES.items():
            fp = os.path.join(m_dir, fname)
            part_p = fp + ".part"
            if os.path.exists(fp):
                act_sz = os.path.getsize(fp)
                bak_ok = os.path.exists(fp + ".bak")
                st = "OK" if (act_sz == exp_sz or bak_ok) else f"SIZE_MISMATCH (got {act_sz}, expected {exp_sz})"
                if bak_ok:
                    st += " [CPU/Device Patch Applied (.bak present)]"
                lines.append(f"  - {fname:36s}: {act_sz:12d} bytes | {st}")
            elif os.path.exists(part_p):
                part_sz = os.path.getsize(part_p)
                lines.append(f"  - {fname:36s}: INCOMPLETE .part ({part_sz/1e6:.1f} / {exp_sz/1e6:.1f} MB)")
            else:
                lines.append(f"  - {fname:36s}: MISSING (expected {exp_sz} bytes)")

    # 6. Active Download Bus Status
    section("5. BACKGROUND DOWNLOAD MANAGER PROGRESS")
    if download_bus is not None:
        lines.append(f"Env Downloading : {download_bus.is_env_running()} | {download_bus.env_pct}% | {download_bus.env_text}")
        lines.append(f"Mdl Downloading : {download_bus.is_model_running()} | {download_bus.model_pct}% | {download_bus.model_text}")
        if download_bus.env_logs:
            lines.append("--- Recent Runtime Installer Logs (last 25 lines) ---")
            for ln in download_bus.env_logs[-25:]:
                lines.append("  " + ln)
    else:
        lines.append("DownloadBus     : N/A")

    # 7. Inference Worker Bridge Telemetry & Stderr
    section("6. INFERENCE WORKER SUBPROCESS & STDERR LOGS")
    if bridge is not None:
        lines.append(f"Worker Running  : {bridge.is_running()}")
        lines.append(f"Model Loaded    : {bridge.is_loaded()}")
        lines.append(f"Worker Busy     : {bridge.is_busy()}")
        lines.append(f"Device Info     : {bridge.device_info()}")
        lines.append(f"Last Stage      : {getattr(bridge, 'last_stage', '')}")
        lines.append(f"Last Exit Code  : {getattr(bridge, 'last_exit_code', 0)}")
        lines.append(f"Last Error      : {getattr(bridge, 'last_error', '')}")
        lines.append(f"Worker Command  : {getattr(bridge, 'worker_cmd_used', [])}")
        ev_hist = getattr(bridge, "event_history", [])
        if ev_hist:
            lines.append("--- Worker Event Timeline (last 35 events) ---")
            for ev in ev_hist[-35:]:
                lines.append("  " + ev)
        err_lines = getattr(bridge, "stderr_lines", [])
        if err_lines:
            lines.append("--- Worker STDERR Output (last 50 lines) ---")
            for el in err_lines[-50:]:
                lines.append("  " + el)
        else:
            lines.append("Worker STDERR   : (empty / no errors emitted)")
    else:
        lines.append("InferenceBridge : N/A")

    lines.append("")
    lines.append(sep)
    lines.append("  END OF DIAGNOSTIC REPORT")
    lines.append(sep)
    return "\n".join(lines)
