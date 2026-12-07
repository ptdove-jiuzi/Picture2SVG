# -*- mode: python ; coding: utf-8 -*-
# PyInstaller ONEFILE spec for Picture2SVG.exe (~55 MB single executable, NO _internal folder!).
# Heavy AI runtime (PyTorch CPU/CUDA + Transformers) and Model weights are NOT bundled inside
# the EXE — they are downloaded on demand from official repositories in Settings.

import os

hidden = [
    "pytoshop",
    "pytoshop.user",
    "pytoshop.user.nested_layers",
    "pytoshop.codecs",
    "packbits",
    "six",
    "PIL",
    "requests",
    "picture2svg.i18n",
    "picture2svg.ui.icons",
    "picture2svg.ui.theme",
    "picture2svg.ui.animations",
    "picture2svg.ui.download_bus",
    "picture2svg.core.env_manager",
    "picture2svg.core.env_discovery",
    "picture2svg.core.fast_download",
    "picture2svg.core.updater",
    "picture2svg.core.hw_probe",
    "picture2svg.core.diagnostics",
]

datas = [
    ("..\\picture2svg\\assets", "picture2svg\\assets"),
    # Bundle lightweight worker python sources (~30 KB) so the external Python+PyTorch
    # runtime configured in Settings can execute `python -m picture2svg.core.worker`
    ("..\\picture2svg\\__init__.py", "worker_src\\picture2svg"),
    ("..\\picture2svg\\core\\__init__.py", "worker_src\\picture2svg\\core"),
    ("..\\picture2svg\\core\\worker.py", "worker_src\\picture2svg\\core"),
    ("..\\picture2svg\\core\\runner.py", "worker_src\\picture2svg\\core"),
    ("..\\picture2svg\\core\\model_manager.py", "worker_src\\picture2svg\\core"),
    ("..\\picture2svg\\core\\fast_download.py", "worker_src\\picture2svg\\core"),
]

excludes = [
    # Exclude heavy AI runtime packages from the GUI executable (installed via Settings -> Runtime Environment)
    "torch",
    "torchvision",
    "torchaudio",
    "transformers",
    "tokenizers",
    "safetensors",
    "accelerate",
    "huggingface_hub",
    "einops",
    "triton",
    # Exclude unused heavy Qt modules to keep the single-file EXE compact (~55 MB)
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DAnimation",
    "PySide6.Qt3DExtras",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtDesigner",
    "tkinter",
    "matplotlib",
    "pytest",
    "IPython",
]

a = Analysis(
    ["..\\run.py"],
    pathex=[".."],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Picture2SVG",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="..\\picture2svg\\assets\\icon.ico",
)
