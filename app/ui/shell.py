# -*- coding: utf-8 -*-
"""打开目录 / 文件，带多级兜底。

为什么要兜底
------------
os.startfile 走 ShellExecute，需要当前进程和桌面外壳（explorer，中完整性）
处在同一完整性级别。如果程序被解压到被系统管控的目录（沙箱、网盘同步目录、
安全软件托管目录），进程可能继承成"低完整性"，这时 ShellExecute 会被
Windows 直接拒绝，报 [WinError 5] 拒绝访问 —— 跟路径和权限都没关系。

所以这里按顺序尝试：
1. os.startfile（正常情况一次成功）
2. ShellExecuteW("open")
3. 直接 CreateProcess 起 explorer.exe（不受上面的外壳限制）
"""

import os
import subprocess
import sys

RESTRICTED_HINT = (
    "如果上面几种方式都没成功，通常是程序文件夹被系统当作「受管控目录」了"
    "（沙箱、网盘同步目录、安全软件加固目录）。把整个文件夹移到桌面或 D:\\ 下面，"
    "再打开一次即可。"
)


def open_path(path):
    """用资源管理器打开目录。返回 (ok, error_text)。"""
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        return False, "目录不存在：%s" % path
    if sys.platform != "win32":
        return False, "只有 Windows 支持这个操作。"

    last_error = ""
    try:
        os.startfile(path)  # noqa: S606
        return True, ""
    except OSError as error:
        last_error = str(error)

    try:
        import ctypes

        result = ctypes.windll.shell32.ShellExecuteW(None, "open", path, None, None, 1)
        if int(result) > 32:
            return True, ""
        last_error = "ShellExecuteW 返回 %d" % int(result)
    except Exception as error:  # noqa: BLE001
        last_error = str(error)

    try:
        subprocess.Popen(["explorer.exe", path])
        return True, ""
    except OSError as error:
        last_error = str(error)

    return False, last_error + "\n\n" + RESTRICTED_HINT


def open_file(path):
    """用默认程序打开文件（导出后顺手打开用）。返回 (ok, error_text)。"""
    if sys.platform != "win32":
        return False, "只有 Windows 支持这个操作。"
    try:
        os.startfile(path)  # noqa: S606
        return True, ""
    except OSError as error:
        return False, str(error)
