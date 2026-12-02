# -*- coding: utf-8 -*-
"""通用小工具：UTC 时钟（含 NTP 软校准偏移）与原子写文件。

时间口径约定（全项目统一）：
  - 落盘的时间戳一律用 UTC，格式 2026-12-02T09:50:00.000Z
  - "今日请假 / 今日已抽"这类业务边界用本地日期 YYYY-MM-DD
  - NTP 只校准日志显示时间（软校时），绝不改系统时钟，
    因此这里用模块级偏移量 _CLOCK_OFFSET_SECONDS 参与计算。

兼容性：Python 3.8 语法。
"""
import os
import tempfile
from datetime import datetime, timedelta, timezone

_CLOCK_OFFSET_SECONDS = 0.0


def set_clock_offset(seconds):
    """设置 NTP 偏移（秒）。正数表示本机时钟偏慢，需要往前补。"""
    global _CLOCK_OFFSET_SECONDS
    _CLOCK_OFFSET_SECONDS = float(seconds)


def clock_offset():
    return _CLOCK_OFFSET_SECONDS


def utc_now():
    """当前 UTC 时间（叠加 NTP 偏移）。"""
    return datetime.now(timezone.utc) + timedelta(seconds=_CLOCK_OFFSET_SECONDS)


def utc_iso(moment=None):
    """转成 ISO-8601 UTC 字符串，毫秒精度，固定以 Z 结尾。"""
    stamp = utc_now() if moment is None else moment
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(timezone.utc).replace(tzinfo=None)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (stamp.microsecond // 1000)


def local_now():
    """当前本地时间（叠加 NTP 偏移，但不做时区换算以外的处理）。"""
    return datetime.now() + timedelta(seconds=_CLOCK_OFFSET_SECONDS)


def local_date(moment=None):
    """本地日期 YYYY-MM-DD，用于"今日"这类自然日边界。"""
    stamp = local_now() if moment is None else moment
    return stamp.strftime("%Y-%m-%d")


def atomic_write_bytes(path, data):
    """原子写文件：先写同目录临时文件并 fsync，再 os.replace 覆盖。

    断电时要么是旧文件、要么是新文件，不会出现半截 JSON。
    """
    path = os.path.abspath(path)
    directory = os.path.dirname(path)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory)

    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".part", dir=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


def atomic_write_text(path, text, encoding="utf-8"):
    if not isinstance(text, str):
        raise TypeError("text 必须是 str")
    atomic_write_bytes(path, text.encode(encoding))


def read_text(path, encoding="utf-8"):
    with open(path, "r", encoding=encoding, newline="") as handle:
        return handle.read()


def safe_makedirs(path):
    if path and not os.path.isdir(path):
        os.makedirs(path)
    return path


def human_size(num_bytes):
    """人类可读体积，用于状态栏/提示。"""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return "%.1f %s" % (size, unit)
        size /= 1024.0
    return "%.1f GB" % size


def truncate(text, limit):
    """按字符截断，避免日志/标题过长撑破界面。"""
    text = str(text)
    if limit <= 0 or len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "\u2026"


def parse_iso(value):
    """解析本项目写出的 ISO-8601 UTC 字符串；失败返回 None。"""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%f%z")
    except ValueError:
        pass
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        return None


def optional(value):
    """把空字符串统一成 None，便于 Optional 字段判空。"""
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


__all__ = [
    "set_clock_offset",
    "clock_offset",
    "utc_now",
    "utc_iso",
    "local_now",
    "local_date",
    "atomic_write_bytes",
    "atomic_write_text",
    "read_text",
    "safe_makedirs",
    "human_size",
    "truncate",
    "parse_iso",
    "optional",
]
