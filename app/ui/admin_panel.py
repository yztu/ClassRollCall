# -*- coding: utf-8 -*-
"""后台面板：名单 / 抽选规则 / 统计导出。

主屏永远只显示名字和"已抽 X / 共 Y"；权重、分层系数、免抽标记、统计数据
全部收在这里，老师在投影前关掉即可，学生看不到任何痕迹。
"""
import os

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import exporter
from app.models import GROUP_LABELS, GROUP_ORDER, MODE_WEIGHTED
from app.ui import dialogs
from app.ui.roster_dialog import RosterWidget

COOLDOWN_CHOICES = (0, 2, 5, 10, 15, 20, 30, 45, 60)
STAT_COLUMNS = ("姓名", "分组", "权重", "今日次数", "累计次数", "最后抽中")


class AdminPanel(QDialog):
    """老师用的后台面板。保存时直接改 room / progress，由调用方落盘。"""

    def __init__(self, room, progress, store=None, parent=None):
        super(AdminPanel, self).__init__(parent)
        self.room = room
        self.progress = progress
        self.store = store
        self.setWindowTitle("后台面板 —— %s" % room.name)
        self.resize(760, 600)
        self._build()
        self._load_settings()

    # ------------------------------------------------------------------ UI
    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self.tabs = QTabWidget()
        self.roster = RosterWidget(self.room, self.progress, self)
        self.tabs.addTab(self.roster, "名单")
        self.tabs.addTab(self._build_rules(), "抽选规则")
        self.tabs.addTab(self._build_stats(), "统计")
        layout.addWidget(self.tabs, 1)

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

    def _build_rules(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(10)

        tip = QLabel(
            "分层系数只在「加权模式」生效：系数越大越容易被抽到。"
            "个人权重与分层系数相乘后会被夹在 0.1 ~ 5.0 之间。"
        )
        tip.setWordWrap(True)
        tip.setObjectName("Muted")
        layout.addWidget(tip)

        self.mode_hint = QLabel("")
        self.mode_hint.setObjectName("Muted")
        self.mode_hint.setWordWrap(True)
        layout.addWidget(self.mode_hint)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.group_boxes = {}
        for key in GROUP_ORDER:
            box = QDoubleSpinBox()
            box.setRange(0.1, 5.0)
            box.setSingleStep(0.1)
            box.setDecimals(1)
            box.setValue(1.0)
            box.setButtonSymbols(QAbstractSpinBox.NoButtons)
            box.setFixedWidth(90)
            box.valueChanged.connect(self._sync_roster_weights)
            self.group_boxes[key] = box
            form.addRow(GROUP_LABELS[key], box)

        self.cooldown_box = QComboBox()
        self.cooldown_box.setFixedWidth(200)
        for minutes in COOLDOWN_CHOICES:
            self.cooldown_box.addItem("不冷却" if minutes == 0 else "%d 分钟" % minutes, minutes)
        form.addRow("刚抽过的人冷却", self.cooldown_box)

        self.exit_box = QComboBox()
        self.exit_box.setFixedWidth(220)
        self.exit_box.addItem("自动保存（下次接着抽）", "save")
        self.exit_box.addItem("退出即清空本轮", "clear")
        self.exit_box.addItem("每次退出时询问", "ask")
        form.addRow("退出程序时", self.exit_box)
        layout.addLayout(form)

        self.ghost_box = QCheckBox("对特定名单静默跳过（高级，默认关闭）")
        self.ghost_box.setToolTip("开启后，标记过的学生不会进入抽取池；界面上不会显示任何提示。")
        layout.addWidget(self.ghost_box)

        note = QLabel(
            "冷却只在「放回」模式下有意义：不放回时，已抽过的人本来就不在池子里。"
        )
        note.setWordWrap(True)
        note.setObjectName("Muted")
        layout.addWidget(note)
        layout.addStretch(1)
        return page

    def _build_stats(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 8, 4, 8)
        layout.setSpacing(10)

        self.stats_hint = QLabel("按累计次数统计本班所有历史记录。")
        self.stats_hint.setObjectName("Muted")
        layout.addWidget(self.stats_hint)

        self.stats_table = QTableWidget(0, len(STAT_COLUMNS))
        self.stats_table.setHorizontalHeaderLabels(list(STAT_COLUMNS))
        self.stats_table.verticalHeader().setVisible(False)
        self.stats_table.setAlternatingRowColors(True)
        self.stats_table.setShowGrid(False)
        self.stats_table.verticalHeader().setDefaultSectionSize(32)
        self.stats_table.setEditTriggers(QTableWidget.NoEditTriggers)
        header = self.stats_table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, len(STAT_COLUMNS)):
            header.setSectionResizeMode(column, QHeaderView.Fixed)
        self.stats_table.setColumnWidth(1, 84)
        self.stats_table.setColumnWidth(2, 70)
        self.stats_table.setColumnWidth(3, 84)
        self.stats_table.setColumnWidth(4, 84)
        self.stats_table.setColumnWidth(5, 130)
        layout.addWidget(self.stats_table, 1)

        row = QHBoxLayout()
        self.export_button = QPushButton("导出 CSV")
        self.export_button.clicked.connect(self._export_csv)
        row.addWidget(self.export_button)
        row.addStretch(1)
        layout.addLayout(row)

        self._fill_stats()
        return page

    # ------------------------------------------------------------------ 数据
    def _load_settings(self):
        settings = self.room.settings or {}
        weights = settings.get("group_weights") or {}
        for key, box in self.group_boxes.items():
            try:
                box.setValue(float(weights.get(key, 1.0)))
            except (TypeError, ValueError):
                box.setValue(1.0)
        minutes = int(settings.get("cooldown_minutes") or 0)
        index = self.cooldown_box.findData(minutes)
        if index < 0:
            # 外部写入的分钟数不在预设列表里，补一个选项而不是丢掉老师的设置
            self.cooldown_box.addItem("%d 分钟" % minutes, minutes)
            index = self.cooldown_box.count() - 1
        self.cooldown_box.setCurrentIndex(index)
        self.ghost_box.setChecked(bool(settings.get("ghost_skip", False)))
        policy = settings.get("exit_policy", "save")
        index = self.exit_box.findData(policy)
        self.exit_box.setCurrentIndex(index if index >= 0 else 0)
        self._sync_roster_weights()
        self._refresh_mode_hint()

    def _sync_roster_weights(self, *_args):
        """规则页改系数时，名单页的"有效权重"要立刻跟着变。"""
        roster = getattr(self, "roster", None)
        if roster is None:
            return
        roster.set_group_weights(self._current_weights())

    def _current_weights(self):
        result = {}
        for key, box in self.group_boxes.items():
            try:
                result[key] = float(box.value())
            except (TypeError, ValueError):
                result[key] = 1.0
        return result

    def _refresh_mode_hint(self):
        mode = (self.room.settings or {}).get("mode")
        if mode == MODE_WEIGHTED:
            self.mode_hint.setText(
                "当前是「加权」模式：下面的分层系数和每个人的权重都会生效。"
            )
        else:
            self.mode_hint.setText(
                "当前是「随机」模式：下面的分层系数与个人权重都不生效。"
                "想按权重抽，保存时切到加权模式即可（会询问你）。"
            )

    def _fill_stats(self):
        rows = []
        if self.store is not None:
            try:
                rows = exporter.collect_rows(self.room, self.store.iter_progress(self.room.cid))
            except Exception:
                rows = []
        self.stats_table.setRowCount(len(rows))
        for index, values in enumerate(rows):
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column > 1:
                    item.setTextAlignment(Qt.AlignCenter)
                self.stats_table.setItem(index, column, item)

    def _export_csv(self):
        default_name = "%s_点名统计_%s.csv" % (
            _safe_name(self.room.name),
            self.room.updated_at[:10] or "",
        )
        base_dir = getattr(self.store, "data_dir", "") or ""
        exports = os.path.join(base_dir, "exports") if base_dir else ""
        if exports:
            try:
                os.makedirs(exports, exist_ok=True)
            except OSError:
                exports = ""
        start = os.path.join(exports, default_name) if exports else default_name
        path, _selected = QFileDialog.getSaveFileName(self, "导出点名统计", start, "CSV 文件 (*.csv)")
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        try:
            count = exporter.export_csv(path, self.room, self.store.iter_progress(self.room.cid))
        except Exception as exc:  # 磁盘满 / 只读 U 盘 / 文件被 Excel 占用
            dialogs.warn(self, "导出失败", "写文件时出错：\n%s" % exc)
            return
        self.stats_hint.setText("已导出 %d 行到 %s" % (count, path))

    # ------------------------------------------------------------------ 行为
    def _accept(self):
        self.roster.apply()
        settings = self.room.settings
        weights = dict((key, float(box.value())) for key, box in self.group_boxes.items())
        tuned = any(abs(value - 1.0) > 0.001 for value in weights.values())
        if tuned and settings.get("mode") != MODE_WEIGHTED:
            switch = dialogs.ask(
                self,
                "这些系数暂时不会生效",
                "你调过分层系数或权重，但当前是「随机」模式——随机模式下人人概率相同，"
                "系数不起作用。\n\n要现在切换到「加权」模式吗？",
                yes_text="切到加权",
                no_text="保持随机",
            )
            if switch:
                settings["mode"] = MODE_WEIGHTED
        settings["group_weights"] = weights
        settings["cooldown_minutes"] = int(self.cooldown_box.currentData() or 0)
        settings["ghost_skip"] = bool(self.ghost_box.isChecked())
        settings["exit_policy"] = self.exit_box.currentData() or "save"
        self.accept()


def _safe_name(text):
    bad = '\\/:*?"<>|'
    cleaned = "".join("_" if ch in bad else ch for ch in str(text or "")).strip()
    return cleaned or "班级"


__all__ = ["AdminPanel", "COOLDOWN_CHOICES"]
