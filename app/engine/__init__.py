# -*- coding: utf-8 -*-
"""抽选引擎：随机 / 加权两套核心，外加有效池与幽灵保护。

对外只暴露 Engine.draw()，界面不需要知道内部用了哪种算法。
引擎层禁止 import Qt——这样能被命令行自检和打包前的冒烟测试直接调用。
"""
import random
from dataclasses import dataclass, field
from typing import List, Optional

from app.engine import ghost, pool as pool_mod, random_picker, weighted_picker
from app.models import MODE_RANDOM, MODE_WEIGHTED, Student

REASON_OK = ""
REASON_EMPTY = "pool_empty"
REASON_PARTIAL = "partial"


@dataclass
class DrawResult(object):
    picked: List[Student] = field(default_factory=list)
    pool: Optional[pool_mod.Pool] = None
    requested: int = 0
    reason: str = REASON_OK
    message: str = ""

    @property
    def ok(self):
        return bool(self.picked)

    def names(self):
        return [student.name for student in self.picked]


class Engine(object):
    """抽选引擎。rng 可注入，测试时 seed 固定即可复现。"""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()

    def build_pool(self, room, progress=None, replace=None, ghost_skip=None):
        return pool_mod.build_pool(room, progress, replace=replace, ghost_skip=ghost_skip)

    def draw(self, room, progress=None, count=None, mode=None, replace=None):
        settings = room.settings or {}
        if mode is None:
            mode = settings.get("mode", MODE_RANDOM)
        if mode not in (MODE_RANDOM, MODE_WEIGHTED):
            mode = MODE_RANDOM
        if replace is None:
            replace = bool(settings.get("replace", True))

        pool = pool_mod.build_pool(room, progress, replace=replace)
        requested = _as_count(count, settings.get("multi", 1))

        if pool.is_empty():
            return DrawResult(
                picked=[],
                pool=pool,
                requested=requested,
                reason=REASON_EMPTY,
                message=pool_mod.describe_empty(pool),
            )

        candidates = pool.candidates()
        actual = min(requested, len(candidates))

        if mode == MODE_WEIGHTED:
            group_weights = settings.get("group_weights") or {}
            picked = weighted_picker.draw(
                candidates, actual, lambda student: weighted_picker.base_weight(student, group_weights), self.rng
            )
        else:
            picked = random_picker.draw(candidates, actual, self.rng)

        reason = REASON_PARTIAL if actual < requested else REASON_OK
        message = ""
        if reason == REASON_PARTIAL:
            message = "今天只剩 %d 人可抽，不足 %d 人。" % (actual, requested)
        elif pool.has_ghost_only():
            message = ""  # 只剩幽灵的情况不能让界面显得异常，保持静默
        return DrawResult(
            picked=picked,
            pool=pool,
            requested=requested,
            reason=reason,
            message=message,
        )


def _as_count(value, fallback):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = int(fallback or 1)
    return number if number >= 1 else 1


__all__ = [
    "Engine",
    "DrawResult",
    "REASON_OK",
    "REASON_EMPTY",
    "REASON_PARTIAL",
    "ghost",
    "pool_mod",
    "random_picker",
    "weighted_picker",
]
