# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置（--onedir 模式）。

要点：
  * console=False —— GUI 程序不能有黑框；因此自检结果一律走 --selftest-report 文件回传
  * upx=False     —— 加壳会显著提高杀软误报率，明确不启用
  * 精简靠 excludes + DROP_FILES，删错会导致启动即崩，改动后必须跑一次 --selftest 验证
"""
import os

APP_NAME = "ClassRollCall"
ICON_PATH = os.path.join("assets", "app.ico")

# 这些 DLL 只有 QML / OpenGL / 网络 / 软渲染场景才会用到，本程序是纯 QWidget 界面。
# 它们合计约 40MB，是在 CI 里跑 --selftest 验证过才敢删的；一旦界面起不来要立刻恢复。
DROP_FILES = (
    "opengl32sw.dll",       # Qt 的软件 OpenGL 兜底（20MB），QWidget 用不到
    "d3dcompiler_47.dll",   # 上面那个的依赖
    "libGLESv2.dll",        # ANGLE（两处）
    "libEGL.dll",
    "Qt5Quick.dll",
    "Qt5Qml.dll",
    "Qt5QmlModels.dll",
    "Qt5Network.dll",       # 本程序不联网（NTP 走标准库 socket）
    "Qt5Svg.dll",
    "Qt5Pdf.dll",
    "Qt5VirtualKeyboard.dll",
    # 注意：libcrypto-3.dll / libssl-3.dll 不能删。
    # hashlib.pbkdf2_hmac 由 _hashlib 提供，而 _hashlib 依赖 libcrypto，
    # 删掉后加密层直接失效（自检 crypto/store 两项会失败）。
)


def _keep(entry):
    """entry = (dest_name, source_path, typecode)；按文件名过滤掉用不到的大件。"""
    name = str(entry[0]).replace("\\", "/").rsplit("/", 1)[-1]
    if name in DROP_FILES:
        print("  [drop] %s" % entry[0])
        return False
    return True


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

a.binaries = [item for item in a.binaries if _keep(item)]
a.datas = [item for item in a.datas if _keep(item)]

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
