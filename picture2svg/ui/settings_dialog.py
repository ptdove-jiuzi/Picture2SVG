# -*- coding: utf-8 -*-
"""Settings dialog: inference / model management / DeepSeek API / about."""
import os

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QDoubleSpinBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QProgressDialog, QPushButton, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from picture2svg.core import model_manager
from picture2svg.core.runner import memory_info, recommend_precision


class DownloadThread(QThread):
    progress = Signal(str)
    finished_ok = Signal(bool)

    def __init__(self, model_dir, source):
        super().__init__()
        self.model_dir = model_dir
        self.source = source
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        def cb(info):
            kind = info.get("kind", "")
            if kind == "progress":
                done, total = info.get("done", 0), info.get("total", 0)
                spd = info.get("speed", 0) / 1e6
                self.progress.emit(
                    f"{info.get('name')}: {done/1e6:.0f}/{total/1e6:.0f} MB "
                    f"({spd:.1f} MB/s)")
            elif kind in ("file_done",):
                self.progress.emit(f"完成: {info.get('name')}")
            elif kind in ("retry", "err"):
                self.progress.emit(f"重试: {info.get('name')} {info.get('error','')}")
            elif kind == "start":
                gb = info.get("total_missing", 0) / 1e9
                self.progress.emit(f"开始下载/校验，缺少约 {gb:.2f} GB")
            elif kind == "finished":
                self.progress.emit("校验完成 ✓" if info.get("ok")
                                    else "校验失败 ✗")
        try:
            dl = model_manager.ModelDownloader(
                self.model_dir, self.source, progress=cb,
                should_cancel=lambda: self._cancel)
            ok = dl.run()
            self.finished_ok.emit(ok)
        except Exception as e:
            self.progress.emit(f"错误: {e}")
            self.finished_ok.emit(False)


class ModelWidget(QWidget):
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._dl_thread = None
        lay = QFormLayout(self)

        self.dir_edit = QLineEdit(settings.get("model_dir", ""))
        browse = QPushButton("浏览…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.dir_edit, 1)
        row.addWidget(browse)
        wrap = QWidget()
        wrap.setLayout(row)
        lay.addRow("模型目录:", wrap)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        lay.addRow("校验状态:", self.status_label)

        src_row = QHBoxLayout()
        self.source_combo = QComboBox()
        self.source_combo.addItem("hf-mirror（国内镜像，推荐）", "hf-mirror")
        self.source_combo.addItem("HuggingFace 官方", "hf")
        self.source_combo.addItem("ModelScope 官方", "modelscope")
        idx = self.source_combo.findData(settings.get("download_source"))
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)
        self.dl_btn = QPushButton("下载 / 继续下载")
        self.dl_btn.clicked.connect(self._download)
        self.open_repo_btn = QPushButton("打开官方仓库")
        self.open_repo_btn.clicked.connect(self._open_repo)
        src_row.addWidget(self.source_combo, 1)
        src_row.addWidget(self.dl_btn)
        src_row.addWidget(self.open_repo_btn)
        w2 = QWidget()
        w2.setLayout(src_row)
        lay.addRow("", w2)

        self.progress_label = QLabel("")
        self.progress_label.setStyleSheet("color:#9a9aa6;")
        lay.addRow("", self.progress_label)

        note = QLabel(
            "说明：Picture2SVG 不内置也不分发模型权重。\n"
            "模型 baidu/Unlimited-SVG（MIT 许可，约 6.67 GB）来自官方仓库，"
            "可由本软件代为下载（断点续传），也可自行下载后指定目录。\n"
            "首次使用时本软件会自动对官方代码打一处设备兼容补丁（保留 .bak 备份）。")
        note.setStyleSheet("color:#8a8a95;")
        note.setWordWrap(True)
        lay.addRow("", note)

        self._refresh_status()

    def _browse(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "选择模型目录（Unlimited-SVG 快照所在文件夹）",
                                             self.dir_edit.text() or "")
        if d:
            self.dir_edit.setText(d)
            self.settings["model_dir"] = d
            self.settings.save()
            self._refresh_status()
            self.changed.emit()

    def _refresh_status(self):
        d = self.dir_edit.text()
        ok, missing = model_manager.validate_model_dir(d)
        if ok:
            self.status_label.setText("✓ 模型文件齐全，可以使用")
            self.status_label.setStyleSheet("color:#3ecf6e;")
        else:
            left = model_manager.missing_bytes(d) / 1e9
            self.status_label.setText(
                f"✗ 缺少 {len(missing)} 个文件（约 {left:.2f} GB），"
                f"例如：{', '.join(missing[:3])}")
            self.status_label.setStyleSheet("color:#e06c60;")

    def _open_repo(self):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl("https://huggingface.co/baidu/Unlimited-SVG"))

    def _download(self):
        self.settings["download_source"] = self.source_combo.currentData()
        self.settings.save()
        self._dl_thread = DownloadThread(self.dir_edit.text(),
                                         self.source_combo.currentData())
        self.progress_label.setText("准备下载…")
        self._dl_thread.progress.connect(self.progress_label.setText)
        self._dl_thread.finished_ok.connect(self._dl_finished)
        self.dl_btn.setEnabled(False)
        self._dl_thread.start()

    def _dl_finished(self, ok):
        self.dl_btn.setEnabled(True)
        self._refresh_status()
        if ok:
            self.progress_label.setText("下载完成，模型已就绪 ✓")
        self.changed.emit()


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("设置 — Picture2SVG")
        self.resize(560, 480)

        tabs = QTabWidget()
        tabs.addTab(self._inference_tab(), "推理")
        self.model_widget = ModelWidget(settings)
        tabs.addTab(self.model_widget, "模型")
        tabs.addTab(self._api_tab(), "DeepSeek API")
        tabs.addTab(self._about_tab(), "关于")

        btns = QHBoxLayout()
        btns.addStretch(1)
        close = QPushButton("关闭")
        close.clicked.connect(self.accept)
        btns.addWidget(close)

        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addLayout(btns)

    # ---------------------------------------------------------------- tabs
    def _inference_tab(self):
        w = QWidget()
        lay = QFormLayout(w)
        s = self.settings

        self.device_combo = QComboBox()
        self.device_combo.addItem("自动检测", "auto")
        self.device_combo.addItem("CPU", "cpu")
        self.device_combo.addItem("CUDA（NVIDIA 显卡）", "cuda")
        idx = self.device_combo.findData(s.get("device", "auto"))
        self.device_combo.setCurrentIndex(max(idx, 0))
        lay.addRow("计算设备:", self.device_combo)

        self.prec_combo = QComboBox()
        self.prec_combo.addItem("自动（Windows 用 mmap，显存机器用 BF16）", "auto")
        self.prec_combo.addItem("BF16 原味（需 ~8GB 空闲内存）", "bf16")
        self.prec_combo.addItem("mmap 零拷贝（省内存，Windows 默认）", "mmap")
        self.prec_combo.addItem("INT8 量化（仅 Linux 低内存）", "int8")
        idx = self.prec_combo.findData(s.get("precision", "auto"))
        self.prec_combo.setCurrentIndex(max(idx, 0))
        lay.addRow("精度策略:", self.prec_combo)

        mem = memory_info()
        rec = recommend_precision()
        memlab = QLabel(f"当前空闲内存 {mem['avail_phys_gb']:.1f} GB / "
                        f"Commit 余量 {mem['avail_page_gb']:.1f} GB · 建议: {rec}")
        memlab.setStyleSheet("color:#8a8a95;")
        lay.addRow("", memlab)

        self.res_combo = QComboBox()
        self.res_combo.addItem("自动（CPU→1024 快速 / CUDA→2048 精细）", "auto")
        self.res_combo.addItem("2048（官方推荐，CPU 上较慢）", "2048")
        self.res_combo.addItem("1280（平衡）", "1280")
        self.res_combo.addItem("1024（CPU 推荐）", "1024")
        idx = self.res_combo.findData(str(s.get("resolution", "auto")))
        self.res_combo.setCurrentIndex(max(idx, 0))
        lay.addRow("推理分辨率:", self.res_combo)

        self.tokens_spin = QSpinBox()
        self.tokens_spin.setRange(512, 40000)
        self.tokens_spin.setSingleStep(512)
        self.tokens_spin.setValue(int(s.get("max_new_tokens", 30000)))
        lay.addRow("最大生成 token:", self.tokens_spin)

        self.temp_spin = QDoubleSpinBox()
        self.temp_spin.setRange(0.0, 1.0)
        self.temp_spin.setSingleStep(0.05)
        self.temp_spin.setValue(float(s.get("temperature", 0.0)))
        lay.addRow("温度(0=贪心):", self.temp_spin)
        templab = QLabel("图示/CAD/图表建议 0~0.3；照片风景建议 0.5~0.8（官方建议）")
        templab.setStyleSheet("color:#8a8a95;")
        lay.addRow("", templab)

        self.threads_spin = QSpinBox()
        self.threads_spin.setRange(0, 64)
        self.threads_spin.setValue(int(s.get("cpu_threads", 0)))
        lay.addRow("CPU 线程(0=全部):", self.threads_spin)

        self.lowmem_check = QComboBox()
        self.lowmem_check.addItem("开启（默认）", True)
        self.lowmem_check.addItem("关闭", False)
        self.lowmem_check.setCurrentIndex(0 if s.get("low_mem", True) else 1)
        lay.addRow("低内存注意力分块:", self.lowmem_check)

        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(0, 240)
        self.idle_spin.setValue(int(s.get("idle_unload_min", 15)))
        lay.addRow("空闲自动卸载(分钟,0=常驻):", self.idle_spin)
        return w

    def _api_tab(self):
        w = QWidget()
        lay = QFormLayout(w)
        s = self.settings

        self.base_edit = QLineEdit(s.get("api_base", "https://api.deepseek.com"))
        lay.addRow("API Base:", self.base_edit)

        self.key_edit = QLineEdit(s.get("api_key", ""))
        self.key_edit.setEchoMode(QLineEdit.Password)
        lay.addRow("API Key:", self.key_edit)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setCurrentText(s.get("api_model", "deepseek-chat"))
        self.model_combo.setMinimumWidth(220)
        refresh = QPushButton("刷新模型列表")
        refresh.clicked.connect(self._refresh_models)
        test = QPushButton("测试连接")
        test.clicked.connect(self._test_api)
        row = QHBoxLayout()
        row.addWidget(self.model_combo, 1)
        row.addWidget(refresh)
        row.addWidget(test)
        wrap = QWidget()
        wrap.setLayout(row)
        lay.addRow("模型:", wrap)

        self.api_status = QLabel("")
        self.api_status.setWordWrap(True)
        lay.addRow("", self.api_status)

        note = QLabel(
            "默认为 DeepSeek 官方 API（OpenAI 兼容）。填入你的 API Key 即可使用"
            "「AI 图层命名 / 编排」：拆分完成后由大模型读取每层结构描述，"
            "自动给出专业图层名与分组。Key 只保存在本机配置文件。")
        note.setStyleSheet("color:#8a8a95;")
        note.setWordWrap(True)
        lay.addRow("", note)
        return w

    def _refresh_models(self):
        from picture2svg.core.deepseek import DeepSeekClient
        client = DeepSeekClient(self.base_edit.text().strip(),
                                self.key_edit.text().strip(),
                                self.model_combo.currentText())
        try:
            models = client.list_models()
            cur = self.model_combo.currentText()
            self.model_combo.clear()
            self.model_combo.addItems(models)
            if cur in models:
                self.model_combo.setCurrentText(cur)
            self.api_status.setText(f"已获取 {len(models)} 个模型：" +
                                    ", ".join(models[:6]))
            self.api_status.setStyleSheet("color:#3ecf6e;")
        except Exception as e:
            self.api_status.setText(f"获取失败: {e}")
            self.api_status.setStyleSheet("color:#e06c60;")

    def _test_api(self):
        from picture2svg.core.deepseek import DeepSeekClient
        client = DeepSeekClient(self.base_edit.text().strip(),
                                self.key_edit.text().strip(),
                                self.model_combo.currentText())
        msg = client.test_connection()
        self.api_status.setText(msg)
        self.api_status.setStyleSheet(
            "color:#3ecf6e;" if msg.startswith("OK") else "color:#e06c60;")

    def _about_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        import picture2svg
        label = QLabel(
            f"<h3>Picture2SVG</h3>版本 {picture2svg.__version__}<br><br>"
            "把图片变成<strong>可编辑的分层 SVG</strong>：模型逐笔重绘，"
            "图层像 Photoshop 一样管理，导出 SVG / 分层 PSD / PNG。<br><br>"
            "<b>模型来源（重要）</b><br>"
            "推理模型：<a href='https://huggingface.co/baidu/Unlimited-SVG'>"
            "baidu/Unlimited-SVG</a> · Baidu Inc. · MIT License<br>"
            "代码仓库：<a href='https://github.com/baidu/Unlimited-SVG'>"
            "github.com/baidu/Unlimited-SVG</a>（其架构源自 DeepSeek-OCR）<br>"
            "模型权重不由本软件分发，需用户自行从官方渠道获取。<br><br>"
            "本软件代码采用 MIT License 开源。")
        label.setTextFormat(Qt.RichText)
        label.setOpenExternalLinks(True)
        label.setWordWrap(True)
        lay.addWidget(label)
        lay.addStretch(1)
        return w

    # ---------------------------------------------------------------- save
    def accept(self):
        s = self.settings
        s["device"] = self.device_combo.currentData()
        s["precision"] = self.prec_combo.currentData()
        s["resolution"] = self.res_combo.currentData()
        s["max_new_tokens"] = self.tokens_spin.value()
        s["temperature"] = self.temp_spin.value()
        s["cpu_threads"] = self.threads_spin.value()
        s["low_mem"] = self.lowmem_check.currentData()
        s["idle_unload_min"] = self.idle_spin.value()
        s["model_dir"] = self.dir_edit_for_save()
        s["download_source"] = self.model_widget.source_combo.currentData()
        s["api_base"] = self.base_edit.text().strip()
        s["api_key"] = self.key_edit.text().strip()
        s["api_model"] = self.model_combo.currentText().strip()
        s.save()
        super().accept()

    def dir_edit_for_save(self):
        return self.model_widget.dir_edit.text().strip()
