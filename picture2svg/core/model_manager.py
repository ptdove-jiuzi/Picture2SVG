# -*- coding: utf-8 -*-
"""Model directory management for baidu/Unlimited-SVG.

The software never bundles model weights. Users either point the app at an
existing snapshot directory or download the weights through this module
(HuggingFace / hf-mirror.com / ModelScope, resumable direct HTTP).
"""
import os
import re
import shutil
import threading
import time
from typing import Callable, List, Optional, Tuple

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
        if os.path.exists(p + ".part"):
            have = max(have, os.path.getsize(p + ".part"))
        if have < expected:
            total += expected - have
    return total


class ModelDownloader:
    """Resumable multi-source downloader. Run start() in a worker thread."""

    def __init__(self, model_dir: str, source: str = "hf-mirror",
                 progress: Optional[Callable[[dict], None]] = None,
                 should_cancel: Optional[Callable[[], bool]] = None):
        self.model_dir = model_dir
        self.source = source if source in SOURCES else "hf-mirror"
        self.progress = progress or (lambda d: None)
        self.should_cancel = should_cancel or (lambda: False)
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def _report(self, **kw):
        self.progress(kw)

    def _fetch(self, name: str, expected: int) -> bool:
        final_path = os.path.join(self.model_dir, name)
        part_path = final_path + ".part"

        def _complete(size: int) -> bool:
            return size == expected if expected > 0 else size > 0

        if os.path.exists(final_path) and _complete(os.path.getsize(final_path)):
            return True
        attempt = 0
        while not self._cancel and not self.should_cancel() and attempt < 300:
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
                url = SOURCES[self.source].format(name)
                with requests.get(url, headers=headers, stream=True, timeout=(20, 90)) as r:
                    if have > 0 and r.status_code == 200:  # server ignored Range
                        have, mode = 0, "wb"
                    r.raise_for_status()
                    done = have
                    t0 = time.time()
                    with open(part_path, mode) as f:
                        for chunk in r.iter_content(chunk_size=1 << 20):
                            if self._cancel or self.should_cancel():
                                self._report(kind="cancelled", name=name)
                                return False
                            f.write(chunk)
                            done += len(chunk)
                            now = time.time()
                            if now - t0 >= 0.5:
                                self._report(kind="progress", name=name, done=done,
                                             total=expected, speed=(done - have) / (now - t0))
                                t0 = now
                if _complete(os.path.getsize(part_path)):
                    os.replace(part_path, final_path)
                    self._report(kind="file_done", name=name)
                    return True
                self._report(kind="retry", name=name,
                             done=os.path.getsize(part_path), total=expected)
            except Exception as e:
                self._report(kind="retry", name=name, error=str(e))
                time.sleep(min(3 + attempt, 20))
        return False

    def run(self) -> bool:
        os.makedirs(self.model_dir, exist_ok=True)
        self._report(kind="start", total_missing=missing_bytes(self.model_dir))
        for name, size in REQUIRED_FILES.items():
            if self._cancel or self.should_cancel():
                self._report(kind="cancelled", name=name)
                return False
            if not self._fetch(name, size):
                return False
        for name, size in EXTRA_FILES.items():   # best-effort
            try:
                self._fetch(name, size)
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
