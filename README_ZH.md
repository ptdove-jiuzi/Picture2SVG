<!-- markdownlint-disable MD033 MD041 -->

<div align="center">

<img src="docs/images/logo.png" width="118" alt="Picture2SVG" />

# Picture2SVG

### 把任意图片变成**结构化、可编辑的分层 SVG** —— 完全本地运行，Windows 原生软件。

<p>
  <a href="README.md"><img alt="English" src="https://img.shields.io/badge/🇺🇸_English-README.md-64748b?style=for-the-badge" /></a>
  <a href="README_ZH.md"><img alt="Language" src="https://img.shields.io/badge/🇨🇳_简体中文-✓-2563eb?style=for-the-badge" /></a>
</p>

<p>
  <img alt="平台" src="https://img.shields.io/badge/Windows-10_%7C_11-0078D6?logo=windows&logoColor=white" />
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" />
  <img alt="许可" src="https://img.shields.io/badge/许可-MIT-22c55e" />
  <img alt="模型" src="https://img.shields.io/badge/模型-Unlimited--SVG_(MIT)-a855f7" />
  <img alt="后端" src="https://img.shields.io/badge/CPU_%2B_NVIDIA_CUDA_12.4-76b900?logo=nvidia&logoColor=white" />
  <img alt="体积" src="https://img.shields.io/badge/主程序-65_MB_单文件-0ea5e9" />
</p>

**A/B 滑块对比 · Photoshop 风格图层面板 · 分层 PSD 导出 · DeepSeek AI 图层命名 · 英文 / 中文**

</div>

---

## ⬇️ 直接下载

> **不需要装 Python，不需要装 CUDA，不需要任何依赖。选一个文件，双击就能用。**

<div align="center">

| 下载 | 体积 | 说明 |
|:--|:--:|:--|
| **[⬇ Picture2SVG-Setup.exe](https://github.com/ptdove-jiuzi/Picture2SVG/releases/latest/download/Picture2SVG-Setup.exe)** | **65.5 MB** | **推荐。** 图形化安装向导：自选安装目录、创建桌面 / 开始菜单快捷方式、装完直接启动。 |
| **[⬇ Picture2SVG.exe](https://github.com/ptdove-jiuzi/Picture2SVG/releases/latest/download/Picture2SVG.exe)** | **65.4 MB** | 免安装便携版单文件。没有 `_internal` 文件夹，拷到任意位置双击即运行。 |

<sub>→ 全部版本见 [**Releases 页面**](https://github.com/ptdove-jiuzi/Picture2SVG/releases) · 支持 Windows 10 / 11 64 位</sub>

</div>

### 首次启动：两步新手教程

软件本体刻意做得极小（**65 MB**）。真正占空间的部分，**全部由你选择目录，从官方上游按需下载**：

<table>
<tr><th align="left" width="150">步骤</th><th align="left">会发生什么</th></tr>
<tr>
<td><b>① 运行环境</b><br><sub>CPU ≈250 MB<br>CUDA ≈2.7 GB</sub></td>
<td>新手教程会自动检测你的显卡，给出 <b>NVIDIA CUDA 12.4</b> 或 <b>CPU</b> 两种 PyTorch 方案。点一下即可从<b>官方源</b>下载并配置一套独立的 Python 3.12 运行环境：<a href="https://www.python.org/ftp/python/3.12.9/">python.org</a> · <a href="https://download.pytorch.org/whl/cu124">download.pytorch.org（CUDA）</a> · <a href="https://download.pytorch.org/whl/cpu">（CPU）</a> · <a href="https://pypi.org/simple">pypi.org</a>。对话框中实时显示百分比进度与 pip 日志。</td>
</tr>
<tr>
<td><b>② 模型权重</b><br><sub>6.67 GB</sub></td>
<td><code>baidu/Unlimited-SVG</code> 权重可从 <b>Hugging Face 官方</b>、<b>hf-mirror 镜像</b>或 <b>ModelScope 官方</b>下载 —— 支持断点续传，也可以直接指向你已经下载好的文件夹。</td>
</tr>
</table>

不内置、不强装、不污染系统环境：运行环境就在你自己选的文件夹里，想删随时删掉整个文件夹即可。

---

## 📸 界面预览

<div align="center">

**A/B 滑动对比 —— 左侧原图、右侧矢量重绘，拖动中间分割线**

<img src="docs/images/ui_en_split.png" alt="A/B 滑块对比" width="880" />

<br><br>

**Photoshop 风格图层面板 —— 显隐、独奏、重命名、排序、逐层导出**

<img src="docs/images/ui_zh_split.png" alt="中文界面与图层面板" width="880" />

<br><br>

<table>
<tr>
<td align="center" width="50%">
<img src="docs/images/wizard_zh_onboarding.png" alt="新手教程" />
<br><sub><b>首次启动新手教程</b> —— 中英双语、自动检测显卡</sub>
</td>
<td align="center" width="50%">
<img src="docs/images/settings_zh_runtime.png" alt="运行环境设置" />
<br><sub><b>运行环境设置</b> —— 官方 PyTorch 一键安装，实时日志</sub>
</td>
</tr>
</table>

</div>

---

## 🖼 真实案例实测

以下每一组都是**未做任何修饰的真实运行结果**——左半边为原始位图，右半边为**软件实际导出的 SVG 原样重渲**。每张图都附上原始 `.svg` 直链（仅 20~50 KB！），可直接丢进 Illustrator / Inkscape / Photoshop 检查每一个图层；标注里的小圆点分隔名就是模型自己生成的语义图层名。

<table>
<tr>
<td width="50%" valign="top">

**野生鸟类特写** — Canon EOS-1D X Mark II 实拍 · 5472×3648 → **8 个图层**
<sub>`body · neck-plumage · head-feathers · face · wing-base · flight-feather-coverts · foreground-leg`</sub>

<img src="docs/examples/compare-bird-closeup.jpg" width="880" />

[原始 SVG · 36 KB](docs/examples/bird-closeup-all.svg) · [原图](docs/examples/bird-closeup.jpg)

</td>
<td width="50%" valign="top">

**明亮植被中的鸟** — Canon EOS-1D X Mark II 实拍 · 5472×3648 → **7 个图层**
<sub>`foliage · body · tail-wing · wing · head-and-neck-details · foreground`</sub>

<img src="docs/examples/compare-bird-in-foliage.jpg" width="880" />

[原始 SVG · 28 KB](docs/examples/bird-in-foliage-all.svg) · [原图](docs/examples/bird-in-foliage.jpg)

</td>
</tr>
<tr>
<td width="50%" valign="top">

**金毛寻回犬肖像** — 1536×1536 → **12 个图层**
<sub>`rear-coat-locks · head · ear-shading · forehead-and-cheek-fur · eyes · mouth · tongue · front-legs · outer-fur-details · coat-texture`</sub>

<img src="docs/examples/compare-golden-retriever.jpg" width="880" />

[原始 SVG · 23 KB](docs/examples/golden-retriever-all.svg) · [原图](docs/examples/golden-retriever.png)

</td>
<td width="50%" valign="top">

**枝头栖息鸟 — 照片类最细拆分** — 2339×2339 → **14 个图层**
<sub>`distant-twigs · background-perch · bird-tail · bird-body · bird-folded-wing · bird-legs-and-feet · bird-head-and-neck · bird-beak · bird-eye · perching-branch · foreground-tail-branch`</sub>

<img src="docs/examples/compare-perched-bird.jpg" width="880" />

[原始 SVG · 28 KB](docs/examples/perched-bird-all.svg) · [原图](docs/examples/perched-bird.jpg)

</td>
</tr>
<tr>
<td width="50%" valign="top">

**现代玻璃塔楼** — 降噪增强后的实拍 · 5472×3648 → **7 个图层**
<sub>`distant-construction · rear-building · main-tower · facade-reflections · roof-and-roof-trim · foreground-dome`</sub>

<img src="docs/examples/compare-glass-tower.jpg" width="880" />

[原始 SVG · 21 KB](docs/examples/glass-tower-all.svg) · [原图](docs/examples/glass-tower.jpg)

</td>
<td width="50%" valign="top">

**AI 生成公园长椅** — MiniMax H3 文生图 · 2496×1664 → **14 个图层**
<sub>`distant-buildings · distant-woodland · tree-trunks · overhead-foliage · distant-people · litter-bin · bench-frame-rear · bench-seat · bench-back-slats · bench-arms · foreground-grasses · sunlit-details`</sub>

<img src="docs/examples/compare-ai-park-bench.jpg" width="880" />

[原始 SVG · 34 KB](docs/examples/ai-park-bench-all.svg) · [原图](docs/examples/ai-park-bench.jpg)

</td>
</tr>
<tr>
<td width="50%" valign="top">

**AI 生成雾中湖景** — MiniMax H3 文生图 · 5024×3360 → **7 个图层**
<sub>`lake-and-reflections · mountain-range · shoreline-and-distant-ripples · mist-and-water-highlights · midground-rocks · foreground-rocks`</sub>

<img src="docs/examples/compare-ai-misty-lake.jpg" width="880" />

[原始 SVG · 49 KB](docs/examples/ai-misty-lake-selected.svg) · [第二次运行 · 45 KB](docs/examples/ai-misty-lake-selected-alt.svg) · [原图](docs/examples/ai-misty-lake.jpg)

</td>
<td width="50%" valign="top">

**动漫角色正面立绘 — 最深图层树** — 1760×1344 → **22 个图层**
<sub>`sweeping-tail · back-hair · maid-headdress · side-bows · hair-ribbons · dress-body · sleeves · collar-bow · apron · shoes · skirt-ruffles · face · eyes-and-expression · hair-cap · temple-curls · forehead-ornament …`</sub>

<img src="docs/examples/compare-anime-maid.jpg" width="880" />

[原始 SVG · 33 KB](docs/examples/anime-maid-all.svg) · [原图](docs/examples/anime-maid.png)

</td>
</tr>
</table>

<sub>①②⑤ 为真实摄影作品（①② 使用 Canon EOS-1D X Mark II 拍摄）；⑥⑦ 为 AI 生成图像，⑧ 为插画——用来展示模型对合成艺术素材的拆分表现。超过 4 MB 的位图已为仓库体积做了重压缩；SVG 文件为软件导出的原封不动字节。</sub>

---

## ✨ 和别的图片转 SVG 工具差在哪

大多数工具丢给你的是**一堆扁平路径**。Picture2SVG 给你的是**一份真正能编辑的分层文档** —— 因为 Unlimited-SVG 本身就是逐笔重绘、并输出带语义分组与 `id` 的 SVG 元素，而本软件把每一个元素都变成了真实的图层。

<table>
<tr><th align="left" width="230">能力</th><th align="left">说明</th></tr>
<tr>
<td><b>🎚 五种对比模式</b></td>
<td><b>滑块</b>（拖动 / 方向键 ±1%，Shift ±5%）· <b>左右并排</b> · <b>淡入淡出</b>（滚轮调节）· <b>差异热力图</b> · <b>按住空格翻转</b>。随时热切换，分割线位置保持不变。A / B 两侧可分别选择「原图」或「SVG 合成」，自由组合。</td>
</tr>
<tr>
<td><b>🗂 真实图层树</b></td>
<td>SVG 的每个顶层子元素都成为一个图层（结构无关，兼容模型任何输出）。眼睛显隐、<b>Alt + 点击独奏（Solo）</b>、双击重命名、拖拽调整叠加顺序、逐层勾选导出、删除，并实时渲染缩略图与主色色块。</td>
</tr>
<tr>
<td><b>💾 分层 PSD 导出</b></td>
<td>不是一张压平的图 —— 而是真正的 Photoshop 文档：每个 SVG 分组一层，图层名、显隐状态都正确，并附带一张合成预览。</td>
</tr>
<tr>
<td><b>⏹ 随时停止，不浪费算力</b></td>
<td>生成过程逐 token 流式输出并实时重绘。解码阶段点停止 → 半成品 SVG 自动闭合、仍然可以正常编辑导出；视觉编码阶段点停止 → 1.6 秒内回收推理进程（此时还没有任何产出，零损失）。</td>
</tr>
<tr>
<td><b>🤖 AI 图层命名</b></td>
<td>可选接入 DeepSeek（任何 OpenAI 兼容接口）：它会读取每个图层的结构信息（元素类型、几何、配色、文本内容），返回专业的图层名与语义分组，中英文皆可。</td>
</tr>
<tr>
<td><b>🌐 中英双语界面</b></td>
<td>默认英文。点一下右上角 `EN / 中文`（或在设置里选择），整个界面、对话框、新手教程、默认图层名称全部实时切换，无需重启。</td>
</tr>
<tr>
<td><b>🧠 按你的硬件跑</b></td>
<td>纯 CPU 笔记本能用，N 卡能跑满。Windows 上采用零拷贝 <code>mmap</code> 加载（模型约 2 秒就绪、私有内存仅约 350 MB），16 GB 内存机器也能跑；检测到 N 卡则走 BF16 + CUDA 官方路径。AMD / Intel 显卡自动回退 CPU。</td>
</tr>
<tr>
<td><b>✈️ 不分发模型</b></td>
<td>软件里既没有模型权重，也不打包 torch。两者都直接从官方仓库获取，许可清晰，安装包才能只有 65 MB。</td>
</tr>
</table>

---

## 🚀 快速开始

### 方式一 —— 安装包（推荐）

1. 从 [Releases](https://github.com/ptdove-jiuzi/Picture2SVG/releases) 下载 **`Picture2SVG-Setup.exe`**。
2. 运行，选择安装目录，勾选「创建桌面快捷方式」，点 **立即安装**。
3. 按 **两步新手教程** 配置运行环境与模型 → 打开图片 → 点 **开始拆分**。

### 方式二 —— 便携版

把 `Picture2SVG.exe` 拷到任意位置（U 盘也行），双击运行。

### 方式三 —— 从源码运行

```powershell
git clone https://github.com/ptdove-jiuzi/Picture2SVG.git
cd Picture2SVG

uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

python run.py
```

<sub>源码模式需要本机已装好 AI 依赖（见 `requirements.txt`）。打包版不需要 —— 它在设置里按需下载。</sub>

---

## ⚙️ 硬件要求与实测性能

以下数字全部来自**实测**（Intel i5-12490F，6 核 12 线程，16 GB 内存，无 NVIDIA 显卡，`mmap` 精度，1024 × 1024 推理）：

| 阶段 | 实测 |
|:--|:--|
| 模型加载（`mmap` 零拷贝） | **约 2 秒**，私有内存约 350 MB |
| 视觉编码 + 预填充 | 约 52 秒 |
| Token 解码 | **17.5 tok/s** |
| 简单图片端到端（235 tokens） | **76 秒** |
| 复杂图片（约 1 万 tokens） | 约 10 分钟 —— 可随时中断，保留半成品 |
| 运行时工作集 | 约 6.4 GB（文件映射页，不占提交内存） |

**有 NVIDIA 显卡时**，同一个构建会走官方 BF16 / CUDA 路径（`torch.autocast("cuda", bfloat16)`，2048 × 2048 全局视图），速度会有数量级的提升。*GPU 具体耗时取决于显卡型号，开发机无 N 卡故未实测 —— 欢迎提交你的跑分。*

| 档位 | 需求 | 建议设置 |
|:--|:--|:--|
| **CPU** | 16 GB 内存、支持 AVX2、运行环境所在盘约 3 GB 空闲 | 分辨率 `1024`，精度 `自动（mmap）`，低内存注意力开启 |
| **CPU（内存紧张）** | 8 GB 内存 | 分辨率 `1024`，关闭其他大程序 |
| **NVIDIA GPU** | 任意支持 BF16 的显卡（12 GB 显存以上更从容） | 分辨率 `2048`，精度 `自动（BF16）` |

---

## 🧩 工作原理

```
┌────────────── Picture2SVG.exe（65 MB，内部不含 torch）──────────────┐
│  Qt 界面：A/B 对比画布 · 图层面板 · 设置 · 新手教程                  │
│                                                                    │
│  QProcess ──JSON 行协议──►  <你的运行环境>/python.exe               │
│                             -m picture2svg.core.worker             │
│                                     │                              │
│                                     ├─ model_loader（mmap / BF16） │
│                                     ├─ runner（流式输出 + 可中断）  │
│                                     └─ svg 文档（半成品安全解析）   │
│                                                                    │
│  导出（界面线程）：SVG（全部 / 勾选 / 可见）· 分层 PSD · PNG        │
└────────────────────────────────────────────────────────────────────┘
              ▲                                  ▲
  官方 Python + PyTorch               baidu/Unlimited-SVG 权重
  (python.org / pytorch.org)          (Hugging Face · hf-mirror · ModelScope)
```

**为什么要用子进程？** 模型要吃掉约 6.7 GB，界面只要约 150 MB。把推理隔离出去，就能空闲自动卸载、安全取消，而且推理侧崩溃永远不会把编辑器一起带走。

**为什么 EXE 只有 65 MB？** PyTorch 与 Transformers 在打包时被**排除**了，由你配置的外部运行环境来执行。软件内还附带了一份极小的 worker 源码，让那套外部环境无需代码仓库即可直接运行。

```
picture2svg/
├── core/     worker（标准输入输出协议）· runner（设备无关推理）
│            env_manager（官方运行环境安装器）· hw_probe · model_manager · deepseek
├── svg/      document（图层树、半成品安全解析）· render（Qt 栅格化）
├── export/   exporters（SVG / PSD / PNG）· psd（pytoshop 兼容层）
└── ui/       main_window · compare_view · layer_panel · settings_dialog
             model_wizard（新手教程）· inference_bridge · icons
```

---

## ❓ 常见问题

<details>
<summary><b>运行环境下载失败 / 很慢怎么办？</b></summary>

直接重试，pip 会从断点继续。如果访问 PyPI 慢，在 **设置 → 运行环境** 里把 PyPI 源切到清华镜像。也可以点 **浏览…** 直接指向本机已有的、已经装好 `torch` + `transformers` 的 Python 3.12 环境。
</details>

<details>
<summary><b>需要自己装 CUDA 或 cuDNN 吗？</b></summary>

不需要。CUDA 方案下载的是 PyTorch 官方 wheel 包，其中已内置 CUDA 12.4 运行时，你只要有一个较新的 NVIDIA 驱动即可。检测不到 N 卡时，软件会自动留在 CPU 模式。
</details>

<details>
<summary><b>我是 AMD / Intel 显卡，能用显卡加速吗？</b></summary>

上游模型的推理管线是面向 CUDA 的，非 N 卡会走 CPU 模式。能用，只是慢一些。
</details>

<details>
<summary><b>Windows 上为什么用 <code>mmap</code> 精度？</b></summary>

PyTorch 官方 Windows wheel 不包含 INT8 `quantized::linear` 的 CPU 内核，而常驻 BF16 又需要约 8 GB 空闲提交内存。把 safetensors 文件内存映射进来，既能保持**完整 BF16 精度**，又让操作系统按需换入换出 —— 模型文件本身就是后备存储。Linux 构建可以使用流式 INT8 量化。
</details>

<details>
<summary><b>我的数据 / API Key 存在哪？</b></summary>

`%APPDATA%\Picture2SVG\config.json`。DeepSeek 的 Key 除了发给**你自己配置的接口**以外不会离开本机。图片只从本地磁盘读取并交给本地模型。
</details>

<details>
<summary><b>生成的 SVG 图层太少 / 太多？</b></summary>

调高 **最大生成 token 数**（复杂照片往往需要 1 万以上）。照片类建议温度 `0.5–0.8` 避免重复笔触；CAD、图表、图标保持 `0–0.3`。也可以提前停止，然后手动编辑半成品。
</details>

---

## 🙏 模型来源声明

**本项目只是一个 Windows 前端。所有能力来自百度开源的模型 —— 引用时请引用模型本身，而不只是这个软件。**

<table>
<tr><td><b>模型</b></td><td><a href="https://huggingface.co/baidu/Unlimited-SVG">baidu/Unlimited-SVG</a> ——《Unlimited SVG Works: Trace On — Projection of Visual Worlds into SVG-Anything》</td></tr>
<tr><td><b>作者</b></td><td>Baidu Inc. —— ERNIE 多模态团队</td></tr>
<tr><td><b>许可</b></td><td>MIT</td></tr>
<tr><td><b>规模</b></td><td>总参数 3.34 B · 每 token 激活约 0.5 B（MoE）</td></tr>
<tr><td><b>血缘</b></td><td>基于 <a href="https://github.com/deepseek-ai/DeepSeek-OCR">DeepSeek-OCR</a>：DeepEncoder 把 2048 × 2048 图片压缩为 1024 个视觉 token，再由 DeepSeek-V2 MoE 解码器重绘成 SVG</td></tr>
<tr><td><b>链接</b></td><td><a href="https://github.com/baidu/Unlimited-SVG">GitHub</a> · <a href="https://huggingface.co/baidu/Unlimited-SVG">Hugging Face</a> · <a href="https://modelscope.cn/models/baidu/Unlimited-SVG">ModelScope</a> · <a href="https://unlimited-svg.github.io/">项目主页</a></td></tr>
</table>

```bibtex
@misc{unlimitedsvg2026,
  title  = {Unlimited SVG Works: Trace On -- Projection of Visual Worlds into SVG-Anything},
  author = {Baidu ERNIE, Multimodal Team},
  year   = {2026},
  url    = {https://unlimited-svg.github.io/}
}
```

### 本仓库与官方代码的关系

官方推理脚本面向 Linux + CUDA。本项目**不改变模型的任何数学行为**，只是：

1. 以设备无关的方式复刻了 `model.infer()` 的全局视图路径（`crop_mode=False`），使其能在 Windows 的 CPU **与** CUDA 上运行；
2. 首次加载时对官方远程代码打一处最小的、有文档记录的设备补丁 —— `masked_scatter_(…cuda())` → `.to(inputs_embeds.device)`，原文件保留为 `.bak`，在 CUDA 上行为完全不变；
3. 增加了流式输出、可取消、2048² SAM 的分块低内存注意力，以及内存映射式权重加载。

完整第三方清单见 [NOTICE](NOTICE)。

---

<div align="center">

**技术栈** PySide6（Qt for Python）· PyTorch · Hugging Face Transformers · pytoshop

**代码：** [MIT](LICENSE) · **模型：** [MIT](https://huggingface.co/baidu/Unlimited-SVG) © Baidu Inc. · **本项目从不分发模型权重**

<sub>如果它帮你省下了一个下午的描图时间，一个 ⭐ 能让更多人找到它。</sub>

</div>
