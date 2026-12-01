# -*- coding: utf-8 -*-
"""Official Runtime Environment Manager for Picture2SVG.

Allows the lightweight single-file Picture2SVG.exe (~55 MB, no bundled torch)
to download and configure an isolated Python 3.12 + PyTorch (CPU or NVIDIA
CUDA 12.4) inference environment directly from official upstream repositories:

  • Python 3.12 Embeddable: https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip
  • PyPA get-pip:           https://bootstrap.pypa.io/get-pip.py
  • PyTorch Official CUDA:  https://download.pytorch.org/whl/cu124
  • PyTorch Official CPU:   https://download.pytorch.org/whl/cpu
  • PyPI Official:          https://pypi.org/simple
"""
import os
import re
import subprocess
import sys
import zipfile
from typing import Callable, Dict, List, Optional, Tuple

import requests

PYTHON_EMBED_URL = "https://www.python.org/ftp/python/3.12.9/python-3.12.9-embed-amd64.zip"
GET_PIP_URL = "https://bootstrap.pypa.io/get-pip.py"

PYTORCH_CPU_INDEX = "https://download.pytorch.org/whl/cpu"
PYTORCH_CUDA124_INDEX = "https://download.pytorch.org/whl/cu124"
PYPI_OFFICIAL_INDEX = "https://pypi.org/simple"
PYPI_MIRROR_INDEX = "https://pypi.tuna.tsinghua.edu.cn/simple"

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


def detect_host_gpu() -> Dict[str, object]:
    """Detect NVIDIA / AMD / Intel GPU on the host PC without importing torch."""
    # 1. Try nvidia-smi first
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=4, creationflags=_creation_flags()
        )
        if r.returncode == 0 and r.stdout.strip():
            line = r.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in line.split(",")]
            name = parts[0]
            vram_mb = float(parts[1]) if len(parts) > 1 and parts[1].replace(".", "").isdigit() else 0.0
            driver = parts[2] if len(parts) > 2 else ""
            return {
                "has_nvidia": True,
                "gpu_name": name,
                "vram_gb": round(vram_mb / 1024.0, 1),
                "driver": driver,
                "recommended_profile": "cuda124",
            }
    except Exception:
        pass

    # 2. Fallback to PowerShell Win32_VideoController on Windows
    gpu_names: List[str] = []
    if os.name == "nt":
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance Win32_VideoController).Name"],
                capture_output=True, text=True, timeout=5, creationflags=_creation_flags()
            )
            if r.returncode == 0:
                for ln in r.stdout.splitlines():
                    ln = ln.strip()
                    if ln and "Parsec" not in ln and "Remote" not in ln:
                        gpu_names.append(ln)
        except Exception:
            pass

    for g in gpu_names:
        if "NVIDIA" in g.upper() or "GEFORCE" in g.upper() or "RTX" in g.upper() or "QUADRO" in g.upper():
            return {
                "has_nvidia": True,
                "gpu_name": g,
                "vram_gb": 0.0,
                "driver": "",
                "recommended_profile": "cuda124",
            }

    return {
        "has_nvidia": False,
        "gpu_name": gpu_names[0] if gpu_names else "CPU",
        "vram_gb": 0.0,
        "driver": "",
        "recommended_profile": "cpu",
    }


def resolve_python_exe(runtime_dir: str) -> Optional[str]:
    """Find python.exe inside a runtime folder (supports embeddable root, venv Scripts/, or direct path)."""
    if not runtime_dir:
        return None
    runtime_dir = os.path.abspath(runtime_dir)
    if os.path.isfile(runtime_dir) and runtime_dir.lower().endswith("python.exe"):
        return runtime_dir
    candidates = [
        os.path.join(runtime_dir, "python.exe"),
        os.path.join(runtime_dir, "Scripts", "python.exe"),
        os.path.join(runtime_dir, "bin", "python"),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return None


def validate_runtime_dir(runtime_dir: str) -> Dict[str, object]:
    """Validate whether runtime_dir contains a ready Python environment with torch & transformers.

    Returns:
      {
        "ok": bool,
        "python_exe": str or None,
        "torch_version": str,
        "cuda_built": str,
        "cuda_available": bool,
        "gpu_name": str,
        "missing": list[str],
        "summary": str,
      }
    """
    py = resolve_python_exe(runtime_dir)
    if not py:
        # Also check if we are running from source inside a valid dev venv
        if not getattr(sys, "frozen", False) and os.path.isfile(sys.executable):
            dev_dir = os.path.dirname(os.path.dirname(sys.executable))
            if os.path.abspath(runtime_dir) == os.path.abspath(dev_dir):
                py = sys.executable
    if not py:
        return {
            "ok": False,
            "python_exe": None,
            "torch_version": "",
            "cuda_built": "",
            "cuda_available": False,
            "gpu_name": "",
            "missing": ["python.exe"],
            "summary": "Not installed",
        }

    probe_code = (
        "import json, importlib\n"
        f"reqs = {list(REQUIRED_IMPORTS)!r}\n"
        "missing = []\n"
        "for m in reqs:\n"
        "    try:\n"
        "        importlib.import_module(m)\n"
        "    except Exception:\n"
        "        missing.append(m)\n"
        "info = {'missing': missing, 'torch': '', 'cuda_built': '', 'cuda_avail': False, 'gpu_name': ''}\n"
        "if 'torch' not in missing:\n"
        "    import torch\n"
        "    info['torch'] = torch.__version__\n"
        "    info['cuda_built'] = getattr(torch.version, 'cuda', '') or ''\n"
        "    info['cuda_avail'] = bool(torch.cuda.is_available())\n"
        "    if info['cuda_avail']:\n"
        "        try:\n"
        "            info['gpu_name'] = torch.cuda.get_device_name(0)\n"
        "        except Exception:\n"
        "            pass\n"
        "print('PROBE_JSON:' + json.dumps(info))\n"
    )
    try:
        r = subprocess.run(
            [py, "-c", probe_code],
            capture_output=True, text=True, timeout=25, creationflags=_creation_flags()
        )
        out = r.stdout or ""
        for ln in out.splitlines():
            if ln.startswith("PROBE_JSON:"):
                import json
                data = json.loads(ln[len("PROBE_JSON:"):])
                missing = data.get("missing", [])
                ok = len(missing) == 0
                tv = data.get("torch", "")
                cb = data.get("cuda_built", "")
                ca = bool(data.get("cuda_avail", False))
                gn = data.get("gpu_name", "")
                if ok:
                    if ca:
                        summary = f"Ready · PyTorch {tv} (CUDA {cb} Active · {gn})"
                    elif cb:
                        summary = f"Ready · PyTorch {tv} (CUDA {cb} + CPU Dual Engine)"
                    else:
                        summary = f"Ready · PyTorch {tv} (CPU Engine)"
                else:
                    summary = f"Incomplete · Missing: {', '.join(missing[:4])}"
                return {
                    "ok": ok,
                    "python_exe": py,
                    "torch_version": tv,
                    "cuda_built": cb,
                    "cuda_available": ca,
                    "gpu_name": gn,
                    "missing": missing,
                    "summary": summary,
                }
    except Exception as e:
        return {
            "ok": False,
            "python_exe": py,
            "torch_version": "",
            "cuda_built": "",
            "cuda_available": False,
            "gpu_name": "",
            "missing": [str(e)],
            "summary": f"Probe error: {e}",
        }

    return {
        "ok": False,
        "python_exe": py,
        "torch_version": "",
        "cuda_built": "",
        "cuda_available": False,
        "gpu_name": "",
        "missing": list(REQUIRED_IMPORTS),
        "summary": "Environment uninitialized",
    }


class RuntimeInstaller:
    """Downloads official Python 3.12 Embeddable + pip + official PyTorch (CPU or CUDA 12.4) & HF packages."""

    def __init__(
        self,
        runtime_dir: str,
        profile: str = "cuda124",  # "cpu" | "cuda124"
        use_pypi_mirror: bool = False,
        on_log: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, str], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
    ):
        self.runtime_dir = os.path.abspath(runtime_dir)
        self.profile = profile if profile in ("cpu", "cuda124") else "cpu"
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

    def _download_file(self, url: str, dest: str, label: str, pct_start: int, pct_end: int) -> bool:
        self._log(f"GET {url}")
        with requests.get(url, stream=True, timeout=(20, 90)) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length", 0) or 0)
            done = 0
            with open(dest, "wb") as f:
                for chunk in r.iter_content(chunk_size=1 << 18):
                    if self.should_cancel():
                        return False
                    f.write(chunk)
                    done += len(chunk)
                    if total > 0:
                        pct = pct_start + int((pct_end - pct_start) * done / total)
                        self.on_progress(
                            pct, f"{label}: {done / 1e6:.1f} / {total / 1e6:.1f} MB"
                        )
        return True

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
        self._log("EXEC: " + " ".join(cmd))
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        self._proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=self.runtime_dir,
            env=env,
            creationflags=_creation_flags(),
        )
        step = 0
        assert self._proc.stdout is not None
        for line in self._proc.stdout:
            if self.should_cancel():
                self.cancel()
                return False
            ln = line.strip()
            if not ln:
                continue
            self._log(ln)
            if any(k in ln for k in ("Collecting", "Downloading", "Installing", "Successfully")):
                step = min(step + 1, 25)
                pct = pct_start + int((pct_end - pct_start) * step / 26)
                self.on_progress(pct, f"{stage_title}: {ln[:68]}")
        ret = self._proc.wait()
        self._proc = None
        if ret != 0:
            self._log(f"Command exited with code {ret}")
            return False
        return True

    def run(self) -> Tuple[bool, str]:
        try:
            os.makedirs(self.runtime_dir, exist_ok=True)
            py_exe = resolve_python_exe(self.runtime_dir)

            # Step 1: Bootstrap official Python 3.12 Embeddable if not present
            if not py_exe:
                self._prog(2, "Downloading official Python 3.12.9 runtime from python.org…")
                zip_path = os.path.join(self.runtime_dir, "python-embed.zip")
                if not self._download_file(PYTHON_EMBED_URL, zip_path, "Python 3.12.9", 2, 12):
                    return False, "Cancelled"
                self._prog(13, "Extracting Python 3.12.9 runtime…")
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
                self._prog(12, f"Found existing Python executable: {py_exe}")

            # Step 2: Bootstrap official pip if not present
            r_pip = subprocess.run(
                [py_exe, "-m", "pip", "--version"],
                capture_output=True, text=True, creationflags=_creation_flags()
            )
            if r_pip.returncode != 0:
                self._prog(15, "Downloading official get-pip.py from bootstrap.pypa.io…")
                get_pip_path = os.path.join(self.runtime_dir, "get-pip.py")
                if not self._download_file(GET_PIP_URL, get_pip_path, "get-pip.py", 15, 20):
                    return False, "Cancelled"
                if not self._run_cmd_stream([py_exe, get_pip_path, "--no-warn-script-location"], 20, 28, "Bootstrapping pip"):
                    return False, "Failed to bootstrap pip"
                try:
                    os.remove(get_pip_path)
                except Exception:
                    pass

            # Step 3: Install PyTorch from official download.pytorch.org repository
            if self.profile == "cuda124":
                torch_idx = PYTORCH_CUDA124_INDEX
                torch_pkgs = ["torch==2.6.0+cu124", "torchvision==0.21.0+cu124"]
                title = "Installing Official PyTorch 2.6.0 (NVIDIA CUDA 12.4)"
            else:
                torch_idx = PYTORCH_CPU_INDEX
                torch_pkgs = ["torch==2.6.0+cpu", "torchvision==0.21.0+cpu"]
                title = "Installing Official PyTorch 2.6.0 (CPU)"

            pypi_idx = PYPI_MIRROR_INDEX if self.use_pypi_mirror else PYPI_OFFICIAL_INDEX
            self._prog(30, f"{title} from {torch_idx}…")
            torch_cmd = [
                py_exe, "-m", "pip", "install",
                "--no-warn-script-location",
                "--index-url", torch_idx,
                "--extra-index-url", pypi_idx,
            ] + torch_pkgs
            if not self._run_cmd_stream(torch_cmd, 30, 72, title):
                return False, f"Failed during {title}"

            # Step 4: Install official Transformers & Unlimited-SVG runtime packages
            self._prog(74, f"Installing official Transformers & SVG packages from {pypi_idx}…")
            core_cmd = [
                py_exe, "-m", "pip", "install",
                "--no-warn-script-location",
                "--index-url", pypi_idx,
            ] + CORE_PACKAGES
            if not self._run_cmd_stream(core_cmd, 74, 96, "Installing Transformers & dependencies"):
                return False, "Failed installing Transformers dependencies"

            # Step 5: Verify environment
            self._prog(98, "Verifying installed runtime environment…")
            status = validate_runtime_dir(self.runtime_dir)
            if not status["ok"]:
                return False, f"Verification failed: {status['summary']}"
            self._prog(100, status["summary"])
            return True, str(status["summary"])
        except Exception as e:
            return False, f"{type(e).__name__}: {e}"
