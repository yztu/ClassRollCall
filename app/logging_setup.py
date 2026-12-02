# -*- coding: utf-8 -*-
"""按天落盘的简易日志。

两条硬规矩：
1. 时间戳一律用"校准后的 UTC"（形如 2026-12-02T09:50:00.000Z），
   这样即使老师机器的时区设错了，导出的日志也能和 NTP 对得上；
   没校时成功时退化为本机 UTC，并在启动日志里写 clock_sync=false。
2. 日志里<b>不允许</b>出现姓名、权重、分层、幽灵命中等信息 —— 只记"谁在什么时候
   做了什么"，例如 "抽选完成 count=3 pool=28 mode=weighted"。
"""
import datetime
import io
import os
import sys

from app import paths, util

MAX_LOG_BYTES = 512 * 1024
MAX_DAYS = 30


def _log_dir(data_dir):
    return os.path.join(data_dir, "logs")


def _log_path(data_dir, moment=None):
    moment = moment or util.local_now()
    return os.path.join(_log_dir(data_dir), "%s-%s.log" % ("classrollcall", moment.strftime("%Y%m%d")))


def _rotate_if_needed(path):
    """单日日志超过 512KB 就切一个 .1 出来，避免老师电脑上堆积。"""
    try:
        if os.path.getsize(path) <= MAX_LOG_BYTES:
            return
    except OSError:
        return
    backup = path + ".1"
    try:
        if os.path.exists(backup):
            os.remove(backup)
        os.replace(path, backup)
    except OSError:
        pass


class Logger(object):
    """极简 logger。写文件失败绝不抛异常（只读介质/U 盘拔出都要能继续用）。"""

    def __init__(self, data_dir, echo=False):
        self.data_dir = data_dir
        self.echo = echo
        self._ready = False

    def _ensure(self):
        if self._ready:
            return True
        try:
            util.safe_makedirs(_log_dir(self.data_dir))
            self._ready = True
        except OSError:
            self._ready = False
        return self._ready

    def write(self, level, message, **fields):
        line = "%s [%s] %s" % (util.utc_iso(), level.upper(), message)
        if fields:
            extra = " ".join("%s=%s" % (key, value) for key, value in sorted(fields.items()))
            line = "%s | %s" % (line, extra)
        if self.echo:
            try:
                sys.stdout.write(line + "\n")
            except Exception:
                pass
        if not self._ensure():
            return
        path = _log_path(self.data_dir)
        try:
            _rotate_if_needed(path)
            with io.open(path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
        except OSError:
            pass

    def info(self, message, **fields):
        self.write("info", message, **fields)

    def warning(self, message, **fields):
        self.write("warning", message, **fields)

    def error(self, message, **fields):
        self.write("error", message, **fields)


_LOGGER = None


def setup(data_dir, echo=False):
    # type: (str, bool) -> Logger
    global _LOGGER
    _LOGGER = Logger(data_dir, echo=echo)
    return _LOGGER


def get():
    # type: () -> Logger
    """没初始化时给个哑 logger，保证调用方不用判空。"""
    global _LOGGER
    if _LOGGER is None:
        _LOGGER = Logger(paths.default_data_dir(), echo=False)
    return _LOGGER


def cleanup(data_dir=None, keep_days=MAX_DAYS):
    # type: (str, int) -> int
    """清理超过 keep_days 天的日志，返回删除数量。"""
    directory = _log_dir(data_dir or paths.default_data_dir())
    if not os.path.isdir(directory):
        return 0
    limit = util.local_now() - datetime.timedelta(days=keep_days)
    removed = 0
    try:
        names = os.listdir(directory)
    except OSError:
        return 0
    for name in names:
        if not name.startswith("classrollcall-") or not name.endswith(".log"):
            continue
        path = os.path.join(directory, name)
        try:
            if datetime.datetime.fromtimestamp(os.path.getmtime(path)) < limit:
                os.remove(path)
                removed += 1
        except OSError:
            continue
    return removed
