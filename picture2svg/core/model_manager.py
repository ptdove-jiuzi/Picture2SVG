# -*- coding: utf-8 -*-
"""Model directory management for baidu/Unlimited-SVG.

The software never bundles model weights. Users either point the app at an
existing snapshot directory or download the weights through this module
(Auto fastest mirror / HuggingFace / hf-mirror.com / ModelScope,
multi-connection resumable HTTP).
"""
import concurrent.futures
import json
import os
import re
import shutil
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

import requests

MODEL_REPO_ID = "baidu/Unlimited-SVG"

# exact snapshot layout (name -> expected byte size), from the official repo tree
REQUIRED_FILES = {
    "config.json": 2898,
    "configuration.json": 76,
    "configuration_deepseek_v2.py": 10646,
    "conversation.py": 9253,
    "deepencoder.py": 38008,
    "modeling_deepseekv2.py": 82954,
    "modeling_unlimitedsvg.py": 40143,
    "processor_config.json": 460,
    "special_tokens_map.json": 801,
    "tokenizer.json": 10350376,
    "tokenizer_config.json": 760325,
    "model.safetensors.index.json": 257611,
    "model-00001-of-000001.safetensors": 6672547088,
}
# cosmetic but useful (license + card); size 0 = any non-empty size accepted
EXTRA_FILES = {
    "LICENSE": 1060,
    "README.md": 0,
}

SOURCES = {
    "hf":        "https://huggingface.co/{}/resolve/main/{{}}",
    "hf-mirror": "https://hf-mirror.com/{}/resolve/main/{{}}",
    "modelscope": "https://modelscope.cn/models/baidu/Unlimited-SVG/resolve/master/{}",
}
SOURCES["hf"] = SOURCES["hf"].format(MODEL_REPO_ID)
SOURCES["hf-mirror"] = SOURCES["hf-mirror"].format(MODEL_REPO_ID)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Picture2SVG-model-downloader/1.0"


def _file_ok(path: str, expected: int) -> bool:
    if not os.path.exists(path):
        return False
    if os.path.getsize(path) == expected:
        return True
    # tolerate our own CPU patch: the original bytes live in the .bak
    bak = path + ".bak"
    if os.path.exists(bak) and os.path.getsize(bak) == expected:
        return True
    return False


def validate_model_dir(model_dir: str) -> Tuple[bool, List[str]]:
    """Return (ok, missing_files). ok == every REQUIRED file exists with the right size."""
    if not model_dir or not os.path.isdir(model_dir):
        return False, list(REQUIRED_FILES.keys())
    missing = []
    for name, expected in REQUIRED_FILES.items():
        if not _file_ok(os.path.join(model_dir, name), expected):
            missing.append(name)
    return (not missing), missing


def missing_bytes(model_dir: str) -> int:
    total = 0
    for name, expected in REQUIRED_FILES.items():
        p = os.path.join(model_dir, name)
        if _file_ok(p, expected):
            continue
        have = os.path.getsize(p) if os.path.exists(p) else 0
        part_json = p + ".part.json"
        if os.path.exists(part_json):
            try:
                data = json.load(open(part_json, "r", encoding="utf-8"))
                have = max(have, sum(int(s[2]) for s in data.get("segments", [])))
            except Exception:
                pass
        elif os.path.exists(p + ".part"):
            have = max(have, os.path.getsize(p + ".part"))
        if have < expected:
            total += expected - have
    return total


def pick_source_order(timeout: float = 8.0) -> List[Tuple[str, float]]:
    """Measure download throughput (MB/s) across all official mirrors in parallel."""
    probe_file = "model-00001-of-000001.safetensors"

    def _bench(src: str) -> Tuple[str, float]:
        url = SOURCES[src].format(probe_file)
        t0 = time.time()
        n = 0
        try:
            with requests.get(
                url,
                headers={"Range": "bytes=0-4194303", "User-Agent": UA},
                stream=True,
                timeout=(timeout, timeout),
                allow_redirects=True,
            ) as r:
                if r.status_code not in (200, 206):
                    return src, 0.0
                for chunk in r.iter_content(chunk_size=1 << 16):
                    if not chunk:
                        continue
                    n += len(chunk)
                    if time.time() - t0 >= 3.5:
                        break
            dt = max(time.time() - t0, 0.05)
            return src, round(n / dt / 1e6, 2)
        except Exception:
            return src, 0.0

    results: List[Tuple[str, float]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        futs = [pool.submit(_bench, s) for s in SOURCES]
        for f in concurrent.futures.as_completed(futs):
            try:
                results.append(f.result())
            except Exception:
                pass
    results.sort(key=lambda x: x[1], reverse=True)
    return results


class ModelDownloader:
    """Resumable multi-source & multi-connection downloader. Run run() in a worker thread."""

    def __init__(self, model_dir: str, source: str = "auto",
                 progress: Optional[Callable[[dict], None]] = None,
                 should_cancel: Optional[Callable[[], bool]] = None,
                 connections: int = 8):
        self.model_dir = model_dir
        self.source = source if (source == "auto" or source in SOURCES) else "auto"
        self.progress = progress or (lambda d: None)
        self.should_cancel = should_cancel or (lambda: False)
        self.connections = max(1, min(int(connections or 8), 16))
        self._cancel = False
        self._lock = threading.Lock()
        self._done_by_file: Dict[str, int] = {}
        self._overall_total = sum(REQUIRED_FILES.values())

    def cancel(self):
        self._cancel = True

    def _report(self, **kw):
        self.progress(kw)

    def _init_done_map(self):
        with self._lock:
            self._done_by_file.clear()
            for name, expected in REQUIRED_FILES.items():
                p = os.path.join(self.model_dir, name)
                if _file_ok(p, expected):
                    self._done_by_file[name] = expected
                elif os.path.exists(p + ".part.json"):
                    try:
                        data = json.load(open(p + ".part.json", "r", encoding="utf-8"))
                        self._done_by_file[name] = min(expected, sum(int(s[2]) for s in data.get("segments", [])))
                    except Exception:
                        self._done_by_file[name] = 0
                elif os.path.exists(p + ".part"):
                    self._done_by_file[name] = min(expected, os.path.getsize(p + ".part"))
                else:
                    self._done_by_file[name] = 0

    def _update_done(self, name: str, done: int) -> int:
        with self._lock:
            if name in REQUIRED_FILES:
                self._done_by_file[name] = min(done, REQUIRED_FILES[name])
            return sum(self._done_by_file.values())

    def _fetch(self, name: str, expected: int, sources: Optional[List[str]] = None) -> bool:
        final_path = os.path.join(self.model_dir, name)
        part_path = final_path + ".part"

        def _complete(size: int) -> bool:
            return size == expected if expected > 0 else size > 0

        if _file_ok(final_path, expected) or (os.path.exists(final_path) and _complete(os.path.getsize(final_path))):
            if expected > 0:
                self._update_done(name, expected)
            return True

        order = list(sources) if sources else (
            [self.source] + [s for s in SOURCES if s != self.source]
            if self.source in SOURCES else list(SOURCES.keys())
        )

        # Large file (>= 64 MB): multi-connection SegmentedDownloader with source fallback
        if expected >= (64 << 20):
            # Lazy import so frozen worker_src does not require fast_download at import time
            from picture2svg.core.fast_download import SegmentedDownloader

            for src in order:
                if self._cancel or self.should_cancel():
                    self._report(kind="cancelled", name=name)
                    return False
                url = SOURCES[src].format(name)

                def _seg_prog(done, total, spd_bps, conns, _src=src):
                    ov_done = self._update_done(name, done)
                    self._report(
                        kind="progress", name=name, done=done, total=total,
                        overall_done=ov_done, overall_total=self._overall_total,
                        speed=spd_bps, conns=conns, source=_src,
                    )

                dl = SegmentedDownloader(
                    url=url,
                    dest=final_path,
                    expected_size=expected,
                    connections=self.connections,
                    progress=_seg_prog,
                    should_cancel=lambda: self._cancel or self.should_cancel(),
                    log=lambda msg, _src=src: self._report(kind="retry", name=name, error=f"[{_src}] {msg}"),
                    user_agent=UA,
                )
                if dl.run():
                    ov_done = self._update_done(name, expected)
                    self._report(kind="file_done", name=name, source=src,
                                 overall_done=ov_done, overall_total=self._overall_total)
                    return True
                if self._cancel or self.should_cancel():
                    self._report(kind="cancelled", name=name)
                    return False
            return False

        # Small files (< 64 MB): resumable single-stream with source fallback
        for src in order:
            attempt = 0
            while not self._cancel and not self.should_cancel() and attempt < 8:
                attempt += 1
                try:
                    have = os.path.getsize(part_path) if os.path.exists(part_path) else 0
                    if expected > 0 and have > expected:
                        have = 0
                    headers = {"User-Agent": UA}
                    mode = "wb"
                    if have > 0:
                        headers["Range"] = f"bytes={have}-"
                        mode = "ab"
                    url = SOURCES[src].format(name)
                    with requests.get(url, headers=headers, stream=True, timeout=(15, 60), allow_redirects=True) as r:
                        if have > 0 and r.status_code == 200:  # server ignored Range
                            have, mode = 0, "wb"
                        r.raise_for_status()
                        done = have
                        last_done = done
                        t0 = time.time()
                        with open(part_path, mode) as f:
                            for chunk in r.iter_content(chunk_size=1 << 18):
                                if self._cancel or self.should_cancel():
                                    self._report(kind="cancelled", name=name)
                                    return False
                                if not chunk:
                                    continue
                                f.write(chunk)
                                done += len(chunk)
                                now = time.time()
                                if now - t0 >= 0.4:
                                    ov_done = self._update_done(name, done)
                                    self._report(
                                        kind="progress", name=name, done=done, total=expected,
                                        overall_done=ov_done, overall_total=self._overall_total,
                                        speed=(done - last_done) / max(now - t0, 0.05),
                                        conns=1, source=src,
                                    )
                                    last_done = done
                                    t0 = now
                    if _complete(os.path.getsize(part_path)):
                        os.replace(part_path, final_path)
                        ov_done = self._update_done(name, expected if expected > 0 else os.path.getsize(final_path))
                        self._report(kind="file_done", name=name, source=src,
                                     overall_done=ov_done, overall_total=self._overall_total)
                        return True
                    self._report(kind="retry", name=name,
                                 done=os.path.getsize(part_path), total=expected)
                except Exception as e:
                    self._report(kind="retry", name=name, error=f"[{src}] {e}")
                    time.sleep(min(1 + attempt, 6))
        return False

    def run(self) -> bool:
        os.makedirs(self.model_dir, exist_ok=True)
        self._init_done_map()
        self._report(kind="start", total_missing=missing_bytes(self.model_dir),
                     overall_total=self._overall_total)

        if self.source == "auto":
            results = pick_source_order()
            self._report(kind="probe", results=results)
            order = [s for s, _ in results] or list(SOURCES.keys())
        else:
            order = [self.source] + [s for s in SOURCES if s != self.source]

        small_files = [(n, sz) for n, sz in REQUIRED_FILES.items() if sz < (64 << 20)]
        big_files = [(n, sz) for n, sz in REQUIRED_FILES.items() if sz >= (64 << 20)]

        if small_files:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                futs = {pool.submit(self._fetch, n, sz, order): n for n, sz in small_files}
                for fut in concurrent.futures.as_completed(futs):
                    if self._cancel or self.should_cancel():
                        self._report(kind="cancelled", name=futs[fut])
                        return False
                    if not fut.result():
                        return False

        for name, size in big_files:
            if self._cancel or self.should_cancel():
                self._report(kind="cancelled", name=name)
                return False
            if not self._fetch(name, size, order):
                return False

        for name, size in EXTRA_FILES.items():   # best-effort
            try:
                self._fetch(name, size, order)
            except Exception:
                pass
        ok, _ = validate_model_dir(self.model_dir)
        self._report(kind="finished", ok=ok)
        return ok


# ---------------------------------------------------------------------------
# CPU-compatibility patch for the official remote code.
#
# modeling_unlimitedsvg.py hard-codes one .cuda() inside UnlimitedSVGModel.forward.
# On CPU (or any non-default device) this crashes; we rewrite it to follow
# inputs_embeds' device. GPU behaviour is unchanged. Idempotent; keeps a .bak.
# ---------------------------------------------------------------------------

PATCH_TARGET = "modeling_unlimitedsvg.py"
PATCH_ORIGINAL = (
    "inputs_embeds[idx].masked_scatter_(images_seq_mask[idx].unsqueeze(-1).cuda(), "
    "images_in_this_batch)"
)
PATCH_FIXED = (
    "inputs_embeds[idx].masked_scatter_(images_seq_mask[idx].unsqueeze(-1).to("
    "inputs_embeds.device), images_in_this_batch)"
)


def ensure_cpu_patch(model_dir: str) -> str:
    """Apply the device patch. Returns 'patched' | 'already' | 'missing'."""
    path = os.path.join(model_dir, PATCH_TARGET)
    if not os.path.exists(path):
        return "missing"
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    if PATCH_FIXED in src:
        return "already"
    if PATCH_ORIGINAL not in src:
        return "already"  # unknown layout — assume upstream fixed it
    bak = path + ".bak"
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
    src = src.replace(PATCH_ORIGINAL, PATCH_FIXED)
    # belt and suspenders: the same line might appear via a different indentation
    src = re.sub(
        r"images_seq_mask\[idx\]\.unsqueeze\(-1\)\.cuda\(\)",
        "images_seq_mask[idx].unsqueeze(-1).to(inputs_embeds.device)",
        src,
    )
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(src)
    os.replace(tmp, path)
    return "patched"
