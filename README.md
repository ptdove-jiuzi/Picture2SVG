# Picture2SVG

**把任何图片变成可编辑的分层 SVG。** 由 Baidu 开源的 **Unlimited-SVG**（3.34B / 0.5B 激活）
驱动：AI 逐笔把图片重绘为干净、语义分组的矢量图形，你可以像 Photoshop 一样
管理图层、A/B 滑动对比、导出 SVG / 分层 PSD / PNG，还可以接入 DeepSeek API
让大模型自动为图层命名与编排。

![modes](scripts/ui_shots/mode_split.png)

## 特性

- 🖼 **图片 → 分层 SVG**：模型看图后逐笔重绘，右侧实时预览生成过程
- 🎚 **A/B 对比**：分割滑块（拖动分割线 / 方向键微调）· 并排 · 淡入淡出（滚轮）· 差分 · 按住空格翻转；A/B 两侧内容可自由组合（原图 / 当前图层合成）
- 🗂 **PS 风格图层面板**：眼睛开关、Alt 点眼 Solo、双击改名、拖拽排序、勾选导出、删除；缩略图实时渲染
- 💾 **导出**：SVG（全部 / 仅勾选层 / 无视显隐）、**分层 PSD**（层名 = 命名结果，含显隐状态与合成底图）、PNG
- ✨ **AI 图层命名 / 编排**：填入 DeepSeek API Key，拆分完成后自动生成专业中文图层名与分组（OpenAI 兼容，模型可换）
- 🧠 **本地推理**：CPU（含低内存 mmap 模式）或 NVIDIA GPU；模型常驻子进程，空闲自动卸载
- ⏹ **随时停止保留半成品**：中断后已生成的部分自动闭合，可直接编辑 / 导出
- 📦 **不内置模型**：首次运行向导引导你从 HuggingFace / hf-mirror / ModelScope 下载官方权重（断点续传），或指向已有目录

## 硬件要求（实测）

| 档位 | 配置 | 实测表现 |
|---|---|---|
| **CPU 推理（本项目实测机）** | i5-12490F + 16GB 内存 | mmap 模式加载 ~2 秒、常驻 ~350MB 私有内存；视觉编码 ~50 秒 + 解码 **17.5 tok/s**；简单图 1 分钟、复杂图（1 万 token）约 10 分钟 |
| CPU 低配 | 8GB 内存 | 用 1024 分辨率 + 低内存模式可跑，速度同上 |
| **GPU 推理** | 任意 BF16 显卡（≥12GB 显存，如 RTX 3060 12GB / 4090） | 官方"实时生成"体验，BF16 全速 |

> 模型权重约 6.67 GB（BF16, safetensors），需要 ~7GB 以上空闲磁盘。

## 快速开始（源码运行）

```bash
# 1. Python 3.12
uv venv .venv --python 3.12        # 或 python -m venv .venv

# 2. 依赖
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
#    或: pip install -r requirements.txt

# 3. 运行
python run.py
```

首次启动会出现模型向导：
- **下载**：选 hf-mirror（国内推荐）/ HuggingFace 官方 / ModelScope，支持断点续传；
- **或手动**：自行下载 `baidu/Unlimited-SVG` 全部快照文件放入一个文件夹，在向导里选中即可。

然后：打开图片 → 开始拆分 → 左图原图 / 右图逐笔重绘 → 图层面板随便玩 → 导出。

### 使用 DeepSeek AI 命名

设置 → DeepSeek API → 填入 API Key（默认官方端点，点「刷新模型列表」可选你账号下的模型，如 flash 系列）→ 主界面点 **AI 图层命名 ✨**。

## 打包（可选）

```powershell
uv pip install --python .venv/Scripts/python.exe pyinstaller
.venv\Scripts\python.exe -m PyInstaller scripts\picture2svg.spec
# 产物在 dist\Picture2SVG\，运行 Picture2SVG.exe
```

## 目录结构

```
picture2svg/
├── core/         worker(子进程协议) · runner(设备无关推理) · model_manager(校验/下载/补丁) · deepseek(API)
├── svg/          document(图层解析/序列化) · render(Qt 栅格化)
├── export/       exporters(SVG/PNG/PSD) · psd(pytoshop 兼容层)
└── ui/           main_window · compare_view(A/B对比) · layer_panel · settings · wizard · inference_bridge
scripts/          smoke_test · e2e_test · ui_test · picture2svg.spec · build_win.ps1
```

## 常见问题

- **Windows 上为什么用 mmap 精度模式？** PyTorch 的 Windows 轮子不含 INT8 `quantized::linear`
  CPU 内核；mmap 零拷贝方案保证 BF16 原味精度的同时，让 16GB 内存的机器也能跑
  （权重常驻文件映射页，由操作系统按需换入换出，不占 Commit）。Linux 低内存机器可选择 int8 模式。
- **模型目录校验失败？** 需要官方快照的完整文件（软件会列出缺失项）。hf-mirror 下载偶发
  中断没关系，重新点下载会断点续传。
- **推理太慢？** CPU 上建议 1024 分辨率；或使用 NVIDIA 显卡（设置 → 计算设备 → CUDA）。
- **AMD / Intel 显卡？** 官方推理管线为 CUDA；非 NVIDIA 显卡请使用 CPU 模式。

## 许可与致谢

- 代码：MIT（见 [LICENSE](LICENSE)）
- 模型：**Unlimited-SVG © Baidu Inc.（MIT）**——见 [NOTICE](NOTICE)，本软件不分发权重
- 模型架构源自 [DeepSeek-OCR](https://github.com/deepseek-ai/DeepSeek-OCR)
- UI 框架：Qt for Python（PySide6）

## 引用本软件的同时请引用模型

```bibtex
@misc{unlimitedsvg2026,
  title  = {Unlimited SVG Works: Trace On -- Projection of Visual Worlds into SVG-Anything},
  author = {Baidu ERNIE, Multimodal Team},
  year   = {2026},
  url    = {https://unlimited-svg.github.io/}
}
```
