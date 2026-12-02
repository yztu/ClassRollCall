# -*- coding: utf-8 -*-
"""智能班级点名器 —— 应用包。

分层约定（改代码前请先读 docs/开发计划.md 的「架构红线」）：
    app/win32/   唯一允许出现 Win32 API 调用的地方
    app/engine/  纯逻辑，禁止 import 任何 Qt
    app/ui/      只做展示与交互，禁止直接读写文件
"""
