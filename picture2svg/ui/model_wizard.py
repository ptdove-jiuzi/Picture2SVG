# -*- coding: utf-8 -*-
"""First-run model wizard: point at an existing snapshot or download it."""
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QPushButton,
                                QVBoxLayout)

from picture2svg.core import model_manager


class ModelWizard(QDialog):
    """Shown when no valid model directory is configured."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("欢迎使用 Picture2SVG — 配置模型")
        self.setModal(True)
        self.setMinimumWidth(560)

        lay = QVBoxLayout(self)
        title = QLabel("<h2>Picture2SVG</h2>")
        title.setTextFormat(Qt.RichText)
        lay.addWidget(title)
        intro = QLabel(
            "本软件不内置模型。它使用 Baidu 开源的 <b>Unlimited-SVG</b>"
            "（3.34B 参数 / 0.5B 激活，MIT 许可，约 6.67 GB）"
            "把图片重绘为分层可编辑 SVG。<br><br>"
            "请选择获取模型的方式：")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        self.btn_pick = QPushButton("① 选择已有的模型文件夹（已自行下载）")
        self.btn_pick.clicked.connect(self._pick)
        lay.addWidget(self.btn_pick)

        self.btn_mirror = QPushButton("② 下载模型 — hf-mirror 镜像（国内推荐，支持断点续传）")
        self.btn_mirror.clicked.connect(lambda: self._choose("hf-mirror"))
        lay.addWidget(self.btn_mirror)

        self.btn_hf = QPushButton("③ 下载模型 — HuggingFace 官方")
        self.btn_hf.clicked.connect(lambda: self._choose("hf"))
        lay.addWidget(self.btn_hf)

        self.btn_ms = QPushButton("④ 下载模型 — ModelScope 官方")
        self.btn_ms.clicked.connect(lambda: self._choose("modelscope"))
        lay.addWidget(self.btn_ms)

        self.btn_skip = QPushButton("暂不配置（稍后在「设置 → 模型」中完成）")
        self.btn_skip.clicked.connect(self.reject)
        lay.addWidget(self.btn_skip)

        link = QLabel(
            "官方仓库：<a href='https://github.com/baidu/Unlimited-SVG'>GitHub</a> · "
            "<a href='https://huggingface.co/baidu/Unlimited-SVG'>Hugging Face</a> · "
            "<a href='https://modelscope.cn/models/baidu/Unlimited-SVG'>ModelScope</a>")
        link.setOpenExternalLinks(True)
        lay.addWidget(link)

        self.result_action = None  # ("pick"|"download", payload)

    def _pick(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(
            self, "选择 Unlimited-SVG 快照文件夹（内含 model-00001-of-000001.safetensors）",
            self.settings.get("model_dir", ""))
        if not d:
            return
        self.settings["model_dir"] = d
        self.settings.save()
        ok, missing = model_manager.validate_model_dir(d)
        if ok:
            self.accept()
        else:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "目录不完整",
                "该文件夹缺少必需文件：\n" + "\n".join(missing[:8]) +
                "\n\n请选择包含完整官方下载内容的文件夹。")

    def _choose(self, source):
        self.settings["download_source"] = source
        self.settings.save()
        self.result_action = ("download", source)
        self.accept()
