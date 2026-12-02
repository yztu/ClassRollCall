# -*- coding: utf-8 -*-
"""Aero 合成检测：只有 Win7 需要它。

Win7 关掉 Aero（切到基本主题）后，窗口合成全部走 CPU，
这时再叠动画会明显卡顿；Win8 以后合成是系统级的，不再有这个问题。
"""
import ctypes
import sys


def windows_version():
    # type: () -> tuple
    """(major, minor) —— 只用 sys.getwindowsversion()，不碰注册表。"""
    try:
        info = sys.getwindowsversion()
    except AttributeError:
        return (0, 0)
    return (int(info.major), int(info.minor))


def is_windows_7():
    # type: () -> bool
    return windows_version() == (6, 1)


def composition_enabled():
    # type: () -> bool
    """桌面窗口管理器（DWM）是否在合成。Win7 上等于"Aero 是否开着"。"""
    try:
        enabled = ctypes.c_int(0)
        result = ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))
        if result != 0:
            return False
        return bool(enabled.value)
    except (AttributeError, OSError):
        # 老系统没有 dwmapi 或者调用失败：当作"没开"
        return False


def needs_light_render():
    # type: () -> dict
    if not is_windows_7():
        return {"light": False, "reason": ""}
    if composition_enabled():
        return {"light": False, "reason": ""}
    return {"light": True, "reason": "Windows 7 没有开启 Aero 透明效果"}
