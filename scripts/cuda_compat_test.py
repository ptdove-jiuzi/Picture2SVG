# -*- coding: utf-8 -*-
"""Verification suite for broad CUDA compatibility, ComfyUI standalone discovery, and Runtime settings UI."""
import os
import sys
import tempfile
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from picture2svg.app import ensure_system_fonts  # noqa: E402
from picture2svg.core import env_discovery, env_manager  # noqa: E402
from picture2svg.i18n import set_lang  # noqa: E402
from picture2svg.settings import SETTINGS  # noqa: E402
from picture2svg.ui.download_bus import DOWNLOAD_BUS, ENV_SCANNER, UPDATE_MANAGER  # noqa: E402
from picture2svg.ui.icons import app_icon  # noqa: E402
from picture2svg.ui.settings_dialog import SettingsDialog  # noqa: E402
from picture2svg.ui.theme import set_theme  # noqa: E402


def _base_probe(**overrides):
    p = {
        "python_version": "3.12.9",
        "bits": 64,
        "pip_ok": True,
        "versions": {
            "torch": "2.7.1+cu128",
            "torchvision": "0.22.1+cu128",
            "transformers": "4.46.3",
            "tokenizers": "0.20.3",
            "huggingface_hub": "0.36.0",
            "safetensors": "0.8.0",
            "einops": "0.8.2",
            "addict": "2.4.0",
            "easydict": "1.14",
            "accelerate": "1.16.0",
            "regex": "2024.11.6",
            "pyyaml": "6.0.2",
            "packaging": "24.2",
            "filelock": "3.17.0",
            "requests": "2.32.3",
            "urllib3": "2.3.0",
            "certifi": "2025.1.31",
            "charset-normalizer": "3.4.1",
            "idna": "3.10",
            "psutil": "6.1.1",
            "tqdm": "4.67.1",
            "numpy": "2.2.2",
            "pillow": "11.1.0",
            "fsspec": "2025.2.0",
            "typing_extensions": "4.12.2",
        },
        "failures": {},
        "torch": "2.7.1+cu128",
        "cuda_built": "12.8",
        "cuda_avail": True,
        "gpu_name": "NVIDIA GeForce RTX 5060",
        "compute_cap": "12.0",
        "cuda_sm": "sm_120",
        "cuda_kernel_ok": True,
        "cuda_error": "",
        "bf16_ok": True,
    }
    p.update(overrides)
    return p


def main():
    app = QApplication(sys.argv)
    ensure_system_fonts()
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    f = QFont("Segoe UI", 10)
    f.setFamilies(["Segoe UI", "Microsoft YaHei UI"])
    app.setFont(f)

    shots_dir = os.path.join(ROOT, "scripts", "ui_shots")
    os.makedirs(shots_dir, exist_ok=True)
    orig_settings = dict(SETTINGS)

    dlg = None
    try:
        print("==========================================================")
        print("1. TESTING MULTI-GPU / MULTI-CUDA PROFILE RECOMMENDATIONS")
        print("==========================================================")
        # From 5060ERR.txt nvidia-smi header
        assert env_manager.parse_driver_cuda(
            smi_text="| NVIDIA-SMI 621.24                 KMD Version: 621.24        CUDA UMD Version: 13.5     |"
        ) == (13, 5)
        assert env_manager.recommend_cuda_profile(
            gpu_name="NVIDIA GeForce RTX 5060", driver="621.24", compute_cap="12.0", driver_cuda="13.5", has_nvidia=True
        ) == "cuda128"
        assert env_manager.recommend_cuda_profile(
            gpu_name="NVIDIA GeForce RTX 5090", driver="", compute_cap="", driver_cuda="", has_nvidia=True
        ) == "cuda128"
        # RTX 4070 across driver generations
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 4070", driver="580.88") == "cuda128"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 4070", driver="572.16") == "cuda128"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 4070", driver="561.09") == "cuda126"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 4070", driver="552.44") == "cuda124"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 4070", driver="535.98") == "cuda118"
        # RTX 3060 / 2060
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 3060", driver="552.44") == "cuda124"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 3060", driver="572.16") == "cuda128"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 2060", driver="552.44") == "cuda124"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce RTX 2060", driver="525.60") == "cuda118"
        # Pascal GTX 1080 MUST stay <= cuda124 (never cuda128/cuda130)
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce GTX 1080", driver="580.88") == "cuda124"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce GTX 1080", driver="552.44") == "cuda124"
        assert env_manager.recommend_cuda_profile("NVIDIA GeForce GTX 1080", driver="525.60") == "cuda118"
        # CPU fallback
        assert env_manager.recommend_cuda_profile("AMD Radeon Pro WX 3100", has_nvidia=False) == "cpu"
        print("  [PASS] GPU architecture & driver -> CUDA profile matrix verified.")

        print("\n==========================================================")
        print("2. TESTING PLAN_OVERLAY & REAL CUDA KERNEL COMPATIBILITY")
        print("==========================================================")
        # RTX 5060 + uv/pip-less ComfyUI cu128 + newer transformers 5.x -> reusable overlay!
        p_comfy_uv = _base_probe(pip_ok=False)
        p_comfy_uv["versions"]["transformers"] = "5.0.0"
        st, pkgs, reason = env_discovery.plan_overlay(p_comfy_uv)
        assert st == "overlay", (st, reason)
        assert "transformers==4.46.3" in pkgs, pkgs

        # RTX 5060 + cu130 clean env -> ready!
        p_cu130 = _base_probe(torch="2.9.1+cu130", cuda_built="13.0")
        p_cu130["versions"]["torch"] = "2.9.1+cu130"
        p_cu130["versions"]["torchvision"] = "0.24.1+cu130"
        st, pkgs, reason = env_discovery.plan_overlay(p_cu130)
        assert st == "ready", (st, reason)

        # RTX 5060 + old PyTorch cu124 where CUDA kernels fail -> unusable with clear switch message!
        p_old_5060 = _base_probe(
            torch="2.6.0+cu124",
            cuda_built="12.4",
            cuda_kernel_ok=False,
            cuda_error="AcceleratorError: no kernel image is available for execution on the device",
        )
        p_old_5060["versions"]["torch"] = "2.6.0+cu124"
        st, pkgs, reason = env_discovery.plan_overlay(p_old_5060)
        assert st == "unusable" and "CUDA incompatible" in reason and "sm_120" in reason, (st, reason)

        # GTX 1080 + cu128 where sm_61 kernels were dropped -> unusable!
        p_1080_cu128 = _base_probe(
            gpu_name="NVIDIA GeForce GTX 1080",
            compute_cap="6.1",
            cuda_sm="sm_61",
            cuda_kernel_ok=False,
            cuda_error="RuntimeError: CUDA error: no kernel image is available",
        )
        st, pkgs, reason = env_discovery.plan_overlay(p_1080_cu128)
        assert st == "unusable" and "sm_61" in reason, (st, reason)
        print("  [PASS] CUDA kernel compatibility & pip-less ComfyUI overlay rules verified.")

        print("\n==========================================================")
        print("3. TESTING COMFYUI STANDALONE-ENV DISCOVERY")
        print("==========================================================")
        with tempfile.TemporaryDirectory() as tmp_dir:
            comfy_py = os.path.join(tmp_dir, "ComfyUI", "standalone-env", "python.exe")
            os.makedirs(os.path.dirname(comfy_py), exist_ok=True)
            with open(comfy_py, "wb") as f_py:
                f_py.write(b"MZ")
            cands = env_discovery.discover_candidates(extra_roots=[tmp_dir], time_budget=2.0)
            matched = [c for c in cands if os.path.realpath(c["python_exe"]).lower() == os.path.realpath(comfy_py).lower()]
            assert matched, f"Expected ComfyUI standalone-env to be discovered in {cands}"
            assert "ComfyUI" in matched[0]["label"], matched[0]
        print("  [PASS] ComfyUI standalone-env discovery verified.")

        print("\n==========================================================")
        print("4. TESTING RUNTIME SETTINGS UI, SWITCH BUTTON & SCREENSHOTS")
        print("==========================================================")
        set_lang("zh")
        set_theme("dark")
        SETTINGS["runtime_dir"] = r"E:\ComfyUI\standalone-env"
        SETTINGS["runtime_source"] = "ComfyUI"
        dlg = SettingsDialog(SETTINGS, initial_tab=1)
        dlg.show()
        app.processEvents()

        rw = dlg.runtime_widget
        assert rw.prof_combo.count() == 7, rw.prof_combo.count()
        keys = [rw.prof_combo.itemData(i) for i in range(rw.prof_combo.count())]
        assert keys == ["auto", "cuda128", "cuda130", "cuda126", "cuda124", "cuda118", "cpu"], keys
        assert rw.cuda_tip_label.isVisible() is True
        assert "切换到软件独立 CUDA 环境" in rw.cuda_tip_label.text()
        assert rw.switch_managed_btn.isVisible() is True

        # Populate a simulated mixed scan result (incompatible ComfyUI cu124 vs reusable cu128)
        rw._populate_detected([
            {
                "label": "ComfyUI", "python": "3.12.9", "torch": "2.7.1+cu128", "cuda_built": "12.8",
                "cuda_available": True, "cuda_kernel_ok": True, "cuda_sm": "sm_120",
                "gpu_name": "NVIDIA GeForce RTX 5060", "status": "overlay", "overlay_mb": 14,
                "reason": "Needs 3 compatibility packages",
            },
            {
                "label": "OldWebUI", "python": "3.12.9", "torch": "2.6.0+cu124", "cuda_built": "12.4",
                "cuda_available": True, "cuda_kernel_ok": False, "cuda_sm": "sm_120",
                "gpu_name": "NVIDIA GeForce RTX 5060", "status": "unusable", "overlay_mb": 0,
                "reason": "CUDA incompatible: NVIDIA GeForce RTX 5060 (sm_120) cannot execute kernels on PyTorch 2.6.0+cu124.",
            },
        ])
        app.processEvents()

        dlg.grab().save(os.path.join(shots_dir, "v0921_settings_runtime_zh_dark.png"))
        set_theme("light")
        app.processEvents()
        dlg.grab().save(os.path.join(shots_dir, "v0921_settings_runtime_zh_light.png"))

        # Test overwrite protection & one-click switch to managed runtime
        started_calls = []
        with patch.object(DOWNLOAD_BUS, "start_env_download", side_effect=lambda d, p, m: started_calls.append((d, p, m))):
            rw._install()
            assert started_calls, "Expected _install() to start env download"
            assert os.path.normcase(started_calls[0][0]) == os.path.normcase(env_manager.default_runtime_dir()), started_calls

            started_calls.clear()
            with patch.object(env_manager, "resolve_python_exe", return_value=None):
                rw._switch_to_managed_runtime()
            assert started_calls and os.path.normcase(started_calls[0][0]) == os.path.normcase(env_manager.default_runtime_dir())
        print("  [PASS] RuntimeWidget multi-CUDA selector, ComfyUI safeguard & screenshots verified.")

        print("\n==========================================================")
        print("ALL CUDA COMPATIBILITY & RUNTIME UI TESTS PASSED 100%!")
        print("==========================================================")
    finally:
        SETTINGS.clear()
        SETTINGS.update(orig_settings)
        SETTINGS["theme"] = orig_settings.get("theme", "dark")
        SETTINGS["language"] = orig_settings.get("language", "en")
        SETTINGS.save()
        set_theme(SETTINGS["theme"])
        set_lang(SETTINGS["language"])

        if dlg is not None and dlg.runtime_widget._probe_thread and dlg.runtime_widget._probe_thread.isRunning():
            dlg.runtime_widget._probe_thread.wait(10000)
        ENV_SCANNER.wait(30000)
        UPDATE_MANAGER.wait_all(30000)
        if dlg is not None:
            dlg.close()
        app.processEvents()


if __name__ == "__main__":
    main()
