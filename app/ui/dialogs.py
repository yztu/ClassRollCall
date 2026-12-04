# -*- coding: utf-8 -*-
"""统一的中文提示框。

Qt 自带的 QMessageBox.Yes/No/Ok 按钮在中文 Windows 上也是英文（没有加载
qt_zh_CN 翻译文件），老师看到 "Yes / No" 会犹豫一下，所以这里统一换成中文按钮。
"""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app import crypto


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


def choose_item(parent, title, text, choices):
    """从 [(value, label), ...] 中选一项，按唯一 value 返回 (value, True) 或 (None, False)。"""
    if not choices:
        return None, False

    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.resize(360, 320)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)

    if text:
        label = QLabel(text)
        label.setWordWrap(True)
        layout.addWidget(label)

    listing = QListWidget(dialog)
    for value, label_text in choices:
        item = QListWidgetItem(str(label_text))
        item.setData(Qt.UserRole, value)
        listing.addItem(item)
    listing.setCurrentRow(0)
    listing.itemDoubleClicked.connect(dialog.accept)
    layout.addWidget(listing, 1)

    buttons = QHBoxLayout()
    buttons.addStretch(1)
    cancel = QPushButton("取消")
    cancel.clicked.connect(dialog.reject)
    buttons.addWidget(cancel)
    ok_btn = QPushButton("确定")
    ok_btn.setObjectName("Primary")
    ok_btn.setDefault(True)
    ok_btn.clicked.connect(dialog.accept)
    buttons.addWidget(ok_btn)
    layout.addLayout(buttons)

    if dialog.exec_() != QDialog.Accepted:
        return None, False
    current = listing.currentItem()
    if current is None:
        return None, False
    return current.data(Qt.UserRole), True


class ImportPreviewDialog(QDialog):
    """导入预览弹窗：老师可以勾选/取消、双击改名、或补录被过滤漏掉的姓名。"""

    def __init__(self, result, names, target_name="", duplicate_count=0, parent=None):
        super(ImportPreviewDialog, self).__init__(parent)
        self.setWindowTitle("导入名单预览")
        self.resize(520, 520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        parts = [result.summary()]
        if target_name:
            parts.append("目标班级：「%s」（已过滤 %d 个已有重名）" % (target_name, duplicate_count))
        summary_label = QLabel("\n".join(parts))
        summary_label.setWordWrap(True)
        layout.addWidget(summary_label)

        if result.skipped:
            preview = "、".join(result.skipped[:8])
            if len(result.skipped) > 8:
                preview += " 等共 %d 条" % len(result.skipped)
            skipped_label = QLabel("已忽略：%s（可在下方手动补录）" % preview)
            skipped_label.setWordWrap(True)
            skipped_label.setObjectName("Muted")
            layout.addWidget(skipped_label)

        self.table = QTableWidget(0, 1, self)
        self.table.setHorizontalHeaderLabels(["姓名（双击可修改，取消勾选不导入）"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(30)
        layout.addWidget(self.table, 1)

        for name in names:
            self._append_row(name, checked=True)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        select_all = QPushButton("全选")
        select_all.clicked.connect(lambda: self._set_all(True))
        tools.addWidget(select_all)
        select_none = QPushButton("全不选")
        select_none.clicked.connect(lambda: self._set_all(False))
        tools.addWidget(select_none)
        add_btn = QPushButton("补录一行")
        add_btn.clicked.connect(self._add_manual)
        tools.addWidget(add_btn)
        tools.addStretch(1)
        layout.addLayout(tools)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        confirm = QPushButton("确认导入")
        confirm.setObjectName("Primary")
        confirm.clicked.connect(self.accept)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

    def _append_row(self, name, checked=True):
        row = self.table.rowCount()
        self.table.insertRow(row)
        item = QTableWidgetItem(name)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable)
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.table.setItem(row, 0, item)
        return item

    def _set_all(self, checked):
        state = Qt.Checked if checked else Qt.Unchecked
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None:
                item.setCheckState(state)

    def _add_manual(self):
        item = self._append_row("新同学", checked=True)
        row = self.table.rowCount() - 1
        self.table.setCurrentCell(row, 0)
        self.table.editItem(item)

    def selected_names(self):
        names = []
        seen = set()
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is None or item.checkState() != Qt.Checked:
                continue
            name = crypto.normalize_name(item.text())
            if not name:
                continue
            key = crypto.normalize_key(name)
            if key in seen:
                continue
            seen.add(key)
            names.append(name)
        return names


__all__ = ["ask", "inform", "warn", "choose_item", "ImportPreviewDialog"]
