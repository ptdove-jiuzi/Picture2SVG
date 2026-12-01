# -*- coding: utf-8 -*-
"""Persistent application settings (JSON under %APPDATA%/Picture2SVG/config.json)."""
import json
import os
import sys

APP_NAME = "Picture2SVG"


def config_dir() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    return os.path.join(base, APP_NAME)


def config_path() -> str:
    return os.path.join(config_dir(), "config.json")


DEFAULTS = {
    # model
    "model_dir": os.path.join(os.path.expanduser("~"), "Picture2SVG", "Models", "Unlimited-SVG"),
    "download_source": "hf-mirror",  # hf | hf-mirror | modelscope
    # inference
    "device": "auto",            # auto | cpu | cuda
    "resolution": "auto",        # auto | 2048 | 1280 | 1024  (image edge fed to the model)
    "max_new_tokens": 30000,
    "temperature": 0.0,          # 0 = greedy (官方默认)
    "cpu_threads": 0,            # 0 = all cores
    "low_mem": True,             # CPU 分块注意力，防峰值内存爆掉
    "idle_unload_min": 15,       # 推理进程空闲 N 分钟后自动退出（0=常驻）
    "crop_to_content": True,     # 导出/显示时把 viewBox 裁剪到原图内容区
    # DeepSeek API
    "api_base": "https://api.deepseek.com",
    "api_key": "",
    "api_model": "deepseek-chat",   # OpenAI 兼容名，可在设置里拉取列表（如 V4.1 flash）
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
