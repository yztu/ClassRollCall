# -*- coding: utf-8 -*-
"""显卡检测：只用 ctypes 调 EnumDisplayDevicesW。

为什么不用 wmic：新版 Windows 已经移除了它（Win11 22H2 起陆续移除），
老机器上又常常被安全软件拦，干脆直接问 GDI。

判定目标很窄：只用来判断"这台机器是不是渲染很吃力"，比如
没有驱动的基本显示适配器、2010 年前后的 Intel 核显、GT 610/710 这类入门卡。
"""
import ctypes
import re
from ctypes import wintypes
from typing import List, Optional

DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x00000001
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x00000004

# 一张适配器最多这么多设备（现实中极少超过 4 个）
_MAX_ADAPTERS = 16

# Intel 老核显的型号：三位数型号小于 620 的一律算老（HD 2000~530, UHD 600 等），
# 四位数型号是 2010~2014 年的 HD 3000/4000/5000 一代。
_HD_MODEL = re.compile(r"\b(?:HD|UHD)\s+Graphics\s+(\d{3,4})\b", re.IGNORECASE)
# "HD Graphics" 后面不带数字：2009~2010 年的第一代核显
_HD_NO_MODEL = re.compile(r"\b(?:HD|GRAPHICS)\s*$", re.IGNORECASE)
_HD_FAMILY = re.compile(r"\bHD\s+GRAPHICS\s+(FAMILY|P600|P630)\b", re.IGNORECASE)
_GMA = re.compile(r"\b(GMA|950|945|965|3150|3100|3000\b)", re.IGNORECASE)
_SOFTWARE = re.compile(
    r"(microsoft\s+basic|basic\s+display|standard\s+vga|标准\s*vga|基本显示)", re.IGNORECASE
)
# 明确放行的现代核显/独显关键字（不含 UHD/HD 数字型号，那些交给 _HD_MODEL 判）
_MODERN_OK = re.compile(r"(\bIRIS\b|\bARC\b|\bRX\s*\d|\bRTX\b|\bGTX\b|\bQUADRO\b|RADEON\s+PRO)", re.IGNORECASE)
# 裸的 "HD Graphics"（不带型号，且不是 UHD）
_BARE_HD = re.compile(r"(?<!U)\bHD\s+Graphics\b", re.IGNORECASE)
# 入门独显：GT 610 / GT 710 这些是当年最常见的"亮机卡"
_LOW_END_NVIDIA = re.compile(r"\bGT\s*(610|710|730|1030)\b", re.IGNORECASE)


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("DeviceName", wintypes.WCHAR * 32),
        ("DeviceString", wintypes.WCHAR * 128),
        ("StateFlags", wintypes.DWORD),
        ("DeviceID", wintypes.WCHAR * 128),
        ("DeviceKey", wintypes.WCHAR * 128),
    ]


def enumerate_adapters():
    # type: () -> List[dict]
    """返回当前挂在桌面上的显卡（含"基本显示适配器"这种无驱动状态）。"""
    user32 = ctypes.windll.user32
    adapters = []
    for index in range(_MAX_ADAPTERS):
        device = DISPLAY_DEVICEW()
        device.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        ok = user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0)
        if not ok:
            break
        if not (device.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP):
            # 没接显示器的虚拟适配器忽略掉
            continue
        adapters.append(
            {
                "name": (device.DeviceString or "").strip(),
                "device": (device.DeviceName or "").strip(),
                "primary": bool(device.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE),
            }
        )
    return adapters


def is_software_renderer(name):
    # type: (str) -> bool
    """没有显卡驱动时的"基本显示适配器"，DX 全靠 CPU 软渲染。"""
    return bool(_SOFTWARE.search(name or ""))


def is_weak_adapter(name):
    # type: (str) -> bool
    """这台显卡是不是弱到需要压低动画/特效。"""
    text = (name or "").strip()
    if not text:
        return False
    if is_software_renderer(text):
        return True
    if _LOW_END_NVIDIA.search(text):
        return True

    lowered = text.lower()
    match = _HD_MODEL.search(text)
    model_is_old = False
    if match:
        model = match.group(1)
        # HD 3000/4000/5000 是四位数老核显；UHD 三位数小于 620 也偏弱
        model_is_old = (len(model) == 4) or (int(model) < 620)

    # 现代核显/独显：Iris、Arc、RX/RTX/GTX/Quadro 一律放行
    # （型号老不老已经在上面用 _HD_MODEL 判过了，这里不再重复）
    if _MODERN_OK.search(text):
        return False

    if "intel" in lowered:
        if _GMA.search(text):
            return True
        if _HD_FAMILY.search(text):
            return True
        if match:
            return model_is_old
        # 只有裸的 "Intel(R) HD Graphics"（不带型号）是 2009~2010 的第一代核显；
        # "UHD Graphics" 不带数字则是新一代，不能误伤
        if _BARE_HD.search(text):
            return True
        return False

    # 其它厂商（AMD/NVIDIA）默认按能用处理，只有上面列出的亮机卡才降级
    return False


def describe(name):
    # type: (str) -> str
    """给日志/关于页用的一句人话（不暴露给大屏）。"""
    text = (name or "").strip() or "未知显卡"
    if is_software_renderer(text):
        return "%s（未安装显卡驱动）" % text
    if is_weak_adapter(text):
        return "%s（较老的显示芯片）" % text
    return text


def primary_adapter():
    # type: () -> Optional[dict]
    adapters = enumerate_adapters()
    for adapter in adapters:
        if adapter.get("primary"):
            return adapter
    return adapters[0] if adapters else None


def needs_light_render():
    # type: () -> dict
    """综合判断是否要按"轻量渲染"跑；返回原因方便写日志。"""
    adapters = enumerate_adapters()
    if not adapters:
        # 枚举不到就当未知，不做降级，免得在老机器上误判
        return {"light": False, "reason": "", "adapters": []}
    names = [item["name"] for item in adapters]
    weak = [name for name in names if is_weak_adapter(name)]
    if weak:
        return {
            "light": True,
            "reason": "显卡较老：%s" % describe(weak[0]),
            "adapters": names,
        }
    return {"light": False, "reason": "", "adapters": names}
