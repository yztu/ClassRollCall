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


def _bind():
    """统一声明 Win32 签名。

    不声明会踩两个坑：GetCurrentProcess() 返回伪句柄 -1，ctypes 默认按 int 处理，
    64 位下高 32 位丢失，OpenProcessToken 直接拿到无效句柄（错误 6）。
    """
    kernel32 = ctypes.windll.kernel32
    advapi = ctypes.windll.advapi32

    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.SetLastError.argtypes = [wintypes.DWORD]
    kernel32.GetLastError.restype = wintypes.DWORD

    advapi.LookupPrivilegeValueW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        ctypes.POINTER(LUID),
    ]
    advapi.LookupPrivilegeValueW.restype = wintypes.BOOL
    advapi.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    advapi.OpenProcessToken.restype = wintypes.BOOL
    advapi.AdjustTokenPrivileges.argtypes = [
        wintypes.HANDLE,
        wintypes.BOOL,
        ctypes.POINTER(TOKEN_PRIVILEGES),
        wintypes.DWORD,
        ctypes.POINTER(TOKEN_PRIVILEGES),
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.AdjustTokenPrivileges.restype = wintypes.BOOL
    return kernel32, advapi


def is_admin():
    # type: () -> bool
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


ERROR_SUCCESS = 0
ERROR_NOT_ALL_ASSIGNED = 1300
ERROR_PRIVILEGE_NOT_HELD = 1314

_last_denied = {"name": "", "code": 0}


def last_error_detail():
    # type: () -> str
    """最近一次开特权失败的说明，直接拼进给老师看的结果里。"""
    data = _last_denied
    if not data.get("name"):
        return ""
    return "%s 失败（Windows 错误 %d）" % (data["name"], data["code"])


def _enable(name):
    # type: (str) -> bool
    """打开单个特权。失败返回 False（比如普通权限下改时间）。"""
    kernel32, advapi = _bind()
    _last_denied["name"] = ""
    _last_denied["code"] = 0

    luid = LUID()
    if not advapi.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
        _last_denied["name"] = name
        _last_denied["code"] = kernel32.GetLastError()
        return False

    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(
        kernel32.GetCurrentProcess(),
        TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY,
        ctypes.byref(token),
    ):
        _last_denied["name"] = name
        _last_denied["code"] = kernel32.GetLastError()
        return False

    try:
        privileges = TOKEN_PRIVILEGES()
        privileges.PrivilegeCount = 1
        privileges.Privileges[0].Luid = luid
        privileges.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED

        # 关键：先把 last error 清零。AdjustTokenPrivileges 成功时不会重置它，
        # 不先清零就会读到之前遗留的 1300/1314，把成功当失败。
        kernel32.SetLastError(ERROR_SUCCESS)
        result = advapi.AdjustTokenPrivileges(
            token, False, ctypes.byref(privileges), 0, None, None
        )
        code = kernel32.GetLastError()
        if not result or code not in (ERROR_SUCCESS,):
            _last_denied["name"] = name
            _last_denied["code"] = code or 5
            return False
        return True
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
