# -*- coding: utf-8 -*-
"""后台小任务：用 QThread 跑阻塞操作，绝不卡住界面。

目前只有两件事会走这里：
- 启动时的 NTP 软校时（UDP 可能要等几百毫秒到几秒）
- 退出前的日志清理

约定：任务函数在子线程执行，结果通过信号回到主线程（Qt 的信号跨线程会自动排队），
所以回调里可以直接改界面。
"""
from PyQt5.QtCore import QThread, pyqtSignal


class Task(QThread):
    """把任意无参函数丢到后台线程跑。"""

    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, func, parent=None):
        super(Task, self).__init__(parent)
        self._func = func

    def run(self):
        try:
            result = self._func()
        except Exception as error:  # 后台出错不能把整个程序带崩
            self.failed.emit("%s: %s" % (error.__class__.__name__, error))
            return
        self.done.emit(result)


def run_in_background(func, on_done=None, on_failed=None, parent=None):
    """启动一个后台任务并持有引用，防止 QThread 被 GC 提前销毁。

    返回 Task 对象；调用方一般不用管它，需要串行等待时再 join。
    """
    task = Task(func, parent)
    if on_done is not None:
        task.done.connect(on_done)
    if on_failed is not None:
        task.failed.connect(on_failed)
    # 挂到 parent 上，父对象析构时会一起回收
    if parent is not None and not hasattr(parent, "_bg_tasks"):
        parent._bg_tasks = []
    if parent is not None:
        parent._bg_tasks.append(task)
        task.finished.connect(lambda: _forget(parent, task))
    task.start()
    return task


def _forget(parent, task):
    tasks = getattr(parent, "_bg_tasks", None)
    if tasks and task in tasks:
        try:
            tasks.remove(task)
        except ValueError:
            pass


def wait_all(parent, timeout_ms=3000):
    """退出时等后台任务收尾，避免进程退出时线程还在跑。"""
    for task in list(getattr(parent, "_bg_tasks", [])):
        if task.isRunning():
            task.wait(timeout_ms)
