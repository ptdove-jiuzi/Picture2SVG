# -*- coding: utf-8 -*-
"""Multi-connection HTTP Range segmented downloader with resume & SHA-256 verification."""
import ctypes
import errno
import hashlib
import json
import math
import os
import queue
import re
import shutil
import threading
import time
from collections import deque
from typing import Callable, List, Optional

import requests

DEFAULT_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Picture2SVG/0.9.2.2"


def _preallocate_sparse(file_obj, total: int) -> bool:
    """Mark a Windows NTFS file sparse and set its logical size in <1 ms
    via SetFilePointerEx + SetEndOfFile (avoiding MSVC _chsize_s zero-fill)."""
    if total <= 0:
        return True
    if os.name == "nt":
        try:
            import msvcrt
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.DeviceIoControl.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(wintypes.DWORD),
                ctypes.c_void_p,
            ]
            k32.DeviceIoControl.restype = wintypes.BOOL
            k32.SetFilePointerEx.argtypes = [
                wintypes.HANDLE,
                ctypes.c_longlong,
                ctypes.POINTER(ctypes.c_longlong),
                wintypes.DWORD,
            ]
            k32.SetFilePointerEx.restype = wintypes.BOOL
            k32.SetEndOfFile.argtypes = [wintypes.HANDLE]
            k32.SetEndOfFile.restype = wintypes.BOOL

            handle = wintypes.HANDLE(msvcrt.get_osfhandle(file_obj.fileno()))
            bytes_ret = wintypes.DWORD(0)
            k32.DeviceIoControl(
                handle, 0x000900C4, None, 0, None, 0, ctypes.byref(bytes_ret), None
            )
            new_pos = ctypes.c_longlong(0)
            if k32.SetFilePointerEx(handle, int(total), ctypes.byref(new_pos), 0):
                if k32.SetEndOfFile(handle):
                    return True
        except Exception:
            pass
    file_obj.truncate(total)
    return False


def compute_sha256(path: str, chunk_size: int = 8 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest().lower()


def _parse_total_from_range(hdr: str) -> int:
    m = re.search(r"/(\d+)\s*$", hdr or "")
    return int(m.group(1)) if m else 0


def _split_segments(start: int, end_incl: int, connections: int, min_segment: int) -> List[List[int]]:
    if end_incl < start:
        return []
    length = end_incl - start + 1
    n_segs = max(1, min(connections * 4, math.ceil(length / max(min_segment, 1))))
    seg_len = math.ceil(length / n_segs)
    segs: List[List[int]] = []
    cur = start
    while cur <= end_incl:
        s_end = min(end_incl, cur + seg_len - 1)
        segs.append([cur, s_end, 0])
        cur = s_end + 1
    return segs


class SegmentedDownloader:
    """Download a file using parallel HTTP Range connections with crash-safe resume."""

    def __init__(
        self,
        url: str,
        dest: str,
        expected_size: int = 0,
        connections: int = 8,
        min_segment: int = 8 << 20,
        progress: Optional[Callable[[int, int, float, int], None]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
        log: Optional[Callable[[str], None]] = None,
        user_agent: str = DEFAULT_UA,
        sha256: str = "",
    ):
        self.url = url
        self.dest = dest
        self.expected_size = int(expected_size or 0)
        self.connections = max(1, min(int(connections or 8), 16))
        self.min_segment = max(1 << 20, int(min_segment or (8 << 20)))
        self.progress = progress or (lambda _d, _t, _s, _c: None)
        self.should_cancel = should_cancel or (lambda: False)
        self.log = log or (lambda _m: None)
        self.user_agent = user_agent or DEFAULT_UA
        self.sha256 = (sha256 or "").strip().lower()

        self._lock = threading.Lock()
        self._url_lock = threading.Lock()
        self._stop = threading.Event()
        self._failed = False
        self._fail_reason = ""
        self._final_url = url
        self._active_conns = 0

    def _headers(self, extra: Optional[dict] = None) -> dict:
        h = {"User-Agent": self.user_agent}
        if extra:
            h.update(extra)
        return h

    def _probe(self):
        with requests.get(
            self.url,
            headers=self._headers({"Range": "bytes=0-0"}),
            stream=True,
            timeout=(15, 30),
            allow_redirects=True,
        ) as r:
            r.raise_for_status()
            final_url = r.url
            if r.status_code == 206:
                total = _parse_total_from_range(r.headers.get("Content-Range", ""))
                if total <= 0:
                    total = self.expected_size
                return True, final_url, total
            clen = int(r.headers.get("Content-Length", 0) or 0)
            total = clen if clen > 0 else self.expected_size
            return False, final_url, total

    def _refresh_final_url(self) -> str:
        with self._url_lock:
            try:
                _ok, u, _tot = self._probe()
                if u:
                    self._final_url = u
            except Exception:
                pass
            return self._final_url

    def _single_stream_fallback(self, url: str, part_path: str, total: int) -> bool:
        for attempt in range(15):
            if self.should_cancel() or self._stop.is_set():
                return False
            try:
                have = os.path.getsize(part_path) if os.path.exists(part_path) else 0
                if total > 0 and have > total:
                    have = 0
                hdrs = self._headers({"Range": f"bytes={have}-"} if have > 0 else None)
                mode = "ab" if have > 0 else "wb"
                with requests.get(url, headers=hdrs, stream=True, timeout=(20, 90), allow_redirects=True) as r:
                    if have > 0 and r.status_code == 200:
                        have, mode = 0, "wb"
                    r.raise_for_status()
                    clen = int(r.headers.get("Content-Length", 0) or 0)
                    tot = (have + clen) if (clen > 0 and r.status_code == 206) else (clen or total)
                    done = have
                    samples = deque([(time.time(), done)], maxlen=32)
                    last_ui = 0.0
                    with open(part_path, mode) as f:
                        for chunk in r.iter_content(chunk_size=1 << 19):
                            if self.should_cancel() or self._stop.is_set():
                                return False
                            if not chunk:
                                continue
                            f.write(chunk)
                            done += len(chunk)
                            now = time.time()
                            samples.append((now, done))
                            if now - last_ui >= 0.25:
                                last_ui = now
                                while len(samples) > 2 and now - samples[0][0] > 3.0:
                                    samples.popleft()
                                dt = max(now - samples[0][0], 0.05)
                                spd = max(0.0, (done - samples[0][1]) / dt)
                                self.progress(done, tot, spd, 1)
                if total <= 0 or os.path.getsize(part_path) == total:
                    return self._finalize(part_path, None)
            except Exception as e:
                self.log(f"Download retry ({attempt + 1}): {e}")
                time.sleep(min(2 + attempt, 10))
        return False

    def _finalize(self, part_path: str, state_path: Optional[str]) -> bool:
        if self.sha256:
            try:
                got = compute_sha256(part_path)
            except Exception as e:
                self.log(f"SHA-256 read error: {e}")
                return False
            if got != self.sha256:
                self.log(f"SHA-256 mismatch: expected {self.sha256[:16]}…, got {got[:16]}… — deleting corrupted file")
                for p in (part_path, state_path):
                    if p and os.path.exists(p):
                        try:
                            os.remove(p)
                        except Exception:
                            pass
                return False
        os.replace(part_path, self.dest)
        if state_path and os.path.exists(state_path):
            try:
                os.remove(state_path)
            except Exception:
                pass
        return True

    @staticmethod
    def _save_state(state_path: str, total: int, segments: List[List[int]]):
        tmp = state_path + ".tmp"
        payload = {"size": total, "segments": segments}
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        os.replace(tmp, state_path)

    def _load_or_init_segments(self, part_path: str, state_path: str, total: int) -> List[List[int]]:
        if os.path.exists(state_path) and os.path.exists(part_path):
            try:
                if os.path.getsize(part_path) == total:
                    data = json.load(open(state_path, "r", encoding="utf-8"))
                    if int(data.get("size", -1)) == total and isinstance(data.get("segments"), list):
                        segs = [[int(a), int(b), int(c)] for a, b, c in data["segments"]]
                        if segs and segs[0][0] == 0 and segs[-1][1] == total - 1:
                            return segs
            except Exception:
                pass

        segs: List[List[int]] = []
        if os.path.exists(part_path):
            have = min(os.path.getsize(part_path), total)
            if 0 < have < total:
                with open(part_path, "r+b") as f:
                    _preallocate_sparse(f, total)
                segs = [[0, have - 1, have]] + _split_segments(have, total - 1, self.connections, self.min_segment)
                self._save_state(state_path, total, segs)
                return segs
            if have == total and total > 0:
                return [[0, total - 1, total]]

        with open(part_path, "wb") as f:
            _preallocate_sparse(f, total)
        segs = _split_segments(0, total - 1, self.connections, self.min_segment)
        self._save_state(state_path, total, segs)
        return segs

    def run(self) -> bool:
        dest_dir = os.path.dirname(self.dest)
        if dest_dir:
            os.makedirs(dest_dir, exist_ok=True)

        if os.path.exists(self.dest):
            sz = os.path.getsize(self.dest)
            if (self.expected_size > 0 and sz == self.expected_size) or (self.expected_size == 0 and sz > 0):
                if not self.sha256 or compute_sha256(self.dest) == self.sha256:
                    self.progress(sz, sz, 0.0, 0)
                    return True

        part_path = self.dest + ".part"
        state_path = self.dest + ".part.json"

        supports_range = False
        total = self.expected_size
        for attempt in range(5):
            if self.should_cancel():
                return False
            try:
                supports_range, self._final_url, total = self._probe()
                break
            except Exception as e:
                self.log(f"Probe retry ({attempt + 1}): {e}")
                time.sleep(min(1 + attempt, 5))
        else:
            return False

        if not supports_range or total <= 0:
            return self._single_stream_fallback(self._final_url, part_path, total)

        segments = self._load_or_init_segments(part_path, state_path, total)
        pending = [i for i, (s, e, d) in enumerate(segments) if d < (e - s + 1)]
        if not pending:
            if os.path.getsize(part_path) == total:
                ok = self._finalize(part_path, state_path)
                if ok:
                    self.progress(total, total, 0.0, 0)
                return ok

        already_done = sum(s[2] for s in segments)
        needed = max(0, total - already_done) + (32 << 20)
        try:
            free_bytes = shutil.disk_usage(dest_dir or ".").free
            if free_bytes < needed:
                msg = (
                    f"Insufficient disk space: need {needed / 1e6:.1f} MB, "
                    f"free {free_bytes / 1e6:.1f} MB"
                )
                self.log(msg)
                return False
        except Exception:
            pass

        q_idx: "queue.Queue[int]" = queue.Queue()
        for idx in pending:
            q_idx.put(idx)

        n_workers = min(self.connections, len(pending))
        self._stop.clear()
        self._failed = False
        self._active_conns = 0

        def worker():
            sess = requests.Session()
            try:
                with open(part_path, "r+b") as f:
                    while not self._stop.is_set() and not self.should_cancel():
                        try:
                            idx = q_idx.get_nowait()
                        except queue.Empty:
                            break

                        seg_ok = False
                        for attempt in range(30):
                            if self._stop.is_set() or self.should_cancel():
                                break
                            with self._lock:
                                s, e, d = segments[idx]
                                pos = s + d
                                rem = e - pos + 1
                            if rem <= 0:
                                seg_ok = True
                                break

                            try:
                                with self._lock:
                                    self._active_conns += 1
                                try:
                                    cur_url = self._final_url
                                    with sess.get(
                                        cur_url,
                                        headers=self._headers({"Range": f"bytes={pos}-{e}"}),
                                        stream=True,
                                        timeout=(15, 60),
                                        allow_redirects=True,
                                    ) as r:
                                        if r.status_code in (401, 403, 410):
                                            self._refresh_final_url()
                                            raise RuntimeError(f"HTTP {r.status_code} (refreshed URL)")
                                        if r.status_code != 206:
                                            raise RuntimeError(f"Unexpected HTTP {r.status_code} for Range")
                                        for chunk in r.iter_content(chunk_size=1 << 19):  # 512 KB
                                            if self._stop.is_set() or self.should_cancel():
                                                break
                                            if not chunk:
                                                continue
                                            if len(chunk) > rem:
                                                chunk = chunk[:rem]
                                            f.seek(pos)
                                            f.write(chunk)
                                            written = len(chunk)
                                            pos += written
                                            rem -= written
                                            with self._lock:
                                                segments[idx][2] += written
                                            if rem <= 0:
                                                break
                                finally:
                                    with self._lock:
                                        self._active_conns = max(0, self._active_conns - 1)
                                if rem <= 0:
                                    seg_ok = True
                                    break
                            except OSError as exc:
                                if getattr(exc, "errno", None) == errno.ENOSPC:
                                    with self._lock:
                                        self._failed = True
                                        self._fail_reason = f"Disk full: {exc}"
                                    self.log(self._fail_reason)
                                    self._stop.set()
                                    break
                                if attempt in (0, 4, 14, 29):
                                    self.log(f"Seg {idx} retry ({attempt + 1}): {exc}")
                                wait_s = min(1.0 + 0.5 * attempt, 10.0)
                                t_end = time.time() + wait_s
                                while time.time() < t_end and not self._stop.is_set() and not self.should_cancel():
                                    time.sleep(0.1)
                            except Exception as exc:
                                if attempt in (0, 4, 14, 29):
                                    self.log(f"Seg {idx} retry ({attempt + 1}): {exc}")
                                wait_s = min(1.0 + 0.5 * attempt, 10.0)
                                t_end = time.time() + wait_s
                                while time.time() < t_end and not self._stop.is_set() and not self.should_cancel():
                                    time.sleep(0.1)

                        if not seg_ok and not self._stop.is_set() and not self.should_cancel():
                            with self._lock:
                                self._failed = True
                                self._fail_reason = f"Segment {idx} failed after 30 retries"
                            self._stop.set()
                            break
            finally:
                sess.close()

        threads = [threading.Thread(target=worker, daemon=True) for _ in range(n_workers)]
        for t in threads:
            t.start()

        with self._lock:
            init_done = sum(s[2] for s in segments)
        samples = deque([(time.time(), init_done)], maxlen=40)
        last_save = time.time()

        while any(t.is_alive() for t in threads):
            if self.should_cancel():
                self._stop.set()
                break
            time.sleep(0.25)
            with self._lock:
                done = sum(s[2] for s in segments)
                conns = self._active_conns
            now = time.time()
            samples.append((now, done))
            while len(samples) > 2 and now - samples[0][0] > 3.0:
                samples.popleft()
            dt = max(now - samples[0][0], 0.05)
            spd = max(0.0, (done - samples[0][1]) / dt)
            self.progress(done, total, spd, conns)
            if now - last_save >= 1.0:
                last_save = now
                with self._lock:
                    snap = [list(s) for s in segments]
                try:
                    self._save_state(state_path, total, snap)
                except Exception:
                    pass

        for t in threads:
            t.join(timeout=10)

        with self._lock:
            snap = [list(s) for s in segments]
            done = sum(s[2] for s in snap)
        try:
            self._save_state(state_path, total, snap)
        except Exception:
            pass

        if self._stop.is_set() or self.should_cancel() or self._failed:
            if self._fail_reason:
                self.log(self._fail_reason)
            return False

        if any(s[2] < (s[1] - s[0] + 1) for s in snap):
            return False
        if not os.path.exists(part_path) or os.path.getsize(part_path) != total:
            return False

        ok = self._finalize(part_path, state_path)
        if ok:
            self.progress(total, total, 0.0, 0)
        return ok
