# -*- coding: utf-8 -*-
"""GitHub release checker & one-click updater for Picture2SVG."""
import os
import re
import subprocess
import sys
import tempfile
from typing import Callable, Dict, Optional, Tuple

import requests

from picture2svg import __version__
from picture2svg.core.fast_download import SegmentedDownloader

GITHUB_REPO = "ptdove-jiuzi/Picture2SVG"
RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_LATEST_WEB = f"https://github.com/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"
UA = f"Picture2SVG/{__version__}"


def parse_version(ver: str) -> Tuple[int, ...]:
    s = str(ver or "").strip().lstrip("vV")
    core = re.split(r"[^0-9.]", s, maxsplit=1)[0]
    parts = [int(p) for p in core.split(".") if p.isdigit()]
    return tuple(parts) if parts else (0,)


def is_newer(latest: str, current: str) -> bool:
    a = list(parse_version(latest))
    b = list(parse_version(current))
    n = max(len(a), len(b))
    a.extend([0] * (n - len(a)))
    b.extend([0] * (n - len(b)))
    return tuple(a) > tuple(b)


def _probe_asset_size(url: str, timeout: float = 10.0) -> int:
    try:
        with requests.get(
            url,
            headers={"Range": "bytes=0-0", "User-Agent": UA},
            stream=True,
            timeout=(timeout, timeout),
            allow_redirects=True,
        ) as r:
            if r.status_code == 206:
                m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range", ""))
                if m:
                    return int(m.group(1))
            if r.status_code == 200:
                cl = int(r.headers.get("Content-Length", 0) or 0)
                if cl > 0:
                    return cl
    except Exception:
        pass
    return 0


def check_latest_release(current_version: str = __version__, timeout: float = 12.0) -> Dict[str, object]:
    """Query GitHub latest release via REST API with 302 web-redirect fallback."""
    last_err = ""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": UA}

    # 1. Primary: GitHub REST API
    for _ in range(2):
        try:
            r = requests.get(RELEASES_API, headers=headers, timeout=timeout)
            if r.status_code == 200:
                data = r.json() or {}
                tag = str(data.get("tag_name", "") or "").strip()
                latest = tag.lstrip("vV")
                assets: Dict[str, Dict[str, object]] = {}
                for a in data.get("assets") or []:
                    name = str(a.get("name", "") or "")
                    dl = str(a.get("browser_download_url", "") or "")
                    if name and dl:
                        assets[name] = {"url": dl, "size": int(a.get("size", 0) or 0)}
                return {
                    "ok": True,
                    "error": "",
                    "current_version": current_version,
                    "latest_version": latest,
                    "tag": tag,
                    "has_update": bool(latest and is_newer(latest, current_version)),
                    "release_url": str(data.get("html_url", "") or RELEASES_PAGE),
                    "published_at": str(data.get("published_at", "") or ""),
                    "notes": str(data.get("body", "") or "").strip(),
                    "assets": assets,
                    "source": "api",
                }
            last_err = f"GitHub API HTTP {r.status_code}"
            if r.status_code in (403, 429):
                break
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"

    # 2. Fallback: HTTP 302 redirect from /releases/latest (immune to API rate-limits)
    for _ in range(3):
        try:
            r = requests.get(
                RELEASES_LATEST_WEB,
                headers={"User-Agent": UA},
                allow_redirects=False,
                timeout=timeout,
            )
            loc = r.headers.get("location") or r.headers.get("Location") or ""
            m = re.search(r"/releases/tag/([^/?#\s]+)", loc)
            if m:
                tag = m.group(1).strip()
                latest = tag.lstrip("vV")
                assets = {}
                for fname in ("Picture2SVG.exe", "Picture2SVG-Setup.exe"):
                    url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/{fname}"
                    sz = _probe_asset_size(url, timeout=timeout)
                    if sz > 0:
                        assets[fname] = {"url": url, "size": sz}
                return {
                    "ok": True,
                    "error": "",
                    "current_version": current_version,
                    "latest_version": latest,
                    "tag": tag,
                    "has_update": bool(latest and is_newer(latest, current_version)),
                    "release_url": f"https://github.com/{GITHUB_REPO}/releases/tag/{tag}",
                    "published_at": "",
                    "notes": "",
                    "assets": assets,
                    "source": "web_redirect",
                }
            last_err = f"Redirect check HTTP {r.status_code}"
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"

    return {
        "ok": False,
        "error": last_err or "Failed to reach GitHub",
        "current_version": current_version,
        "latest_version": "",
        "tag": "",
        "has_update": False,
        "release_url": RELEASES_PAGE,
        "published_at": "",
        "notes": "",
        "assets": {},
        "source": "",
    }


def _is_dir_writable(path: str) -> bool:
    if not path or not os.path.isdir(path):
        return False
    probe = os.path.join(path, f".p2svg_write_test_{os.getpid()}")
    try:
        with open(probe, "wb") as f:
            f.write(b"ok")
        os.remove(probe)
        return True
    except Exception:
        try:
            if os.path.exists(probe):
                os.remove(probe)
        except Exception:
            pass
        return False


def choose_update_asset(
    release_info: Dict[str, object],
    frozen: Optional[bool] = None,
    exe_path: Optional[str] = None,
) -> Dict[str, object]:
    """Select download target and update mode based on frozen state and write permissions."""
    is_frozen = getattr(sys, "frozen", False) if frozen is None else bool(frozen)
    cur_exe = os.path.abspath(exe_path or sys.executable)
    exe_dir = os.path.dirname(cur_exe)
    assets: Dict[str, dict] = dict(release_info.get("assets") or {})
    temp_dir = os.path.join(tempfile.gettempdir(), "Picture2SVG_update")

    if is_frozen and _is_dir_writable(exe_dir) and "Picture2SVG.exe" in assets:
        info = assets["Picture2SVG.exe"]
        return {
            "mode": "replace_exe",
            "asset_name": "Picture2SVG.exe",
            "url": str(info.get("url", "")),
            "size": int(info.get("size", 0) or 0),
            "dest_path": os.path.join(exe_dir, "Picture2SVG.exe.new"),
            "current_exe": cur_exe,
        }

    if is_frozen and "Picture2SVG-Setup.exe" in assets:
        info = assets["Picture2SVG-Setup.exe"]
        return {
            "mode": "run_installer",
            "asset_name": "Picture2SVG-Setup.exe",
            "url": str(info.get("url", "")),
            "size": int(info.get("size", 0) or 0),
            "dest_path": os.path.join(temp_dir, "Picture2SVG-Setup.exe"),
            "current_exe": cur_exe,
        }

    # Source / dev mode (never overwrite python.exe)
    pick_name = "Picture2SVG-Setup.exe" if "Picture2SVG-Setup.exe" in assets else (
        "Picture2SVG.exe" if "Picture2SVG.exe" in assets else ""
    )
    info = assets.get(pick_name, {})
    return {
        "mode": "download_only",
        "asset_name": pick_name,
        "url": str(info.get("url", "")),
        "size": int(info.get("size", 0) or 0),
        "dest_path": os.path.join(temp_dir, pick_name) if pick_name else "",
        "current_exe": cur_exe,
    }


def download_update(
    release_info: Dict[str, object],
    progress: Optional[Callable[[int, str], None]] = None,
    should_cancel: Optional[Callable[[], bool]] = None,
    log: Optional[Callable[[str], None]] = None,
    frozen: Optional[bool] = None,
    exe_path: Optional[str] = None,
) -> Tuple[bool, str, str]:
    """Download the appropriate update executable. Returns (ok, mode_or_err, dest_path)."""
    plan = choose_update_asset(release_info, frozen=frozen, exe_path=exe_path)
    url = str(plan.get("url", "") or "")
    dest = str(plan.get("dest_path", "") or "")
    exp_sz = int(plan.get("size", 0) or 0)
    mode = str(plan.get("mode", "download_only"))
    asset_name = str(plan.get("asset_name", "update.exe"))

    if not url or not dest:
        return False, "No downloadable release asset found", ""

    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest):
        try:
            os.remove(dest)
        except Exception:
            pass

    def _on_prog(done: int, total: int, spd_bps: float, conns: int):
        if progress:
            pct = int(100 * done / max(total, 1)) if total > 0 else 0
            spd = spd_bps / 1e6
            c_txt = f" · {conns} conn" if conns > 1 else ""
            progress(
                max(1, min(99, pct)),
                f"{asset_name}: {done / 1e6:.1f} / {total / 1e6:.1f} MB{c_txt} ({spd:.1f} MB/s)",
            )

    dl = SegmentedDownloader(
        url=url,
        dest=dest,
        expected_size=exp_sz,
        connections=8,
        progress=_on_prog,
        should_cancel=should_cancel,
        log=log,
        user_agent=UA,
    )
    ok = dl.run()
    if not ok:
        return False, "Download cancelled or failed", ""

    if not os.path.isfile(dest):
        return False, "Downloaded file missing", ""
    actual_sz = os.path.getsize(dest)
    if exp_sz > 0 and actual_sz != exp_sz:
        return False, f"Size mismatch: {actual_sz} != {exp_sz}", ""
    try:
        with open(dest, "rb") as f:
            hdr = f.read(2)
        if hdr != b"MZ":
            return False, "Downloaded file is not a valid Windows executable", ""
    except Exception as e:
        return False, str(e), ""

    if progress:
        progress(100, f"{asset_name} ready ({actual_sz / 1e6:.1f} MB)")
    return True, mode, dest


def build_replace_bat(current_exe: str, new_exe: str, pid: int) -> str:
    """Build Windows self-replacing batch script executed after app exit."""
    old_exe = current_exe + ".old"
    return (
        "@echo off\r\n"
        "setlocal\r\n"
        f'set "CUR={current_exe}"\r\n'
        f'set "NEW={new_exe}"\r\n'
        f'set "OLD={old_exe}"\r\n'
        "for /L %%i in (1,1,30) do (\r\n"
        f'  tasklist /FI "PID eq {int(pid)}" 2>NUL | find "{int(pid)}" >NUL\r\n'
        "  if errorlevel 1 goto :ready\r\n"
        "  timeout /t 1 /nobreak >NUL\r\n"
        ")\r\n"
        ":ready\r\n"
        'if exist "%OLD%" del /f /q "%OLD%" >NUL 2>&1\r\n'
        'move /y "%CUR%" "%OLD%" >NUL 2>&1\r\n'
        'move /y "%NEW%" "%CUR%" >NUL 2>&1\r\n'
        'if exist "%CUR%" start "" "%CUR%"\r\n'
        'if exist "%OLD%" del /f /q "%OLD%" >NUL 2>&1\r\n'
        '(goto) 2>nul & del "%~f0"\r\n'
    )


def apply_downloaded_update(
    mode: str,
    downloaded_path: str,
    current_exe: str = "",
    pid: Optional[int] = None,
) -> Tuple[bool, str]:
    """Apply downloaded update according to mode."""
    if mode == "replace_exe":
        cur = os.path.abspath(current_exe or sys.executable)
        proc_pid = int(pid if pid is not None else os.getpid())
        bat_path = os.path.join(tempfile.gettempdir(), "p2svg_apply_update.bat")
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(build_replace_bat(cur, os.path.abspath(downloaded_path), proc_pid))
        flags = 0x08000000 | 0x00000008  # CREATE_NO_WINDOW | DETACHED_PROCESS
        subprocess.Popen(["cmd.exe", "/c", bat_path], creationflags=flags, close_fds=True)
        return True, "restarting"

    if mode == "run_installer":
        if os.name == "nt":
            os.startfile(os.path.abspath(downloaded_path))
        else:
            subprocess.Popen([os.path.abspath(downloaded_path)])
        return True, "installer_launched"

    return True, os.path.abspath(downloaded_path)
