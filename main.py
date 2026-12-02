# -*- coding: utf-8 -*-
"""智能班级点名器 —— 进程入口。

本文件只负责四件事，业务逻辑一律下沉到 app/：
  1. 解析命令行（自检 / 提权子任务）
  2. 在创建 QApplication 之前设定高 DPI 策略
  3. 单实例互斥
  4. 拉起主窗口

兼容性约束：需同时运行在 Python 3.8.10（32 位云端打包）与更高版本（本地调试），
因此禁止使用 3.9+ 语法（dict 合并运算符、内建泛型 list[str]、str.removeprefix 等）。
"""
import argparse
import ctypes
import json
import os
import struct
import sys

from app import paths, version


def _parse_args(argv):
    parser = argparse.ArgumentParser(
        prog=version.APP_ID, add_help=False, allow_abbrev=False
    )
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--selftest-report", dest="selftest_report", default=None)
    parser.add_argument("--elevated", choices=("mem", "time"), default=None)
    parser.add_argument("--result-file", dest="result_file", default=None)
    known, _unknown = parser.parse_known_args(argv)
    return known


def _message_box(text, title=None, icon=0x10):
    """无 Qt 兜底提示：Qt 加载失败时也要能把原因告诉用户。"""
    try:
        ctypes.windll.user32.MessageBoxW(
            None, str(text), str(title or version.APP_NAME), icon
        )
    except Exception:
        pass


def _run_selftest(report_path):
    checks = []

    def run(name, func):
        try:
            detail = func()
            checks.append({"name": name, "ok": True, "detail": str(detail)})
        except Exception as exc:
            checks.append({
                "name": name,
                "ok": False,
                "detail": "%s: %s" % (type(exc).__name__, exc),
            })

    def _python():
        return "%s (%d 位)" % (sys.version.split()[0], struct.calcsize("P") * 8)

    def _qt():
        from PyQt5.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
        return "Qt %s / PyQt %s" % (QT_VERSION_STR, PYQT_VERSION_STR)

    def _exe_dir():
        path = paths.exe_dir()
        if not os.path.isdir(path):
            raise RuntimeError("目录不存在: %s" % path)
        return path

    def _data_dir():
        path = paths.ensure_dir(paths.default_data_dir())
        probe = os.path.join(path, ".write_probe")
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        return path

    def _resources():
        return paths.resource_dir()

    run("python", _python)
    run("qt", _qt)
    run("exe_dir", _exe_dir)
    run("data_dir_writable", _data_dir)
    run("resource_dir", _resources)

    passed = all(item["ok"] for item in checks)
    report = {
        "app": version.APP_NAME,
        "version": version.VERSION,
        "frozen": paths.FROZEN,
        "passed": passed,
        "checks": checks,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if report_path:
        try:
            with open(report_path, "w", encoding="utf-8") as handle:
                handle.write(text)
        except Exception:
            return 2
    else:
        print(text)
    return 0 if passed else 1


def _acquire_instance():
    from PyQt5.QtCore import QSharedMemory

    memory = QSharedMemory(version.APP_ID + ".instance")
    if not memory.create(1):
        return None
    return memory


def _run_app():
    try:
        from PyQt5.QtCore import Qt
        from PyQt5.QtWidgets import QApplication
    except Exception as exc:
        _message_box(
            "启动失败：无法加载 PyQt5 / Qt 运行库。\n\n"
            "常见原因：\n"
            "1. 系统缺少 Visual C++ 2015-2022 运行库或 UCRT（Win7 需先装 KB2999226）\n"
            "2. 杀毒软件拦截了 Qt5Core.dll\n\n"
            "原始错误：%s" % exc
        )
        return 3

    # 必须在 QApplication 实例化之前设置，否则 150% 缩放的屏幕会模糊、控件错位
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setApplicationName(version.APP_NAME)
    app.setApplicationVersion(version.VERSION)
    app.setOrganizationName(version.APP_ID)

    lock = _acquire_instance()
    if lock is None:
        _message_box("点名器已经在运行了，请切换到已打开的窗口。", icon=0x40)
        return 0
    # 必须持有引用，否则对象被回收后互斥信号量随之释放，单实例保护失效
    app.instance_lock = lock

    from app.ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    return app.exec_()


def main(argv=None):
    args = _parse_args(sys.argv[1:] if argv is None else argv)

    if args.elevated:
        from tools import elevated_ops

        return elevated_ops.run(args.elevated, args.result_file)

    if args.selftest:
        return _run_selftest(args.selftest_report)

    return _run_app()


if __name__ == "__main__":
    sys.exit(main())
