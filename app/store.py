# -*- coding: utf-8 -*-
"""数据仓库：所有班级/进度的落盘与读取，唯一入口。

目录布局（全部位于"数据目录"下，默认 <EXE目录>\\ClassData）：
    ClassData/
        config.json          全局设置（明文，便于老师手工排查）
        classes/
            index.dat        班级索引（加密）
            <cid>.dat        单个班级（加密）
        progress/
            <cid>_<date>.dat 某班某天的进度（加密）
        logs/                按天的运行日志（阶段 4 接入）
        _trash/              删除的班级移到这里，不直接销毁

为什么一个班级一个文件：天然隔离，某个班级文件损坏不会连累其他班级，
也便于老师把单个文件拷走或恢复。
"""
import json
import os
import shutil

from app import crypto, util
from app.models import ClassRoom, Progress, default_settings, new_id

INDEX_FILE = "index.dat"


class StoreError(Exception):
    """数据读写失败（目录不可写、文件损坏等）。"""


def _dumps(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class Store(object):
    def __init__(self, data_dir):
        if not data_dir:
            raise StoreError("未指定数据目录")
        self.data_dir = os.path.abspath(data_dir)
        self.classes_dir = os.path.join(self.data_dir, "classes")
        self.progress_dir = os.path.join(self.data_dir, "progress")
        self.logs_dir = os.path.join(self.data_dir, "logs")
        self.trash_dir = os.path.join(self.data_dir, "_trash")
        for path in (self.data_dir, self.classes_dir, self.progress_dir, self.logs_dir):
            util.safe_makedirs(path)

    # ------------------------------------------------------------------
    # 底层读写
    # ------------------------------------------------------------------
    def _read_encrypted(self, path):
        if not os.path.isfile(path):
            return None
        try:
            with open(path, "rb") as handle:
                blob = handle.read()
        except OSError as exc:
            raise StoreError("读取失败：%s（%s）" % (path, exc))
        if not blob:
            return None
        try:
            plain = crypto.decrypt(blob)
        except crypto.CryptoError as exc:
            raise StoreError("数据文件损坏：%s（%s）" % (os.path.basename(path), exc))
        try:
            return json.loads(plain.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise StoreError("数据内容无法解析：%s（%s）" % (os.path.basename(path), exc))

    def _write_encrypted(self, path, payload):
        blob = crypto.encrypt(_dumps(payload).encode("utf-8"))
        try:
            util.atomic_write_bytes(path, blob)
        except OSError as exc:
            raise StoreError("写入失败：%s（%s）" % (path, exc))

    # ------------------------------------------------------------------
    # 班级
    # ------------------------------------------------------------------
    def _index_path(self):
        return os.path.join(self.classes_dir, INDEX_FILE)

    def _scan_classes(self):
        """索引丢失/损坏时的兜底：扫目录重建，宁可慢也不丢班级。"""
        found = []
        if not os.path.isdir(self.classes_dir):
            return found
        for name in sorted(os.listdir(self.classes_dir)):
            if not name.endswith(".dat") or name == INDEX_FILE:
                continue
            try:
                payload = self._read_encrypted(os.path.join(self.classes_dir, name))
                room = ClassRoom.from_dict(payload) if payload else None
            except StoreError:
                continue
            if room is not None:
                entry = room.meta()
                entry["file"] = name
                found.append(entry)
        return found

    def load_index(self):
        payload = None
        try:
            payload = self._read_encrypted(self._index_path())
        except StoreError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("classes"), list):
            return payload
        entries = self._scan_classes()
        index = {"schema": 1, "classes": entries}
        if entries:
            # 顺手修复索引；修复失败不影响本次读取
            try:
                self._write_encrypted(self._index_path(), index)
            except StoreError:
                pass
        return index

    def _save_index(self, entries):
        self._write_encrypted(self._index_path(), {"schema": 1, "classes": entries})

    def list_classes(self):
        return list(self.load_index().get("classes") or [])

    def _class_path(self, cid):
        return os.path.join(self.classes_dir, "%s.dat" % cid)

    def load_class(self, cid):
        payload = self._read_encrypted(self._class_path(cid))
        if payload is None:
            raise StoreError("班级不存在或文件已丢失：%s" % cid)
        try:
            return ClassRoom.from_dict(payload)
        except (ValueError, TypeError) as exc:
            raise StoreError("班级数据无法解析：%s（%s）" % (cid, exc))

    def save_class(self, room):
        if not room.cid:
            room.cid = new_id()
        room.touch()
        self._write_encrypted(self._class_path(room.cid), room.to_dict())
        self._upsert_index(room)
        return room

    def create_class(self, name, students=None):
        room = ClassRoom(
            cid=new_id(),
            name=(name or "").strip() or "未命名班级",
            created_at=util.utc_iso(),
            updated_at=util.utc_iso(),
            students=list(students or []),
            settings=default_settings(),
        )
        return self.save_class(room)

    def rename_class(self, cid, name):
        room = self.load_class(cid)
        room.name = (name or "").strip() or room.name
        return self.save_class(room)

    def delete_class(self, cid):
        """软删除：文件移入 _trash 并打时间戳，误删还能捞回来。"""
        path = self._class_path(cid)
        if not os.path.isfile(path):
            raise StoreError("班级不存在：%s" % cid)
        util.safe_makedirs(self.trash_dir)
        stamp = util.utc_iso().replace(":", "").replace("-", "")
        target = os.path.join(self.trash_dir, "%s_%s.dat" % (cid, stamp))
        try:
            shutil.move(path, target)
        except OSError as exc:
            raise StoreError("删除失败：%s（%s）" % (cid, exc))
        self._remove_from_index(cid)
        return target

    def _upsert_index(self, room):
        index = self.load_index()
        entries = [entry for entry in index.get("classes") or [] if entry.get("cid") != room.cid]
        entry = room.meta()
        entry["file"] = "%s.dat" % room.cid
        entries.append(entry)
        entries.sort(key=lambda item: str(item.get("name") or ""))
        self._save_index(entries)

    def _remove_from_index(self, cid):
        index = self.load_index()
        entries = [entry for entry in index.get("classes") or [] if entry.get("cid") != cid]
        self._save_index(entries)

    # ------------------------------------------------------------------
    # 进度
    # ------------------------------------------------------------------
    def _progress_path(self, cid, date):
        return os.path.join(self.progress_dir, "%s_%s.dat" % (cid, date))

    def load_progress(self, cid, date=None):
        date = date or util.local_date()
        payload = None
        try:
            payload = self._read_encrypted(self._progress_path(cid, date))
        except StoreError:
            payload = None
        if payload is None:
            return Progress(cid=cid, date=date, updated_at=util.utc_iso())
        try:
            progress = Progress.from_dict(payload)
        except (ValueError, TypeError):
            return Progress(cid=cid, date=date, updated_at=util.utc_iso())
        progress.cid = cid
        progress.date = date
        return progress

    def save_progress(self, progress):
        if not progress.cid or not progress.date:
            raise StoreError("进度缺少班级或日期，拒绝保存")
        progress.updated_at = util.utc_iso()
        self._write_encrypted(self._progress_path(progress.cid, progress.date), progress.to_dict())
        return progress

    def list_progress_dates(self, cid):
        prefix = "%s_" % cid
        dates = []
        if not os.path.isdir(self.progress_dir):
            return dates
        for name in os.listdir(self.progress_dir):
            if name.startswith(prefix) and name.endswith(".dat"):
                dates.append(name[len(prefix): -len(".dat")])
        dates.sort(reverse=True)
        return dates

    def iter_progress(self, cid):
        """按日期从旧到新遍历该班所有进度文件（统计导出用）。"""
        result = []
        for date in sorted(self.list_progress_dates(cid)):
            result.append(self.load_progress(cid, date))
        return result

    # ------------------------------------------------------------------
    # 维护
    # ------------------------------------------------------------------
    def stats(self):
        """体积/数量统计，供设置页与导出使用。"""
        total = 0
        files = 0
        for root, _dirs, names in os.walk(self.data_dir):
            for name in names:
                path = os.path.join(root, name)
                try:
                    total += os.path.getsize(path)
                    files += 1
                except OSError:
                    continue
        return {"files": files, "bytes": total, "classes": len(self.list_classes())}


__all__ = ["Store", "StoreError", "INDEX_FILE"]
