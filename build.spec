# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（--onedir 模式）。

要点：
  * console=False —— GUI 程序不能有黑框；因此自检结果一律走 --selftest-report 文件回传
  * upx=False     —— 加壳会显著提高杀软误报率，明确不启用
  * 精简靠 excludes，删错会导致启动即崩，改动后必须跑一次 --selftest 验证
"""
import os

APP_NAME = "ClassRollCall"
ICON_PATH = os.path.join("assets", "app.ico")

datas = []
if os.path.isdir("assets"):
    datas.append(("assets", "assets"))

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[
        # openpyxl 的子模块是动态导入的，不显式声明会在打包后缺模块
        "openpyxl.cell._writer",
        "openpyxl.workbook",
        "openpyxl.reader.excel",
        "openpyxl.writer.excel",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # 标准库里用不到的大件
        "tkinter", "turtle", "idlelib", "unittest", "pydoc", "doctest",
        "lib2to3", "distutils", "setuptools", "pip", "wheel",
        # PyQt5 里本程序不用的模块（去掉可省十几 MB）
        "PyQt5.QtQml", "PyQt5.QtQuick", "PyQt5.QtQuickWidgets",
        "PyQt5.QtMultimedia", "PyQt5.QtMultimediaWidgets",
        "PyQt5.QtBluetooth", "PyQt5.QtNfc", "PyQt5.QtPositioning",
        "PyQt5.QtLocation", "PyQt5.QtSensors", "PyQt5.QtSerialPort",
        "PyQt5.QtWebSockets", "PyQt5.QtWebChannel", "PyQt5.QtWebEngine",
        "PyQt5.QtDesigner", "PyQt5.QtHelp", "PyQt5.QtTest", "PyQt5.QtSql",
        "PyQt5.QtXml", "PyQt5.QtXmlPatterns", "PyQt5.QtOpenGL",
        "PyQt5.QtPrintSupport", "PyQt5.QtDBus", "PyQt5.QtWinExtras",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=ICON_PATH if os.path.isfile(ICON_PATH) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)
