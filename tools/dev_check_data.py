# -*- coding: utf-8 -*-
"""数据层冒烟测试（开发期用，不参与打包）。

跑法：python tools/dev_check_data.py
覆盖：加密往返/篡改检出、班级 CRUD、索引丢失自愈、进度读写、
      重复姓名、脏数据容错、软删除。

注意：只在"工作区内的临时子目录"里折腾，不碰真实 ClassData 数据。
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import crypto, paths, util  # noqa: E402
from app.models import ClassRoom, Progress, Student  # noqa: E402
from app.store import Store  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    if condition:
        print("  [ok]   %s %s" % (label, detail))
    else:
        print("  [FAIL] %s %s" % (label, detail))
        FAILURES.append(label)


def test_crypto():
    print("== 加密 ==")
    payload = ("张三,李四,王五," * 200).encode("utf-8")
    blob = crypto.encrypt(payload)
    check("往返一致", crypto.decrypt(blob) == payload, "%d 字节" % len(payload))
    check("密文与明文不同", blob[len(blob) // 2:] not in payload)

    tampered = bytearray(blob)
    tampered[40] ^= 0xFF
    try:
        crypto.decrypt(bytes(tampered))
        check("篡改检出", False)
    except crypto.CryptoError:
        check("篡改检出", True)

    try:
        crypto.decrypt(b"not-our-file")
        check("非法文件头", False)
    except crypto.CryptoError:
        check("非法文件头", True)

    a = crypto.ghost_digest("张 三")
    b = crypto.ghost_digest(" 张三 ")
    c = crypto.ghost_digest("张三")
    check("姓名比对一致", a == b == c, a[:12])
    check("空串归一化", crypto.normalize_name("\u3000 张  三 ") == "张 三")
    check("比对口径去空白", crypto.normalize_key("\u3000 张  三 ") == "张三")


def test_store(root):
    print("== 仓库 ==")
    store = Store(root)
    check("空车出厂", store.list_classes() == [])

    students = []
    for index in range(50):
        students.append(Student(name="学生%02d" % index, group="normal"))
    students.append(Student(name="  重 复 名 ", group="good"))
    students.append(Student(name="重复名"))  # 归一化后同名：允许存在，引擎层去重
    room = store.create_class("高一(3)班", students)
    check("建班", len(room.students) == 52, "cid=%s" % room.cid)

    loaded = store.load_class(room.cid)
    check("读回学生数", len(loaded.students) == 52)
    check("姓名已清洗", loaded.find_by_name("重复名") is not None)

    # 进度
    progress = store.load_progress(room.cid)
    first = loaded.students[0].sid
    progress.mark_drawn(first)
    progress.set_absent(loaded.students[1].sid, True)
    store.save_progress(progress)
    again = store.load_progress(room.cid)
    check("进度往返", again.drawn == [first] and len(again.absent) == 1)
    check("放回单人", again.release(first) and not again.drawn)
    again.clear_absent()
    check("清空请假", again.absent == [])

    # 索引自愈：删掉索引文件后应能从班级文件重建
    index_file = os.path.join(store.classes_dir, "index.dat")
    os.remove(index_file)
    rebuilt = store.load_index()
    check("索引自愈", len(rebuilt.get("classes") or []) == 1)

    # 索引损坏：写入垃圾字节后同样应自愈
    with open(index_file, "wb") as handle:
        handle.write(b"garbage-not-encrypted")
    rebuilt = store.load_index()
    check("索引损坏自愈", len(rebuilt.get("classes") or []) == 1)

    # 密文文件里不应出现明文姓名
    with open(os.path.join(store.classes_dir, "%s.dat" % room.cid), "rb") as handle:
        raw = handle.read()
    check("落盘无明文姓名", "学生00".encode("utf-8") not in raw)

    # 软删除
    target = store.delete_class(room.cid)
    check("软删除入回收站", os.path.isfile(target) and store.list_classes() == [])

    # 脏数据容错
    dirty = {
        "cid": "dirty1",
        "name": "脏数据班",
        "students": [
            {"name": "正常"},
            {"name": "   "},
            "字符串不是对象",
            {"name": "坏分组", "group": "外星人", "weight": "abc"},
        ],
        "settings": "不是字典",
    }
    dirty_room = ClassRoom.from_dict(dirty)
    check("脏数据容错", len(dirty_room.students) == 2, "%d 人" % len(dirty_room.students))
    check("非法分组回退普通", dirty_room.students[1].group == "normal")
    check("非法权重回退默认", dirty_room.students[1].weight == 1.0)


def test_config(root):
    from app import config

    print("== 设置 ==")
    settings = config.load_settings(root)
    check("默认退出策略", settings.get("exit_policy") == config.EXIT_ASK)
    settings["theme_mode"] = "乱写的值"
    settings["corner_style"] = "cut"
    settings["log_retain_days"] = "不是数字"
    saved = config.save_settings(root, settings)
    check("非法值被纠正", saved["theme_mode"] == config.THEME_AUTO and saved["log_retain_days"] == 120)
    reloaded = config.load_settings(root)
    check("设置往返", reloaded["theme_mode"] == config.THEME_AUTO and reloaded["corner_style"] == "cut")

    # 损坏的设置文件不应该影响启动
    with open(config.settings_path(root), "w", encoding="utf-8") as handle:
        handle.write("{坏掉的 JSON")
    check("损坏设置回退默认", config.load_settings(root)["exit_policy"] == config.EXIT_ASK)


def main():
    root = os.path.join(paths.exe_dir(), "_devcheck_data")
    shutil.rmtree(root, ignore_errors=True)
    try:
        test_crypto()
        test_store(root)
        test_config(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("")
    if FAILURES:
        print("失败 %d 项：%s" % (len(FAILURES), ", ".join(FAILURES)))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
