# -*- coding: utf-8 -*-
"""离屏渲染主界面并截图，用来在没有老师电脑的情况下检查排版。

用法（项目根目录）：
    python tools/dev_ui_shot.py

产物：ClassData/_shots/*.png
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication  # noqa: E402

from app.models import Student  # noqa: E402
from app.store import Store  # noqa: E402
from app.ui import theme  # noqa: E402
from app.ui.admin_panel import AdminPanel  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402

NAMES = [
    "王梓涵", "李昊然", "张雨欣", "刘子轩", "陈思远", "杨嘉怡",
    "赵梓萱", "黄博文", "周欣怡", "吴俊杰", "徐若曦", "孙浩然",
    "马晨曦", "朱一鸣", "胡诗涵", "郭子墨", "何梦琪", "高天宇",
]

SHOT_DIR = os.path.join(ROOT, "ClassData", os.environ.get("UI_SHOT_DIR", "_shots"))
DATA_DIR = os.path.join(ROOT, "ClassData", "_ui_shot")
CORNER = os.environ.get("UI_CORNER", "round")


def prepare_store():
    store = Store(DATA_DIR)
    entries = store.list_classes()
    if entries:
        return store, store.load_class(entries[0]["cid"])
    room = store.create_class("高三(1)班", [Student(name=name) for name in NAMES])
    room.settings["mode"] = "random"
    room.settings["replace"] = True
    room.settings["multi"] = 1
    store.save_class(room)
    return store, room


def shot(window, name):
    app = QApplication.instance()
    app.processEvents()
    path = os.path.join(SHOT_DIR, name)
    window.grab().save(path)
    print("  已保存 %s" % path)


def main():
    if os.path.isdir(SHOT_DIR) is False:
        os.makedirs(SHOT_DIR, exist_ok=True)
    store, room = prepare_store()

    app = QApplication(sys.argv[:1])
    theme.set_corner_style(CORNER)
    theme.apply_theme(app, theme.MODE_PERFORMANCE)

    window = MainWindow(theme.MODE_PERFORMANCE, data_dir=DATA_DIR)
    window.resize(1000, 640)
    window.show()
    app.processEvents()

    # 1. 空闲态
    shot(window, "01_idle.png")

    # 2. 单人结果（模拟已抽完一次）
    first = room.students[0]
    window.roll.set_results([first])
    window.progress.mark_drawn(first.sid)
    window._refresh_status()
    shot(window, "02_single.png")

    # 3. 连抽 4 人
    four = room.students[1:5]
    window.roll.set_results(four)
    shot(window, "03_multi4.png")

    # 4. 人数不满的提示（连抽 8 人，池里只剩 3 人）
    for student in window.room.students[:-3]:
        window.progress.mark_drawn(student.sid)
    window.room.settings["replace"] = False
    window.replace_box.setChecked(False)
    window.multi_box.setCurrentIndex(window.multi_box.findData(8))
    partial = window.engine.draw(window.room, window.progress)
    window.roll.set_results(partial.picked)
    window._show_notice(partial.message, seconds=0)
    window._refresh_status()
    shot(window, "04_partial.png")

    # 5. 空池提示（把所有人都设为已抽）
    # 注意：必须改 window.room / window.progress，因为 MainWindow 初始化时
    # 会自己 load_class 一份新对象，和上面 prepare_store 返回的不是同一个实例。
    for student in window.room.students:
        window.progress.mark_drawn(student.sid)
    window.roll.clear()
    window._refresh_status()
    shot(window, "05_pool_empty.png")

    # 6. 全新空数据目录（老师的"第一次打开"）
    empty_dir = os.path.join(ROOT, "ClassData", "_ui_shot_empty")
    fresh = MainWindow(theme.MODE_PERFORMANCE, data_dir=empty_dir)
    fresh.resize(1000, 640)
    fresh.show()
    shot(fresh, "06_empty.png")
    fresh.close()

    # 7. 后台面板（名单 / 抽选规则 / 统计）
    panel = AdminPanel(window.room, window.progress, window.store)
    panel.resize(760, 600)
    panel.show()
    shot(panel, "07_admin_roster.png")
    panel.tabs.setCurrentIndex(1)
    shot(panel, "08_admin_rules.png")
    panel.tabs.setCurrentIndex(2)
    shot(panel, "09_admin_stats.png")
    panel.close()

    window.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
