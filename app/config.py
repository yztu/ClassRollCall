# -*- coding: utf-8 -*-
"""全局设置 + 数据目录定位。

为什么需要 locator.json：
    老师可以把数据目录改到 U 盘（抗冰点还原），但"数据在哪"这件事
    必须记在一个固定位置 —— 而注册表/AppData 都被明令禁止，
    所以固定位置就是 EXE 目录下的 ClassData\\locator.json。

    注意：locator 只记"指针"，不含任何学生数据，明文 JSON 也无所谓；
    真正的班级数据在目标目录里，且是加密的。

U 盘盘符漂移：locator 里预留了 volume_serial 与 relative_hint 字段，
卷序列号的读取（ctypes GetVolumeInformationW）在 Win32 阶段接入，
本阶段先保证结构就位，不做盘符猜测（猜错比找不到更危险）。

兼容性：Python 3.8。
"""
import json
import os

from app import paths, util

LOCATOR_NAME = "locator.json"
SETTINGS_NAME = "config.json"

THEME_AUTO = "auto"
THEME_PERFORMANCE = "performance"

CORNER_ROUND = "round"
CORNER_CUT = "cut"

EXIT_SAVE = "save"
EXIT_CLEAR = "clear"
EXIT_ASK = "ask"

STATUS_DEFAULT = "default"
STATUS_CUSTOM = "custom"
STATUS_FALLBACK = "fallback"

DEFAULT_SETTINGS = {
    "schema": 1,
    "theme_mode": THEME_AUTO,
    "corner_style": CORNER_ROUND,
    "exit_policy": EXIT_ASK,
    "last_class": "",
    "log_retain_days": 120,
    "ghost_enabled": True,
    "auto_ntp": True,
    "skip_fps_cap": False,
}


# ----------------------------------------------------------------------
# 数据目录定位
# ----------------------------------------------------------------------
def locator_path():
    return os.path.join(paths.default_data_dir(), LOCATOR_NAME)


def read_locator():
    path = locator_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_locator(target_dir, volume_serial="", relative_hint=""):
    """把数据目录指针写回默认位置（目标目录本身不变动）。"""
    abs_target = os.path.abspath(target_dir)
    if not volume_serial:
        from app.win32 import volume

        volume_serial = volume.get_volume_serial(abs_target)
    if not relative_hint:
        _drive, tail = os.path.splitdrive(abs_target)
        relative_hint = tail.lstrip("\\/")
    payload = {
        "schema": 1,
        "data_dir": abs_target,
        "volume_serial": str(volume_serial or ""),
        "relative_hint": str(relative_hint or ""),
        "updated_at": util.utc_iso(),
    }
    paths.ensure_dir(paths.default_data_dir())
    util.atomic_write_text(locator_path(), json.dumps(payload, ensure_ascii=False, indent=2))
    return payload


def clear_locator():
    """恢复默认数据目录：删掉指针文件即可，数据本身不动。"""
    path = locator_path()
    if os.path.isfile(path):
        os.remove(path)


def resolve_data_dir():
    """决定本次运行使用哪个数据目录。

    返回 dict：
        path     实际使用的目录（已确保存在）
        status   default | custom | fallback
        custom   是否用户自定义过
        expected 自定义时原本想用的目录（fallback 时用于提示）
    """
    default_dir = paths.default_data_dir()
    locator = read_locator()
    target = str(locator.get("data_dir") or "").strip()
    if not target:
        return {
            "path": paths.ensure_dir(default_dir),
            "status": STATUS_DEFAULT,
            "custom": False,
            "expected": default_dir,
        }

    try:
        paths.ensure_dir(target)
        writable = _probe_writable(target)
    except OSError:
        writable = False

    if writable:
        return {
            "path": os.path.abspath(target),
            "status": STATUS_CUSTOM,
            "custom": True,
            "expected": os.path.abspath(target),
        }

    # 盘符漂移时尝试通过卷序列号 + 相对路径重定位（例如 U 盘从 E: 变成 F:）
    serial = str(locator.get("volume_serial") or "").strip()
    rel_hint = str(locator.get("relative_hint") or "").strip()
    if serial and rel_hint:
        from app.win32 import volume

        relocated = volume.find_path_by_serial(serial, rel_hint)
        if relocated and _probe_writable(relocated):
            return {
                "path": relocated,
                "status": STATUS_CUSTOM,
                "custom": True,
                "expected": os.path.abspath(target),
            }

    # 自定义目录不可用（U 盘没插、盘符变了、只读）：退回默认目录，
    # 但绝不悄悄改写 locator —— 下次插上 U 盘还要能回到原处。
    return {
        "path": paths.ensure_dir(default_dir),
        "status": STATUS_FALLBACK,
        "custom": True,
        "expected": os.path.abspath(target),
    }


def _probe_writable(directory):
    probe = os.path.join(directory, ".write_probe")
    try:
        with open(probe, "w", encoding="utf-8") as handle:
            handle.write("ok")
        os.remove(probe)
        return True
    except OSError:
        return False


def data_dir_warning(data_dir):
    """返回需要在界面上提示的风险文案；无风险返回 None。

    冰点还原/还原卡只还原系统盘，所以这里判断的是数据目录本身。
    """
    if not paths.is_system_drive(data_dir):
        return None
    return (
        "数据目录位于系统盘（%s），若本机启用了冰点还原/还原卡，"
        "重启后名单与进度会丢失。建议在设置里把数据目录改到 U 盘或非系统盘。"
        % os.path.splitdrive(data_dir)[0]
    )


# ----------------------------------------------------------------------
# 全局设置
# ----------------------------------------------------------------------
def settings_path(data_dir):
    return os.path.join(data_dir, SETTINGS_NAME)


def load_settings(data_dir):
    settings = dict(DEFAULT_SETTINGS)
    path = settings_path(data_dir)
    if not os.path.isfile(path):
        return settings
    try:
        with open(path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        # 设置文件坏了不该影响启动，直接回默认值
        return settings
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key in settings:
                settings[key] = value
    return _normalize(settings)


def save_settings(data_dir, settings):
    merged = dict(DEFAULT_SETTINGS)
    merged.update(settings or {})
    merged = _normalize(merged)
    util.atomic_write_text(
        settings_path(data_dir), json.dumps(merged, ensure_ascii=False, indent=2)
    )
    return merged


def _normalize(settings):
    if settings.get("theme_mode") not in (THEME_AUTO, THEME_PERFORMANCE):
        settings["theme_mode"] = THEME_AUTO
    if settings.get("corner_style") not in (CORNER_ROUND, CORNER_CUT):
        settings["corner_style"] = CORNER_ROUND
    if settings.get("exit_policy") not in (EXIT_SAVE, EXIT_CLEAR, EXIT_ASK):
        settings["exit_policy"] = EXIT_ASK
    settings["last_class"] = str(settings.get("last_class") or "")
    try:
        settings["log_retain_days"] = max(1, int(settings.get("log_retain_days") or 120))
    except (TypeError, ValueError):
        settings["log_retain_days"] = 120
    settings["ghost_enabled"] = bool(settings.get("ghost_enabled", True))
    settings["auto_ntp"] = bool(settings.get("auto_ntp", True))
    settings["skip_fps_cap"] = bool(settings.get("skip_fps_cap", False))
    return settings


__all__ = [
    "LOCATOR_NAME",
    "SETTINGS_NAME",
    "THEME_AUTO",
    "THEME_PERFORMANCE",
    "CORNER_ROUND",
    "CORNER_CUT",
    "EXIT_SAVE",
    "EXIT_CLEAR",
    "EXIT_ASK",
    "STATUS_DEFAULT",
    "STATUS_CUSTOM",
    "STATUS_FALLBACK",
    "DEFAULT_SETTINGS",
    "locator_path",
    "read_locator",
    "write_locator",
    "clear_locator",
    "resolve_data_dir",
    "data_dir_warning",
    "settings_path",
    "load_settings",
    "save_settings",
]
