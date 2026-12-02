# -*- coding: utf-8 -*-
"""路径权威 —— 全工程唯一允许计算路径的模块。

两条轨道必须分清（PyInstaller 6.x 的 --onedir 布局下极易踩坑）：

  只读资源  随程序发布，打包后位于 sys._MEIPASS（onedir 里实际是 _internal\\ 子目录）
  可写数据  必须锚定 EXE 物理所在目录，绝对不能写进 _internal，否则重新打包即丢数据

其它模块一律通过本模块取路径，禁止各自 os.path.join 拼装。
"""
import os
import sys

#: 是否处于 PyInstaller 打包运行态
FROZEN = bool(getattr(sys, "frozen", False))

#: 默认数据目录名（相对 EXE 所在目录）
DATA_DIR_NAME = "ClassData"


def exe_dir():
    """可写根：EXE 所在目录；源码运行时是项目根目录。"""
    if FROZEN:
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_dir(*parts):
    """只读资源根：打包后取 _MEIPASS，源码运行时取项目根目录。"""
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if parts:
        return os.path.join(base, *parts)
    return base


def default_data_dir():
    """默认数据目录：<EXE 所在目录>\\ClassData。"""
    return os.path.join(exe_dir(), DATA_DIR_NAME)


def logs_dir(data_dir=None):
    """日志目录：<数据目录>\\logs。"""
    return os.path.join(data_dir or default_data_dir(), "logs")


def ensure_dir(path):
    """确保目录存在（单层/多层均可），返回原路径。"""
    if path and not os.path.isdir(path):
        os.makedirs(path)
    return path


def is_system_drive(path):
    """判断路径是否落在系统盘（C:）。

    冰点还原 / 还原卡只会还原系统盘，因此是否提示「还原风险」看的是**数据目录**，
    而不是 EXE 所在目录 —— EXE 放 C 盘但数据已指到 U 盘的场景不该误报。
    """
    if not path:
        return False
    drive = os.path.splitdrive(os.path.abspath(path))[0]
    system_drive = os.environ.get("SystemDrive", "C:")
    return drive.upper() == system_drive.upper()
