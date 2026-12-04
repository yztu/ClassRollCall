# -*- coding: utf-8 -*-
"""卷序列号读取与可移动磁盘重定位（仅 Win32 使用）。

用途：老师把 ClassData 放在 U 盘里，换电脑后盘符从 E: 变成 F: 时，
通过 locator.json 里记录的 volume_serial + relative_hint 自动找回数据目录。
"""
import ctypes
import os
import sys
from ctypes import wintypes


def _drive_root(path):
    # type: (str) -> str
    drive, _tail = os.path.splitdrive(os.path.abspath(path))
    if not drive:
        return ""
    return drive.rstrip("\\/") + "\\"


def get_volume_serial(path):
    # type: (str) -> str
    """读取路径所在分区的卷序列号（8 位十六进制大写），失败返回空串。"""
    if sys.platform != "win32" or not path:
        return ""
    root = _drive_root(path)
    if not root:
        return ""
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetVolumeInformationW.argtypes = [
            wintypes.LPCWSTR,
            wintypes.LPWSTR,
            wintypes.DWORD,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            wintypes.LPWSTR,
            wintypes.DWORD,
        ]
        kernel32.GetVolumeInformationW.restype = wintypes.BOOL
        serial = wintypes.DWORD(0)
        ok = kernel32.GetVolumeInformationW(
            root, None, 0, ctypes.byref(serial), None, None, None, 0
        )
        if not ok:
            return ""
        return "%08X" % int(serial.value)
    except Exception:
        return ""


def iter_drive_roots():
    """枚举当前系统所有盘符根目录（如 ['C:\\\\', 'D:\\\\']）。"""
    if sys.platform != "win32":
        return []
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.GetLogicalDriveStringsW.argtypes = [wintypes.DWORD, wintypes.LPWSTR]
        kernel32.GetLogicalDriveStringsW.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(256)
        length = kernel32.GetLogicalDriveStringsW(len(buf), buf)
        if not length:
            return []
        raw = buf[:length]
        return [item for item in raw.split("\0") if item]
    except Exception:
        return []


def find_path_by_serial(volume_serial, relative_hint):
    # type: (str, str) -> str
    """按卷序列号和相对路径定位目录；找不到返回空串。"""
    expected = str(volume_serial or "").strip().upper()
    rel = str(relative_hint or "").strip().lstrip("\\/")
    if not expected or not rel:
        return ""
    for root in iter_drive_roots():
        if get_volume_serial(root) == expected:
            candidate = os.path.join(root, rel)
            if os.path.isdir(candidate):
                return os.path.abspath(candidate)
    return ""


__all__ = ["get_volume_serial", "iter_drive_roots", "find_path_by_serial"]
