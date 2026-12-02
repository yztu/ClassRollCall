# -*- coding: utf-8 -*-
"""结果滚动区（大屏主视觉）。

两条铁律：
  1. 只画姓名。权重、分层、请假、幽灵……任何后台信息都不许出现在这里。
  2. 先算后滚：结果数组在动画开始前就已确定，最后一帧必然是真实结果，
     所以老师随时按 Esc/关闭都不会"滚到一个假的答案"。

性能：只要不滚动就没有任何定时器在跑（待机 0% CPU）。
"""
import math
import random

from PyQt5.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from app.ui import theme

IDLE_HINT = "按 空格 开始抽取"
ROLLING_HINT = "抽取中…"


class RollView(QWidget):
    """自绘的结果面板。完成滚动后发出 finished(results)。"""

    finished = pyqtSignal(object)

    def __init__(self, parent=None, mode=theme.MODE_PERFORMANCE):
        super(RollView, self).__init__(parent)
        self._mode = mode
        self._results = []
        self._ticker = []
        self._display = ""
        self._hint = IDLE_HINT
        self._note = ""
        self._running = False
        self._frame = 0
        self._frames = 0
        self._base_interval = theme.frame_interval()
        self._rng = random.Random()

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.CoarseTimer)  # 粗定时器省电，动画不需要微秒精度
        self._timer.timeout.connect(self._on_tick)

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(520, 300)

    # ------------------------------------------------------------------ 状态
    def set_mode(self, mode):
        self._mode = mode
        self.update()

    def set_hint(self, text):
        self._hint = text or IDLE_HINT
        if not self._running and not self._results:
            self.update()

    def set_note(self, text):
        """卡片底部的小字提示（例如"人数不满"），空字符串表示不显示。"""
        self._note = text or ""
        self.update()

    def is_rolling(self):
        return self._running

    def results(self):
        return list(self._results)

    def clear(self, hint=None):
        self._stop_timer()
        self._results = []
        self._display = ""
        self._running = False
        if hint is not None:
            self._hint = hint
        self.update()

    def set_results(self, results):
        """直接定格显示结果，不播动画（副屏同步用）。"""
        self._stop_timer()
        self._running = False
        self._display = ""
        self._results = list(results or [])
        self.update()

    # ------------------------------------------------------------------ 动画
    def start_roll(self, candidates, results, duration_ms=1400):
        """开始滚动。candidates 只用于滚动过程中闪过的名字。"""
        names = [student.name for student in candidates if getattr(student, "name", "")]
        results = list(results or [])
        if not results:
            self.clear()
            return

        self._results = results
        self._ticker = names or [student.name for student in results]
        self._frame = 0
        # 帧数由时长和基准间隔决定，再夹在一个合理区间里，别让老机器滚太久
        frames = int(max(6, min(28, round(float(duration_ms) / self._base_interval))))
        self._frames = frames
        self._running = True
        self._display = self._rng.choice(self._ticker)
        self.update()
        self._timer.start(self._base_interval)

    def _on_tick(self):
        self._frame += 1
        if self._frame >= self._frames:
            self._finish()
            return

        # 越到后面越慢：50% 之后把间隔逐步拉长到 4 倍，制造"停下来"的感觉
        progress = float(self._frame) / float(self._frames)
        if progress > 0.5:
            ratio = (progress - 0.5) / 0.5
            next_interval = int(self._base_interval * (1.0 + 3.0 * ratio * ratio))
        else:
            next_interval = self._base_interval
        self._display = self._rng.choice(self._ticker)
        self.update()
        self._timer.start(next_interval)

    def _finish(self):
        self._stop_timer()
        self._running = False
        self._display = ""
        self.update()
        self.finished.emit(list(self._results))

    def _stop_timer(self):
        if self._timer.isActive():
            self._timer.stop()

    def hideEvent(self, event):
        # 窗口最小化/隐藏时别让动画继续烧 CPU
        self._stop_timer()
        super(RollView, self).hideEvent(event)

    # ------------------------------------------------------------------ 绘制
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = theme.cut_path(rect, 18, ("tl", "br"))
        # 只填充不描边：1px 描边在 125%/150% 缩放和 45° 切角上会被抗锯齿糊成
        # 一条发暗的斜线，看起来像"黑边"。卡片与背景本身就是两种浅色，够区分了。
        painter.fillPath(path, theme.color("card"))

        inner = rect.adjusted(24, 20, -24, -20)
        if self._running and self._display:
            self._draw_single(painter, inner, self._display, ROLLING_HINT)
        elif self._results:
            self._draw_results(painter, inner)
        else:
            self._draw_idle(painter, inner)

        if self._note:
            painter.setPen(theme.color("warn"))
            note_rect = QRectF(rect.left() + 24, rect.bottom() - 30, rect.width() - 48, 22)
            self._draw_centered(painter, note_rect, self._note, max_size=13, bold=False)

    def _draw_idle(self, painter, rect):
        painter.setPen(theme.color("faint"))
        self._draw_centered(painter, rect, self._hint, max_size=26, bold=False)

    def _draw_single(self, painter, rect, text, caption):
        body = rect.adjusted(0, 0, 0, -28)
        painter.setPen(theme.color("ink"))
        self._draw_centered(painter, body, text, max_size=110, bold=True)

        painter.setPen(theme.color("faint"))
        caption_rect = QRectF(rect.left(), rect.bottom() - 26, rect.width(), 24)
        self._draw_centered(painter, caption_rect, caption, max_size=14, bold=False)

    def _draw_results(self, painter, rect):
        students = [student for student in self._results if getattr(student, "name", "")]
        count = len(students)
        if count == 0:
            self._draw_idle(painter, rect)
            return

        if count == 1:
            self._draw_single(painter, rect, students[0].name, "")
            return

        columns = 2 if count <= 4 else (3 if count <= 9 else 4)
        rows = int(math.ceil(float(count) / columns))
        gap = 10.0
        cell_w = (rect.width() - gap * (columns - 1)) / columns
        cell_h = (rect.height() - gap * (rows - 1)) / rows
        max_size = max(18, int(cell_h * 0.45))

        for index, student in enumerate(students):
            row = index // columns
            column = index % columns
            cell = QRectF(
                rect.left() + column * (cell_w + gap),
                rect.top() + row * (cell_h + gap),
                cell_w,
                cell_h,
            )
            cell_path = theme.cut_path(cell, 10, ("tl", "br"))
            painter.fillPath(cell_path, theme.color("accent_soft"))
            painter.setPen(theme.color("ink"))
            self._draw_centered(painter, cell.adjusted(8, 6, -8, -6), student.name,
                                max_size=max_size, bold=True)

    # ------------------------------------------------------------------ 工具
    def _draw_centered(self, painter, rect, text, max_size=48, bold=True):
        """按可用空间自动缩字号，保证长名字也不被截断。"""
        if not text or rect.width() <= 0 or rect.height() <= 0:
            return

        size = max(10, int(max_size))
        while size > 9:
            font = QFont(theme.FONT_FAMILY)
            font.setPointSize(size)
            font.setBold(bold)
            metrics = QFontMetrics(font)
            bounds = metrics.boundingRect(text)
            if bounds.width() <= rect.width() and bounds.height() <= rect.height():
                break
            size -= 2

        font = QFont(theme.FONT_FAMILY)
        font.setPointSize(max(9, size))
        font.setBold(bold)
        painter.setFont(font)
        painter.drawText(rect, Qt.AlignCenter, text)


__all__ = ["RollView", "IDLE_HINT", "ROLLING_HINT"]
