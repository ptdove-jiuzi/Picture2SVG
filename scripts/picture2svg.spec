# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Picture2SVG (onedir).
# Model weights are NEVER bundled — fetched by the user at runtime.

import sys
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_submodules,
    copy_metadata,
)

# Packages imported dynamically by Unlimited-SVG's trust_remote_code files
# (modeling_unlimitedsvg.py, deepencoder.py, modeling_deepseekv2.py) and by
# our runtime exporters.
DYNAMIC_PKGS = [
    "addict",
    "easydict",
    "einops",
    "tqdm",
    "accelerate",
    "safetensors",
    "tokenizers",
    "huggingface_hub",
    "transformers",
    "torchvision",
    "PIL",
    "requests",
    "pytoshop",
    "packbits",
    "six",
]

hidden = [
    "safetensors.torch",
    "pytoshop.user",
    "pytoshop.user.nested_layers",
    "pytoshop.codecs",
]
for _pkg in DYNAMIC_PKGS:
    try:
        hidden += collect_submodules(_pkg)
    except Exception:
        hidden.append(_pkg)

datas = []
for _pkg in DYNAMIC_PKGS:
    try:
        datas += copy_metadata(_pkg)
    except Exception:
        pass

a = Analysis(
    ["..\\run.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pytest", "IPython",
              "torch.utils.tensorboard"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Picture2SVG",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Picture2SVG",
)
