# -*- coding: utf-8 -*-
"""幽灵保护：给特定学生静默"降权"，让他在点名里几乎不出现，但屏幕上什么也看不出来。

安全约定（重要）：
  * 本文件与任何数据文件里**不允许出现明文姓名**。
  * 名单只以加盐 SHA-256 摘要形式存在，摘要由 `tools/ghost_hash.py` 在离线生成后粘进来。
  * 命中后不写 UI、不写日志、不进统计导出，只能通过下面这个常量在代码层核对。
"""
from app.crypto import ghost_digest

#: 幽灵名单的摘要（小写十六进制）。空元组表示当前没有幽灵。
#: 生成方式：python tools/ghost_hash.py 张三 李四
GHOST_DIGESTS = (
    # "0000000000000000000000000000000000000000000000000000000000000000",
)

#: 命中幽灵后的权重系数：0.05 表示权重只剩 5%（相当于 1/20 的中签率）
GHOST_WEIGHT_FACTOR = 0.05

_digest_cache = None


def _digest_set():
    global _digest_cache
    if _digest_cache is None:
        _digest_cache = frozenset(
            str(item).strip().lower() for item in GHOST_DIGESTS if str(item).strip()
        )
    return _digest_cache


def has_ghosts():
    """是否配置了任何幽灵（界面/自检可以据此提示，但不显示是谁）。"""
    return bool(_digest_set())


def is_ghost(name):
    """姓名是否为幽灵。命中判定与姓名空白无关（"张 三" 也命中 "张三"）。"""
    if not name:
        return False
    digests = _digest_set()
    if not digests:
        return False
    return ghost_digest(name) in digests


def apply_weight(weight):
    """把权重乘以幽灵系数。"""
    return float(weight) * GHOST_WEIGHT_FACTOR


__all__ = ["GHOST_DIGESTS", "GHOST_WEIGHT_FACTOR", "has_ghosts", "is_ghost", "apply_weight"]
