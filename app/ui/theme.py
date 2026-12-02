# -*- coding: utf-8 -*-
"""视觉主题：性能模式（主力）/ 画质模式（可选覆盖）。

性能模式的硬约束（老教室电脑跑得动才叫能用）：
  * 只允许直角、圆角、45° 切角；禁止毛玻璃、高光渐变、投影
  * 动画帧率锁 30~50 FPS；没有动画时不得有任何 timer 在跑
画质模式只是"多一点圆角和一层很淡的阴影"，仍然不用 Acrylic。

颜色统一从这里取，界面代码里不要再出现字面色值。
"""
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QFont, QPainterPath

MODE_PERFORMANCE = "performance"
MODE_QUALITY = "quality"

FPS_MIN = 30
FPS_MAX = 50
FPS_DEFAULT = 40

COLORS = {
    "bg": "#eef1f6",
    "card": "#ffffff",
    "ink": "#1c2634",
    "muted": "#6b7c93",
    "faint": "#9aa8ba",
    "line": "#d8e0ea",
    "accent": "#2f6fed",
    "accent_dark": "#1f55c4",
    "accent_soft": "#e9f0ff",
    "ok": "#0f9d58",
    "warn": "#c26a00",
    "danger": "#d93025",
}

FONT_FAMILY = "Microsoft YaHei UI"


def color(name):
    return QColor(COLORS.get(name, "#000000"))


def frame_interval(fps=None):
    """动画帧间隔（毫秒）。FPS 夹在 30~50 之间，外面传什么都不让它跑飞。"""
    value = int(fps or FPS_DEFAULT)
    value = max(FPS_MIN, min(FPS_MAX, value))
    return int(round(1000.0 / value))


def base_font(size=10, bold=False):
    font = QFont(FONT_FAMILY)
    font.setPointSize(size)
    font.setBold(bold)
    return font


def cut_path(rect, size=16, corners=("tl", "br")):
    """45° 切角路径：性能模式的主要视觉语言。

    corners 里写 "tl"/"tr"/"br"/"bl" 表示哪些角要切。
    """
    cut = max(0, min(int(size), rect.width() // 4, rect.height() // 4))
    if cut == 0:
        path = QPainterPath()
        path.addRect(rect)
        return path

    x1, y1 = rect.left(), rect.top()
    x2, y2 = rect.right(), rect.bottom()
    tl = "tl" in corners
    tr = "tr" in corners
    br = "br" in corners
    bl = "bl" in corners

    points = [QPointF(x1 + cut if tl else x1, y1)]
    if tr:
        points += [QPointF(x2 - cut, y1), QPointF(x2, y1 + cut)]
    else:
        points.append(QPointF(x2, y1))
    if br:
        points += [QPointF(x2, y2 - cut), QPointF(x2 - cut, y2)]
    else:
        points.append(QPointF(x2, y2))
    if bl:
        points += [QPointF(x1 + cut, y2), QPointF(x1, y2 - cut)]
    else:
        points.append(QPointF(x1, y2))
    if tl:
        points += [QPointF(x1, y1 + cut)]

    path = QPainterPath()
    path.moveTo(points[0])
    for point in points[1:]:
        path.lineTo(point)
    path.closeSubpath()
    return path


def build_qss(mode=MODE_PERFORMANCE):
    """整体样式表。性能模式尽量只用边框和底色，不做阴影。"""
    radius = 6 if mode == MODE_QUALITY else 0
    c = COLORS
    return """
    QWidget {
        background: %(bg)s;
        color: %(ink)s;
        font-family: "%(family)s";
        font-size: 13px;
    }
    QMainWindow, QDialog {
        background: %(bg)s;
    }
    QLabel#Title {
        font-size: 17px;
        font-weight: bold;
    }
    QLabel#Muted {
        color: %(muted)s;
    }
    QLabel#StatStrong {
        font-size: 15px;
        font-weight: bold;
        color: %(accent)s;
    }
    QFrame#Panel {
        background: %(card)s;
        border: 1px solid %(line)s;
        border-radius: %(radius)dpx;
    }
    QPushButton {
        background: %(card)s;
        border: 1px solid %(line)s;
        border-radius: %(radius)dpx;
        padding: 7px 14px;
    }
    QPushButton:hover {
        border-color: %(accent)s;
        color: %(accent)s;
    }
    QPushButton:pressed {
        background: %(accent_soft)s;
    }
    QPushButton:disabled {
        color: %(faint)s;
        border-color: %(line)s;
    }
    QPushButton#Primary {
        background: %(accent)s;
        color: #ffffff;
        border: 1px solid %(accent)s;
        font-weight: bold;
        padding: 10px 26px;
        font-size: 15px;
    }
    QPushButton#Primary:hover {
        background: %(accent_dark)s;
    }
    QPushButton#Primary:disabled {
        background: %(faint)s;
        border-color: %(faint)s;
    }
    QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
        background: %(card)s;
        border: 1px solid %(line)s;
        border-radius: %(radius)dpx;
        padding: 5px 8px;
        min-height: 20px;
    }
    QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {
        border-color: %(accent)s;
    }
    /* 数字框一律去掉上下按钮（QAbstractSpinBox.NoButtons）：
       扁平主题里那两个小方块很难看，老师用键盘或滚轮改值更顺手 */
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
        width: 0px;
        height: 0px;
        border: none;
    }
    QCheckBox {
        spacing: 6px;
        background: transparent;
    }
    QCheckBox::indicator {
        width: 14px;
        height: 14px;
        border: 1px solid %(line)s;
        border-radius: 3px;
        background: %(card)s;
    }
    QCheckBox::indicator:hover {
        border-color: %(accent)s;
    }
    QCheckBox::indicator:checked {
        background: %(accent)s;
        border-color: %(accent)s;
    }
    QTableWidget, QTableView {
        background: %(card)s;
        alternate-background-color: %(bg)s;
        border: 1px solid %(line)s;
        gridline-color: %(line)s;
    }
    QHeaderView::section {
        background: %(bg)s;
        color: %(muted)s;
        border: none;
        border-bottom: 1px solid %(line)s;
        padding: 6px 8px;
    }
    QTabWidget::pane {
        border: 1px solid %(line)s;
        background: %(card)s;
    }
    QTabBar::tab {
        background: %(bg)s;
        color: %(muted)s;
        border: 1px solid %(line)s;
        padding: 6px 14px;
    }
    QTabBar::tab:selected {
        background: %(card)s;
        color: %(ink)s;
        border-bottom-color: %(card)s;
    }
    QToolButton {
        background: transparent;
        border: 1px solid transparent;
        border-radius: %(radius)dpx;
        padding: 5px 8px;
    }
    QToolButton:hover {
        background: %(accent_soft)s;
        color: %(accent)s;
    }
    QStatusBar {
        background: %(card)s;
        border-top: 1px solid %(line)s;
        color: %(muted)s;
        padding: 6px 10px;
    }
    QStatusBar::item { border: none; }
    QScrollArea {
        border: none;
        background: transparent;
    }
    """ % {
        "bg": c["bg"],
        "card": c["card"],
        "ink": c["ink"],
        "muted": c["muted"],
        "faint": c["faint"],
        "line": c["line"],
        "accent": c["accent"],
        "accent_dark": c["accent_dark"],
        "accent_soft": c["accent_soft"],
        "family": FONT_FAMILY,
        "radius": radius,
    }


def apply_theme(app, mode=MODE_PERFORMANCE):
    """给 QApplication 套主题。高 DPI 已在 main.py 里处理，这里只负责观感。"""
    app.setStyleSheet(build_qss(mode))
    app.setFont(base_font(10))


__all__ = [
    "MODE_PERFORMANCE",
    "MODE_QUALITY",
    "FPS_MIN",
    "FPS_MAX",
    "FPS_DEFAULT",
    "COLORS",
    "FONT_FAMILY",
    "color",
    "frame_interval",
    "base_font",
    "cut_path",
    "build_qss",
    "apply_theme",
    "Qt",
]
