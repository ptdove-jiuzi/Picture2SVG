# -*- coding: utf-8 -*-
"""Bilingual i18n dictionary & live translation bus (English default + Simplified Chinese)."""
from typing import Callable, List
from picture2svg.settings import SETTINGS

_LISTENERS: List[Callable[[str], None]] = []


def current_lang() -> str:
    lang = SETTINGS.get("language", "en")
    return lang if lang in ("en", "zh") else "en"


def set_lang(lang: str) -> None:
    if lang not in ("en", "zh"):
        lang = "en"
    if SETTINGS.get("language") != lang:
        SETTINGS["language"] = lang
        SETTINGS.save()
    for cb in list(_LISTENERS):
        try:
            cb(lang)
        except Exception:
            pass


def on_lang_changed(cb: Callable[[str], None]) -> None:
    if cb not in _LISTENERS:
        _LISTENERS.append(cb)


STRINGS = {
    "en": {
        # Toolbar & Main Actions
        "app_subtitle": "AI Vectorizer · Powered by Unlimited-SVG",
        "open_image": "Open Image",
        "open_image_tip": "Open a raster image (Ctrl+O)",
        "start_split": "Vectorize",
        "start_split_tip": "Convert image to layered SVG using Unlimited-SVG (Ctrl+R)",
        "stop_split": "Stop",
        "stop_split_tip": "Stop generation and keep partial SVG layers",
        "toolbar_temp": "Temp:",
        "temp_guide_tooltip": (
            "<div style='padding:4px 2px; line-height:1.45;'>"
            "<b style='color:#38BDF8; font-size:13px;'>Official Sampling Temperature Guide</b><br>"
            "• <b style='color:#FDE047;'>0.00 (Greedy Default)</b>: Deterministic output, highest geometric precision.<br>"
            "• <b style='color:#34D399;'>0.00 – 0.30</b>: Best for <b>CAD, diagrams, flowcharts, icons, logos &amp; small text</b> "
            "(preserves crisp lines and exact coordinates).<br>"
            "• <b style='color:#C084FC;'>0.50 – 0.80</b>: Best for <b>natural scenes, photos &amp; complex illustrations</b> "
            "(prevents repetitive loops and produces richer, varied strokes)."
            "</div>"
        ),
        "ai_naming": "AI Layer Naming",
        "ai_naming_tip": "Auto-organize & name layers via DeepSeek API",
        "export": "Export",
        "export_tip": "Export SVG, Layered PSD, or PNG",
        "settings": "Settings",
        "settings_tip": "Configure model, compute device, theme, updates, and DeepSeek API",
        "theme_dark": "Dark",
        "theme_light": "Light",
        "theme_tip": "Switch between Dark and Light studio theme",
        "update_badge": "Update v{ver}",
        "update_badge_tip": "New version available on GitHub — click to view & update",
        "fit_view": "Fit View (F)",
        "zoom_100": "1:1 (1)",

        # Compare Bar & Modes
        "compare_mode": "COMPARE",
        "side_a": "SIDE A",
        "side_b": "SIDE B",
        "src_orig": "Original Picture",
        "src_svg": "SVG Composite",
        "src_svg_short": "SVG Vector",
        "src_orig_short": "Original",
        "src_live": "SVG Generating…",
        "mode_split": "A/B Slider",
        "mode_side": "Side by Side",
        "mode_fade": "Crossfade",
        "mode_diff": "Difference",
        "mode_toggle": "Hold Space",
        "chip_fade": "Crossfade {pct}% (Scroll Wheel)",
        "chip_diff": "Difference Heatmap (Red = Delta)",
        "chip_toggle_b": "B · Holding Space (SVG)",
        "chip_toggle_a": "A · Hold Space to Flip",

        # Empty State Canvas
        "empty_title": "Drop an Image Here to Vectorize",
        "empty_sub": "Or click “Open Image” (Ctrl+O) · Supports PNG, JPG, WebP, BMP, TIFF",
        "empty_pill_1": "0.5B Activated MoE · Trace On",
        "empty_pill_2": "A/B Interactive Slider Comparison",
        "empty_pill_3": "Photoshop-Style Layer Tree & PSD Export",
        "empty_pill_4": "DeepSeek AI Smart Layer Naming",

        # Layer Panel
        "layers_title": "LAYERS",
        "show_all": "Show",
        "show_all_tip": "Make all layers visible",
        "hide_all": "Hide",
        "hide_all_tip": "Hide all layers",
        "select_all": "All",
        "select_all_tip": "Check all layers for selective export",
        "select_none": "None",
        "select_none_tip": "Uncheck all layers",
        "layer_export_tip": "Include this layer when exporting selected layers",
        "layer_eye_tip": "Toggle visibility (Alt+Click or Right-Click = Solo this layer)",
        "layer_empty_hint": "Vector layers will appear here during & after conversion.\n\n• Click eye icon to show/hide\n• Alt+Click eye to Solo a single layer\n• Double-click name to rename\n• Drag rows to reorder paint stack",
        "layer_live_wait": "Generating vector layers live…\nLayers and thumbnails will appear here stroke by stroke.",
        "ctx_solo": "Solo This Layer (Alt+Click Eye)",
        "ctx_hide": "Hide This Layer",
        "ctx_show": "Show This Layer",
        "ctx_up": "Move Layer Up",
        "ctx_down": "Move Layer Down",
        "ctx_delete": "Delete Layer…",
        "elements_unit": "{n} items",

        # Export Menu
        "exp_svg_vis": "Export SVG (Visible Layers)",
        "exp_svg_sel": "Export SVG (Checked Layers Only)",
        "exp_svg_all": "Export SVG (All Layers)",
        "exp_psd_all": "Export Layered PSD (Photoshop)…",
        "exp_psd_sel": "Export Layered PSD (Checked Only)…",
        "exp_png": "Export PNG (Current Composite)…",
        "dlg_exp_psd": "Export Layered PSD",
        "dlg_exp_png": "Export PNG",
        "dlg_exp_svg": "Export SVG",
        "exp_progress": "Exporting… {name}",
        "exp_psd_layer": "PSD Layer {i}/{total}: {name}",
        "exp_done_status": "Exported · {name} ({kb:.0f} KB)",
        "exp_done_title": "Export Complete",
        "exp_done_msg": "Saved to:\n{path}\n\nSize: {kb:.1f} KB",
        "exp_fail_title": "Export Failed",
        "exp_no_checked": "No layers are checked for export.",

        # Status & Inference Messages
        "status_ready": "Ready · Open an image to start",
        "status_loaded_img": "Loaded {name} ({w}×{h}) · Click “Vectorize” to start",
        "status_prep": "Preparing inference…",
        "status_loading_model": "Loading Unlimited-SVG model… (first load takes ~5-30s)",
        "status_loading_weights": "Loading model weights… {detail}",
        "status_vision": "Vision encoding & prefill… (Model is analyzing image geometry)",
        "status_streaming": "Vectorizing · {tokens} tokens · {rate:.1f} tok/s · ETA {min}m {sec}s (Stop anytime to keep partial)",
        "status_stopping": "Stopping… (keeping generated SVG layers)",
        "status_done": "Complete · {n} layers · {tokens} tokens · {elapsed:.0f}s",
        "status_done_aborted": "Stopped (Partial kept) · {n} layers · {tokens} tokens · {elapsed:.0f}s",
        "status_no_svg": "No valid SVG generated",
        "status_aborted_empty": "Stopped before any layer was generated (model reloads instantly next time)",
        "sb_env_dl": "Env {pct}%",
        "sb_model_dl": "Model {pct}%",
        "sb_env_done": "Runtime environment configured: {msg}",
        "sb_model_done": "Model download finished: {msg}",
        "device_resident": "{device} · {ram:.0f} MB",

        # Dialogs & Alerts
        "msg_info": "Notice",
        "msg_open_first": "Please open an image first.",
        "msg_bad_img_title": "Cannot Open Image",
        "msg_bad_img": "Not a valid image file:\n{path}",
        "msg_del_title": "Delete Layer",
        "msg_del_confirm": "Delete layer “{name}”?\n(Only affects the current SVG tree; original image is untouched.)",
        "msg_del_fail": "Delete Failed",
        "msg_load_err_title": "Model Load Failed",
        "msg_infer_err_title": "Inference Failed",
        "msg_no_svg_title": "No SVG Generated",
        "msg_no_svg_body": "The model output did not contain a valid SVG.\nTips:\n• Try a clearer image\n• Increase Max Tokens in Settings\n• Adjust Temperature (0.5–0.8 for photos)",
        "msg_worker_exit_title": "Inference Worker Exited",
        "msg_worker_exit_body": "The inference subprocess exited unexpectedly (possibly out of system memory).\nTip: Close heavy background apps or lower inference resolution to 1024 in Settings.",
        "msg_need_split_first": "Please vectorize an image first.",
        "msg_need_apikey_title": "DeepSeek API Key Required",
        "msg_need_apikey_body": "Please enter your API Key in “Settings → DeepSeek API” (defaults to official DeepSeek endpoint).\nOnce configured, AI will automatically organize and name all SVG layers.",
        "status_ai_naming": "AI is analyzing and naming layers…",
        "status_ai_done": "AI Naming Complete · Updated {n} layers{groups}",
        "status_ai_fail": "AI Naming Failed",

        # Settings Dialog
        "settings_title": "Settings — Picture2SVG",
        "tab_general": "Inference && Language",
        "tab_env": "Runtime Environment",
        "tab_model": "Model Directory",
        "tab_api": "DeepSeek API",
        "tab_diag": "Diagnostics",
        "tab_about": "Updates && About",
        "btn_gen_diag": "Generate Diagnostic Report",
        "btn_copy_diag": "Copy to Clipboard",
        "btn_save_diag": "Save as .txt…",
        "diag_copied": "● Diagnostic report copied to clipboard — paste it to the assistant for inspection!",
        "diag_hint": "Click “Generate Diagnostic Report” to inspect your GPU/CUDA driver, Python runtime packages, model file integrity, live download/load progress, and worker error logs.",
        "btn_close": "Save && Close",
        "btn_browse": "Browse…",
        "lbl_runtime_dir": "Environment Folder:",
        "lbl_runtime_status": "Environment Status:",
        "lbl_runtime_profile": "Hardware Profile:",
        "prof_auto": "Auto Match GPU & Driver (Recommended: {rec})",
        "prof_cuda128": "NVIDIA RTX 50xx / 40xx / 30xx — PyTorch 2.7.1 + CUDA 12.8 (Blackwell sm_120+)",
        "prof_cuda130": "NVIDIA Latest Driver — PyTorch 2.9.1 + CUDA 13.0",
        "prof_cuda126": "NVIDIA RTX 40xx / 30xx — PyTorch 2.7.1 + CUDA 12.6",
        "prof_cuda124": "NVIDIA RTX 40xx–20xx / GTX 10xx — PyTorch 2.6.0 + CUDA 12.4",
        "prof_cuda118": "NVIDIA Older Driver (GTX 10xx / 9xx / Tesla) — PyTorch 2.7.1 + CUDA 11.8",
        "prof_cpu": "CPU Only — Official PyTorch 2.7.1 CPU (Lightweight)",
        "lbl_pypi_source": "PyPI Package Index:",
        "pypi_official": "PyPI Official (https://pypi.org/simple)",
        "pypi_mirror": "Tsinghua PyPI Mirror (Fast in China)",
        "btn_install_env": "Download && Configure Official Environment",
        "btn_switch_managed": "Switch to Managed CUDA Env",
        "btn_recheck_env": "Verify Environment",
        "lbl_detected_envs": "Detected AI Envs:",
        "btn_scan_envs": "Scan PC",
        "btn_use_env": "Use Selected",
        "env_scan_running": "Scanning ComfyUI / Conda / AI environments on this PC…",
        "env_scan_none": "No existing PyTorch environment detected (click Download && Configure below).",
        "env_scan_found": "Found {n} Python environments ({ok} reusable with PyTorch).",
        "env_status_ready": "● Ready to use directly — 0 MB extra download.",
        "env_status_overlay": "● Reusable — needs only ~{mb} MB compatibility overlay (your original environment stays untouched).",
        "env_status_unusable": "● Not compatible: {reason}",
        "env_cuda_fallback_tip": (
            "CUDA Compatibility Notice: Picture2SVG supports almost all NVIDIA CUDA runtimes (CUDA 11.8 / 12.4 / 12.6 / 12.8 / 13.0, GTX 10xx to RTX 50xx). "
            "If your current or ComfyUI CUDA environment is incompatible with your GPU or fails to run, click “Switch to Managed CUDA Env” below to install and switch to our own matched CUDA runtime (ComfyUI stays untouched)."
        ),
        "env_switched_managed_ready": "Switched to Picture2SVG's own verified CUDA runtime ({summary}).",
        "cuda_err_switch_hint": (
            "Tip: Your current Python/CUDA environment may not match this GPU architecture. "
            "Open Settings → Runtime Environment and click “Switch to Managed CUDA Env” to use Picture2SVG's matched CUDA runtime."
        ),
        "env_note": "Official Sources Used:\n• Python 3.12 Embeddable: https://www.python.org/ftp/python/3.12.9/\n• PyTorch Official Wheels: https://download.pytorch.org/whl/ (cu118 / cu124 / cu126 / cu128 / cu130 / cpu)\n• HuggingFace Transformers & Safetensors: https://pypi.org/simple/\nYou can click “Use Selected” to reuse ComfyUI / Conda / SD WebUI, or “Switch to Managed CUDA Env” if CUDA kernels are incompatible.",
        "lbl_language": "Interface Language:",
        "lbl_theme": "Appearance Theme:",
        "theme_opt_dark": "Dark Obsidian (Default)",
        "theme_opt_light": "Light Cloud Studio",
        "upd_section": "GitHub Auto-Update",
        "upd_cur_ver": "Installed Version:",
        "upd_latest_ver": "Latest on GitHub:",
        "upd_auto_check": "Automatically check GitHub for updates on startup",
        "upd_btn_check": "Check for Updates",
        "upd_btn_install": "One-Click Update",
        "upd_btn_open": "GitHub Releases",
        "upd_status_idle": "Click “Check for Updates” to query github.com/ptdove-jiuzi/Picture2SVG.",
        "upd_status_checking": "Checking GitHub Releases…",
        "upd_status_up_to_date": "● You are on the latest version (v{ver}).",
        "upd_status_available": "● New version v{ver} is available! Click One-Click Update to upgrade.",
        "upd_status_err": "● Update check failed: {err}",
        "upd_downloading": "Downloading update from GitHub…",
        "upd_done_restart_title": "Update Ready",
        "upd_done_restart_msg": "Picture2SVG v{ver} has been downloaded.\n\nThe app will now close, replace the executable, and restart automatically. Proceed?",
        "upd_done_setup_msg": "Installer for v{ver} has been downloaded.\n\nLaunch the installer now?",
        "upd_done_dev_msg": "Release package downloaded to:\n{path}\n\n(Running from source — executable is not auto-replaced in dev mode.)",
        "upd_fail_title": "Update Failed",
        "lbl_device": "Compute Device:",
        "dev_auto": "Auto Detect (CUDA GPU if available, else CPU)",
        "dev_cpu": "CPU Only",
        "dev_cuda": "CUDA (NVIDIA GPU)",
        "gpu_probe_ok": "● CUDA GPU Detected: {name} ({vram:.1f} GB VRAM · CUDA {cuda})",
        "gpu_probe_none": "● No NVIDIA GPU on this PC — Using CPU (CUDA {cuda} engine bundled for NVIDIA PCs)",
        "lbl_precision": "Memory & Precision:",
        "prec_auto": "Auto (mmap zero-copy on Windows / BF16 on GPU)",
        "prec_mmap": "mmap Zero-Copy BF16 (Low RAM, Windows Recommended)",
        "prec_bf16": "BF16 Resident (Requires ~8 GB free RAM/VRAM)",
        "prec_int8": "INT8 Dynamic Quantization (Linux CPU only)",
        "lbl_mem_probe": "System Free RAM: {phys:.1f} GB / Commit Avail: {page:.1f} GB · Recommended: {rec}",
        "lbl_resolution": "Inference Resolution:",
        "res_auto": "Auto (CPU → 1024 Fast / CUDA → 2048 Full)",
        "res_2048": "2048 × 2048 (Official Global View, slower on CPU)",
        "res_1280": "1280 × 1280 (Balanced)",
        "res_1024": "1024 × 1024 (CPU Recommended, 4× faster vision)",
        "lbl_max_tokens": "Max Generated Tokens:",
        "lbl_temp": "Sampling Temperature:",
        "lbl_temp_hint": "0 = Greedy deterministic; 0.0–0.3 for CAD/charts/icons; 0.5–0.8 for natural photos",
        "lbl_threads": "CPU Threads (0 = Auto):",
        "lbl_lowmem": "Low-Memory Attention:",
        "opt_on": "Enabled (Recommended)",
        "opt_off": "Disabled",
        "lbl_idle": "Auto-Unload Idle Worker (min, 0=Never):",

        # Model Tab
        "lbl_model_dir": "Model Directory:",
        "lbl_model_status": "Validation:",
        "model_ok": "● Ready — All Unlimited-SVG model files verified",
        "model_missing": "● Missing {n} file(s) (~{gb:.2f} GB remaining), e.g.: {files}",
        "src_auto": "Auto (Speed Test Fastest Mirror, Multi-Conn)",
        "src_mirror": "hf-mirror.com (Multi-Conn Resumable)",
        "src_hf": "Hugging Face Official (huggingface.co)",
        "src_ms": "ModelScope Official (modelscope.cn)",
        "btn_download": "Download / Resume",
        "btn_open_repo": "Official Repo",
        "model_note": "Note: Picture2SVG does NOT bundle model weights.\nWeights for baidu/Unlimited-SVG (MIT License, ~6.67 GB) are fetched directly from official repositories (with breakpoint resume), or you can point to any pre-downloaded folder.\nOn first load, a 1-line CPU device compatibility patch is automatically applied (.bak preserved).",
        "dl_prep": "Starting download…",
        "dl_done": "● Download complete — model ready",

        # API Tab
        "lbl_api_base": "API Base URL:",
        "lbl_api_key": "API Key:",
        "lbl_api_model": "Model Name:",
        "btn_refresh_models": "Fetch Models",
        "btn_test_api": "Test Connection",
        "api_note": "Defaults to the official DeepSeek API (OpenAI-compatible).\nEnter your API Key to unlock “AI Layer Naming”: after vectorization, DeepSeek inspects each layer's geometry, colors, and text to assign clean, Photoshop-style layer names and semantic groups.\n(You can select deepseek-chat, DeepSeek-V4.1 flash, or any model available on your endpoint.)",

        # Wizard
        "wiz_title": "Welcome to Picture2SVG — First-Time Setup Guide",
        "wiz_intro": "<b>Picture2SVG</b> is a lightweight single-file application. To keep the installer compact (~66 MB), both the <b>Python + PyTorch Runtime Environment</b> and the <b>Baidu Unlimited-SVG Model (6.67 GB)</b> are downloaded on demand directly from official repositories into any drive you choose.<br><br><b>Quick Onboarding Steps:</b><br>1. <b>Runtime Environment</b>: Reuse your local ComfyUI/AI environment, or choose <i>Auto Match NVIDIA CUDA / CPU Mode</i> in Settings from official <code>python.org</code> &amp; <code>download.pytorch.org</code>.<br>2. <b>Model Directory</b>: Download <code>baidu/Unlimited-SVG</code> from official Hugging Face / ModelScope.<br>3. Open any picture and click <b>Vectorize</b>!",
        "wiz_scanning": "Scanning this PC for existing ComfyUI / AI environments & model weights…",
        "wiz_btn_reuse": "Reuse Local {label} (PyTorch {torch} · {dev}) — Skip 2.5 GB Download",
        "wiz_btn_found_model": "Use Found Model Folder: {path}",
        "wiz_btn_auto": "Download Model — Auto Fastest Mirror (Multi-Conn Resumable)",
        "wiz_btn_open_env": "1. Configure Runtime Environment (Python + Official PyTorch CPU/CUDA)…",
        "wiz_btn_pick": "2. Select Existing Model Folder (baidu/Unlimited-SVG)",
        "wiz_btn_mirror": "3. Download Model — hf-mirror.com (Resumable)",
        "wiz_btn_hf": "4. Download Model — Hugging Face Official (huggingface.co)",
        "wiz_btn_ms": "5. Download Model — ModelScope Official (modelscope.cn)",
        "wiz_btn_skip": "Skip Tutorial for Now (Configure Later in Settings)",
    },
    "zh": {
        # Toolbar & Main Actions
        "app_subtitle": "AI 矢量重绘 · 基于 Unlimited-SVG",
        "open_image": "打开图片",
        "open_image_tip": "打开一张位图图片 (Ctrl+O)",
        "start_split": "开始拆分",
        "start_split_tip": "使用 Unlimited-SVG 将图片重绘为分层 SVG (Ctrl+R)",
        "stop_split": "停止",
        "stop_split_tip": "停止生成并保留当前已生成的 SVG 图层",
        "toolbar_temp": "模型温度:",
        "temp_guide_tooltip": (
            "<div style='padding:4px 2px; line-height:1.5;'>"
            "<b style='color:#38BDF8; font-size:13px;'>官方模型温度 (Temperature) 调节建议</b><br>"
            "• <b style='color:#FDE047;'>0.00（默认贪心模式）</b>：完全确定性输出，几何精度最高。<br>"
            "• <b style='color:#34D399;'>0.00 ~ 0.30</b>：适合 <b>CAD 图纸、图表、流程图、Logo、图标与带文字图片</b>"
            "（保持线条笔直、几何与文字坐标精确）。<br>"
            "• <b style='color:#C084FC;'>0.50 ~ 0.80</b>：适合 <b>自然风景、实拍照片、人物与复杂插画</b>"
            "（避免重复死循环，让矢量笔触和色块更自然丰富）。"
            "</div>"
        ),
        "ai_naming": "AI 图层命名",
        "ai_naming_tip": "通过 DeepSeek API 自动为图层命名与编排分组",
        "export": "导出",
        "export_tip": "导出 SVG、分层 PSD 或 PNG",
        "settings": "设置",
        "settings_tip": "设置模型目录、CPU/GPU 设备、主题、自动更新与 DeepSeek API",
        "theme_dark": "深色",
        "theme_light": "浅色",
        "theme_tip": "一键切换深色 / 浅色界面主题",
        "update_badge": "新版本 v{ver}",
        "update_badge_tip": "发现 GitHub 新版本 — 点击查看并一键更新",
        "fit_view": "适应窗口 (F)",
        "zoom_100": "1:1 (1)",

        # Compare Bar & Modes
        "compare_mode": "对比模式",
        "side_a": "A 侧",
        "side_b": "B 侧",
        "src_orig": "原始图片",
        "src_svg": "SVG 合成",
        "src_svg_short": "SVG 矢量",
        "src_orig_short": "原图",
        "src_live": "SVG 逐笔生成中…",
        "mode_split": "A/B 滑块",
        "mode_side": "左右并排",
        "mode_fade": "淡入淡出",
        "mode_diff": "差异热力图",
        "mode_toggle": "按住空格翻转",
        "chip_fade": "淡入淡出 {pct}%（滚轮调节）",
        "chip_diff": "差分视图（高亮红色 = 差异区域）",
        "chip_toggle_b": "B · 按住空格中 (SVG)",
        "chip_toggle_a": "A · 按住空格切换对比",

        # Empty State Canvas
        "empty_title": "拖入图片开始 AI 矢量拆分",
        "empty_sub": "或点击左上角「打开图片」(Ctrl+O) · 支持 PNG, JPG, WebP, BMP, TIFF",
        "empty_pill_1": "0.5B 激活参数 MoE · 逐笔矢量重绘",
        "empty_pill_2": "A/B 交互式滑块丝滑对比",
        "empty_pill_3": "PS 风格图层控制与分层 PSD 导出",
        "empty_pill_4": "DeepSeek AI 智能图层命名与编排",

        # Layer Panel
        "layers_title": "图层",
        "show_all": "全显",
        "show_all_tip": "显示全部图层",
        "hide_all": "全隐",
        "hide_all_tip": "隐藏全部图层",
        "select_all": "全选",
        "select_all_tip": "全部勾选导出",
        "select_none": "全不选",
        "select_none_tip": "全部取消导出勾选",
        "layer_export_tip": "勾选后包含在「仅导出勾选图层」中",
        "layer_eye_tip": "显示/隐藏图层（Alt+点击 或 右键 = 仅显示此层 Solo）",
        "layer_empty_hint": "开始拆分后，矢量图层将实时显示在这里。\n\n• 点击眼睛图标：显示 / 隐藏图层\n• Alt+点击眼睛：独奏（Solo）仅看该层\n• 双击图层名称：直接重命名\n• 上下拖拽图层：调整叠加绘制顺序",
        "layer_live_wait": "正在实时生成矢量图层…\n模型绘制的每个图层与缩略图将逐个实时出现在这里。",
        "ctx_solo": "仅显示此图层 (Solo)",
        "ctx_hide": "隐藏此图层",
        "ctx_show": "显示此图层",
        "ctx_up": "上移一层",
        "ctx_down": "下移一层",
        "ctx_delete": "删除此图层…",
        "elements_unit": "{n} 元素",

        # Export Menu
        "exp_svg_vis": "导出 SVG（当前可见图层）",
        "exp_svg_sel": "导出 SVG（仅勾选导出的图层）",
        "exp_svg_all": "导出 SVG（全部图层，无视显隐）",
        "exp_psd_all": "导出分层 PSD（Photoshop 可直接打开）…",
        "exp_psd_sel": "导出分层 PSD（仅勾选图层）…",
        "exp_png": "导出 PNG（当前合成结果）…",
        "dlg_exp_psd": "导出分层 PSD",
        "dlg_exp_png": "导出 PNG",
        "dlg_exp_svg": "导出 SVG",
        "exp_progress": "正在导出… {name}",
        "exp_psd_layer": "正在写入 PSD 图层 {i}/{total}: {name}",
        "exp_done_status": "导出完成 · {name} ({kb:.0f} KB)",
        "exp_done_title": "导出完成",
        "exp_done_msg": "已保存至：\n{path}\n\n文件大小：{kb:.1f} KB",
        "exp_fail_title": "导出失败",
        "exp_no_checked": "没有勾选任何要导出的图层。",

        # Status & Inference Messages
        "status_ready": "就绪 · 打开一张图片开始",
        "status_loaded_img": "已载入 {name} ({w}×{h}) · 点击「开始拆分」",
        "status_prep": "正在准备推理…",
        "status_loading_model": "正在加载 Unlimited-SVG 模型…（首次约 5~30 秒）",
        "status_loading_weights": "正在加载模型权重… {detail}",
        "status_vision": "视觉编码与预填充中…（模型正在审视图像结构）",
        "status_streaming": "逐笔重绘中 · {tokens} tokens · {rate:.1f} tok/s · 预计剩余 {min}分{sec}秒（随时停止可保留半成品）",
        "status_stopping": "正在停止…（保留已生成的 SVG 图层）",
        "status_done": "拆分完成 · {n} 个图层 · {tokens} tokens · 用时 {elapsed:.0f}s",
        "status_done_aborted": "已停止（保留半成品）· {n} 个图层 · {tokens} tokens · 用时 {elapsed:.0f}s",
        "status_no_svg": "未生成有效 SVG",
        "status_aborted_empty": "已停止（尚未生成图层；下次启动无需重新下载环境，模型 2 秒内重新加载）",
        "sb_env_dl": "环境下载 {pct}%",
        "sb_model_dl": "模型下载 {pct}%",
        "sb_env_done": "运行环境配置完成：{msg}",
        "sb_model_done": "模型下载完成：{msg}",
        "device_resident": "{device} · {ram:.0f} MB",

        # Dialogs & Alerts
        "msg_info": "提示",
        "msg_open_first": "请先打开一张图片。",
        "msg_bad_img_title": "无法打开图片",
        "msg_bad_img": "不是有效的图片文件：\n{path}",
        "msg_del_title": "删除图层",
        "msg_del_confirm": "确定要删除图层「{name}」吗？\n（删除只影响当前 SVG 图层树，原图不受影响）",
        "msg_del_fail": "删除失败",
        "msg_load_err_title": "模型加载失败",
        "msg_infer_err_title": "推理失败",
        "msg_no_svg_title": "未得到有效 SVG",
        "msg_no_svg_body": "模型输出中没有可解析的 SVG。建议尝试：\n• 换一张更清晰的图片\n• 在设置中提高最大 token 数\n• 调整采样温度（自然照片建议 0.5~0.8）",
        "msg_worker_exit_title": "推理进程退出",
        "msg_worker_exit_body": "推理子进程意外退出（可能因系统内存不足）。\n建议：关闭其他大型程序后重试，或在设置中将推理分辨率调为 1024。",
        "msg_need_split_first": "请先完成一次图片拆分。",
        "msg_need_apikey_title": "需要配置 API Key",
        "msg_need_apikey_body": "请在「设置 → DeepSeek API」中填入 API Key（默认 DeepSeek 官方接口）。\n填入后即可一键使用 AI 图层自动命名与编排。",
        "status_ai_naming": "AI 正在分析并为图层命名…",
        "status_ai_done": "AI 命名完成 · 已更新 {n} 个图层{groups}",
        "status_ai_fail": "AI 命名失败",

        # Settings Dialog
        "settings_title": "设置 — Picture2SVG",
        "tab_general": "推理与语言",
        "tab_env": "运行环境 (PyTorch)",
        "tab_model": "模型目录",
        "tab_api": "DeepSeek API",
        "tab_diag": "故障诊断",
        "tab_about": "更新与关于",
        "btn_gen_diag": "一键生成环境与进度诊断报告",
        "btn_copy_diag": "复制到剪贴板",
        "btn_save_diag": "保存为 .txt…",
        "diag_copied": "● 诊断报告已复制到剪贴板，可直接粘贴发给开发者检验！",
        "diag_hint": "点击「一键生成环境与进度诊断报告」，将自动读取当前显卡/CUDA状态、Python 运行时依赖、模型文件校验、当前加载/下载进度以及后台子进程报错日志，生成完整长文本供排查。",
        "btn_close": "保存并关闭",
        "btn_browse": "浏览…",
        "lbl_runtime_dir": "运行环境目录:",
        "lbl_runtime_status": "环境就绪状态:",
        "lbl_runtime_profile": "硬件加速方案:",
        "prof_auto": "自动匹配本机显卡与驱动（推荐: {rec}）",
        "prof_cuda128": "NVIDIA RTX 50xx / 40xx / 30xx — PyTorch 2.7.1 + CUDA 12.8（支持 Blackwell 50系）",
        "prof_cuda130": "NVIDIA 最新驱动 — PyTorch 2.9.1 + CUDA 13.0",
        "prof_cuda126": "NVIDIA RTX 40xx / 30xx — PyTorch 2.7.1 + CUDA 12.6",
        "prof_cuda124": "NVIDIA RTX 40xx–20xx / GTX 10xx — PyTorch 2.6.0 + CUDA 12.4",
        "prof_cuda118": "NVIDIA 旧版驱动 (GTX 10xx / 9xx / Tesla) — PyTorch 2.7.1 + CUDA 11.8",
        "prof_cpu": "仅 CPU 推理 — PyTorch 2.7.1 CPU 官方轻量化版",
        "lbl_pypi_source": "PyPI 官方/镜像源:",
        "pypi_official": "PyPI 官方源 (https://pypi.org/simple)",
        "pypi_mirror": "清华 TUNA 镜像源（国内高速）",
        "btn_install_env": "一键从官方仓库下载并配置环境",
        "btn_switch_managed": "切换到软件独立 CUDA 环境",
        "btn_recheck_env": "重新检测环境",
        "lbl_detected_envs": "检测到 AI 环境:",
        "btn_scan_envs": "重新扫描",
        "btn_use_env": "使用选中环境",
        "env_scan_running": "正在搜索本机 ComfyUI / Conda / AI 环境与配置…",
        "env_scan_none": "未发现可用的 PyTorch 环境（可点击下方一键下载配置）。",
        "env_scan_found": "共发现 {n} 个 Python 环境（其中 {ok} 个包含 PyTorch 可直接复用）。",
        "env_status_ready": "● 可直接使用 — 无需额外下载任何依赖。",
        "env_status_overlay": "● 可复用 — 仅需下载约 {mb} MB 兼容包到独立隔离目录（绝不改动原环境）。",
        "env_status_unusable": "● 不可复用：{reason}",
        "env_cuda_fallback_tip": (
            "CUDA 适配说明：本软件已适配绝大多数 NVIDIA CUDA 环境（CUDA 11.8 / 12.4 / 12.6 / 12.8 / 13.0，兼容 GTX 10 系至 RTX 50 系）。"
            "如果当前或复用的 ComfyUI CUDA 环境不适配您的显卡或无法正常运作，可直接点击下方「切换到软件独立 CUDA 环境」，安装并切换到我们自己匹配的独立 CUDA 环境（不会修改原有 ComfyUI）。"
        ),
        "env_switched_managed_ready": "已切换到软件自带独立 CUDA 运行环境（{summary}）。",
        "cuda_err_switch_hint": (
            "提示：当前 Python/CUDA 环境与本机显卡架构可能不适配。建议打开「设置 → 运行环境」，"
            "点击「切换到软件独立 CUDA 环境」以安装并使用匹配您显卡的官方 CUDA 环境。"
        ),
        "env_note": "全部采用官方直链下载配置：\n• Python 3.12 官方嵌入式环境: https://www.python.org/ftp/python/3.12.9/\n• PyTorch 官方仓库: https://download.pytorch.org/whl/ (cu118 / cu124 / cu126 / cu128 / cu130 / cpu)\n• HuggingFace Transformers 依赖: https://pypi.org/simple/\n可复用 ComfyUI / SD WebUI / Conda；若 CUDA 核函数不适配，请点击「切换到软件独立 CUDA 环境」。",
        "lbl_language": "界面语言 (Language):",
        "lbl_theme": "界面主题 (Theme):",
        "theme_opt_dark": "深色 · 曜石黑（默认）",
        "theme_opt_light": "浅色 · 云影白",
        "upd_section": "GitHub 自动更新",
        "upd_cur_ver": "当前版本:",
        "upd_latest_ver": "GitHub 最新版:",
        "upd_auto_check": "启动时自动检查 GitHub 仓库更新",
        "upd_btn_check": "检查更新",
        "upd_btn_install": "一键更新",
        "upd_btn_open": "打开 GitHub 发布页",
        "upd_status_idle": "点击「检查更新」从 github.com/ptdove-jiuzi/Picture2SVG 获取最新版本。",
        "upd_status_checking": "正在从 GitHub 获取最新版本信息…",
        "upd_status_up_to_date": "● 已是最新版本 (v{ver})。",
        "upd_status_available": "● 发现新版本 v{ver}，可点击「一键更新」直接升级。",
        "upd_status_err": "● 检查更新失败：{err}",
        "upd_downloading": "正在从 GitHub 下载更新包…",
        "upd_done_restart_title": "更新已就绪",
        "upd_done_restart_msg": "Picture2SVG v{ver} 已下载完成。\n\n是否立即关闭软件、自动替换新版并重启？",
        "upd_done_setup_msg": "v{ver} 安装包已下载完成。\n\n是否立即启动安装向导？",
        "upd_done_dev_msg": "更新包已下载至：\n{path}\n\n（当前为源码运行模式，不会覆盖 Python 环境。）",
        "upd_fail_title": "更新失败",
        "lbl_device": "计算设备:",
        "dev_auto": "自动检测（优先 NVIDIA CUDA，否则 CPU）",
        "dev_cpu": "仅使用 CPU",
        "dev_cuda": "CUDA（NVIDIA 显卡）",
        "gpu_probe_ok": "● 已检测到 NVIDIA 显卡: {name} ({vram:.1f} GB 显存 · CUDA {cuda})",
        "gpu_probe_none": "● 当前电脑无 NVIDIA 显卡 — 使用 CPU 模式（已内置 CUDA {cuda} 引擎，在 N 卡电脑上自动开启 GPU 加速）",
        "lbl_precision": "内存与精度策略:",
        "prec_auto": "自动（Windows 用 mmap 零拷贝 / GPU 用 BF16）",
        "prec_mmap": "mmap 零拷贝 BF16（省内存，Windows 推荐）",
        "prec_bf16": "BF16 常驻内存（需 ~8GB 空闲内存/显存）",
        "prec_int8": "INT8 动态量化（仅限 Linux CPU）",
        "lbl_mem_probe": "当前空闲物理内存: {phys:.1f} GB / Commit 余量: {page:.1f} GB · 推荐: {rec}",
        "lbl_resolution": "推理分辨率:",
        "res_auto": "自动（CPU → 1024 快速 / CUDA → 2048 精细）",
        "res_2048": "2048 × 2048（官方推荐全局分辨率，CPU 较慢）",
        "res_1280": "1280 × 1280（平衡档）",
        "res_1024": "1024 × 1024（CPU 推荐，视觉编码快 4 倍）",
        "lbl_max_tokens": "最大生成 Token 数:",
        "lbl_temp": "采样温度 (Temperature):",
        "lbl_temp_hint": "0 = 贪心确定性输出；CAD/图表/图标建议 0~0.3；自然风景照片建议 0.5~0.8",
        "lbl_threads": "CPU 线程数 (0 = 自动):",
        "lbl_lowmem": "低内存注意力分块:",
        "opt_on": "开启（推荐）",
        "opt_off": "关闭",
        "lbl_idle": "空闲自动卸载模型 (分钟, 0=常驻):",

        # Model Tab
        "lbl_model_dir": "模型目录:",
        "lbl_model_status": "校验状态:",
        "model_ok": "● 就绪 — 模型文件完整，可正常使用",
        "model_missing": "● 缺少 {n} 个文件（约需下载 {gb:.2f} GB），如：{files}",
        "src_auto": "自动测速选最快源（多线程加速 · 推荐）",
        "src_mirror": "hf-mirror.com（多线程断点续传）",
        "src_hf": "Hugging Face 官方 (huggingface.co)",
        "src_ms": "ModelScope 魔搭官方 (modelscope.cn)",
        "btn_download": "下载 / 继续下载",
        "btn_open_repo": "打开官方仓库",
        "model_note": "说明：Picture2SVG 不内置也不分发模型权重。\n模型 baidu/Unlimited-SVG（MIT 许可，约 6.67 GB）来自官方仓库，可由本软件直接下载（支持断点续传），也可自行下载后指定文件夹。\n首次加载时软件会自动对官方代码打一处 CPU 设备兼容补丁（保留 .bak 备份）。",
        "dl_prep": "准备下载…",
        "dl_done": "● 下载完成，模型已就绪",

        # API Tab
        "lbl_api_base": "API 接口地址:",
        "lbl_api_key": "API Key:",
        "lbl_api_model": "模型名称:",
        "btn_refresh_models": "拉取模型列表",
        "btn_test_api": "测试连接",
        "api_note": "默认接入 DeepSeek 官方 API（OpenAI 兼容格式）。\n填入你的 API Key 即可使用「AI 图层命名」：拆分完成后由大模型读取每个图层的几何结构、颜色与文本，自动生成符合 Photoshop 习惯的图层名与分组。\n（支持 deepseek-chat、DeepSeek-V4.1 flash 或接口下任意可用模型。）",

        # Wizard
        "wiz_title": "欢迎使用 Picture2SVG — 新手配置教程",
        "wiz_intro": "<b>Picture2SVG</b> 采用轻量单文件架构（仅 ~66 MB）。为了让软件安装包足够小巧，<b>Python + PyTorch 推理环境</b>与 <b>Baidu Unlimited-SVG 模型权重 (6.67 GB)</b> 均支持在软件设置中根据你的电脑配置，直接从官方仓库按需下载到任意磁盘。<br><br><b>新手两步配置指引：</b><br>1. <b>配置运行环境</b>：自动检测复用本机 ComfyUI / AI 环境，或根据 N 卡型号/CPU 在设置中一键从 <code>python.org</code> 与 <code>download.pytorch.org</code> 下载匹配版本。<br>2. <b>配置模型权重</b>：从 Hugging Face 官方 / 镜像或 ModelScope 下载 <code>baidu/Unlimited-SVG</code>。<br>3. 打开图片，点击<b>「开始拆分」</b>即可！",
        "wiz_scanning": "正在搜索本机已有的 ComfyUI / AI 环境与模型文件…",
        "wiz_btn_reuse": "直接使用本机 {label} 环境（PyTorch {torch} · {dev}），免下载 2.5 GB",
        "wiz_btn_found_model": "直接选用已发现的模型目录：{path}",
        "wiz_btn_auto": "在线下载模型 — 自动测速选最快源（多线程加速，推荐）",
        "wiz_btn_open_env": "① 前往设置配置运行环境（Python + 官方 PyTorch CPU / NVIDIA CUDA）…",
        "wiz_btn_pick": "② 选择已有的模型文件夹（baidu/Unlimited-SVG）",
        "wiz_btn_mirror": "③ 在线下载模型 — hf-mirror 国内镜像（支持断点续传）",
        "wiz_btn_hf": "④ 在线下载模型 — Hugging Face 官方仓库 (huggingface.co)",
        "wiz_btn_ms": "⑤ 在线下载模型 — ModelScope 魔搭官方仓库 (modelscope.cn)",
        "wiz_btn_skip": "暂不配置（稍后在右上角「设置」中配置环境与模型）",
    },
}


def tr(key: str, **kwargs) -> str:
    lang = current_lang()
    table = STRINGS.get(lang, STRINGS["en"])
    text = table.get(key) or STRINGS["en"].get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
