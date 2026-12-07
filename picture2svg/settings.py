# -*- coding: utf-8 -*-
"""Persistent application settings (JSON under %APPDATA%/Picture2SVG/config.json)."""
import json
import os

APP_NAME = "Picture2SVG"


def config_dir() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    return os.path.join(base, APP_NAME)


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


def _default_runtime_dir() -> str:
    # If the developer's local .venv exists next to the repo, use it automatically;
    # otherwise default to ~/Picture2SVG/Runtime
    dev_venv = r"D:\AIUSE\Unlimited-SVG\.venv"
    if os.path.isfile(os.path.join(dev_venv, "Scripts", "python.exe")):
        return dev_venv
    return os.path.join(os.path.expanduser("~"), "Picture2SVG", "Runtime")


DEFAULTS = {
    # UI language & theme: default English ("en"), dark theme ("dark")
    "language": "en",
    "theme": "dark",
    "auto_check_updates": True,
    # Python + PyTorch Runtime Environment (downloaded on demand or reused from local AI apps)
    "runtime_dir": _default_runtime_dir(),
    "runtime_overlay_dir": "",
    "runtime_overlay_for": "",
    "runtime_source": "",
    "runtime_profile": "auto",   # auto | cpu | cuda124
    "use_pypi_mirror": False,
    # model
    "model_dir": os.path.join(os.path.expanduser("~"), "Picture2SVG", "Models", "Unlimited-SVG"),
    "download_source": "auto",  # auto | hf | hf-mirror | modelscope
    "download_connections": 8,
    # inference
    "device": "auto",            # auto | cpu | cuda
    "precision": "auto",         # auto | mmap | bf16 | int8
    "resolution": "auto",        # auto | 2048 | 1280 | 1024  (image edge fed to the model)
    "max_new_tokens": 30000,
    "temperature": 0.0,          # 0 = greedy (official default)
    "cpu_threads": 0,            # 0 = all cores
    "low_mem": True,             # CPU chunked attention
    "idle_unload_min": 15,       # auto-unload worker after N idle minutes (0=keep resident)
    "crop_to_content": True,     # crop SVG viewBox to original image content area
    # DeepSeek API
    "api_base": "https://api.deepseek.com",
    "api_key": "",
    "api_model": "deepseek-chat",
    # window
    "window_geometry": None,
    "window_state": None,
    "compare_mode": "split",
}


class Settings(dict):
    def __init__(self):
        super().__init__(dict(DEFAULTS))
        self.load()

    def load(self):
        try:
            with open(config_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if k in DEFAULTS:
                    self[k] = v
        except Exception:
            pass

    def save(self):
        try:
            os.makedirs(config_dir(), exist_ok=True)
            with open(config_path(), "w", encoding="utf-8") as f:
                json.dump(dict(self), f, ensure_ascii=False, indent=2)
        except Exception:
            pass


SETTINGS = Settings()
