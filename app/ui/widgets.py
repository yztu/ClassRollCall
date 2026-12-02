# -*- coding: utf-8 -*-
"""小控件集合。

CellCheck 是给表格单元用的勾选框：整格都能点，画法跟别的勾选框一致。
Qt 自带的 QCheckBox 放进 84px 宽的格子里时，只有中间那 14px 的小方块响应
点击，老师会点了半天没反应——所以这里自己画一个填满整格的。
"""
from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtWidgets import QWidget

from app.ui import theme


class CellCheck(QWidget):
    toggled = pyqtSignal(bool)

    def __init__(self, checked=False, parent=None):
        super(CellCheck, self).__init__(parent)
        self._checked = bool(checked)
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("点这一格切换")

    def isChecked(self):
        return self._checked

    def setChecked(self, value):
        value = bool(value)
        if value != self._checked:
            self._checked = value
            self.update()
            self.toggled.emit(value)

    def toggle(self):
        self.setChecked(not self._checked)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.toggle()
            event.accept()
            return
        super(CellCheck, self).mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super(CellCheck, self).enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super(CellCheck, self).leaveEvent(event)

    def paintEvent(self, event):
        from PyQt5.QtGui import QColor, QPainter

        painter = QPainter(self)
        if self._hover:
            # 整格浅蓝：提示"这一整格都能点"，而不是只有中间那个小方块
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.COLORS["accent_soft"]))
            painter.drawRect(self.rect())
        theme.paint_check(painter, QRectF(self.rect()), self._checked, self._hover)


__all__ = ["CellCheck"]
