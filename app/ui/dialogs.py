# -*- coding: utf-8 -*-
"""统一的中文提示框。

Qt 自带的 QMessageBox.Yes/No/Ok 按钮在中文 Windows 上也是英文（没有加载
qt_zh_CN 翻译文件），老师看到 "Yes / No" 会犹豫一下，所以这里统一换成中文按钮。
"""
from PyQt5.QtWidgets import QMessageBox


def ask(parent, title, text, yes_text="确定", no_text="取消", danger=False):
    """返回 True 表示点了"确定"（或自定义的肯定按钮）。"""
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning if danger else QMessageBox.Question)
    yes_button = box.addButton(yes_text, QMessageBox.AcceptRole)
    no_button = box.addButton(no_text, QMessageBox.RejectRole)
    box.setDefaultButton(no_button)
    box.setEscapeButton(no_button)
    box.exec_()
    return box.clickedButton() is yes_button


def inform(parent, title, text):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Information)
    box.addButton("知道了", QMessageBox.AcceptRole)
    box.exec_()


def warn(parent, title, text):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Warning)
    box.addButton("知道了", QMessageBox.AcceptRole)
    box.exec_()


__all__ = ["ask", "inform", "warn"]
