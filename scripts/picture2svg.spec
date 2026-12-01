# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Picture2SVG (onedir).
# Model weights are NEVER bundled — fetched by the user at runtime.

import sys
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

hidden = [
    "safetensors",
    "safetensors.torch",
    "packbits",
    "pytoshop",
    "pytoshop.user",
    "pytoshop.user.nested_layers",
    "pytoshop.codecs",
    "transformers",
    "huggingface_hub",
] + collect_submodules("transformers")

a = Analysis(
    ["..\\run.py"],
    pathex=[".."],
    binaries=[],
    datas=[],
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
