# -*- coding: utf-8 -*-
"""百宝箱：把"要管理员权限的脏活"集中到这里，日常点名永远不需要提权。

提权流程（这是 Windows UAC 的标准做法，没有别的可靠路径）：
    1. 先 IsUserAnAdmin() 看是不是已经是管理员；
    2. 不是的话，先弹一个说明框（告诉老师会看到系统授权窗口、机械硬盘可能卡顿）；
    3. 同意后用 ShellExecuteW("runas") 以管理员身份重开本程序，附 --elevated 参数；
    4. 子进程把结果写到 ClassData/_elevated/ 下的 JSON，这边轮询读取；
    5. 老师点了"拒绝"（ShellExecuteW 返回 <=32）就安静退出，不当作错误。
"""
import json
import os
import subprocess
import sys

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from app import paths, util, version
from app.win32 import privilege

POLL_INTERVAL_MS = 300
POLL_TIMEOUT_MS = 180000
GUIDE_HDD_NOTE = (
    "系统会弹出「用户账户控制」窗口，需要你点“是”。\n"
    "如果电脑用的是机械硬盘，弹出到完成之间可能卡顿十几秒，属于正常现象。"
)


def _result_dir(data_dir):
    # type: (str) -> str
    directory = os.path.join(data_dir, "_elevated")
    util.safe_makedirs(directory)
    return directory


def _launch_command(task, result_file):
    # type: (str, str) -> tuple
    """返回 (可执行文件, 参数串, 工作目录)。打包后是 exe，开发时是 python + main.py。"""
    args = ["--elevated", task, "--result-file", result_file]
    if paths.FROZEN:
        return sys.executable, subprocess.list2cmdline(args), paths.exe_dir()
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "main.py")
    return sys.executable, subprocess.list2cmdline([script] + args), paths.exe_dir()


class Toolbox(QDialog):
    """百宝箱窗口。"""

    def __init__(self, room, progress, data_dir, parent=None):
        super(Toolbox, self).__init__(parent)
        self.room = room
        self.progress = progress
        self.data_dir = data_dir
        self._poll_timer = None
        self._ticks = 0
        self._max_ticks = 1
        self._pending_task = ""
        self._pending_label = ""

        self.setWindowTitle("百宝箱")
        self.setMinimumWidth(560)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self._build()

    # ---------------------------------------------------------------- 界面
    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(10)

        hint = QLabel("这里的功能不参与点名。需要管理员的会先征求你同意，取消也不影响任何已有点名数据。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6b7c93;")
        layout.addWidget(hint)

        layout.addWidget(self._memory_group())
        layout.addWidget(self._time_group())
        layout.addWidget(self._tools_group())

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("关闭")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color: #6b7c93;")
        layout.addWidget(self.status)

    def _card(self, title):
        card = QFrame()
        card.setObjectName("Panel")
        box = QVBoxLayout(card)
        box.setContentsMargins(14, 12, 14, 12)
        box.setSpacing(8)
        heading = QLabel(title)
        heading.setStyleSheet("font-weight: bold;")
        box.addWidget(heading)
        return card, box

    def _memory_group(self):
        card, box = self._card("全局释放系统内存")
        note = QLabel(
            "把其它程序暂时不用的内存交还系统（不是关闭程序）。\n"
            "需要管理员权限；个别杀毒软件可能提示“修改其它进程”，选择允许即可。"
        )
        note.setWordWrap(True)
        box.addWidget(note)
        button = QPushButton("立即释放")
        button.clicked.connect(lambda: self._run_elevated("mem", "全局释放系统内存"))
        row = QHBoxLayout()
        row.addWidget(button)
        row.addStretch(1)
        box.addLayout(row)
        return card

    def _time_group(self):
        card, box = self._card("校准并修改 Windows 系统时间")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        self.clock_label = QLabel(self._clock_text())
        self.offset_label = QLabel("尚未测试")
        grid.addWidget(QLabel("本机时间（UTC）"), 0, 0)
        grid.addWidget(self.clock_label, 0, 1)
        grid.addWidget(QLabel("与标准时间偏差"), 1, 0)
        grid.addWidget(self.offset_label, 1, 1)
        box.addLayout(grid)

        note = QLabel(
            "先测偏差（不需要管理员），再由你把偏差写进系统时间（需要管理员）。\n"
            "只在上课电脑时间明显不准时才用，学校有统一校时服务器的话优先用它。"
        )
        note.setWordWrap(True)
        box.addWidget(note)

        row = QHBoxLayout()
        test = QPushButton("测试偏差")
        test.clicked.connect(self._test_offset)
        write = QPushButton("写入系统时间")
        write.clicked.connect(lambda: self._run_elevated("time", "校准系统时间"))
        row.addWidget(test)
        row.addWidget(write)
        row.addStretch(1)
        box.addLayout(row)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(
            lambda: self.clock_label.setText(self._clock_text())
        )
        self._clock_timer.start(1000)
        return card

    def _tools_group(self):
        card, box = self._card("不用管理员的小工具")
        note = QLabel("打开日志目录、导出点名统计；这两项随时可用。")
        note.setWordWrap(True)
        box.addWidget(note)
        row = QHBoxLayout()
        open_logs = QPushButton("打开日志目录")
        open_logs.clicked.connect(self._open_logs)
        export = QPushButton("导出点名统计")
        export.clicked.connect(self._export_csv)
        row.addWidget(open_logs)
        row.addWidget(export)
        row.addStretch(1)
        box.addLayout(row)
        return card

    # ---------------------------------------------------------------- 文案
    @staticmethod
    def _clock_text():
        return util.utc_now().strftime("%Y-%m-%d %H:%M:%S")

    def _say(self, text):
        self.status.setText(text)

    # ---------------------------------------------------------------- 提权
    def _run_elevated(self, task, label):
        if self._poll_timer is not None:
            self._say("上一个操作还没结束，请稍等。")
            return

        result_file = os.path.join(_result_dir(self.data_dir), "result-%s.json" % task)
        try:
            if os.path.exists(result_file):
                os.remove(result_file)
        except OSError:
            pass

        if not privilege.is_admin():
            from app.ui import dialogs, shell

            agreed = dialogs.ask(
                self,
                "需要管理员权限",
                "%s\n\n%s" % (label, GUIDE_HDD_NOTE),
                yes_text="继续",
                no_text="取消",
            )
            if not agreed:
                self._say("已取消，系统没有任何改动。")
                return

        exe, params, workdir = _launch_command(task, result_file)
        try:
            handle = None
            if sys.platform == "win32":
                import ctypes

                handle = ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", exe, params, workdir, 1
                )
            if handle is not None and int(handle) <= 32:
                code = int(handle)
                if code == 5:
                    # 受管控目录里的进程常常连 UAC 窗口都弹不出来
                    self._say(
                        "系统拒绝了这次提权（错误 5）。常见原因是程序文件夹被安全软件 / "
                        "沙箱 / 网盘同步“托管”了，UAC 窗口弹不出来。把整个文件夹移到桌面或 "
                        "D:\\ 下再试，也可以右键 ClassRollCall.exe →「以管理员身份运行」。"
                    )
                elif code == 5:
                    self._say("系统拒绝了这次提权（错误 5），可能是策略限制。")
                elif code in (31, 32):
                    self._say("找不到要运行的程序（错误 %d）。" % code)
                else:
                    self._say("已取消管理员授权，系统没有任何改动。")
                return
        except Exception as error:
            self._say("无法启动提权进程：%s" % error)
            return

        self._pending_task = task
        self._pending_label = label
        self._say("正在等待管理员进程完成……")
        self._ticks = 0
        self._max_ticks = max(1, POLL_TIMEOUT_MS // POLL_INTERVAL_MS)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(lambda: self._poll(result_file))
        self._poll_timer.start(POLL_INTERVAL_MS)
        self._poll(result_file)

    def _poll(self, result_file):
        self._ticks += 1
        if self._ticks > self._max_ticks:
            self._stop_poll()
            self._say("等太久没有结果，可能被系统安全软件拦下了。可以稍后再试。")
            return
        if not os.path.exists(result_file):
            return
        data = None
        try:
            with open(result_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return  # 还在写，下一轮再读
        self._stop_poll()
        message = str(data.get("message") or "")
        if data.get("ok"):
            self._say("%s：%s" % (self._pending_label, message))
            if self._pending_task == "time":
                self.offset_label.setText("已写入")
        else:
            self._say("%s失败：%s" % (self._pending_label, message))

    def _stop_poll(self):
        if self._poll_timer is not None:
            self._poll_timer.stop()
            self._poll_timer.deleteLater()
            self._poll_timer = None

    # ---------------------------------------------------------------- 小工具
    def _test_offset(self):
        from app.net import ntp
        from app import tasks

        self.offset_label.setText("测试中……")

        def worker():
            return ntp.best_offset()

        def done(result):
            offset, error = result
            if offset is None:
                self.offset_label.setText("连不上时间服务器：%s" % (error or "未知原因"))
                return
            text = "%+.2f 秒" % offset
            if abs(offset) >= 1.0:
                text += "（偏差较大，建议写入）"
            self.offset_label.setText(text)

        def failed(message):
            self.offset_label.setText("测试失败：%s" % message)

        tasks.run_in_background(worker, done, failed, parent=self)

    def _open_logs(self):
        target = os.path.join(self.data_dir, "logs")
        util.safe_makedirs(target)
        ok, error = shell.open_path(target)
        if ok:
            self._say("已打开日志目录。")
        elif shell.RESTRICTED_HINT:
            self._say("打不开目录：%s %s" % (error, shell.RESTRICTED_HINT))
        else:
            self._say("打不开目录：%s" % error)

    def _export_csv(self):
        from app import exporter

        if self.room is None:
            self._say("还没有班级，先点名或用“名单与设置”建一个班。")
            return
        name = (self.room.name or "班级").replace("\\", "_").replace("/", "_")
        default_name = os.path.join(
            self.data_dir, "exports", "%s_点名统计_%s.csv" % (name, util.local_date())
        )
        target, _ = QFileDialog.getSaveFileName(
            self, "导出点名统计", default_name, "CSV 文件 (*.csv)"
        )
        if not target:
            return
        try:
            count = exporter.export_csv(target, self.room, self._all_progress())
        except Exception as error:
            self._say("导出失败：%s" % error)
            return
        self._say("已导出 %d 名学生的统计：%s" % (count, target))

    def _all_progress(self):
        from app import store

        try:
            return list(store.Store(self.data_dir).iter_progress(self.room.cid))
        except Exception:
            return [] if self.progress is None else [self.progress]

    def closeEvent(self, event):
        self._stop_poll()
        self._clock_timer.stop()
        super(Toolbox, self).closeEvent(event)


__all__ = ["Toolbox", "GUIDE_HDD_NOTE", "_launch_command"]
