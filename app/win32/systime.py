# -*- coding: utf-8 -*-
"""系统时间：SetSystemTime 直接吃 UTC，所以传入前必须先换算成 UTC。

注意：调用前必须在同一进程里 enable_system_time()，否则会失败。
"""
import ctypes
from ctypes import wintypes

from app.win32 import privilege


class SYSTEMTIME(ctypes.Structure):
    _fields_ = [
        ("wYear", wintypes.WORD),
        ("wMonth", wintypes.WORD),
        ("wDayOfWeek", wintypes.WORD),
        ("wDay", wintypes.WORD),
        ("wHour", wintypes.WORD),
        ("wMinute", wintypes.WORD),
        ("wSecond", wintypes.WORD),
        ("wMilliseconds", wintypes.WORD),
    ]


def to_systemtime(moment):
    # type: (object) -> SYSTEMTIME
    """把带时区的 datetime 转成 SYSTEMTIME。

    这里刻意**不做本地时间换算**：SetSystemTime 期望的就是 UTC，
    所以调用方应当传 utc_now() 一类的结果；如果传了带时区的本地时间，
    先 astimezone(utc) 再拆字段。
    """
    import datetime

    if moment.tzinfo is not None:
        moment = moment.astimezone(datetime.timezone.utc)
    value = SYSTEMTIME()
    value.wYear = moment.year
    value.wMonth = moment.month
    value.wDayOfWeek = moment.isoweekday() % 7  # 0=周日，与 Win32 一致
    value.wDay = moment.day
    value.wHour = moment.hour
    value.wMinute = moment.minute
    value.wSecond = moment.second
    value.wMilliseconds = moment.microsecond // 1000
    return value


def set_utc(moment):
    # type: (object) -> tuple
    """设置系统时间。返回 (成功?, 说明)。"""
    if not privilege.enable_system_time():
        return False, "没能获得改时间的权限（需要管理员）。"
    value = to_systemtime(moment)
    if ctypes.windll.kernel32.SetSystemTime(ctypes.byref(value)):
        return True, "系统时间已按标准 UTC 校准。"
    code = ctypes.windll.kernel32.GetLastError()
    if code == 5:
        return False, "系统拒绝修改时间（错误 5：权限不足）。"
    return False, "修改系统时间失败（错误 %d）。" % code


def current_utc_text():
    # type: () -> str
    """给界面/日志用的当前 UTC 文案。"""
    from app import util

    return util.utc_iso()
