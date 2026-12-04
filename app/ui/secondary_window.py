# -*- coding: utf-8 -*-
"""副屏窗口：投影/大屏专用，整屏只有名字。

没有按钮、没有菜单、没有任何后台信息——学生看到的就是一个名字。
Esc 退出全屏，主窗口关闭时自动关掉。
"""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QGuiApplication
from PyQt5.QtWidgets import QLabel, QVBoxLayout, QWidget

from app.ui import theme
from app.ui.roll_view import RollView


class SecondaryWindow(QWidget):
    closed = pyqtSignal()
    draw_requested = pyqtSignal()

    def __init__(self, parent=None):
        super(SecondaryWindow, self).__init__(parent, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle("点名副屏")
        self.setStyleSheet("background: %s;" % theme.COLORS["ink"])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(10)

        self.roll = RollView(self)
        # 副屏用深底 + 高对比，投影仪/老显示器上更清楚
        self.roll.setStyleSheet("background: transparent;")
        layout.addWidget(self.roll, 1)

        self.status = QLabel("")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setStyleSheet("color: %s; font-size: 14px;" % theme.COLORS["faint"])
        layout.addWidget(self.status)

    # ------------------------------------------------------------------ 屏幕
    def open_on_second_screen(self):
        """优先放到第二块屏幕；只有一块屏时就在本屏全屏（老师自己也能看）。"""
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        target = screens[0]
        for screen in screens:
            if primary is None or screen is not primary:
                target = screen
                break
        geometry = target.geometry()
        self.move(geometry.topLeft())
        self.resize(geometry.size())
        self.showFullScreen()
        self.raise_()

    def set_fps(self, fps):
        self.roll.set_fps(fps)

    def set_status(self, text):
        self.status.setText(text or "")

    def rolling(self):
        return self.roll.is_rolling()

    def start_roll(self, candidates, results):
        self.roll.start_roll(candidates, results)

    def show_results(self, results):
        self.roll.set_results(results)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
            self.draw_requested.emit()
            return
        if event.key() in (Qt.Key_Escape, Qt.Key_F5):
            self.close()
            return
        super(SecondaryWindow, self).keyPressEvent(event)

    def closeEvent(self, event):
        self.roll.clear()
        self.closed.emit()
        super(SecondaryWindow, self).closeEvent(event)


__all__ = ["SecondaryWindow"]
