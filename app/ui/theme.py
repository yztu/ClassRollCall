# -*- coding: utf-8 -*-
"""视觉主题：性能模式（主力）/ 画质模式（可选覆盖）。

性能模式的硬约束（老教室电脑跑得动才叫能用）：
  * 只允许直角、圆角、45° 切角；禁止毛玻璃、高光渐变、投影
  * 动画帧率锁 30~50 FPS；没有动画时不得有任何 timer 在跑
画质模式只是"多一点圆角和一层很淡的阴影"，仍然不用 Acrylic。

颜色统一从这里取，界面代码里不要再出现字面色值。
"""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QProxyStyle, QStyle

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
    "line_dark": "#b7c4d4",
    "accent": "#2f6fed",
    "accent_dark": "#1f55c4",
    "accent_soft": "#e9f0ff",
    "ok": "#0f9d58",
    "warn": "#c26a00",
    "warn_soft": "#fff6e5",
    "warn_line": "#f0c99a",
    "danger": "#d93025",
}

CHECK_SIZE = 20

# 视觉语言：cut = 45° 切角（原来的主力风格）；round = 圆角（更柔和）
CORNER_CUT = "cut"
CORNER_ROUND = "round"
ROUND_RADIUS = 10

_corner_style = CORNER_ROUND


def set_corner_style(style):
    global _corner_style
    _corner_style = CORNER_CUT if style == CORNER_CUT else CORNER_ROUND


def corner_style():
    return _corner_style


def corner_path(rect, cut_size=18, corners=("tl", "br")):
    """按当前视觉语言给出卡片路径：切角或圆角。"""
    if _corner_style == CORNER_ROUND:
        path = QPainterPath()
        path.addRoundedRect(rect, ROUND_RADIUS, ROUND_RADIUS)
        return path
    return cut_path(rect, cut_size, corners)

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
    if corner_style() == CORNER_ROUND:
        radius = ROUND_RADIUS
    else:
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
    /* 文字标签不要底色块：面板是白的，标签默认继承 bg 会在上面留一块灰 */
    QLabel {
        background: transparent;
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
    /* 控制条上的"模式/连抽"是纯选择项，不该长得像输入框：
       去掉底色和边框，只在悬停时给一点反馈 */
    QComboBox#Flat {
        background: transparent;
        border: none;
        padding: 4px 4px 4px 6px;
        color: %(ink)s;
    }
    QComboBox#Flat:hover {
        color: %(accent)s;
    }
    QComboBox#Flat QAbstractItemView {
        background: %(card)s;
        border: 1px solid %(line)s;
        selection-background-color: %(accent_soft)s;
        selection-color: %(ink)s;
        outline: none;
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
    /* 勾选框交给 Fusion 风格自己画（带对号）。之前用 QSS 画成实心蓝方块，
       没有对号，老师看不出到底勾没勾上。 */
    QTableWidget, QTableView {
        background: %(card)s;
        alternate-background-color: %(bg)s;
        border: 1px solid %(line)s;
        gridline-color: %(line)s;
    }
    QTableWidget::item:hover, QTableView::item:hover {
        background: %(accent_soft)s;
    }
    QTableWidget::item:selected, QTableView::item:selected {
        background: %(accent_soft)s;
        color: %(ink)s;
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
    QMenu {
        background: %(card)s;
        border: 1px solid %(line)s;
        padding: 4px;
    }
    QMenu::item {
        padding: 6px 18px 6px 14px;
        border-radius: 6px;
        color: %(ink)s;
    }
    QMenu::item:selected {
        background: %(accent_soft)s;
        color: %(accent)s;
    }
    QMenu::separator {
        height: 1px;
        background: %(line)s;
        margin: 4px 8px;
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
    QLabel#Notice {
        background: %(warn_soft)s;
        color: %(warn)s;
        border: 1px solid %(warn_line)s;
        border-radius: %(radius)dpx;
        padding: 8px 12px;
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
        "warn": c["warn"],
        "warn_soft": c["warn_soft"],
        "warn_line": c["warn_line"],
        "family": FONT_FAMILY,
        "radius": radius,
    }


def paint_check(painter, rect, checked, hover=False, enabled=True):
    """画一个勾选框：选中是实心蓝底 + 白对号，未选是白底细边。

    不用图片资源（便携版打包少一个坑），也不用矢量外的花活，纯 QPainter。
    """
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing, True)
    side = min(rect.width(), rect.height(), CHECK_SIZE)
    box = QRectF(
        rect.center().x() - side / 2.0,
        rect.center().y() - side / 2.0,
        side,
        side,
    )
    radius = side * 0.22

    if checked:
        if not enabled:
            fill = QColor(COLORS["faint"])
        elif hover:
            fill = QColor("#4a86f7")
        else:
            fill = QColor(COLORS["accent"])
        painter.setPen(Qt.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(box, radius, radius)

        pen = QPen(QColor("#ffffff"), max(1.6, side * 0.14))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        path = QPainterPath()
        path.moveTo(box.left() + side * 0.26, box.top() + side * 0.53)
        path.lineTo(box.left() + side * 0.44, box.top() + side * 0.71)
        path.lineTo(box.left() + side * 0.76, box.top() + side * 0.32)
        painter.drawPath(path)
    else:
        edge = QColor(COLORS["accent"]) if hover else QColor(COLORS["line_dark"])
        painter.setPen(QPen(edge, 1.5))
        # 悬停时底色变浅蓝，鼠标扫过去能看出"这一格可以点"
        painter.setBrush(Qt.NoBrush if not hover else QColor(COLORS["accent_soft"]))
        painter.drawRoundedRect(box.adjusted(0.8, 0.8, -0.8, -0.8), radius, radius)

    painter.restore()


class FlatStyle(QProxyStyle):
    """在 Fusion 之上只改勾选框的绘制，其它控件保持 Qt 原生行为。"""

    def __init__(self):
        super(FlatStyle, self).__init__("Fusion")

    def pixelMetric(self, metric, option=None, widget=None):
        if metric in (QStyle.PM_IndicatorWidth, QStyle.PM_IndicatorHeight):
            return CHECK_SIZE + 4
        return super(FlatStyle, self).pixelMetric(metric, option, widget)

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PE_IndicatorCheckBox:
            state = option.state
            checked = bool(state & QStyle.State_On)
            hover = bool(state & QStyle.State_MouseOver)
            enabled = bool(state & QStyle.State_Enabled)
            paint_check(painter, QRectF(option.rect), checked, hover, enabled)
            return
        super(FlatStyle, self).drawPrimitive(element, option, painter, widget)


def apply_theme(app, mode=MODE_PERFORMANCE):
    """给 QApplication 套主题。高 DPI 已在 main.py 里处理，这里只负责观感。"""
    # Fusion 各 Windows 版本表现一致（Win7 也一样），再叠一层只改勾选框的代理风格。
    app.setStyle(FlatStyle())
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
    "paint_check",
    "FlatStyle",
    "CHECK_SIZE",
    "frame_interval",
    "base_font",
    "cut_path",
    "build_qss",
    "apply_theme",
    "Qt",
]
