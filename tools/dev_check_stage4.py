# -*- coding: utf-8 -*-
"""阶段 4 自测：抽取流水、冷却、统计导出。

跑法：python tools/dev_check_stage4.py
所有姓名都是虚构占位名，仓库里不出现真实学生名单。
"""
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import crypto, exporter, util  # noqa: E402
from app.engine import pool as pool_mod  # noqa: E402
from app.models import Progress, Student, default_settings  # noqa: E402
from app.store import Store  # noqa: E402

CHECKS = []


def check(label, condition, detail=""):
    CHECKS.append((label, bool(condition), detail))


def _room(names):
    from app.models import ClassRoom

    room = ClassRoom(cid="c_stage4", name="测试班", settings=default_settings())
    room.students = [Student(sid="s%02d" % (i + 1), name=name) for i, name in enumerate(names)]
    return room


def main():
    # ---------------------------------------------------------- 抽取流水
    progress = Progress(cid="c_stage4", date="2026-12-02")
    student = Student(sid="s01", name="同学甲")
    progress.mark_drawn(student.sid)
    check("mark_drawn 写入流水", len(progress.history) == 1, str(progress.history))
    check("流水带 UTC 时间戳", progress.history[0][1].endswith("Z"), progress.history[0][1])

    restored = Progress.from_dict(progress.to_dict())
    check("流水可往返序列化", restored.history == progress.history, str(restored.history))

    legacy = Progress.from_dict(
        {
            "cid": "c_stage4",
            "date": "2026-12-02",
            "drawn": ["s01", "s02"],
            "history": [["s01", "2026-12-02T01:00:00.000Z"], {"sid": "s02", "at": "2026-12-02T02:00:00.000Z"}],
        }
    )
    check("兼容两种历史格式", len(legacy.history) == 2, str(legacy.history))

    older = Progress.from_dict({"cid": "c_stage4", "date": "2026-12-01", "drawn": ["s01"], "history": ["s01"]})
    check("兼容裸 sid 历史", older.history and older.history[0][0] == "s01", str(older.history))

    # ---------------------------------------------------------- 冷却
    now = util.utc_now()
    fresh = Progress(cid="c_stage4", date="2026-12-02")
    fresh.mark_drawn("s01", at=util.utc_iso(now))
    fresh.mark_drawn("s02", at=util.utc_iso(now.replace(year=now.year - 1)))

    check("冷却窗口命中刚抽的人", "s01" in fresh.recent_sids(20), str(fresh.recent_sids(20)))
    check("冷却窗口放过很久以前的人", "s02" not in fresh.recent_sids(20))
    check("冷却=0 时不做限制", fresh.recent_sids(0) == set())

    room = _room(["同学甲", "同学乙", "同学丙"])
    t = room.settings
    t["replace"] = True
    t["cooldown_minutes"] = 30
    cooled = pool_mod.build_pool(room, fresh)
    check("冷却中的人不进池", [s.sid for s in cooled.students] == ["s02", "s03"], str([s.sid for s in cooled.students]))
    check("冷却计数出现在统计里", cooled.stats.get("cooling") == 1, str(cooled.stats))

    t["cooldown_minutes"] = 0
    warm = pool_mod.build_pool(room, fresh)
    check("冷却=0 时全员可抽", len(warm.students) == 3, str(len(warm.students)))

    t["cooldown_minutes"] = 30
    only_cooling = Progress(cid="c_stage4", date="2026-12-02")
    for item in room.students:
        only_cooling.mark_drawn(item.sid, at=util.utc_iso(now))
    empty_pool = pool_mod.build_pool(room, only_cooling)
    check("全部冷却时池子为空", empty_pool.is_empty())
    check("空池提示提到冷却", "冷却" in pool_mod.describe_empty(empty_pool), pool_mod.describe_empty(empty_pool))

    # ---------------------------------------------------------- 放回单人
    released = Progress(cid="c_stage4", date="2026-12-02")
    released.mark_drawn("s01")
    released.mark_drawn("s01")
    released.mark_drawn("s02")
    check("同一人可多次记流水", len(released.history) == 3, str(len(released.history)))
    check("drawn 去重保持顺序", released.drawn == ["s01", "s02"], str(released.drawn))
    released.release("s01")
    check("放回单人清掉 draw 记录", "s01" not in released.drawn, str(released.drawn))
    check("放回单人清掉流水", all(sid != "s01" for sid, _ in released.history), str(released.history))
    check("放回不影响其他人", released.drawn == ["s02"], str(released.drawn))

    # ---------------------------------------------------------- 统计导出
    work_dir = os.path.join(ROOT, "ClassData", "_stage4_check")
    if os.path.isdir(work_dir):
        shutil.rmtree(work_dir, ignore_errors=True)
    store = Store(work_dir)
    room2 = store.create_class("统计班", [Student(sid="s1", name="同学甲"), Student(sid="s2", name="同学乙")])
    today = util.local_date()
    p_today = store.load_progress(room2.cid, today)
    p_today.mark_drawn("s1")
    p_today.mark_drawn("s1")
    p_today.mark_drawn("s2")
    store.save_progress(p_today)
    p_old = Progress(cid=room2.cid, date="2026-11-01")
    p_old.mark_drawn("s1")
    store.save_progress(p_old)

    progresses = store.iter_progress(room2.cid)
    check("进度按日期从旧到新", [p.date for p in progresses] == ["2026-11-01", today], str([p.date for p in progresses]))

    rows = exporter.collect_rows(room2, progresses)
    check("统计行数等于人数", len(rows) == 2, str(len(rows)))
    first = rows[0]
    check("今日次数正确", str(first[1]) == "2", str(first))
    check("累计次数正确", str(first[2]) == "3", str(first))
    check("最后抽中时间可读", len(first[3]) >= 16, first[3])
    check("只抽过一次的学生计数正确", str(rows[1][1]) == "1" and str(rows[1][2]) == "1", str(rows[1]))

    csv_path = os.path.join(work_dir, "exports", "统计.csv")
    count = exporter.export_csv(csv_path, room2, progresses)
    check("导出返回行数", count == 2, str(count))
    with io.open(csv_path, "rb") as handle:
        raw = handle.read()
    check("CSV 带 UTF-8 BOM（Excel 直接打开不乱码）", raw.startswith(b"\xef\xbb\xbf"), repr(raw[:6]))
    text = raw.decode("utf-8-sig")
    check("CSV 有中文表头且不含分组权重", text.splitlines()[0] == "姓名,今日次数,累计次数,最后抽中时间", text.splitlines()[0])
    check("CSV 不泄露分组/权重字段", "分组" not in text and "权重" not in text and "1.00" not in text, text.splitlines()[0])
    check("CSV 含学生行", "同学甲" in text, text[:80])

    # 防公式注入转义
    formula_csv = exporter.build_csv([["=cmd|'/C calc'!A0", 0, 0, ""], ["+123", 0, 0, ""]])
    check("CSV 防公式注入转义", "'=cmd|" in formula_csv and "'+123" in formula_csv, formula_csv)

    # ---------------------------------------------------------- 收尾
    failed = [item for item in CHECKS if not item[1]]
    for label, ok, detail in CHECKS:
        print("  [%s] %s%s" % ("ok" if ok else "FAIL", label, (" -> " + detail) if (detail and not ok) else ""))
    print("\n通过 %d 项，失败 %d 项" % (len(CHECKS) - len(failed), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
