# -*- coding: utf-8 -*-
"""内存相关：读物理内存总量、以及只对自己进程瘦身。

注意：EmptyWorkingSet 对"自己"调用是安全的（就是把自己暂时不用的页刷到页面文件），
对别人的进程批量调用容易触发安全软件误报，所以只在百宝箱里、用户明确点了才做，
并且放在 tools/elevated_ops.py 里单独实现。
"""
import ctypes
from ctypes import wintypes

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_QUOTA = 0x0100

GB = 1024 * 1024 * 1024


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def memory_status():
    # type: () -> dict
    """总量/可用量（字节）。失败时返回 0，调用方按"未知"处理。"""
    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    except (AttributeError, OSError):
        ok = 0
    if not ok:
        return {"total": 0, "available": 0, "percent": 0}
    return {
        "total": int(status.ullTotalPhys),
        "available": int(status.ullAvailPhys),
        "percent": int(status.dwMemoryLoad),
    }


def installed_memory():
    # type: () -> int
    """主板上的物理内存容量（KB 转字节）。比"可用量"稳定，不会被缓存影响。"""
    value = ctypes.c_ulonglong(0)
    try:
        ok = ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(value))
    except (AttributeError, OSError):
        ok = 0
    if not ok:
        return 0
    return int(value.value) * 1024


def empty_working_set(pid=None):
    # type: (int) -> bool
    """把自己（或指定进程）的工作集清空。返回是否成功。

    Win7 上没有 PROCESS_QUERY_LIMITED_INFORMATION 之外的花哨权限需求，
    保持最小权限：SET_QUOTA + QUERY_LIMITED_INFORMATION。
    """
    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.argtypes = [wintypes.HANDLE]
    psapi.EmptyWorkingSet.restype = wintypes.BOOL
    if pid is None:
        pid = kernel32.GetCurrentProcessId()
    handle = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    try:
        return bool(psapi.EmptyWorkingSet(handle))
    finally:
        kernel32.CloseHandle(handle)


def own_memory_mb():
    # type: () -> float
    """自己进程当前工作集（MB），用于日志里看瘦身效果。"""
    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
    kernel32 = ctypes.windll.kernel32
    # 必须显式声明参数类型：GetCurrentProcess() 返回的是伪句柄 (-1)，
    # 不声明 argtypes 时 ctypes 会按 int 截断，GetProcessMemoryInfo 直接失败返回 0。
    psapi = ctypes.WinDLL("psapi")
    psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
        ctypes.c_ulong,
    ]
    psapi.GetProcessMemoryInfo.restype = ctypes.c_int
    handle = kernel32.GetCurrentProcess()
    ok = psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb)
    if not ok:
        return 0.0
    return round(counters.WorkingSetSize / float(1024 * 1024), 1)


def needs_light_render():
    # type: () -> dict
    """内存偏小的判定：总内存 <= 4.1GB 或可用 <= 2.0GB。"""
    status = memory_status()
    total = status.get("total") or installed_memory()
    available = status.get("available") or 0
    reasons = []
    if total and total <= int(4.1 * GB):
        reasons.append("总内存只有 %.1fGB" % (total / float(GB)))
    if available and available <= int(2.0 * GB):
        reasons.append("当前可用内存只有 %.1fGB" % (available / float(GB)))
    return {"light": bool(reasons), "reason": "；".join(reasons), "status": status}
