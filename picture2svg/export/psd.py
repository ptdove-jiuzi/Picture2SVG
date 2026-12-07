# -*- coding: utf-8 -*-
"""Layered PSD export via pytoshop (pure-python PSD writer).

numpy>=2 compatibility: we always supply an explicit alpha channel per layer
so pytoshop never takes its ``image=-1`` virtual-mask path (np.uint8(-1)
raises OverflowError on numpy>=2), and we patch the header channel count to
include the transparency channel.
"""
import re
from typing import List, Optional, Sequence

import numpy as np


def _apply_pytoshop_patches():
    import pytoshop
    from pytoshop import enums
    from pytoshop.user import nested_layers as nl

    if getattr(nl, "_p2svg_patched", False):
        return nl

    # pytoshop 1.2.1 expects a *vendored* pytoshop.packbits that its wheel
    # does not ship; inject the PyPI packbits module instead.
    try:
        import packbits as _pb
        import pytoshop.codecs as _codecs
        if not hasattr(_codecs, "packbits"):
            _codecs.packbits = _pb
    except Exception:
        pass

    # header num_channels must count the transparency channel for RGBA
    orig_dc = nl._determine_channels_and_depth

    def fixed_dc(layers, depth, color_mode):
        n, d = orig_dc(layers, depth, color_mode)
        try:
            if color_mode == enums.ColorMode.rgb and any(
                    -1 in im.channels for im in nl._iterate_all_images(layers)):
                n = 4
        except Exception:
            pass
        return n, d

    nl._determine_channels_and_depth = fixed_dc

    # never let pytoshop inject the virtual image=-1 alpha channel
    orig_fi = nl._flatten_image

    def fixed_fi(layer, flat_layers, group_ids, compression, vector_mask):
        if -1 not in layer.channels:
            h = max((layer.bottom or 1) - (layer.top or 0), 1)
            w = max((layer.right or 1) - (layer.left or 0), 1)
            layer.channels[-1] = np.full((h, w), 255, np.uint8)
        orig_fi(layer, flat_layers, group_ids, compression, vector_mask)

    nl._flatten_image = fixed_fi
    nl._p2svg_patched = True
    return nl


def write_psd(path: str, width: int, height: int,
              layers: Sequence[dict],
              composite_rgba: Optional[np.ndarray] = None) -> int:
    """Write a layered PSD.

    layers: sequence of dicts (bottom-most first):
        name: str            layer name (AI-named or default)
        visible: bool        initial visibility in Photoshop
        rgba: np.ndarray     straight-alpha RGBA crop (h, w, 4) uint8
        left, top: int       placement of the crop on the canvas
    composite_rgba: optional (height, width, 4) flattened preview.
    Returns the file size in bytes.
    """
    import pytoshop
    from pytoshop import enums, tagged_block
    from pytoshop.image_data import ImageData

    nl = _apply_pytoshop_patches()

    psd_layers = []
    unicode_names_bottom_up: List[str] = []
    group_id = 1

    def make_image_layer(spec: dict) -> "nl.Image":
        rgba = spec["rgba"]
        h, w = rgba.shape[:2]
        chans = {
            0: np.ascontiguousarray(rgba[:, :, 0]),
            1: np.ascontiguousarray(rgba[:, :, 1]),
            2: np.ascontiguousarray(rgba[:, :, 2]),
            -1: np.ascontiguousarray(rgba[:, :, 3]),
        }
        name = spec.get("name") or "Layer"
        # PSD base LayerRecord name must be ASCII-safe; full Unicode is restored
        # on the UnicodeLayerName (b'luni') tagged blocks after flattening.
        safe = re.sub(r"[^\x20-\x7e]", "_", name)[:255] or "Layer"
        return nl.Image(
            name=safe,
            visible=bool(spec.get("visible", True)),
            opacity=255,
            top=int(spec.get("top", 0)),
            left=int(spec.get("left", 0)),
            bottom=int(spec.get("top", 0)) + h,
            right=int(spec.get("left", 0)) + w,
            channels=chans,
            blend_mode=enums.BlendMode.normal,
        )

    for spec in layers:
        if spec.get("group"):
            members = [m for m in spec["members"] if m["rgba"][:, :, 3].max() > 0]
            if not members:
                continue
            grp_layers = [make_image_layer(s) for s in members]
            for s in members:
                unicode_names_bottom_up.append(s.get("name") or "Layer")
            grp_name = spec.get("name") or "Group"
            unicode_names_bottom_up.append(grp_name)
            grp = nl.Group(
                name=re.sub(r"[^\x20-\x7e]", "_", grp_name)[:255] or "Group",
                visible=True,
                group_id=group_id,
                blend_mode=enums.BlendMode.pass_through,
                layers=grp_layers[::-1],   # nested_layers_to_psd expects top-most first
            )
            group_id += 1
            psd_layers.append(grp)
        else:
            if spec["rgba"][:, :, 3].max() == 0:
                continue
            unicode_names_bottom_up.append(spec.get("name") or "Layer")
            psd_layers.append(make_image_layer(spec))

    # pytoshop's nested_layers_to_psd() expects layers ordered top-most first
    # (it reverses flat_layers internally so the PSD file stores bottom-most first).
    psd = nl.nested_layers_to_psd(
        psd_layers[::-1],
        enums.ColorMode.rgb,
        depth=enums.ColorDepth.depth8,
        size=(int(width), int(height)),   # code unpacks size as (width, height)
    )
    psd.num_channels = 4

    # Restore full Unicode layer names (e.g. Chinese) in the b'luni' tagged blocks
    records = getattr(getattr(getattr(psd, "layer_and_mask_info", None),
                              "layer_info", None), "layer_records", None) or []
    luni_idx = 0
    for rec in records:
        for blk in getattr(rec, "blocks", []) or []:
            if isinstance(blk, tagged_block.UnicodeLayerName):
                if luni_idx < len(unicode_names_bottom_up):
                    blk.name = unicode_names_bottom_up[luni_idx]
                luni_idx += 1

    if composite_rgba is not None:
        comp = np.ascontiguousarray(composite_rgba.transpose(2, 0, 1))
        psd.image_data = ImageData(channels=comp)

    with open(path, "wb") as f:
        psd.write(f)
    import os
    return os.path.getsize(path)
