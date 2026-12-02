# -*- coding: utf-8 -*-
"""阶段 6（百宝箱）自检：权限、时间换算、提权任务协议、窗口构建。

提权本身不能在自检里点（会弹 UAC），所以只验证"不弹窗也能验证的部分"：
任务协议、结果文件格式、命令行拼装、界面能建起来。
"""
import datetime
import io
import json
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

PASSED = []
FAILED = []


def check(label, condition, detail=""):
    if condition:
        PASSED.append(label)
        print("  通过  %s" % label)
    else:
        FAILED.append((label, detail))
        print("  失败  %s  %s" % (label, detail))


def section(title):
    print("")
    print("【%s】" % title)


def main():
    from app import util, version
    from app.models import ClassRoom, Progress, Student
    from app.win32 import mem, privilege, systime

    section("1. 权限判定")
    admin = privilege.is_admin()
    check("is_admin 返回布尔值", isinstance(admin, bool), repr(admin))
    allowed, text = privilege.require_admin()
    check("require_admin 返回 (bool, 文案)", isinstance(allowed, bool) and isinstance(text, str))
    check("说明文案不为空", len(text) > 4, text)

    check(
        "特权开关机制可用（SeChangeNotifyPrivilege 普通进程也能拿）",
        privilege._enable("SeChangeNotifyPrivilege") is True,
        privilege.last_error_detail(),
    )
    if not admin:
        check("非管理员开 SeDebug 会失败", privilege._enable("SeDebugPrivilege") is False)
        check(
            "失败时能给出 Windows 错误码",
            "错误" in privilege.last_error_detail(),
            privilege.last_error_detail(),
        )

    section("2. SYSTEMTIME 换算")
    naive = datetime.datetime(2026, 12, 2, 9, 50, 0, 123000)
    value = systime.to_systemtime(naive)
    check("年份/月/日正确", (value.wYear, value.wMonth, value.wDay) == (2026, 12, 2))
    check("时分秒正确", (value.wHour, value.wMinute, value.wSecond) == (9, 50, 0))
    check("毫秒正确", value.wMilliseconds == 123, value.wMilliseconds)
    check("星期：2026-12-02 是周三(3)", value.wDayOfWeek == 3, value.wDayOfWeek)

    aware = datetime.datetime(
        2026, 12, 2, 17, 50, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=8))
    )
    converted = systime.to_systemtime(aware)
    check("带时区的时间换算成 UTC 9:50", converted.wHour == 9, converted.wHour)

    section("3. 内存接口")
    status = mem.memory_status()
    check("memory_status 有总量", status.get("total", 0) > 0, status.get("total"))
    check("memory_status 有可用量", status.get("available", 0) > 0)
    own = mem.own_memory_mb()
    check("own_memory_mb 合理", 1.0 < own < 4096.0, own)
    check("自身 EmptyWorkingSet 调用不抛异常", mem.empty_working_set() in (True, False))

    section("4. 提权任务协议（结果文件）")
    from tools import elevated_ops

    result_dir = os.path.join(ROOT, "ClassData", "_selftest_elevated")
    util.safe_makedirs(result_dir)
    unknown_file = os.path.join(result_dir, "unknown.json")
    code = elevated_ops.run("bogus", unknown_file)
    check("未知任务返回非 0", code != 0, code)
    with io.open(unknown_file, encoding="utf-8") as handle:
        payload = json.load(handle)
    check("结果文件是 JSON 且 task 正确", payload.get("task") == "bogus")
    check("未知任务 ok=False", payload.get("ok") is False)
    check("结果带 UTC 时间戳", str(payload.get("at", "")).endswith("Z"), payload.get("at"))
    check("结果带版本号", payload.get("version") == version.VERSION)

    mem_file = os.path.join(result_dir, "mem.json")
    code = elevated_ops.run("mem", mem_file)
    with io.open(mem_file, encoding="utf-8") as handle:
        mem_payload = json.load(handle)
    if admin:
        check("管理员下 mem 任务成功", mem_payload.get("ok") is True, mem_payload.get("message"))
        check("mem 结果含 released 计数", "released" in mem_payload)
    else:
        check("非管理员时 mem 任务优雅失败", mem_payload.get("ok") is False)
        check("失败原因说明权限", "SeDebugPrivilege" in str(mem_payload.get("message")) or
              "权限" in str(mem_payload.get("message")), mem_payload.get("message"))

    section("5. 提权命令行拼装")
    from app.ui.toolbox import _launch_command

    exe, params, workdir = _launch_command("mem", "C:/x/result.json")
    check("可执行文件非空", bool(exe), exe)
    check("参数包含 --elevated mem", "--elevated mem" in params, params)
    check("参数包含 --result-file", "--result-file" in params, params)
    check("工作目录存在", os.path.isdir(workdir), workdir)

    section("6. 百宝箱窗口")
    try:
        from PyQt5.QtWidgets import QApplication

        from app.ui import theme
        from app.ui.toolbox import Toolbox

        app = QApplication.instance() or QApplication(sys.argv[:1])
        theme.apply_theme(app)
        room = ClassRoom(cid="toolbox-check", name="百宝箱测试班")
        room.students = [Student(name="测试同学甲")]
        progress = Progress(cid=room.cid, date=util.local_date())
        data_dir = os.path.join(ROOT, "ClassData", "_selftest_toolbox")
        util.safe_makedirs(data_dir)
        box = Toolbox(room, progress, data_dir)
        check("窗口标题是“百宝箱”", box.windowTitle() == "百宝箱", box.windowTitle())
        check("构造不弹窗、状态栏为空", box.status.text() == "", box.status.text())
        check("时钟文案可读", len(box._clock_text()) == 19, box._clock_text())
        box.close()
        check("关闭后轮询定时器已停", box._poll_timer is None)
    except Exception as error:
        check("百宝箱窗口构建", False, "%s: %s" % (type(error).__name__, error))
        traceback.print_exc()

    print("")
    print("通过 %d 项，失败 %d 项。" % (len(PASSED), len(FAILED)))
    for label, detail in FAILED:
        print("  失败项：%s  %s" % (label, detail))
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
