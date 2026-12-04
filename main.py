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
import io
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

    def _crypto():
        from app import crypto

        payload = "张三,李四,王五".encode("utf-8")
        blob = crypto.encrypt(payload)
        if crypto.decrypt(blob) != payload:
            raise RuntimeError("加解密结果不一致")
        tampered = bytearray(blob)
        tampered[-1] ^= 0x01
        try:
            crypto.decrypt(bytes(tampered))
        except crypto.CryptoError:
            return "往返一致，篡改可检出（%d 字节）" % len(blob)
        raise RuntimeError("篡改后仍能解密，认证失效")

    def _store():
        import shutil

        from app.models import Student
        from app.store import Store

        # 不用系统临时目录：便携程序可能跑在只读/受限环境里，
        # 而数据目录本来就是唯一保证可写的位置。
        root = os.path.join(paths.default_data_dir(), "_selftest_store")
        shutil.rmtree(root, ignore_errors=True)
        try:
            store = Store(root)
            room = store.create_class("自检班", [Student(name="张三"), Student(name="李四")])
            if len(store.list_classes()) != 1:
                raise RuntimeError("班级索引数量不对")
            loaded = store.load_class(room.cid)
            if len(loaded.students) != 2:
                raise RuntimeError("学生数量不一致")
            progress = store.load_progress(room.cid)
            progress.mark_drawn(loaded.students[0].sid)
            store.save_progress(progress)
            if len(store.load_progress(room.cid).drawn) != 1:
                raise RuntimeError("进度未持久化")
            store.delete_class(room.cid)
            if store.list_classes():
                raise RuntimeError("删除后索引仍有记录")
            return "建/存/读/进度/删 均正常"
        finally:
            shutil.rmtree(root, ignore_errors=True)

    def _importer():
        from app import importer

        result = importer.import_text("姓名\n1. 张三\n张 三\n李四")
        if result.names != ["张三", "李四"]:
            raise RuntimeError("清洗结果异常: %s" % result.names)
        students = importer.build_students(result.names)
        sids = [student.sid for student in students]
        if len(set(sids)) != len(sids) or not all(sids):
            raise RuntimeError("学生 sid 没有唯一生成: %s" % sids)
        return "清洗/去重正常（%d 人）" % len(result.names)

    def _progress():
        from app import exporter, util
        from app.models import ClassRoom, Progress, Student, default_settings

        progress = Progress(cid="selftest", date=util.local_date())
        progress.mark_drawn("a")
        progress.mark_drawn("a")
        progress.mark_drawn("b")
        if progress.draw_counts() != {"a": 2, "b": 1}:
            raise RuntimeError("流水统计异常: %s" % progress.draw_counts())
        restored = Progress.from_dict(progress.to_dict())
        if restored.history != progress.history:
            raise RuntimeError("流水往返序列化失败")
        room = ClassRoom(
            cid="selftest",
            name="自检班",
            students=[Student(sid="a", name="甲一"), Student(sid="b", name="乙二")],
            settings=default_settings(),
        )
        rows = exporter.collect_rows(room, [progress])
        if len(rows) != 2 or str(rows[0][2]) != "2":
            raise RuntimeError("统计行异常: %s" % rows)
        text = exporter.build_csv(rows)
        if "姓名" not in text or "甲一" not in text:
            raise RuntimeError("CSV 内容异常")
        return "流水/冷却数据/统计导出正常"

    def _engine():
        from app.engine import Engine
        from app.models import ClassRoom, Progress, Student, default_settings

        room = ClassRoom(cid="selftest", name="自检班", students=[], settings=default_settings())
        room.students = [Student(name="甲一"), Student(name="乙二"), Student(name="丙三")]
        result = Engine().draw(room, Progress(cid=room.cid), count=1)
        if not result.ok or len(result.picked) != 1:
            raise RuntimeError("抽取失败: %s" % (result.message or result.reason))
        empty = ClassRoom(cid="empty", name="空班", students=[], settings=default_settings())
        if Engine().draw(empty, Progress(cid="empty")).reason != "pool_empty":
            raise RuntimeError("空池未正确识别")
        return "抽取与空池提示正常"

    def _environment():
        from app import perf

        report = perf.detect(refresh=True)
        if "fps" not in report or "light" not in report:
            raise RuntimeError("探测结果字段不全: %s" % report)
        weak = [name for name in ("Intel(R) HD Graphics 3000", "NVIDIA GeForce GT 710")]
        strong = [name for name in ("Intel(R) UHD Graphics 630", "AMD Radeon HD 7850")]
        from app.win32 import gpu

        for name in weak:
            if not gpu.is_weak_adapter(name):
                raise RuntimeError("老显卡未识别: %s" % name)
        for name in strong:
            if gpu.is_weak_adapter(name):
                raise RuntimeError("新显卡被误判: %s" % name)
        return "fps=%s light=%s 显卡=%s" % (
            report.get("fps"),
            report.get("light"),
            ",".join(report.get("gpu") or []) or "未知",
        )

    def _logging():
        import shutil

        from app import logging_setup, util

        root = os.path.join(paths.default_data_dir(), "_selftest_logs")
        shutil.rmtree(root, ignore_errors=True)
        util.set_clock_offset(0.0)
        logger = logging_setup.setup(root, echo=False)
        logger.info("自检写入", count=1)
        directory = os.path.join(root, "logs")
        names = [name for name in os.listdir(directory) if name.endswith(".log")]
        if not names:
            raise RuntimeError("没有生成日志文件")
        content = io.open(os.path.join(directory, names[0]), encoding="utf-8").read()
        if not content.rstrip().endswith("count=1"):
            raise RuntimeError("日志内容不完整: %s" % content.strip())
        if not content.startswith("20"):
            raise RuntimeError("日志时间戳格式不对: %s" % content[:40])
        return "日志按天落盘，UTC 时间戳正常"

    run("python", _python)
    run("qt", _qt)
    run("exe_dir", _exe_dir)
    run("data_dir_writable", _data_dir)
    run("resource_dir", _resources)
    run("crypto", _crypto)
    run("store", _store)
    run("importer", _importer)
    run("progress", _progress)
    run("engine", _engine)
    run("environment", _environment)
    run("logging", _logging)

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
    QApplication.setAttribute(Qt.AA_DisableWindowContextHelpButton, True)

    app = QApplication(sys.argv)
    app.setApplicationName(version.APP_NAME)
    app.setApplicationVersion(version.VERSION)
    app.setOrganizationName(version.APP_ID)
    from PyQt5.QtGui import QIcon

    icon_path = paths.resource_dir("assets", "app.ico")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    lock = _acquire_instance()
    if lock is None:
        _message_box("点名器已经在运行了，请切换到已打开的窗口。", icon=0x40)
        return 0
    # 必须持有引用，否则对象被回收后互斥信号量随之释放，单实例保护失效
    app.instance_lock = lock

    from app import logging_setup, perf
    from app.ui import theme

    # 界面只有一套（性能型）：取消画质模式后不再有模式切换，
    # 现在只剩"圆角 / 切角"这一种外观偏好。
    corner = theme.CORNER_ROUND
    settings = {}
    data_dir = paths.default_data_dir()
    try:
        from app import config

        data_dir = config.resolve_data_dir().get("path") or paths.default_data_dir()
        settings = config.load_settings(data_dir) or {}
        # 视觉语言：默认圆角（柔和、老师反馈更耐看），切角风格随时可以切回来
        corner = settings.get("corner_style") or theme.CORNER_ROUND
    except Exception:
        pass
    theme.set_corner_style(corner)
    theme.apply_theme(app)

    # 日志与数据目录：日志时间戳用校准后的 UTC，见 app/logging_setup.py
    log = logging_setup.setup(data_dir, echo=False)
    log.info(
        "应用启动",
        version=version.VERSION,
        frozen=int(paths.FROZEN),
        data_dir=data_dir,
        clock_sync="pending" if settings.get("auto_ntp", True) else "false",
    )

    # 环境探测只在启动时做一次：弱显卡/小内存机器把动画帧率压到 30
    try:
        report = perf.detect()
        log.info(
            "环境探测",
            light=int(report.get("light")),
            fps=report.get("fps"),
            memory_total_mb=report.get("memory_total_mb"),
            memory_available_mb=report.get("memory_available_mb"),
            reasons=" / ".join(report.get("reasons") or []) or "无",
        )
    except Exception as error:
        report = {"light": False, "fps": theme.FPS_DEFAULT, "reasons": []}
        log.warning("环境探测失败", error=str(error))

    from app.ui.main_window import MainWindow

    window = MainWindow()
    window.roll.set_fps(report.get("fps") or theme.FPS_DEFAULT)
    window.set_environment_note(report)
    window.show()

    exit_code = app.exec_()
    log.info("应用退出", code=int(exit_code))
    return exit_code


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
