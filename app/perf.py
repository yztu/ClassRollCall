# -*- coding: utf-8 -*-
"""环境探测：把显卡 / 内存 / Aero 的结论合成一个结果。

取消画质模式后这里只剩一个用途：决定滚动动画的帧率与时长。
弱机器上把帧率压到 30 并且缩短动画，避免老师按下空格后先卡两秒。

所有探测都在启动时做一次，结果缓存；探测本身不抛异常。
"""
from app.win32 import aero, gpu, mem

FPS_MIN = 30
FPS_MAX = 50
FPS_DEFAULT = 40

_CACHE = {}


def detect(refresh=False):
    # type: (bool) -> dict
    """返回 {"light", "reasons", "fps", "gpu", "memory_total_mb", "memory_available_mb"}。"""
    if _CACHE and not refresh:
        return _CACHE

    reasons = []
    gpu_names = []

    try:
        gpu_result = gpu.needs_light_render()
        gpu_names = list(gpu_result.get("adapters") or [])
        if gpu_result.get("light"):
            reasons.append(gpu_result.get("reason") or "显卡较弱")
    except Exception as error:  # 探测失败不该影响启动
        reasons.append("显卡检测失败：%s" % error)

    memory_total_mb = 0
    memory_available_mb = 0
    try:
        memory_result = mem.needs_light_render()
        status = memory_result.get("status") or {}
        memory_total_mb = int((status.get("total") or 0) / float(1024 * 1024))
        memory_available_mb = int((status.get("available") or 0) / float(1024 * 1024))
        if memory_result.get("light"):
            reasons.append(memory_result.get("reason") or "内存偏小")
    except Exception as error:
        reasons.append("内存检测失败：%s" % error)

    try:
        aero_result = aero.needs_light_render()
        if aero_result.get("light"):
            reasons.append(aero_result.get("reason") or "未开启 Aero")
    except Exception as error:
        reasons.append("Aero 检测失败：%s" % error)

    light = bool(reasons)
    report = {
        "light": light,
        "reasons": reasons,
        "fps": FPS_MIN if light else FPS_DEFAULT,
        "gpu": gpu_names,
        "memory_total_mb": memory_total_mb,
        "memory_available_mb": memory_available_mb,
    }
    _CACHE.update(report)
    return report


def reset_cache():
    _CACHE.clear()
