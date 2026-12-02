# -*- coding: utf-8 -*-
"""提权子任务入口（百宝箱用）。

设计约束（别改）：
    ShellExecuteW("runas") 拉起的是独立进程，父子之间无法用 stdout 管道通信，
    因此结果统一写入 --result-file 指定的 JSON 文件，由父进程轮询读取。
    另外提权进程只写 ClassData 下的这个 JSON，不碰用户数据文件。

任务：
    mem   遍历非系统进程，尽力调用 EmptyWorkingSet 把它们的工作集交还系统
    time  先用 NTP 算出与标准时间的偏差，再按 UTC 调 SetSystemTime
"""
import ctypes
import json
import os
import sys

from ctypes import wintypes

from app import util, version
from app.win32 import mem, privilege, systime

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_QUOTA = 0x0100
SYSTEM_PIDS = (0, 4)  # Idle 与 System 不可碰


def _payload(task, ok, message, **extra):
    data = {
        "task": task,
        "ok": bool(ok),
        "message": message,
        "app": version.APP_NAME,
        "version": version.VERSION,
        "at": util.utc_iso(),
        "admin": privilege.is_admin(),
    }
    data.update(extra)
    return data


def _write(result_file, data):
    """原子写结果文件；父进程可能正在轮询，不能让它读到半截 JSON。"""
    if not result_file:
        return
    text = json.dumps(data, ensure_ascii=False)
    util.atomic_write_bytes(result_file, text.encode("utf-8"))


def _task_mem():
    # type: () -> dict
    if not privilege.enable_debug():
        return _payload(
            "mem",
            False,
            "没能获得 SeDebugPrivilege，无法操作其它进程。%s"
            % (privilege.last_error_detail() or ""),
            scanned=0,
            released=0,
            freed_mb=0,
        )

    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    # 句柄是 64 位值，不声明签名会被当成 32 位 int 截断（错误 6 就是这么来的）
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.EnumProcesses.argtypes = [
        ctypes.POINTER(wintypes.DWORD),
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    psapi.EnumProcesses.restype = wintypes.BOOL
    psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.restype = wintypes.BOOL

    capacity = 1024
    while True:
        buffer = (wintypes.DWORD * capacity)()
        needed = wintypes.DWORD()
        if not psapi.EnumProcesses(buffer, ctypes.sizeof(buffer), ctypes.byref(needed)):
            return _payload("mem", False, "枚举进程失败。", scanned=0, released=0, freed_mb=0)
        count = needed.value // ctypes.sizeof(wintypes.DWORD)
        if count < capacity:
            break
        capacity *= 2

    own = kernel32.GetCurrentProcessId()
    before = mem.memory_status().get("available", 0)
    scanned = 0
    released = 0
    skipped = 0

    for index in range(count):
        pid = int(buffer[index])
        if pid in SYSTEM_PIDS or pid == own:
            continue
        scanned += 1
        handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_SET_QUOTA, False, pid
        )
        if not handle:
            # 受保护进程、刚退出、权限不够都属于正常情况，静默跳过
            skipped += 1
            continue
        try:
            if psapi.EmptyWorkingSet(handle):
                released += 1
        except Exception:
            skipped += 1
        finally:
            kernel32.CloseHandle(handle)

    after = mem.memory_status().get("available", 0)
    freed_mb = max(0, (after - before)) / (1024.0 * 1024.0)
    message = "已处理 %d 个进程，其中 %d 个释放成功、%d 个跳过；可用内存约增加 %.0f MB。" % (
        scanned,
        released,
        skipped,
        freed_mb,
    )
    return _payload(
        "mem",
        True,
        message,
        scanned=scanned,
        released=released,
        skipped=skipped,
        freed_mb=round(freed_mb, 1),
    )


def _task_time():
    # type: () -> dict
    from app.net import ntp

    offset, error = ntp.best_offset()
    if offset is None:
        return _payload("time", False, "连不上时间服务器：%s" % (error or "未知原因"), offset=None)
    target = util.utc_now()
    import datetime

    corrected = target + datetime.timedelta(seconds=offset)
    ok, message = systime.set_utc(corrected)
    return _payload(
        "time",
        ok,
        message if ok else "%s（未改系统时间）" % message,
        offset=round(offset, 3),
        target=corrected.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


TASKS = {"mem": _task_mem, "time": _task_time}


def run(task, result_file):
    """执行一个提权任务，返回进程退出码。"""
    handler = TASKS.get(task)
    if handler is None:
        _write(result_file, _payload(str(task), False, "未知的提权任务。"))
        return 2
    try:
        data = handler()
    except Exception as exc:  # 提权进程崩溃也要留下原因
        data = _payload(str(task), False, "执行失败：%s: %s" % (type(exc).__name__, exc))
    _write(result_file, data)
    return 0 if data.get("ok") else 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1] if len(sys.argv) > 1 else "", None))
