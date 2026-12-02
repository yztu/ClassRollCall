# -*- coding: utf-8 -*-
"""随机模式：等概率抽取。

"放回/不放回"由池子决定（不放回时已抽的人不在池里），本模块只保证
**同一次连抽内不重复**——否则连抽 5 人会出现同一个名字两次，看起来像 bug。
"""
import random
from typing import List


def draw(candidates, count, rng=None):
    """从 candidates 里等概率抽 count 个（不重复，按抽中顺序返回）。"""
    rng = rng or random.Random()
    count = int(count)
    if count <= 0 or not candidates:
        return []
    if count >= len(candidates):
        result = list(candidates)
        rng.shuffle(result)
        return result
    return rng.sample(list(candidates), count)


__all__ = ["draw"]
