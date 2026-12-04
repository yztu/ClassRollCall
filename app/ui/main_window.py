# -*- coding: utf-8 -*-
"""主窗口：老师在课堂上看到的那一屏。

界面只展示"谁被抽到了"和"抽了多少"，权重/分组/请假/幽灵全部在后台。
每次抽完立刻落盘（原子写），所以断电、拔 U 盘、冰点还原都不会丢进度。
"""
import copy

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QShortcut,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app import config, crypto, importer, logging_setup, paths, tasks, version
from app.engine import Engine
from app.models import MODE_RANDOM, MODE_WEIGHTED, Student, new_id
from app.store import Store, StoreError
from app.ui import dialogs, shell, theme
from app.ui.roll_view import RollView
from app.ui.admin_panel import AdminPanel
from app.ui.secondary_window import SecondaryWindow

EMPTY_HINT = "还没有班级，先点「新建班级」或「导入名单」"
MULTI_MAX = 12


class MainWindow(QMainWindow):
    def __init__(self, data_dir=None):
        super(MainWindow, self).__init__()
        # data_dir 只给自动化测试/截图用；正常启动永远走 config.resolve_data_dir()
        self._forced_data_dir = data_dir
        self.data_dir = data_dir or paths.default_data_dir()
        self.settings = {}
        self.store = None
        self.room = None
        self.progress = None
        self.engine = Engine()
        self.secondary = None
        self._rolling = False
        self._loading = False
        self._warning_text = ""

        self.setWindowTitle("%s v%s" % (version.APP_NAME, version.VERSION))
        self.resize(1000, 640)
        self.setMinimumSize(820, 520)

        self._build_ui()
        self._build_shortcuts()
        self._open_data()

    # ------------------------------------------------------------------ 构建
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 12, 16, 10)
        layout.setSpacing(10)

        layout.addWidget(self._build_header())
        layout.addWidget(self._build_warning())

        # 提示条（人数不满、池空原因等）：放顶部，带底色，不遮挡名字
        self.notice_label = QLabel("")
        self.notice_label.setObjectName("Notice")
        self.notice_label.setWordWrap(True)
        self.notice_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.notice_label.hide()
        layout.addWidget(self.notice_label)
        self._notice_token = 0

        self.roll = RollView(self)
        self.roll.finished.connect(self._on_roll_finished)
        layout.addWidget(self.roll, 1)

        layout.addWidget(self._build_controls())

        self.status = self.statusBar()
        self.status.showMessage("")

    def _build_header(self):
        frame = QFrame()
        frame.setObjectName("Panel")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        row.addWidget(QLabel("班级"))
        self.class_box = QComboBox()
        self.class_box.setMinimumWidth(180)
        self.class_box.setFocusPolicy(Qt.NoFocus)  # 让空格永远落到"开始抽取"
        self.class_box.currentIndexChanged.connect(self._on_class_changed)
        row.addWidget(self.class_box)

        self.new_class_button = QToolButton()
        self.new_class_button.setText("班级管理")
        self.new_class_button.setPopupMode(QToolButton.InstantPopup)
        class_menu = QMenu(self.new_class_button)
        class_menu.addAction("新建班级…", self._new_class)
        class_menu.addAction("重命名当前班级…", self._rename_class)
        class_menu.addSeparator()
        class_menu.addAction("删除当前班级…", self._delete_class)
        self.new_class_button.setMenu(class_menu)
        row.addWidget(self.new_class_button)

        self.import_button = QToolButton()
        self.import_button.setText("导入名单")
        self.import_button.setPopupMode(QToolButton.InstantPopup)
        import_menu = QMenu(self.import_button)
        import_menu.addAction("从文件导入…", self._import_file)
        import_menu.addAction("从剪贴板导入", self._import_clipboard)
        self.import_button.setMenu(import_menu)
        row.addWidget(self.import_button)

        row.addStretch(1)

        self.stat_label = QLabel("已抽 0 / 共 0")
        self.stat_label.setObjectName("StatStrong")
        row.addWidget(self.stat_label)

        self.roster_button = QPushButton("名单与设置")
        self.roster_button.clicked.connect(self._open_roster)
        row.addWidget(self.roster_button)

        self.toolbox_button = QPushButton("百宝箱")
        self.toolbox_button.setToolTip("释放内存、校准系统时间、导出统计")
        self.toolbox_button.clicked.connect(self._open_toolbox)
        row.addWidget(self.toolbox_button)

        self.secondary_button = QPushButton("副屏")
        self.secondary_button.setCheckable(True)
        self.secondary_button.clicked.connect(self._toggle_secondary)
        row.addWidget(self.secondary_button)

        self.menu_button = QToolButton()
        self.menu_button.setText("更多")
        self.menu_button.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.menu_button)
        menu.addAction("打开数据目录", self._open_data_dir)
        menu.addAction("打开日志目录", self._open_logs_dir)
        menu.addSeparator()
        menu.addAction("关于", self._about)
        self.menu_button.setMenu(menu)
        row.addWidget(self.menu_button)

        return frame

    def _build_warning(self):
        self.warning_label = QLabel("")
        self.warning_label.setWordWrap(True)
        self.warning_label.setStyleSheet(
            "color: %s; background: #fff7e6; border: 1px solid #ffe0a3; padding: 6px 10px;"
            % theme.COLORS["warn"]
        )
        self.warning_label.hide()
        return self.warning_label

    def _build_controls(self):
        frame = QFrame()
        frame.setObjectName("Panel")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(10)

        layout.addWidget(QLabel("模式"))
        self.mode_box = QComboBox()
        self.mode_box.addItem("随机（人人平等）", MODE_RANDOM)
        self.mode_box.addItem("加权（轮盘赌）", MODE_WEIGHTED)
        self.mode_box.setFocusPolicy(Qt.NoFocus)
        self.mode_box.currentIndexChanged.connect(self._on_control_changed)
        layout.addWidget(self.mode_box)

        self.replace_box = QCheckBox("放回（可重复抽到）")
        self.replace_box.setFocusPolicy(Qt.NoFocus)
        self.replace_box.clicked.connect(self._on_control_changed)
        layout.addWidget(self.replace_box)

        layout.addWidget(QLabel("连抽"))
        # 用下拉框而不是 QSpinBox：QSpinBox 的上下箭头在扁平样式里会渲染成
        # 两个黑块，很难看，而且老师的场景只需要"1~12 人"这种粗粒度选择。
        self.multi_box = QComboBox()
        for count in range(1, MULTI_MAX + 1):
            self.multi_box.addItem("%d 人" % count, count)
        self.multi_box.setFixedWidth(72)
        self.multi_box.setFocusPolicy(Qt.NoFocus)
        self.multi_box.currentIndexChanged.connect(self._on_control_changed)
        layout.addWidget(self.multi_box)

        self.tts_box = QCheckBox("语音播报")
        self.tts_box.setFocusPolicy(Qt.NoFocus)
        self.tts_box.clicked.connect(self._on_control_changed)
        layout.addWidget(self.tts_box)

        layout.addStretch(1)

        self.release_button = QPushButton("放回单人")
        self.release_button.clicked.connect(self._release_one)
        layout.addWidget(self.release_button)

        self.reset_button = QPushButton("重置本轮")
        self.reset_button.clicked.connect(self._reset_round)
        layout.addWidget(self.reset_button)

        self.draw_button = QPushButton("开始抽取")
        self.draw_button.setObjectName("Primary")
        self.draw_button.clicked.connect(self._start_draw)
        layout.addWidget(self.draw_button)

        return frame

    def _build_shortcuts(self):
        # 空格抽选：真正的课堂快捷键（老师的鼠标往往不在按钮上）
        QShortcut(QKeySequence(Qt.Key_Space), self, self._start_draw)
        QShortcut(QKeySequence(Qt.Key_F2), self, self._open_roster)
        QShortcut(QKeySequence(Qt.Key_F5), self, self._toggle_secondary)

    # ------------------------------------------------------------------ 数据
    def _open_data(self):
        try:
            if self._forced_data_dir:
                info = {"path": self._forced_data_dir, "status": "default"}
            else:
                info = config.resolve_data_dir()
            self.data_dir = info["path"]
            paths.ensure_dir(self.data_dir)
            self.store = Store(self.data_dir)
            self.settings = config.load_settings(self.data_dir)
            if info.get("status") == "fallback":
                self._warning_text = "上次使用的数据目录（U 盘？）不在了，临时使用默认目录，指针未改动。"
        except Exception as exc:
            self._warning_text = "数据目录不可用，已退回默认目录：%s" % exc
            self.data_dir = paths.default_data_dir()
            paths.ensure_dir(self.data_dir)
            self.store = Store(self.data_dir)
            self.settings = config.load_settings(self.data_dir)

        warning = config.data_dir_warning(self.data_dir)
        if warning:
            self._warning_text = (self._warning_text + " " + warning).strip()

        if self._warning_text:
            self.warning_label.setText(self._warning_text)
            self.warning_label.show()

        self.status.showMessage("数据目录：%s · v%s" % (self.data_dir, version.VERSION))
        self._refresh_classes(select_cid=self.settings.get("last_class") or None)
        self._start_background_tasks()

    def _start_background_tasks(self):
        keep_days = int(self.settings.get("log_retain_days") or 120)
        data_dir = self.data_dir
        tasks.run_in_background(
            lambda: logging_setup.cleanup(data_dir, keep_days=keep_days),
            parent=self,
        )
        if not self._forced_data_dir and self.settings.get("auto_ntp", True):
            from app.net import ntp

            def _sync_done(result):
                if isinstance(result, dict) and result.get("ok"):
                    self._log(
                        "时钟软校准成功",
                        offset="%.3f" % float(result.get("offset") or 0.0),
                        source=result.get("source") or "",
                        elapsed_ms=int(result.get("elapsed_ms") or 0),
                        clock_sync="true",
                    )
                else:
                    err = result.get("error") if isinstance(result, dict) else "unknown"
                    self._log("时钟软校准失败", error=err or "unknown", clock_sync="false")

            tasks.run_in_background(
                ntp.sync,
                on_done=_sync_done,
                on_failed=lambda msg: self._log("时钟软校准异常", error=msg, clock_sync="false"),
                parent=self,
            )

    def _remember_last_class(self, cid):
        value = str(cid or "")
        if not self.data_dir or self.settings.get("last_class") == value:
            return
        self.settings["last_class"] = value
        try:
            self.settings = config.save_settings(self.data_dir, self.settings)
        except OSError:
            pass

    def _refresh_classes(self, select_cid=None):
        entries = self.store.list_classes() if self.store else []
        self._loading = True
        self.class_box.clear()
        for entry in entries:
            self.class_box.addItem(str(entry.get("name") or "未命名班级"), entry.get("cid"))
        if not entries:
            self.class_box.addItem("（还没有班级）", None)
        index = 0
        if select_cid:
            found = self.class_box.findData(select_cid)
            index = found if found >= 0 else 0
        self.class_box.setCurrentIndex(index)
        self._loading = False

        if entries:
            self._load_class(self.class_box.itemData(index))
        else:
            self._rolling = False
            self.room = None
            self.progress = None
            self._remember_last_class("")
            self.roll.clear(hint=EMPTY_HINT)
            self._refresh_status()

    def _load_class(self, cid):
        if not cid:
            return
        try:
            self.room = self.store.load_class(cid)
            self.progress = self.store.load_progress(cid)
        except StoreError as exc:
            dialogs.warn(self, "读取失败", str(exc))
            return
        self._rolling = False
        self._remember_last_class(cid)
        self._sync_controls()
        self.roll.clear()
        self._refresh_status()

    def _save_class(self):
        if not self.room:
            return
        try:
            self.store.save_class(self.room)
        except StoreError as exc:
            dialogs.warn(self, "保存失败", str(exc))

    def _save_progress(self):
        if not self.progress:
            return
        try:
            self.store.save_progress(self.progress)
        except StoreError as exc:
            dialogs.warn(self, "进度保存失败", str(exc))

    # ------------------------------------------------------------------ 状态
    def _sync_controls(self):
        if not self.room:
            return
        settings = self.room.settings or {}
        self._loading = True
        self.mode_box.setCurrentIndex(max(0, self.mode_box.findData(settings.get("mode", MODE_RANDOM))))
        self.replace_box.setChecked(bool(settings.get("replace", True)))
        self.multi_box.setCurrentIndex(max(0, self.multi_box.findData(int(settings.get("multi", 1) or 1))))
        self.tts_box.setChecked(bool(settings.get("tts", False)))
        self._loading = False

    def _show_notice(self, text, seconds=8):
        """顶部提示条：带底色、可自动消失。token 用来防止旧的定时器把新提示关掉。"""
        self._notice_token += 1
        token = self._notice_token
        if not text:
            self.notice_label.hide()
            return
        self.notice_label.setText(text)
        self.notice_label.show()
        if seconds:
            QTimer.singleShot(seconds * 1000, lambda: self._hide_notice(token))

    def _hide_notice(self, token):
        if token == self._notice_token:
            self.notice_label.hide()

    def _refresh_status(self):
        if not self.room or not self.progress:
            self.stat_label.setText("已抽 0 / 共 0")
            self.roster_button.setEnabled(False)
            self.reset_button.setEnabled(False)
            self.release_button.setEnabled(False)
            self.draw_button.setEnabled(False)
            return

        total = len(self.room.active_students())
        drawn = len(self.progress.drawn)
        self.stat_label.setText("已抽 %d / 共 %d" % (drawn, total))

        pool = self.engine.build_pool(self.room, self.progress)
        hint = ""
        if pool.is_empty():
            hint = _describe_empty(pool)
        self.roll.set_hint(hint or "按 空格 开始抽取")

        self.roster_button.setEnabled(True)
        self.reset_button.setEnabled(drawn > 0)
        self.release_button.setEnabled(drawn > 0)
        self.draw_button.setEnabled(not self._rolling)

        if self.secondary:
            self.secondary.set_status("已抽 %d / 共 %d" % (drawn, total))

    # ------------------------------------------------------------------ 抽选
    def _start_draw(self):
        if self._rolling or not self.room:
            return
        # 先把结果算出来，再滚动——动画结束后显示的一定是真实结果
        result = self.engine.draw(self.room, self.progress)
        if not result.ok:
            self.roll.clear(hint=result.message or "今天没人可抽了")
            return

        self._rolling = True
        self.draw_button.setEnabled(False)
        candidates = result.pool.candidates() if result.pool else []
        self.roll.start_roll(candidates, result.picked)
        if self.secondary:
            self.secondary.start_roll(candidates, result.picked)
        # 人数不满时给一句明确提示：老师点了"连抽 5 人"只出来 3 人，
        # 不说明白会以为程序出错。提示放状态栏，不打断课堂。
        if result.reason == "partial" and result.message:
            self._show_notice(result.message)
            self.statusBar().showMessage(result.message, 8000)
        else:
            self._show_notice("")

    def _on_roll_finished(self, results):
        self._rolling = False
        self._log("抽选结果确认", count=len(results or []))
        if results and self.progress:
            for student in results:
                self.progress.mark_drawn(student.sid)
            self._save_progress()
        self._refresh_status()
        if self.secondary:
            self.secondary.show_results(results)
        if results and self.tts_box.isChecked():
            from app.win32 import tts

            names = [s.name for s in results if getattr(s, "name", "")]
            if names:
                tts.speak("，".join(names))

    def _reset_round(self):
        if self._rolling or not self.progress or not self.progress.drawn:
            return
        if not dialogs.ask(
            self,
            "重置本轮",
            "把今天已经抽过的记录清空？名单和其它设置不受影响。",
            yes_text="清空本轮",
            danger=True,
        ):
            return
        self.progress.reset_drawn()
        self._save_progress()
        self._log("重置本轮")
        self.roll.clear()
        self._refresh_status()

    def _release_one(self):
        if self._rolling or not self.room or not self.progress or not self.progress.drawn:
            return
        name_counts = {}
        for student in self.room.students:
            name_counts[student.name] = name_counts.get(student.name, 0) + 1
        positions = {student.sid: idx + 1 for idx, student in enumerate(self.room.students)}

        choices = []
        names_by_sid = {}
        for sid in self.progress.drawn:
            student = self.room.find(sid)
            if student is None:
                continue
            label = student.name
            if name_counts.get(student.name, 0) > 1:
                label = "%s（名单第 %d 位）" % (student.name, positions.get(sid, 0))
            choices.append((sid, label))
            names_by_sid[sid] = student.name
        if not choices:
            return
        sid, ok = dialogs.choose_item(self, "放回单人", "选择要放回的人：", choices)
        if not ok or not sid:
            return
        if self.progress.release(sid):
            self._save_progress()
            self._refresh_status()
            self.roll.set_hint("已把 %s 放回候选池" % names_by_sid.get(sid, ""))

    # ------------------------------------------------------------------ 名单
    def _new_class(self):
        name, ok = QInputDialog.getText(self, "新建班级", "班级名称（例如 高一(3)班）：")
        if not ok or not name.strip():
            return
        try:
            room = self.store.create_class(name.strip())
        except StoreError as exc:
            dialogs.warn(self, "新建失败", str(exc))
            return
        self._refresh_classes(select_cid=room.cid)

    def _rename_class(self):
        if not self.room:
            dialogs.warn(self, "没有班级", "当前没有可重命名的班级。")
            return
        name, ok = QInputDialog.getText(
            self, "重命名班级", "新的班级名称：", text=self.room.name
        )
        if not ok or not name.strip() or name.strip() == self.room.name:
            return
        try:
            room = self.store.rename_class(self.room.cid, name.strip())
        except StoreError as exc:
            dialogs.warn(self, "重命名失败", str(exc))
            return
        self._refresh_classes(select_cid=room.cid)
        self.statusBar().showMessage("已重命名为「%s」。" % room.name, 5000)

    def _delete_class(self):
        if not self.room:
            dialogs.warn(self, "没有班级", "当前没有可删除的班级。")
            return
        msg = "确定要删除「%s」吗？\n\n（文件会移入数据目录的 _trash 回收站，不会彻底抹除。）" % self.room.name
        if not dialogs.ask(self, "删除班级", msg, yes_text="删除", no_text="取消", danger=True):
            return
        try:
            self.store.delete_class(self.room.cid)
        except StoreError as exc:
            dialogs.warn(self, "删除失败", str(exc))
            return
        self._refresh_classes()
        self.statusBar().showMessage("已删除班级（已移入回收站）。", 5000)

    def _import_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择名单文件",
            self.data_dir,
            "名单文件 (*.txt *.csv *.xlsx);;所有文件 (*.*)",
        )
        if not path:
            return
        try:
            result = importer.import_file(path)
        except importer.ImportError_ as exc:
            dialogs.warn(self, "导入失败", str(exc))
            return
        self._apply_import(result)

    def _import_clipboard(self):
        text = QApplication.clipboard().text()
        if not text.strip():
            dialogs.inform(self, "剪贴板是空的", "先复制一份名单（每行一个名字也可以）。")
            return
        self._apply_import(importer.import_text(text))

    def _apply_import(self, result):
        if not result.names and not result.skipped:
            dialogs.inform(
                self,
                "没认出名字",
                "这份内容里没有识别到姓名。\n\n%s" % result.summary(),
            )
            return

        if not self.room:
            preview = dialogs.ImportPreviewDialog(result, list(result.names), parent=self)
            if preview.exec_() != dialogs.ImportPreviewDialog.Accepted:
                return
            picked = preview.selected_names()
            if not picked:
                dialogs.inform(self, "没有可导入的名单", "没有勾选任何姓名。")
                return
            room_name, ok = QInputDialog.getText(
                self, "新建班级", "确认导入 %d 人，给这个班级起个名字：" % len(picked)
            )
            if not ok or not room_name.strip():
                return
            students = [Student(sid=new_id(), name=name) for name in picked]
            try:
                room = self.store.create_class(room_name.strip(), students)
            except StoreError as exc:
                dialogs.warn(self, "新建失败", str(exc))
                return
            self._refresh_classes(select_cid=room.cid)
            return

        existing = set(crypto.normalize_key(student.name) for student in self.room.students)
        candidates = [name for name in result.names if crypto.normalize_key(name) not in existing]
        dup_count = len(result.names) - len(candidates)
        if not candidates and not result.skipped:
            dialogs.inform(self, "没有新名字", "识别到的 %d 人都已经在名单里了。" % len(result.names))
            return

        preview = dialogs.ImportPreviewDialog(
            result,
            candidates,
            target_name=self.room.name,
            duplicate_count=dup_count,
            parent=self,
        )
        if preview.exec_() != dialogs.ImportPreviewDialog.Accepted:
            return
        added = [name for name in preview.selected_names() if crypto.normalize_key(name) not in existing]
        if not added:
            dialogs.inform(self, "没有新名字", "没有新增任何学生（可能未勾选或均已存在）。")
            return

        for name in added:
            self.room.students.append(Student(sid=new_id(), name=name))
        self.room.touch()
        self._save_class()
        self._refresh_status()
        dialogs.inform(self, "导入完成", "新增 %d 人，现在共 %d 人。" % (len(added), len(self.room.students)))

    def _open_roster(self):
        if not self.room or not self.progress:
            return
        working_room = copy.deepcopy(self.room)
        working_progress = copy.deepcopy(self.progress)
        dialog = AdminPanel(working_room, working_progress, self.store, self)
        if dialog.exec_() == AdminPanel.Accepted:
            self.room = working_room
            self.progress = working_progress
            self.room.touch()
            self._save_class()
            self._save_progress()
            self._sync_controls()
            self._refresh_status()

    # ------------------------------------------------------------------ 其它
    def _on_class_changed(self, index):
        if self._loading:
            return
        cid = self.class_box.itemData(index)
        if cid:
            self._load_class(cid)

    def _on_control_changed(self, *_args):
        if self._loading or not self.room:
            return
        settings = self.room.settings
        settings["mode"] = self.mode_box.currentData() or MODE_RANDOM
        settings["replace"] = bool(self.replace_box.isChecked())
        settings["multi"] = int(self.multi_box.currentData() or 1)
        settings["tts"] = bool(self.tts_box.isChecked())
        if not settings["tts"]:
            from app.win32 import tts

            tts.stop()
        self.room.touch()
        self._save_class()
        self._refresh_status()

    def _open_toolbox(self):
        from app.ui.toolbox import Toolbox

        dialog = Toolbox(self.room, self.progress, self.data_dir, self)
        dialog.exec_()

    def _toggle_secondary(self, checked):
        if checked:
            if self.secondary is None:
                self.secondary = SecondaryWindow(self)
                self.secondary.closed.connect(self._on_secondary_closed)
                self.secondary.draw_requested.connect(self._start_draw)
            self.secondary.set_fps(self.roll.fps())
            self.secondary.open_on_second_screen()
            if self.roll.results():
                self.secondary.show_results(self.roll.results())
            self.secondary.set_status(self.stat_label.text())
        else:
            if self.secondary:
                self.secondary.close()

    def _on_secondary_closed(self):
        self.secondary_button.setChecked(False)

    def _open_data_dir(self):
        self._open_path(self.data_dir)

    def _open_logs_dir(self):
        path = paths.logs_dir(self.data_dir)
        paths.ensure_dir(path)
        self._open_path(path)

    def _open_path(self, path):
        ok, error = shell.open_path(path)
        if ok:
            return
        dialogs.inform(self, "打开失败", "%s\n\n%s" % (path, error))

    def _about(self):
        QMessageBox.about(
            self,
            "关于",
            "<b>%s</b> v%s<br><br>纯绿色便携版，所有数据都在程序目录旁的 ClassData 里。<br>"
            "数据目录：%s<br>运行环境：Python %s"
            % (version.APP_NAME, version.VERSION, self.data_dir, _python_version()),
        )

    # ------------------------------------------------------------------ 环境提示
    def set_environment_note(self, report):
        """启动时一次性告知：机器较弱时已经把动画压低，省得老师以为卡了。"""
        report = report or {}
        if not report.get("light"):
            return
        reason = (report.get("reasons") or [""])[0]
        self.statusBar().showMessage(
            "已按轻量模式运行：%s（动画帧率 %d）" % (reason, report.get("fps") or theme.FPS_MIN),
            8000,
        )

    def _log(self, message, **fields):
        try:
            logging_setup.get().info(message, **fields)
        except Exception:
            pass

    def closeEvent(self, event):
        # 注意：进度在每次抽完就已经落盘了，这里只是按"退出策略"决定要不要清空本轮。
        # 所以即使老师直接拔电源，也只会丢最后一次操作，不会丢整节课。
        if not self._confirm_exit_policy():
            event.ignore()
            return
        if self._rolling:
            self.roll.clear()
            self._rolling = False
        if self.secondary:
            self.secondary.close()
            self.secondary = None
        self._save_progress()
        tasks.wait_all(self, timeout_ms=300)
        super(MainWindow, self).closeEvent(event)

    def _confirm_exit_policy(self):
        """返回 False 表示老师取消了退出。"""
        if not self.room or not self.progress:
            return True
        policy = str((self.room.settings or {}).get("exit_policy", "save"))
        if policy == "clear":
            self.progress.reset_drawn()
            return True
        if policy != "ask":
            return True
        if not self.progress.drawn:
            return True

        box = QMessageBox(self)
        box.setWindowTitle("退出")
        box.setText("今天已抽 %d / 共 %d 人。" % (len(self.progress.drawn), self.active_total()))
        box.setInformativeText("下次打开时怎么处理这轮进度？")
        keep = box.addButton("保留进度", QMessageBox.AcceptRole)
        clear = box.addButton("清空本轮", QMessageBox.DestructiveRole)
        cancel = box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(keep)
        box.exec_()
        clicked = box.clickedButton()
        if clicked is clear:
            self.progress.reset_drawn()
            return True
        if clicked is cancel:
            return False
        return True

    def active_total(self):
        if not self.room:
            return 0
        return len(self.room.active_students())


def _describe_empty(pool):
    from app.engine import pool as pool_mod

    return pool_mod.describe_empty(pool)


def _python_version():
    import sys

    return "%s (%d 位)" % (sys.version.split()[0], 8 * __import__("struct").calcsize("P"))


__all__ = ["MainWindow", "EMPTY_HINT"]
