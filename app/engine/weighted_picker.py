# -*- coding: utf-8 -*-
"""加权模式：轮盘赌（roulette wheel）。

最终权重 = 学生自身权重 × 所属分层系数（夹在 0.1 ~ 5.0 之间）。

"连抽 N 人"时每抽走一个就把它从盘子里拿掉（否则同一批里可能出现重复），
剩下的重新归一化——所以在不放回模式下，权重高的学生会更快被抽光。
"""
import random
from typing import Callable, List

from app.models import GROUP_LABELS, WEIGHT_MAX, WEIGHT_MIN


def base_weight(student, group_weights=None):
    """学生自身权重 × 分层系数，夹在合法区间内。"""
    weight = float(getattr(student, "weight", 1.0) or 1.0)
    group = getattr(student, "group", "") or ""
    if group_weights and group in GROUP_LABELS:
        try:
            weight *= float(group_weights.get(group, 1.0))
        except (TypeError, ValueError):
            pass
    if weight < WEIGHT_MIN:
        weight = WEIGHT_MIN
    if weight > WEIGHT_MAX:
        weight = WEIGHT_MAX
    return weight


def roulette(pairs, rng):
    """pairs = [(student, weight), ...]，按权重随机取一个。"""
    total = sum(weight for _, weight in pairs)
    if total <= 0:
        return rng.choice([student for student, _ in pairs])
    point = rng.random() * total
    walked = 0.0
    for student, weight in pairs:
        walked += weight
        if point < walked:
            return student
    return pairs[-1][0]


def draw(candidates, count, weight_of, rng=None):
    """加权抽 count 个（同批不重复）。weight_of(student) -> float。"""
    rng = rng or random.Random()
    count = int(count)
    if count <= 0 or not candidates:
        return []

    remaining = list(candidates)
    picked = []
    while remaining and len(picked) < count:
        pairs = [(student, max(1e-9, float(weight_of(student)))) for student in remaining]
        winner = roulette(pairs, rng)
        picked.append(winner)
        remaining.remove(winner)
    return picked


__all__ = ["base_weight", "roulette", "draw"]
