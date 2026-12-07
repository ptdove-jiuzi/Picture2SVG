# -*- coding: utf-8 -*-
"""Download speed, segmented resume, byte-integrity, and SHA-256 verification suite."""
import json
import os
import shutil
import sys
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from picture2svg.core import env_manager, model_manager  # noqa: E402
from picture2svg.core.fast_download import SegmentedDownloader, compute_sha256  # noqa: E402

DLTEST_DIR = r"D:\AIUSE\Unlimited-SVG\_dltest"
REF_MODEL_FILE = r"C:\Users\user\Picture2SVG\Models\Unlimited-SVG\model-00001-of-000001.safetensors"


def main():
    if os.path.exists(DLTEST_DIR):
        shutil.rmtree(DLTEST_DIR, ignore_errors=True)
    os.makedirs(DLTEST_DIR, exist_ok=True)

    try:
        # ------------------------------------------------------------------
        # 1. PyTorch CPU wheel: single-conn 15s baseline vs 8-conn full + SHA256
        # ------------------------------------------------------------------
        print("1. Resolving official PyTorch 2.6.0+cpu wheel URL & SHA-256...")
        w_url, w_sha = env_manager._resolve_pytorch_wheel_url(
            env_manager.PYTORCH_CPU_INDEX, "torch", "2.6.0+cpu"
        )
        assert w_url and w_sha, f"Failed resolving wheel URL/sha256: {w_url} {w_sha}"
        print(f"   URL   : {w_url}")
        print(f"   SHA256: {w_sha}")

        print("   Measuring 15s single-connection baseline...")
        t0 = time.time()
        n_single = 0
        with requests.get(w_url, stream=True, timeout=(15, 30)) as r:
            r.raise_for_status()
            for chunk in r.iter_content(chunk_size=1 << 18):
                if not chunk:
                    continue
                n_single += len(chunk)
                if time.time() - t0 >= 15.0:
                    break
        single_mbps = n_single / max(time.time() - t0, 0.05) / 1e6
        print(f"   Single-connection baseline: {single_mbps:.2f} MB/s")

        whl_full = os.path.join(DLTEST_DIR, "torch_full.whl")
        print("   Running 8-connection SegmentedDownloader for full wheel...")
        t1 = time.time()
        dl1 = SegmentedDownloader(
            w_url, whl_full, connections=8, sha256=w_sha,
            progress=lambda d, tot, spd, c: None,
            log=lambda m: print("   [log]", m),
        )
        ok = dl1.run()
        dt1 = max(time.time() - t1, 0.05)
        assert ok, "Full wheel SegmentedDownloader failed"
        sz1 = os.path.getsize(whl_full)
        multi_mbps = sz1 / dt1 / 1e6
        assert compute_sha256(whl_full) == w_sha, "Wheel SHA-256 mismatch!"
        print(f"   8-conn wheel download: {sz1/1e6:.1f} MB in {dt1:.1f}s = {multi_mbps:.2f} MB/s "
              f"(SHA-256 verified, {multi_mbps/max(single_mbps,0.01):.1f}x vs single)")

        # ------------------------------------------------------------------
        # 2. Resume test on wheel (cancel after ~4s, verify .part.json, resume)
        # ------------------------------------------------------------------
        print("\n2. Testing segmented resume on wheel (cancel after 4s)...")
        whl_res = os.path.join(DLTEST_DIR, "torch_resume.whl")
        t_start = time.time()
        dl2 = SegmentedDownloader(
            w_url, whl_res, connections=8, sha256=w_sha,
            should_cancel=lambda: (time.time() - t_start) >= 4.0,
            log=lambda m: print("   [log]", m),
        )
        ok2 = dl2.run()
        assert not ok2, "Expected first pass to cancel"
        assert os.path.exists(whl_res + ".part.json"), "Expected .part.json state file after cancel"
        state_before = json.load(open(whl_res + ".part.json", "r", encoding="utf-8"))
        done_before = sum(s[2] for s in state_before["segments"])
        print(f"   Cancelled at {done_before/1e6:.1f} MB across {len(state_before['segments'])} segments; resuming...")

        dl2_res = SegmentedDownloader(
            w_url, whl_res, connections=8, sha256=w_sha,
            log=lambda m: print("   [log]", m),
        )
        ok2_res = dl2_res.run()
        assert ok2_res, "Resumed wheel download failed"
        assert compute_sha256(whl_res) == w_sha, "Resumed wheel SHA-256 mismatch!"
        assert not os.path.exists(whl_res + ".part.json"), ".part.json should be removed on completion"
        print("   [PASS] Wheel segmented resume + SHA-256 verified.")

        # ------------------------------------------------------------------
        # 3. Model source speed test + 60s partial safetensors + byte verification
        # ------------------------------------------------------------------
        print("\n3. Running pick_source_order() speed test across model mirrors...")
        order = model_manager.pick_source_order()
        for src, mbps in order:
            print(f"   - {src:12s}: {mbps:.2f} MB/s")
        best_src = order[0][0]
        assert order[0][1] > 0, "No working model mirror found"

        if os.path.exists(REF_MODEL_FILE):
            model_part_dest = os.path.join(DLTEST_DIR, "model-00001-of-000001.safetensors")
            model_url = model_manager.SOURCES[best_src].format("model-00001-of-000001.safetensors")
            exp_size = model_manager.REQUIRED_FILES["model-00001-of-000001.safetensors"]
            print(f"\n   Running 8-conn SegmentedDownloader from {best_src} for 60s...")
            t_m0 = time.time()
            dl_m = SegmentedDownloader(
                model_url, model_part_dest, expected_size=exp_size, connections=8,
                should_cancel=lambda: (time.time() - t_m0) >= 60.0,
                log=lambda m: print("   [log]", m),
                user_agent=model_manager.UA,
            )
            finished_early = dl_m.run()
            elapsed_m = max(time.time() - t_m0, 0.05)

            if finished_early:
                dl_mbps = exp_size / elapsed_m / 1e6
                print(f"   Completed entire 6.67 GB file in {elapsed_m:.1f}s = {dl_mbps:.2f} MB/s! Verifying SHA-256...")
                assert compute_sha256(model_part_dest) == compute_sha256(REF_MODEL_FILE)
                print("   [PASS] Full model SHA-256 matches local reference!")
            else:
                st = json.load(open(model_part_dest + ".part.json", "r", encoding="utf-8"))
                segs = st["segments"]
                got_bytes = sum(s[2] for s in segs)
                dl_mbps = got_bytes / elapsed_m / 1e6
                print(f"   Downloaded {got_bytes/1e6:.1f} MB in {elapsed_m:.1f}s = {dl_mbps:.2f} MB/s across {len(segs)} segments.")
                assert got_bytes > (5 << 20), f"Expected >5 MB downloaded in 60s, got {got_bytes} bytes"
                print("   Verifying every downloaded segment byte-for-byte against local reference...")
                checked_bytes = 0
                with open(model_part_dest + ".part", "rb") as f_dl, open(REF_MODEL_FILE, "rb") as f_ref:
                    for s, _e, d in segs:
                        if d <= 0:
                            continue
                        f_dl.seek(s)
                        f_ref.seek(s)
                        rem = d
                        while rem > 0:
                            blk = min(rem, 4 << 20)
                            b1 = f_dl.read(blk)
                            b2 = f_ref.read(blk)
                            assert b1 == b2, f"Byte mismatch at offset {s + (d - rem)}!"
                            checked_bytes += len(b1)
                            rem -= len(b1)
                assert checked_bytes == got_bytes and checked_bytes > (5 << 20), (
                    f"Verified {checked_bytes} != {got_bytes}"
                )
                print(f"   [PASS] Verified {checked_bytes/1e6:.1f} MB byte-for-byte identical to reference!")

                if dl_mbps >= 15.0:
                    print(f"   Throughput >= 15 MB/s ({dl_mbps:.1f} MB/s) — resuming to completion for full SHA-256 check...")
                    dl_m2 = SegmentedDownloader(
                        model_url, model_part_dest, expected_size=exp_size, connections=8,
                        log=lambda m: print("   [log]", m),
                        user_agent=model_manager.UA,
                    )
                    assert dl_m2.run(), "Model resume to completion failed"
                    assert compute_sha256(model_part_dest) == compute_sha256(REF_MODEL_FILE)
                    print("   [PASS] Full 6.67 GB SHA-256 matches local reference!")
        else:
            print(f"   [SKIP] Reference model file not found at {REF_MODEL_FILE}")

        # ------------------------------------------------------------------
        # 4. ModelDownloader(source="auto") small files test
        # ------------------------------------------------------------------
        print("\n4. Testing ModelDownloader(source='auto') on all small model files (<64 MB)...")
        small_dir = os.path.join(DLTEST_DIR, "model_small")
        orig_req = dict(model_manager.REQUIRED_FILES)
        orig_extra = dict(model_manager.EXTRA_FILES)
        try:
            model_manager.REQUIRED_FILES = {k: v for k, v in orig_req.items() if v < (64 << 20)}
            model_manager.EXTRA_FILES = {}
            events = []
            mdl = model_manager.ModelDownloader(
                small_dir, source="auto",
                progress=lambda kw: events.append(kw),
                connections=8,
            )
            ok_sm = mdl.run()
            assert ok_sm, "Small files ModelDownloader failed"
            ok_val, miss = model_manager.validate_model_dir(small_dir)
            assert ok_val and not miss, f"Small files validation failed: {miss}"
            probe_evs = [e for e in events if e.get("kind") == "probe"]
            assert probe_evs, "Expected probe event when source='auto'"
            print(f"   [PASS] Downloaded & validated {len(model_manager.REQUIRED_FILES)} small files via {probe_evs[0]['results'][0][0]}.")
        finally:
            model_manager.REQUIRED_FILES = orig_req
            model_manager.EXTRA_FILES = orig_extra

        print("\n[PASS] ALL DOWNLOAD TESTS PASSED!")
    finally:
        print("\nCleaning up _dltest temporary files...")
        shutil.rmtree(DLTEST_DIR, ignore_errors=True)


if __name__ == "__main__":
    main()
