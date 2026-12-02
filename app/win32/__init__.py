# -*- coding: utf-8 -*-
"""Win32 相关能力的唯一入口。

引擎层（app/engine）不许 import 这里的任何东西，
UI 层也不许直接调 ctypes —— 一律通过本包的函数，
这样打包成 EXE 后行为可预测，也更方便在非 Windows 上跑测试。
"""
