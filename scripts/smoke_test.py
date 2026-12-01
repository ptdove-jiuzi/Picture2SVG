# -*- coding: utf-8 -*-
"""Headless smoke test: load Unlimited-SVG on this machine and convert one image.

Usage:
  python scripts/smoke_test.py [--model-dir DIR] [--image IMG] [--res 1024]
                               [--max-tokens 3000] [--device cpu]

Reports per-stage timing, tokens/s, RAM. Saves output.raw.txt / output.svg
next to the image for inspection.
"""
import argparse
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("HF_HUB_OFFLINE", "1")

from PIL import Image, ImageDraw  # noqa: E402


def make_test_image(path: str):
    im = Image.new("RGB", (800, 600), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.rectangle([80, 80, 380, 260], fill=(31, 119, 180))
    d.ellipse([420, 100, 700, 300], fill=(214, 39, 40))
    d.polygon([(240, 340), (400, 340), (320, 480)], fill=(44, 160, 44))
    d.text((90, 500), "Hello SVG", fill=(0, 0, 0))
    im.save(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", default=os.path.join(
        os.path.expanduser("~"), "Picture2SVG", "Models", "Unlimited-SVG"))
    ap.add_argument("--image", default="")
    ap.add_argument("--res", type=int, default=1024)
    ap.add_argument("--max-tokens", type=int, default=3000)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--precision", default="auto")
    args = ap.parse_args()

    from picture2svg.core.model_manager import validate_model_dir
    ok, missing = validate_model_dir(args.model_dir)
    print(f"[check] model dir valid={ok} missing={missing}", flush=True)
    if not ok:
        sys.exit(2)

    if not args.image:
        args.image = make_test_image(str(ROOT / "scripts" / "smoke_input.png"))
    print(f"[image] {args.image} res={args.res} max_tokens={args.max_tokens}",
          flush=True)

    from picture2svg.core.runner import ModelRunner, get_process_ram_mb
    t0 = time.time()

    def progress(stage, detail):
        print(f"[load] {stage:16s} {detail}  t={time.time()-t0:6.1f}s "
              f"ram={get_process_ram_mb():.0f}MB", flush=True)

    runner = ModelRunner(args.model_dir, device=args.device,
                         precision=args.precision,
                         threads=0, low_mem=True, progress=progress)
    runner.load()
    print(f"[load] done in {time.time()-t0:.1f}s "
          f"ram={get_process_ram_mb():.0f}MB", flush=True)

    last = {"t": None}

    def on_delta(text, tokens, rate):
        now = time.time()
        if last["t"] is None:
            last["t"] = now
            print(f"[first-token] after {now - t0:.1f}s "
                  f"ram={get_process_ram_mb():.0f}MB", flush=True)
        print(f"[delta] tokens={tokens:5d} rate={rate:5.1f} t/s "
              f"ram={get_process_ram_mb():.0f}MB len={len(text)}", flush=True)

    def on_stage(stage):
        print(f"[stage] {stage} t={time.time()-t0:.1f}s", flush=True)

    t1 = time.time()
    res = runner.generate_stream(
        args.image, resolution=args.res, max_new_tokens=args.max_tokens,
        temperature=0.0, on_delta=on_delta, on_stage=on_stage)
    print(f"[result] tokens={res['tokens']} elapsed={res['elapsed']:.1f}s "
          f"aborted={res['aborted']} "
          f"decode_rate={res['tokens']/max(res['elapsed']-(last['t']-t1),0.1):.1f} t/s "
          f"ram={get_process_ram_mb():.0f}MB", flush=True)

    raw = res["text"]
    out = Path(args.image).with_suffix("")
    (out.parent / (out.name + ".raw.txt")).write_text(raw, encoding="utf-8")
    m = re.search(r"<svg\b.*?</svg>", raw, re.DOTALL)
    if m:
        svg = m.group()
        (out.parent / (out.name + ".svg")).write_text(svg, encoding="utf-8")
        print(f"[svg] saved {out.name}.svg  bytes={len(svg)}", flush=True)
        print("[svg head]", svg[:600].replace("\n", " ")[:600], flush=True)
        # rough structure report
        import xml.etree.ElementTree as ET
        try:
            root = ET.fromstring(svg)
            kids = list(root)
            from collections import Counter
            print(f"[svg root] tag={root.tag} attrib={dict(root.attrib)}",
                  flush=True)
            print(f"[svg children] n={len(kids)} types={Counter(k.tag for k in kids)}",
                  flush=True)
            for k in kids[:12]:
                txt = (k.text or "").strip()[:40]
                print(f"   - {k.tag} {dict(list(k.attrib.items())[:4])} {txt}",
                      flush=True)
        except Exception as e:
            print(f"[svg parse error] {e}", flush=True)
    else:
        print("[svg] NOT FOUND in output!", flush=True)


if __name__ == "__main__":
    main()
