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
import os
import re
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


def detect_host_gpu() -> Dict[str, object]:
    """Detect NVIDIA / AMD / Intel GPU on the host PC without importing torch."""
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


_RUNTIME_PROBE_CACHE: Dict[str, Dict[str, object]] = {}


def get_cached_runtime_status(runtime_dir: str) -> Optional[Dict[str, object]]:
    if not runtime_dir:
        return None
    key = normalize_runtime_dir(runtime_dir)
    return _RUNTIME_PROBE_CACHE.get(key)


def invalidate_runtime_cache(runtime_dir: str = "") -> None:
    if not runtime_dir:
        _RUNTIME_PROBE_CACHE.clear()
    else:
        _RUNTIME_PROBE_CACHE.pop(normalize_runtime_dir(runtime_dir), None)


def validate_runtime_dir(runtime_dir: str, use_cache: bool = True) -> Dict[str, object]:
    """Validate whether runtime_dir contains a ready Python environment with torch & transformers."""
    cache_key = normalize_runtime_dir(runtime_dir) if runtime_dir else ""
    if use_cache and cache_key in _RUNTIME_PROBE_CACHE:
        return _RUNTIME_PROBE_CACHE[cache_key]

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
            "torch_version": "",
            "cuda_built": "",
            "cuda_available": False,
            "gpu_name": "",
            "missing": ["python.exe"],
            "summary": "Not installed",
        }
        if cache_key:
            _RUNTIME_PROBE_CACHE[cache_key] = res
        return res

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
                res = {
                    "ok": ok,
                    "python_exe": py,
                    "torch_version": tv,
                    "cuda_built": cb,
                    "cuda_available": ca,
                    "gpu_name": gn,
                    "missing": missing,
                    "summary": summary,
                }
                if cache_key:
                    _RUNTIME_PROBE_CACHE[cache_key] = res
                return res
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


def _resolve_pytorch_wheel_url(index_base: str, pkg: str, ver: str) -> Optional[str]:
    """Resolve the exact official cp312-win_amd64 wheel URL from download.pytorch.org."""
    try:
        idx_url = f"{index_base.rstrip('/')}/{pkg}/"
        r = requests.get(idx_url, timeout=15)
        r.raise_for_status()
        v_esc = re.escape(ver).replace(r"\+", r"(?:\+|%2B)")
        pat = rf'href=["\']([^"\']*{pkg}-{v_esc}-cp312-cp312-win_amd64\.whl[^"\']*)["\']'
        m = re.search(pat, r.text, re.I)
        if m:
            return urllib.parse.urljoin(idx_url, m.group(1)).split("#")[0]
    except Exception:
        pass
    return None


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
        self.runtime_dir = normalize_runtime_dir(runtime_dir)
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

    def _download_file(self, url: str, dest: str, label: str, pct_start: int, pct_end: int,
                       resumable: bool = True) -> bool:
        """Stream download with HTTP Range resume, sub-second progress bar updates & periodic log lines."""
        part_path = dest + ".part" if resumable else dest
        if os.path.exists(dest) and os.path.getsize(dest) > 1024:
            self.on_progress(pct_end, f"{label}: cached ({os.path.getsize(dest)/1e6:.1f} MB)")
            return True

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
            if self.profile == "cuda124":
                torch_idx = PYTORCH_CUDA124_INDEX
                torch_ver = "2.6.0+cu124"
                tv_ver = "0.21.0+cu124"
                title = "Official PyTorch 2.6.0 (NVIDIA CUDA 12.4)"
            else:
                torch_idx = PYTORCH_CPU_INDEX
                torch_ver = "2.6.0+cpu"
                tv_ver = "0.21.0+cpu"
                title = "Official PyTorch 2.6.0 (CPU)"

            pypi_idx = PYPI_MIRROR_INDEX if self.use_pypi_mirror else PYPI_OFFICIAL_INDEX
            wheel_dir = os.path.join(self.runtime_dir, "wheel_cache")
            os.makedirs(wheel_dir, exist_ok=True)

            local_wheels: List[str] = []
            for pkg_name, pkg_ver, p0, p1 in [
                ("torch", torch_ver, 23, 60),
                ("torchvision", tv_ver, 60, 64),
            ]:
                w_url = _resolve_pytorch_wheel_url(torch_idx, pkg_name, pkg_ver)
                if w_url:
                    fname = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(w_url).path))
                    dest_whl = os.path.join(wheel_dir, fname)
                    if not self._download_file(w_url, dest_whl, f"Downloading {fname}", p0, p1, resumable=True):
                        return False, f"Cancelled or failed downloading {fname}"
                    local_wheels.append(dest_whl)

            self._prog(65, f"Installing {title}…")
            if local_wheels:
                torch_cmd = [
                    py_exe, "-m", "pip", "install",
                    "--no-warn-script-location",
                    "--index-url", pypi_idx,
                    "--extra-index-url", torch_idx,
                ] + local_wheels
            else:
                torch_cmd = [
                    py_exe, "-m", "pip", "install",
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
