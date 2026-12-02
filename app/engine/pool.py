# -*- coding: utf-8 -*-
"""有效池：全员 - 今日请假 - 免抽名单 - (不放回时)已抽 - 幽灵。

这个模块只做"哪些人能抽"，不做随机，方便单独测试与界面展示统计。
所有减法都在这里集中，避免界面和引擎各算一套导致数字对不上。
"""
from dataclasses import dataclass, field
from typing import Dict, List

from app.engine import ghost
from app.models import Progress, Student

__all__ = ["Pool", "build_pool", "STAT_LABELS"]

STAT_LABELS = {
    "total": "全员",
    "inactive": "已停用",
    "absent": "请假",
    "excluded": "免抽",
    "drawn": "本轮已抽",
    "cooling": "冷却中",
    "ghost": "幽灵(静默)",
    "effective": "可选",
}


@dataclass
class Pool(object):
    """可选池。students 与 ghosts 互斥，统计数字直接可给界面用。"""

    students: List[Student] = field(default_factory=list)
    ghosts: List[Student] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=dict)
    reason: str = ""

    def __len__(self):
        return len(self.students) + len(self.ghosts)

    def is_empty(self):
        """连幽灵都没有，才算真的抽不出来。"""
        return not self.students and not self.ghosts

    def candidates(self):
        """正式候选：优先非幽灵；只有当池里只剩幽灵时才轮到幽灵。"""
        return self.students if self.students else self.ghosts

    def has_ghost_only(self):
        return bool(self.ghosts) and not self.students

    def counter_text(self):
        stats = self.stats
        return "可选 %d 人（请假 %d，免抽 %d，已抽 %d）" % (
            len(self.students),
            stats.get("absent", 0),
            stats.get("excluded", 0),
            stats.get("drawn", 0),
        )


def build_pool(room, progress=None, replace=None, ghost_skip=None, cooldown=None):
    """构建有效池。

    replace: 是否放回。不放回时才把"已抽"从池里减掉。
    ghost_skip: 隐蔽开关；True 时幽灵直接进不了池（比降权更彻底）。
    cooldown: 冷却分钟数；放回模式下把"刚抽过的人"暂时挪出池子，避免连着抽到同一个人。
    """
    settings = room.settings or {}
    if replace is None:
        replace = bool(settings.get("replace", True))
    if ghost_skip is None:
        ghost_skip = bool(settings.get("ghost_skip", False))
    if cooldown is None:
        cooldown = int(settings.get("cooldown_minutes") or 0)

    if progress is None:
        progress = Progress(cid=room.cid)

    absent = set(progress.absent)
    excluded = set(progress.excluded)
    drawn = set(progress.drawn)
    # 冷却只在"放回"模式下有意义：不放回时已抽的人本来就不在池里
    cooling = set()
    if replace and cooldown > 0:
        cooling = progress.recent_sids(cooldown)

    stats = {
        "total": len(room.students),
        "inactive": 0,
        "absent": 0,
        "excluded": 0,
        "drawn": 0,
        "cooling": 0,
        "ghost": 0,
        "effective": 0,
    }
    pool = Pool()

    for student in room.students:
        if not student.active:
            stats["inactive"] += 1
            continue
        if student.sid in absent:
            stats["absent"] += 1
            continue
        if student.sid in excluded:
            stats["excluded"] += 1
            continue
        if not replace and student.sid in drawn:
            stats["drawn"] += 1
            continue
        # 冷却中的人只是"暂时"不可抽，规则上仍属于有效池，所以单独计数
        if student.sid in cooling:
            stats["cooling"] += 1
            continue
        # 幽灵判定放在最后：请假/免抽优先级更高，判断顺序不影响结果但要保持稳定
        if ghost.is_ghost(student.name):
            stats["ghost"] += 1
            if ghost_skip:
                continue
            pool.ghosts.append(student)
            continue
        pool.students.append(student)

    stats["effective"] = len(pool.students) + len(pool.ghosts)
    pool.stats = stats
    return pool


def describe_empty(pool):
    """池子空了给出人话解释，而不是一句"没人可抽"。"""
    stats = pool.stats
    if stats.get("total", 0) == 0:
        return "名单是空的，先导入学生名单。"
    if stats.get("inactive", 0) == stats.get("total", 0):
        return "所有学生都被停用了，去后台面板恢复。"
    if not pool.is_empty():
        return ""
    parts = []
    if stats.get("absent"):
        parts.append("%d 人请假" % stats["absent"])
    if stats.get("excluded"):
        parts.append("%d 人免抽" % stats["excluded"])
    if stats.get("cooling"):
        parts.append("%d 人冷却中" % stats["cooling"])
    if stats.get("drawn"):
        parts.append("本轮已全部抽过")
    tail = "（%s）" % "，".join(parts) if parts else ""
    if stats.get("cooling"):
        return "今天没人可抽了%s，等冷却结束或重置本轮。" % tail
    return "今天没人可抽了%s，可以清空请假或重置本轮。" % tail
