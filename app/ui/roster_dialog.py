# -*- coding: utf-8 -*-
"""后台名单面板：分组、权重、今日请假、免抽。

这些就是"大屏上绝对不能出现"的东西，所以它们在独立对话框里，
主窗口只会显示一句"已抽 X / 共 Y"，不暴露任何权重/分层信息。
"""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.models import GROUP_LABELS, GROUP_ORDER, WEIGHT_MAX, WEIGHT_MIN

COLUMNS = ("姓名", "分组", "权重", "今日请假", "免抽")


class RosterWidget(QWidget):
    """名单表格本体。可嵌进任何对话框（后台面板就是把它放进第一个页签）。"""

    def __init__(self, room, progress, parent=None):
        super(RosterWidget, self).__init__(parent)
        self.room = room
        self.progress = progress
        self._group_boxes = []
        self._weight_boxes = []
        self._absent_boxes = []
        self._excluded_boxes = []
        self._build()
        self._fill()

    # ------------------------------------------------------------------ UI
    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.summary = QLabel("")
        self.summary.setObjectName("Muted")
        layout.addWidget(self.summary)

        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.setSectionResizeMode(2, QHeaderView.Fixed)
        header.setSectionResizeMode(3, QHeaderView.Fixed)
        header.setSectionResizeMode(4, QHeaderView.Fixed)
        # 固定列宽：ResizeToContents 会被竖向滚动条挤掉最后一列的标题
        self.table.setColumnWidth(1, 92)
        self.table.setColumnWidth(2, 84)
        self.table.setColumnWidth(3, 84)
        self.table.setColumnWidth(4, 76)
        layout.addWidget(self.table, 1)

        self.clear_absent = QPushButton("清空今日请假")
        self.clear_absent.clicked.connect(self.clear_today_absent)
        layout.addWidget(self.clear_absent, 0, Qt.AlignLeft)

    def _fill(self):
        students = self.room.students
        self.table.setRowCount(len(students))
        absent = set(self.progress.absent)
        excluded = set(self.progress.excluded)

        for row, student in enumerate(students):
            name_item = QTableWidgetItem(student.name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(row, 0, name_item)

            group_box = QComboBox()
            for key in GROUP_ORDER:
                group_box.addItem(GROUP_LABELS[key], key)
            group_box.setCurrentIndex(max(0, group_box.findData(student.group)))
            self.table.setCellWidget(row, 1, group_box)
            self._group_boxes.append(group_box)

            weight_box = QDoubleSpinBox()
            weight_box.setRange(WEIGHT_MIN, WEIGHT_MAX)
            weight_box.setSingleStep(0.1)
            weight_box.setDecimals(1)
            weight_box.setValue(float(student.weight))
            # 去掉丑陋的上下箭头，老师直接输入或滚轮微调
            weight_box.setButtonSymbols(QAbstractSpinBox.NoButtons)
            self.table.setCellWidget(row, 2, weight_box)
            self._weight_boxes.append(weight_box)

            absent_box = _centered_check(student.sid in absent)
            self.table.setCellWidget(row, 3, absent_box)
            self._absent_boxes.append(absent_box)

            excluded_box = _centered_check(student.sid in excluded)
            self.table.setCellWidget(row, 4, excluded_box)
            self._excluded_boxes.append(excluded_box)

        self.refresh_summary()

    def refresh_summary(self):
        total = len(self.room.students)
        absent = sum(1 for box in self._absent_boxes if _checked(box))
        excluded = sum(1 for box in self._excluded_boxes if _checked(box))
        self.summary.setText(
            "共 %d 人 · 请假 %d · 免抽 %d。权重越大越容易被抽到；分组系数在加权模式里生效。"
            % (total, absent, excluded)
        )

    # ------------------------------------------------------------------ 行为
    def clear_today_absent(self):
        for box in self._absent_boxes:
            _set_checked(box, False)
        self.refresh_summary()

    def apply(self):
        """把表格里的改动写回 room / progress（调用方负责落盘）。"""
        absent = []
        excluded = []
        for index, student in enumerate(self.room.students):
            group_box = self._group_boxes[index]
            student.group = group_box.itemData(group_box.currentIndex()) or student.group
            student.weight = float(self._weight_boxes[index].value())
            if _checked(self._absent_boxes[index]):
                absent.append(student.sid)
            if _checked(self._excluded_boxes[index]):
                excluded.append(student.sid)

        self.progress.absent = absent
        self.progress.excluded = excluded


class RosterDialog(QDialog):
    """只有名单的独立对话框（保留给"快速改名单"这类场景）。"""

    def __init__(self, room, progress, parent=None):
        super(RosterDialog, self).__init__(parent)
        self.room = room
        self.progress = progress
        self.setWindowTitle("名单与设置 —— %s" % room.name)
        self.resize(680, 560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)
        self.roster = RosterWidget(room, progress, self)
        layout.addWidget(self.roster, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("保存")
        save.setObjectName("Primary")
        save.clicked.connect(self._accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _accept(self):
        self.roster.apply()
        self.accept()


def _centered_check(checked):
    box = QCheckBox()
    box.setChecked(bool(checked))
    wrapper = QWidget()
    layout = QHBoxLayout(wrapper)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setAlignment(Qt.AlignCenter)
    layout.addWidget(box)
    return wrapper


def _checked(wrapper):
    layout = wrapper.layout()
    if layout is None or layout.count() == 0:
        return False
    item = layout.itemAt(0)
    widget = item.widget()
    return bool(widget.isChecked()) if isinstance(widget, QCheckBox) else False


def _set_checked(wrapper, value):
    layout = wrapper.layout()
    if layout is None or layout.count() == 0:
        return
    widget = layout.itemAt(0).widget()
    if isinstance(widget, QCheckBox):
        widget.setChecked(bool(value))


__all__ = ["RosterWidget", "RosterDialog", "COLUMNS"]
