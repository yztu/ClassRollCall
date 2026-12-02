# -*- coding: utf-8 -*-
"""后台名单面板：改名、分组、权重、今日请假、免抽。

这些就是"大屏上绝对不能出现"的东西，所以它们在独立对话框里，
主窗口只会显示一句"已抽 X / 共 Y"，不暴露任何权重/分层信息。
"""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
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

from app import crypto
from app.models import (
    GROUP_LABELS,
    GROUP_ORDER,
    MODE_WEIGHTED,
    WEIGHT_MAX,
    WEIGHT_MIN,
    Student,
)
from app.ui import dialogs
from app.ui.widgets import CellCheck

COLUMNS = ("姓名", "分组", "权重", "有效权重", "今日请假", "免抽")
CHECK_ABSENT = 4
CHECK_EXCLUDED = 5


class RosterWidget(QWidget):
    """名单表格本体。可嵌进任何对话框（后台面板就是把它放进第一个页签）。"""

    def __init__(self, room, progress, parent=None):
        super(RosterWidget, self).__init__(parent)
        self.room = room
        self.progress = progress
        self._group_weights = dict((room.settings or {}).get("group_weights") or {})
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
        # 姓名可以直接双击改；其它列是控件或只读
        self.table.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, len(COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.Fixed)
        # 固定列宽：ResizeToContents 会被竖向滚动条挤掉最后一列的标题
        self.table.setColumnWidth(1, 92)
        self.table.setColumnWidth(2, 100)
        self.table.setColumnWidth(3, 96)
        self.table.setColumnWidth(CHECK_ABSENT, 84)
        self.table.setColumnWidth(CHECK_EXCLUDED, 72)
        layout.addWidget(self.table, 1)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.add_button = QPushButton("添加学生")
        self.add_button.clicked.connect(self.add_student)
        tools.addWidget(self.add_button)

        self.remove_button = QPushButton("删除选中")
        self.remove_button.clicked.connect(self.remove_selected)
        tools.addWidget(self.remove_button)

        self.clear_absent = QPushButton("清空今日请假")
        self.clear_absent.clicked.connect(self.clear_today_absent)
        tools.addWidget(self.clear_absent)
        tools.addStretch(1)
        layout.addLayout(tools)

    def _fill(self):
        self.table.setRowCount(0)
        absent = set(self.progress.absent)
        excluded = set(self.progress.excluded)
        for student in self.room.students:
            self._add_row(student, student.sid in absent, student.sid in excluded)
        self.refresh_summary()

    def _add_row(self, student, absent=False, excluded=False):
        row = self.table.rowCount()
        self.table.insertRow(row)

        name_item = QTableWidgetItem(student.name)
        name_item.setData(Qt.UserRole, student.sid)
        self.table.setItem(row, 0, name_item)

        group_box = QComboBox()
        for key in GROUP_ORDER:
            group_box.addItem(GROUP_LABELS[key], key)
        group_box.setCurrentIndex(max(0, group_box.findData(student.group)))
        self.table.setCellWidget(row, 1, group_box)

        weight_box = QDoubleSpinBox()
        weight_box.setRange(WEIGHT_MIN, WEIGHT_MAX)
        weight_box.setSingleStep(0.1)
        weight_box.setDecimals(1)
        weight_box.setValue(float(student.weight))
        # 去掉丑陋的上下箭头，老师直接输入或滚轮微调
        weight_box.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.table.setCellWidget(row, 2, weight_box)

        effective_item = QTableWidgetItem("")
        effective_item.setFlags(effective_item.flags() & ~Qt.ItemIsEditable)
        effective_item.setTextAlignment(Qt.AlignCenter)
        self.table.setItem(row, 3, effective_item)

        self.table.setCellWidget(row, CHECK_ABSENT, CellCheck(bool(absent)))
        self.table.setCellWidget(row, CHECK_EXCLUDED, CellCheck(bool(excluded)))

        group_box.currentIndexChanged.connect(
            lambda _index, r=row: self._update_effective(r)
        )
        weight_box.valueChanged.connect(lambda _value, r=row: self._update_effective(r))
        self._update_effective(row)

    # ------------------------------------------------------------------ 有效权重
    def set_group_weights(self, weights):
        """规则页改了分层系数时，名单里的"有效权重"要跟着变。"""
        self._group_weights = dict(weights or {})
        for row in range(self.table.rowCount()):
            self._update_effective(row)

    def _row_group(self, row):
        group_box = self.table.cellWidget(row, 1)
        if group_box is None:
            return ""
        return group_box.itemData(group_box.currentIndex()) or ""

    def _row_weight(self, row):
        weight_box = self.table.cellWidget(row, 2)
        if weight_box is None:
            return 1.0
        return float(weight_box.value())

    def _update_effective(self, row):
        item = self.table.item(row, 3)
        if item is None:
            return
        group = self._row_group(row)
        try:
            factor = float(self._group_weights.get(group, 1.0))
        except (TypeError, ValueError):
            factor = 1.0
        value = self._row_weight(row) * factor
        value = max(WEIGHT_MIN, min(WEIGHT_MAX, value))
        item.setText("%.2f" % value)
        mode = (self.room.settings or {}).get("mode")
        if mode == MODE_WEIGHTED:
            item.setToolTip("个人权重 %.1f × %s系数 %.1f" % (self._row_weight(row), GROUP_LABELS.get(group, group), factor))
        else:
            item.setToolTip("当前是随机模式，这个值不会参与抽选")

    # ------------------------------------------------------------------ 行为
    def add_student(self):
        student = Student(name="新同学")
        self.room.students.append(student)
        self._add_row(student)
        self.refresh_summary()
        row = self.table.rowCount() - 1
        self.table.setCurrentCell(row, 0)
        self.table.editItem(self.table.item(row, 0))

    def remove_selected(self):
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        if not rows:
            dialogs.inform(self, "删除学生", "先在表格里选中要删除的行。")
            return
        if not dialogs.ask(
            self,
            "删除学生",
            "确定删除选中的 %d 名学生吗？\n（只会从本班名单里移除，不影响其它班级）" % len(rows),
            yes_text="删除",
            danger=True,
        ):
            return
        for row in rows:
            self.table.removeRow(row)
        self._reindex()

    def _reindex(self):
        """删行之后行号变了，重新接一遍信号，避免改 A 行更新到 B 行。"""
        for row in range(self.table.rowCount()):
            group_box = self.table.cellWidget(row, 1)
            weight_box = self.table.cellWidget(row, 2)
            if group_box is not None:
                try:
                    group_box.currentIndexChanged.disconnect()
                except TypeError:
                    pass
                group_box.currentIndexChanged.connect(
                    lambda _index, r=row: self._update_effective(r)
                )
            if weight_box is not None:
                try:
                    weight_box.valueChanged.disconnect()
                except TypeError:
                    pass
                weight_box.valueChanged.connect(
                    lambda _value, r=row: self._update_effective(r)
                )
            self._update_effective(row)
        self.refresh_summary()

    def refresh_summary(self):
        total = self.table.rowCount()
        absent = 0
        excluded = 0
        for row in range(total):
            if _checked(self.table.cellWidget(row, CHECK_ABSENT)):
                absent += 1
            if _checked(self.table.cellWidget(row, CHECK_EXCLUDED)):
                excluded += 1
        self.summary.setText(
            "共 %d 人 · 请假 %d · 免抽 %d。双击姓名可以改名；"
            "「有效权重」= 个人权重 × 所属分组系数。" % (total, absent, excluded)
        )

    def clear_today_absent(self):
        for row in range(self.table.rowCount()):
            _set_checked(self.table.cellWidget(row, CHECK_ABSENT), False)
        self.refresh_summary()

    def apply(self):
        """把表格里的改动写回 room / progress（调用方负责落盘）。"""
        old = {student.sid: student for student in self.room.students}
        students = []
        absent = []
        excluded = []
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is None:
                continue
            sid = item.data(Qt.UserRole) or ""
            base = old.get(sid)
            name = crypto.normalize_name(item.text())
            if not name:
                # 名字被清空就保留原来的，避免出现"无名氏"行
                name = base.name if base else "新同学"
                item.setText(name)
            student = base or Student(name=name)
            student.name = name
            student.group = self._row_group(row) or student.group
            student.weight = self._row_weight(row)
            students.append(student)
            if _checked(self.table.cellWidget(row, CHECK_ABSENT)):
                absent.append(student.sid)
            if _checked(self.table.cellWidget(row, CHECK_EXCLUDED)):
                excluded.append(student.sid)

        self.room.students = students
        self.progress.absent = absent
        self.progress.excluded = excluded
        # 被删掉的学生不该再留在"已抽"里，否则统计会出现幽灵条目
        alive = {student.sid for student in students}
        self.progress.drawn = [sid for sid in self.progress.drawn if sid in alive]
        self.progress.history = [
            pair for pair in self.progress.history if pair and pair[0] in alive
        ]


class RosterDialog(QDialog):
    """只有名单的独立对话框（保留给"快速改名单"这类场景）。"""

    def __init__(self, room, progress, parent=None):
        super(RosterDialog, self).__init__(parent)
        self.room = room
        self.progress = progress
        self.setWindowTitle("名单与设置 —— %s" % room.name)
        self.resize(720, 560)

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


def _checked(widget):
    if isinstance(widget, CellCheck):
        return widget.isChecked()
    return False


def _set_checked(widget, value):
    if isinstance(widget, CellCheck):
        widget.setChecked(value)


__all__ = ["RosterWidget", "RosterDialog", "COLUMNS"]
