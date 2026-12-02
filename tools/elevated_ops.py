# -*- coding: utf-8 -*-
"""提权子任务入口（阶段 6 实现）。

设计约束（别改）：
    ShellExecuteW("runas") 拉起的是独立进程，父子之间无法用 stdout 管道通信，
    因此结果统一写入 --result-file 指定的 JSON 文件，由父进程轮询读取。
    另外提权进程不得写 ClassData 之外的位置，也不得碰用户数据文件。
"""
import json


def run(task, result_file):
    """执行一个提权任务，返回进程退出码。"""
    payload = {
        "task": task,
        "ok": False,
        "error": "提权子任务尚未实现（计划于阶段 6 接入）",
    }
    if result_file:
        try:
            with open(result_file, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False)
        except Exception:
            return 2
    return 2
