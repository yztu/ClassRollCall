# -*- coding: utf-8 -*-
"""主窗口（阶段 0 框架版）。

当前只做三件事：展示版本 / 数据目录 / 运行环境，提供「打开数据目录」，
并说明后续功能进度。名单栏、滚动区、进度条与抽选按钮在阶段 3 接入。

视觉基线走「性能模式」：扁平、无阴影、无毛玻璃、无高光。
"""
import os
import struct
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import paths, version

_STYLE = """
QMainWindow { background: #ffffff; }
QLabel#Title { font-size: 20px; font-weight: 600; }
QLabel#Hint  { font-size: 12px; }
QPushButton { padding: 6px 14px; border: 1px solid #d0d0d0; border-radius: 4px;
              background: #ffffff; }
QPushButton:hover { border-color: #909090; }
QPushButton:pressed { background: #f0f0f0; }
"""


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super(MainWindow, self).__init__(parent)
        self.setWindowTitle("%s v%s" % (version.APP_NAME, version.VERSION))
        self.resize(880, 560)
        self.setStyleSheet(_STYLE)
        self._build_ui()

    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(10)

        title = QLabel(version.APP_NAME)
        title.setObjectName("Title")
        root.addWidget(title)

        bits = struct.calcsize("P") * 8
        rows = (
            ("版本", "v%s（阶段 0：框架）" % version.VERSION),
            ("数据目录", paths.default_data_dir()),
            ("运行环境", "Python %s / %d 位" % (sys.version.split()[0], bits)),
        )
        for name, value in rows:
            row = QHBoxLayout()
            caption = QLabel(name + "：")
            caption.setFixedWidth(72)
            row.addWidget(caption)
            content = QLabel(value)
            content.setObjectName("Hint")
            content.setTextInteractionFlags(Qt.TextSelectableByMouse)
            row.addWidget(content, 1)
            root.addLayout(row)

        root.addSpacing(8)
        hint = QLabel(
            "阶段 0 只打通了进程骨架、路径权威与云端打包链路。\n"
            "名单导入、抽选引擎、后台面板、百宝箱等功能将按 docs/开发计划.md 分阶段接入。"
        )
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        root.addStretch(1)

        buttons = QHBoxLayout()
        open_button = QPushButton("打开数据目录")
        open_button.clicked.connect(self._open_data_dir)
        buttons.addWidget(open_button)
        buttons.addStretch(1)
        root.addLayout(buttons)

        self.setCentralWidget(central)

    def _open_data_dir(self):
        target = paths.ensure_dir(paths.default_data_dir())
        try:
            os.startfile(target)
        except Exception as exc:
            QMessageBox.warning(
                self, version.APP_NAME, "无法打开目录：\n%s\n\n%s" % (target, exc)
            )
