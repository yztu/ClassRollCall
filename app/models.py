# -*- coding: utf-8 -*-
"""数据模型：班级 / 学生 / 本轮进度。

设计原则：
  - 一律提供 to_dict() / from_dict()，from_dict 必须能吞下脏数据
    （缺字段、类型错、多出字段都不能崩，只做丢弃）
  - 不依赖 Qt，可被引擎层与命令行工具直接使用
  - 字段命名与落盘 JSON 一致，便于人工排查（内容是加密的，但结构稳定）

兼容性：Python 3.8（typing.List/Dict/Optional，禁用 list[str] 写法）。
"""
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List

from app import crypto, util

GROUP_NORMAL = "normal"
GROUP_GOOD = "good"
GROUP_NAUGHTY = "naughty"
GROUP_ORDER = (GROUP_NORMAL, GROUP_GOOD, GROUP_NAUGHTY)

GROUP_LABELS = {
    GROUP_NORMAL: "普通",
    GROUP_GOOD: "好学生",
    GROUP_NAUGHTY: "顽皮",
}

MODE_RANDOM = "random"
MODE_WEIGHTED = "weighted"

DEFAULT_WEIGHT = 1.0
WEIGHT_MIN = 0.1
WEIGHT_MAX = 5.0


def new_id():
    return uuid.uuid4().hex


def _to_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_bool(value, default=True):
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "是", "真"):
        return True
    if text in ("0", "false", "no", "n", "否", "假"):
        return False
    return default


def _clamp(value, low, high):
    return low if value < low else (high if value > high else value)


@dataclass
class Student(object):
    """单个学生。sid 一旦生成就不改，改名/改分组只动其他字段。"""

    sid: str = ""
    name: str = ""
    group: str = GROUP_NORMAL
    weight: float = DEFAULT_WEIGHT
    active: bool = True
    note: str = ""

    def to_dict(self):
        return {
            "sid": self.sid,
            "name": self.name,
            "group": self.group,
            "weight": round(float(self.weight), 3),
            "active": bool(self.active),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            return None
        name = crypto.normalize_name(raw.get("name"))
        if not name:
            return None
        group = str(raw.get("group") or GROUP_NORMAL)
        if group not in GROUP_LABELS:
            group = GROUP_NORMAL
        weight = _clamp(_to_float(raw.get("weight"), DEFAULT_WEIGHT), WEIGHT_MIN, WEIGHT_MAX)
        return cls(
            sid=str(raw.get("sid") or new_id()),
            name=name,
            group=group,
            weight=weight,
            active=_to_bool(raw.get("active"), True),
            note=str(raw.get("note") or ""),
        )


@dataclass
class ClassRoom(object):
    """一个班级。学生名单直接内嵌，一个班级一个文件，天然隔离。"""

    cid: str = ""
    name: str = ""
    created_at: str = ""
    updated_at: str = ""
    students: List[Student] = field(default_factory=list)
    settings: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        return {
            "cid": self.cid,
            "name": self.name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "students": [student.to_dict() for student in self.students],
            "settings": dict(self.settings),
        }

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            raise ValueError("班级数据不是对象")
        students = []
        for item in raw.get("students") or []:
            student = Student.from_dict(item)
            if student is not None:
                students.append(student)
        settings = raw.get("settings")
        if not isinstance(settings, dict):
            settings = {}
        return cls(
            cid=str(raw.get("cid") or new_id()),
            name=str(raw.get("name") or "未命名班级"),
            created_at=str(raw.get("created_at") or util.utc_iso()),
            updated_at=str(raw.get("updated_at") or util.utc_iso()),
            students=students,
            settings=default_settings(settings),
        )

    # --- 便捷操作 ---
    def find(self, sid):
        for student in self.students:
            if student.sid == sid:
                return student
        return None

    def find_by_name(self, name):
        target = crypto.normalize_name(name)
        for student in self.students:
            if student.name == target:
                return student
        return None

    def active_students(self):
        return [student for student in self.students if student.active]

    def touch(self):
        self.updated_at = util.utc_iso()

    def meta(self):
        """首页列表用的轻量信息，避免为了显示而加载全部学生。"""
        return {
            "cid": self.cid,
            "name": self.name,
            "count": len(self.students),
            "active": len(self.active_students()),
            "updated_at": self.updated_at,
        }


def default_settings(overrides=None):
    """班级级抽选设置：主界面切换后会写回班级文件。"""
    base = {
        "mode": MODE_RANDOM,          # random | weighted
        "replace": True,              # True=放回，False=不放回
        "multi": 1,                   # 连抽人数
        "cooldown_minutes": 20,       # 刚抽到的人多久内降权（幽灵保护）
        "ghost_skip": False,          # 隐蔽快捷键切换的跳过开关（默认关闭）
        "group_weights": {
            GROUP_NORMAL: 1.0,
            GROUP_GOOD: 1.0,
            GROUP_NAUGHTY: 1.0,
        },
    }
    if overrides:
        base.update(overrides)
    if not isinstance(base.get("group_weights"), dict):
        base["group_weights"] = {GROUP_NORMAL: 1.0, GROUP_GOOD: 1.0, GROUP_NAUGHTY: 1.0}
    base["mode"] = base["mode"] if base["mode"] in (MODE_RANDOM, MODE_WEIGHTED) else MODE_RANDOM
    base["replace"] = _to_bool(base.get("replace"), True)
    base["ghost_skip"] = _to_bool(base.get("ghost_skip"), False)
    try:
        base["multi"] = max(1, int(base.get("multi") or 1))
    except (TypeError, ValueError):
        base["multi"] = 1
    try:
        base["cooldown_minutes"] = max(0, int(base.get("cooldown_minutes") or 0))
    except (TypeError, ValueError):
        base["cooldown_minutes"] = 20
    return base


@dataclass
class Progress(object):
    """某班某天的抽选进度。按"日期"分文件，跨天自动从零开始。"""

    cid: str = ""
    date: str = ""
    drawn: List[str] = field(default_factory=list)
    absent: List[str] = field(default_factory=list)
    excluded: List[str] = field(default_factory=list)
    updated_at: str = ""

    def to_dict(self):
        return {
            "cid": self.cid,
            "date": self.date,
            "drawn": list(self.drawn),
            "absent": list(self.absent),
            "excluded": list(self.excluded),
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw, dict):
            raise ValueError("进度数据不是对象")

        def _ids(key):
            values = raw.get(key) or []
            if not isinstance(values, list):
                return []
            seen = set()
            result = []
            for value in values:
                text = str(value or "").strip()
                if text and text not in seen:
                    seen.add(text)
                    result.append(text)
            return result

        return cls(
            cid=str(raw.get("cid") or ""),
            date=str(raw.get("date") or util.local_date()),
            drawn=_ids("drawn"),
            absent=_ids("absent"),
            excluded=_ids("excluded"),
            updated_at=str(raw.get("updated_at") or util.utc_iso()),
        )

    # --- 便捷操作 ---
    def mark_drawn(self, sid):
        if sid and sid not in self.drawn:
            self.drawn.append(sid)
            self.updated_at = util.utc_iso()

    def release(self, sid):
        """放回单人：只从已抽列表里摘掉，不影响请假/免抽。"""
        if sid in self.drawn:
            self.drawn.remove(sid)
            self.updated_at = util.utc_iso()
            return True
        return False

    def reset_drawn(self):
        self.drawn = []
        self.updated_at = util.utc_iso()

    def set_absent(self, sid, absent):
        if absent and sid not in self.absent:
            self.absent.append(sid)
        elif not absent and sid in self.absent:
            self.absent.remove(sid)
        else:
            return
        self.updated_at = util.utc_iso()

    def clear_absent(self):
        if self.absent:
            self.absent = []
            self.updated_at = util.utc_iso()

    def summary(self, total):
        return {
            "drawn": len(self.drawn),
            "absent": len(self.absent),
            "excluded": len(self.excluded),
            "total": int(total),
        }


__all__ = [
    "GROUP_NORMAL",
    "GROUP_GOOD",
    "GROUP_NAUGHTY",
    "GROUP_ORDER",
    "GROUP_LABELS",
    "MODE_RANDOM",
    "MODE_WEIGHTED",
    "DEFAULT_WEIGHT",
    "WEIGHT_MIN",
    "WEIGHT_MAX",
    "new_id",
    "Student",
    "ClassRoom",
    "Progress",
    "default_settings",
]
