# -*- coding: utf-8 -*-
"""阶段 2 冒烟测试：导入清洗 + 有效池 + 随机/加权 + 幽灵保护。

跑法（项目根目录）：
    python tools/dev_check_stage2.py

不依赖 PyQt5，也不写 ClassData 之外的任何位置。
测试用的姓名全是虚构占位（"同学01"、"占位同学A"），不含任何真实名单。
"""
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import crypto, importer  # noqa: E402
from app.engine import Engine, REASON_EMPTY, REASON_PARTIAL, ghost  # noqa: E402
from app.engine import pool as pool_mod  # noqa: E402
from app.models import (  # noqa: E402
    GROUP_GOOD,
    GROUP_NORMAL,
    MODE_RANDOM,
    MODE_WEIGHTED,
    ClassRoom,
    Progress,
    Student,
    default_settings,
    new_id,
)

PASSED = []
FAILED = []


def check(label, condition, detail=""):
    if condition:
        PASSED.append(label)
        print("  [ok] %s" % label)
    else:
        FAILED.append(label)
        print("  [FAIL] %s %s" % (label, detail))


def section(title):
    print("\n== %s ==" % title)


# ---------------------------------------------------------------- 测试数据
def make_room(count=6, settings=None):
    room = ClassRoom(cid="test", name="测试班", students=[], settings=default_settings(settings))
    for index in range(count):
        room.students.append(Student(sid="s%d" % index, name="同学%02d" % index))
    return room


def make_student(name, group=GROUP_NORMAL, weight=1.0, active=True):
    return Student(sid=new_id(), name=name, group=group, weight=weight, active=active)


# ---------------------------------------------------------------- 导入
def test_importer():
    section("导入清洗")
    check("split_text_fields 多分隔符", len(importer.split_text_fields("甲\n乙,丙、丁\t戊")) == 5)
    check("双空格也能拆", importer.split_text_fields("张某    李某") == ["张某", "李某"])
    check("保留单个空格（'张 三' 是一个人）", importer.split_text_fields("张 三") == ["张 三"])

    check("剥序号 '1. 张三'", importer.clean_name("1. 张三") == "张三")
    check("剥序号 '2）李四'", importer.clean_name("2）李四") == "李四")
    check("剥括号备注", importer.clean_name("王五（组长）") == "王五")
    check("表头丢弃", importer.clean_name("姓名") is None)
    check("纯数字丢弃", importer.clean_name("12") is None)
    check("性别列丢弃", importer.clean_name("男") is None)
    check("全空白丢弃", importer.clean_name("   \u3000 ") is None)
    check("说明文字丢弃 '以下是60个人名：'", importer.clean_name("以下是60个人名：") is None)
    check("说明文字丢弃 '名单如下'", importer.clean_name("名单如下") is None)
    check("说明文字丢弃 '共61人'", importer.clean_name("共61人") is None)

    result = importer.normalize_entries(["张三", "张 三", "张三 ", "李四"])
    check("按归一化去重", len(result.names) == 2 and result.duplicates == 2,
          "names=%s dup=%s" % (result.names, result.duplicates))

    result = importer.import_text("姓名\n1. 张三\n2. 李四\n男")
    check("整段文本导入", result.names == ["张三", "李四"], str(result.names))

    # 文件：GBK 的 txt（老电脑最常见）
    checks_dir = os.path.join(ROOT, "ClassData", "_checks")
    os.makedirs(checks_dir, exist_ok=True)
    txt_path = os.path.join(checks_dir, "gbk.txt")
    with open(txt_path, "wb") as handle:
        handle.write("陈一\n林二\n".encode("gbk"))
    result = importer.import_file(txt_path)
    check("GBK txt 导入", result.names == ["陈一", "林二"], str(result.names))

    csv_path = os.path.join(checks_dir, "roster.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as handle:
        handle.write("序号,姓名,性别\n1,张三,男\n2,李四,女\n")
    result = importer.import_file(csv_path)
    check("CSV 只取姓名列", result.names == ["张三", "李四"], str(result.names))

    try:
        import openpyxl  # noqa: F401
        has_openpyxl = True
    except Exception:
        has_openpyxl = False
    if has_openpyxl:
        from openpyxl import Workbook

        xlsx_path = os.path.join(checks_dir, "roster.xlsx")
        book = Workbook()
        sheet = book.active
        sheet.append(["姓名"])
        sheet.append(["赵六"])
        sheet.append(["钱七"])
        book.save(xlsx_path)
        result = importer.import_file(xlsx_path)
        check("xlsx 导入", result.names == ["赵六", "钱七"], str(result.names))
    else:
        print("  [skip] xlsx 导入（本机没装 openpyxl，交给 CI 验证）")

    try:
        importer.import_file(os.path.join(checks_dir, "x.pdf"))
        check("不支持的扩展名要报错", False)
    except importer.ImportError_:
        check("不支持的扩展名要报错", True)


# ---------------------------------------------------------------- 有效池
def test_pool():
    section("有效池")
    room = make_room(6)
    room.students[1].active = False
    progress = Progress(
        cid=room.cid,
        date="2026-12-02",
        drawn=[room.students[4].sid],
        absent=[room.students[2].sid],
        excluded=[room.students[3].sid],
    )

    pool = pool_mod.build_pool(room, progress, replace=False)
    stats = pool.stats
    check("不放回：总数 6", stats["total"] == 6, str(stats))
    check("不放回：停用 1", stats["inactive"] == 1, str(stats))
    check("不放回：请假 1", stats["absent"] == 1, str(stats))
    check("不放回：免抽 1", stats["excluded"] == 1, str(stats))
    check("不放回：已抽 1", stats["drawn"] == 1, str(stats))
    check("不放回：可选 2", len(pool.students) == 2, str(len(pool.students)))

    pool = pool_mod.build_pool(room, progress, replace=True)
    check("放回：已抽的人回到池里（可选 3）", len(pool.students) == 3, str(len(pool.students)))

    empty = make_room(2)
    empty.students[0].active = False
    empty.students[1].active = False
    pool = pool_mod.build_pool(empty, Progress(cid=empty.cid))
    check("全员停用算空池", pool.is_empty())
    check("空池提示说人话", "停用" in pool_mod.describe_empty(pool), pool_mod.describe_empty(pool))


# ---------------------------------------------------------------- 随机
def test_random():
    section("随机模式")
    room = make_room(20)
    engine = Engine(rng=random.Random(20261202))
    progress = Progress(cid=room.cid, date="2026-12-02")

    seen = set()
    repeated = False
    for _ in range(20):
        result = engine.draw(room, progress, count=5, mode=MODE_RANDOM, replace=True)
        names = result.names()
        if len(set(names)) != len(names):
            repeated = True
        for student in result.picked:
            seen.add(student.sid)
    check("连抽 5 人同批不重复", not repeated)
    check("放回模式能覆盖到所有人", len(seen) == 20, "%d/20" % len(seen))

    progress = Progress(cid=room.cid, date="2026-12-02")
    result = engine.draw(room, progress, count=5, mode=MODE_RANDOM, replace=False)
    check("不放回正常抽 5 人", len(result.picked) == 5 and result.reason == "")
    for student in result.picked:
        progress.mark_drawn(student.sid)
    result = engine.draw(room, progress, count=30, mode=MODE_RANDOM, replace=False)
    check("抽超量时按剩余人数给", len(result.picked) == 15, str(len(result.picked)))
    check("抽超量标记 partial", result.reason == REASON_PARTIAL, result.reason)


# ---------------------------------------------------------------- 加权
def test_weighted():
    section("加权模式")
    room = ClassRoom(cid="w", name="加权班", students=[], settings=default_settings())
    heavy = make_student("同学甲", weight=5.0)
    light = make_student("同学乙", weight=0.1)
    room.students = [heavy, light]

    engine = Engine(rng=random.Random(7))
    progress = Progress(cid=room.cid, date="2026-12-02")
    counts = {heavy.sid: 0, light.sid: 0}
    for _ in range(2000):
        result = engine.draw(room, progress, count=1, mode=MODE_WEIGHTED, replace=True)
        counts[result.picked[0].sid] += 1
    check("权重 5.0 明显压过 0.1",
          counts[heavy.sid] > counts[light.sid] * 5,
          "heavy=%d light=%d" % (counts[heavy.sid], counts[light.sid]))

    # 分层系数：好学生 3 倍
    room2 = ClassRoom(cid="w2", name="分层班", students=[], settings=default_settings())
    room2.settings["group_weights"] = {GROUP_NORMAL: 1.0, GROUP_GOOD: 3.0, "naughty": 1.0}
    normal = make_student("同学丙", group=GROUP_NORMAL)
    good = make_student("同学丁", group=GROUP_GOOD)
    room2.students = [normal, good]
    counts = {normal.sid: 0, good.sid: 0}
    for _ in range(600):
        result = engine.draw(room2, progress, count=1, mode=MODE_WEIGHTED, replace=True)
        counts[result.picked[0].sid] += 1
    check("好学生系数生效", counts[good.sid] > counts[normal.sid] * 1.5,
          "good=%d normal=%d" % (counts[good.sid], counts[normal.sid]))

    result = engine.draw(make_room(10), progress, count=4, mode=MODE_WEIGHTED, replace=False)
    check("加权连抽 4 人不重复", len({student.sid for student in result.picked}) == 4)


# ---------------------------------------------------------------- 幽灵
def test_ghost():
    section("幽灵保护")
    original = ghost.GHOST_DIGESTS
    # 用虚构占位名注入一条幽灵摘要（测试结束后还原）
    ghost.GHOST_DIGESTS = (crypto.ghost_digest("占位同学A"),)
    ghost._digest_cache = None
    try:
        check("摘要命中", ghost.is_ghost("占位同学A"))
        check("带空格也命中", ghost.is_ghost("占位 同学A"))
        check("无关的人不命中", not ghost.is_ghost("同学01"))

        room = ClassRoom(cid="g", name="幽灵班", students=[], settings=default_settings())
        room.students = [make_student("占位同学A")] + [make_student("同学%02d" % i) for i in range(5)]
        pool = pool_mod.build_pool(room, Progress(cid=room.cid))
        check("幽灵被单独放一边", len(pool.students) == 5 and len(pool.ghosts) == 1)

        engine = Engine(rng=random.Random(11))
        hit = 0
        for _ in range(300):
            result = engine.draw(room, Progress(cid=room.cid), count=1, mode=MODE_RANDOM, replace=True)
            if result.picked and result.picked[0].name == "占位同学A":
                hit += 1
        check("有别人可抽时幽灵 0 命中", hit == 0, "hit=%d" % hit)

        lone = ClassRoom(cid="g2", name="只剩幽灵", students=[], settings=default_settings())
        lone.students = [make_student("占位同学A")]
        result = engine.draw(lone, Progress(cid=lone.cid), count=1, mode=MODE_RANDOM, replace=True)
        check("只剩幽灵时仍能抽（不卡死）", result.ok and result.picked[0].name == "占位同学A")

        skip_room = ClassRoom(cid="g3", name="跳过开关", students=[], settings=default_settings())
        skip_room.settings["ghost_skip"] = True
        skip_room.students = [make_student("占位同学A")]
        pool = pool_mod.build_pool(skip_room, Progress(cid=skip_room.cid))
        check("幽灵跳过开关生效", pool.is_empty())
    finally:
        ghost.GHOST_DIGESTS = original
        ghost._digest_cache = None


# ---------------------------------------------------------------- 对外接口
def test_facade():
    section("引擎外观")
    engine = Engine(rng=random.Random(3))
    empty = ClassRoom(cid="e", name="空班", students=[], settings=default_settings())
    result = engine.draw(empty, Progress(cid="e"))
    check("空名单返回 pool_empty", result.reason == REASON_EMPTY and not result.ok)
    check("空名单有人话提示", "名单是空的" in result.message, result.message)

    room = make_room(3)
    result = engine.draw(room, Progress(cid=room.cid))
    check("默认按班级设置抽 1 人", len(result.picked) == 1)
    check("返回池子统计", result.pool.stats["total"] == 3)


def main():
    print("阶段 2 冒烟测试（python %s）" % sys.version.split()[0])
    test_importer()
    test_pool()
    test_random()
    test_weighted()
    test_ghost()
    test_facade()

    print("\n通过 %d 项，失败 %d 项" % (len(PASSED), len(FAILED)))
    if FAILED:
        for label in FAILED:
            print("  失败：%s" % label)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
