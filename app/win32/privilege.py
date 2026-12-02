# -*- coding: utf-8 -*-
"""权限相关：是否管理员、以及给当前进程打开某些特权。

都是标准的 AdjustTokenPrivileges 流程，没有注册表写入，也不改任何系统设置。
"""
import ctypes
from ctypes import wintypes

TOKEN_ADJUST_PRIVILEGES = 0x0020
TOKEN_QUERY = 0x0008
SE_PRIVILEGE_ENABLED = 0x00000002

SE_SYSTEMTIME_NAME = "SeSystemtimePrivilege"      # 改系统时间
SE_DEBUG_NAME = "SeDebugPrivilege"                # 操作其它进程
SE_SHUTDOWN_NAME = "SeShutdownPrivilege"          # 预留
SE_INCREASE_QUOTA_NAME = "SeIncreaseQuotaPrivilege"


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]


class TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Privileges", LUID_AND_ATTRIBUTES * 1)]


def is_admin():
    # type: () -> bool
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _enable(name):
    # type: (str) -> bool
    """打开单个特权。失败返回 False（比如普通权限下改时间）。"""
    advapi = ctypes.windll.advapi32
    kernel32 = ctypes.windll.kernel32

    luid = LUID()
    if not advapi.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
        return False

    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(
        kernel32.GetCurrentProcess(),
        TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
        ctypes.byref(token),
    ):
        return False

    try:
        privileges = TOKEN_PRIVILEGES()
        privileges.PrivilegeCount = 1
        privileges.Privileges[0].Luid = luid
        privileges.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
        result = advapi.AdjustTokenPrivileges(
            token, False, ctypes.byref(privileges), 0, None, None
        )
        if not result:
            return False
        # AdjustTokenPrivileges 即使成功也可能"部分成功"，必须再看 GetLastError
        return kernel32.GetLastError() == 0
    finally:
        kernel32.CloseHandle(token)


def enable_system_time():
    # type: () -> bool
    """改系统时间前必须调用，否则 SetSystemTime 会以 ERROR_PRIVILEGE_NOT_HELD 失败。"""
    return _enable(SE_SYSTEMTIME_NAME)


def enable_debug():
    # type: () -> bool
    """遍历其它进程时需要；全局释放内存功能用。"""
    return _enable(SE_DEBUG_NAME)


def require_admin():
    # type: () -> tuple
    """返回 (是否管理员, 说明)。说明给界面直接用。"""
    if is_admin():
        return True, "当前已是管理员权限。"
    return False, "这个操作需要管理员权限，点“继续”会弹出系统授权窗口。"
