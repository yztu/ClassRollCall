# -*- coding: utf-8 -*-
"""点名统计导出（CSV）。

老师要的是能被 Excel 直接双击打开的文件，所以：
- 编码用 utf-8-sig（Excel 不然会把中文显示成乱码）；
- 列名用中文，第一行是表头；
- 只导出统计结果，不导出任何权重算法细节。
"""
import csv
import io
import os

from app import util
from app.models import GROUP_LABELS

__all__ = ["HEADERS", "collect_rows", "build_csv", "export_csv"]

HEADERS = ["姓名", "分组", "权重", "今日次数", "累计次数", "最后抽中时间"]


def _local_text(moment):
    if moment is None:
        return ""
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")


def collect_rows(room, progresses):
    """把「班级 + 历史进度列表」压成一张统计表。

    progresses: 该班按日期从旧到新的 Progress 列表（Store.iter_progress）。
    """
    today = util.local_date()
    today_counts = {}
    total_counts = {}
    last_seen = {}
    for progress in progresses:
        counts = progress.draw_counts()
        for sid, count in counts.items():
            total_counts[sid] = total_counts.get(sid, 0) + count
            if progress.date == today:
                today_counts[sid] = today_counts.get(sid, 0) + count
        for sid, ts in progress.history:
            moment = util.parse_iso(ts)
            if moment is None:
                continue
            if sid not in last_seen or moment > last_seen[sid]:
                last_seen[sid] = moment

    rows = []
    for student in room.students:
        rows.append(
            [
                student.name,
                GROUP_LABELS.get(student.group, student.group),
                "%.2f" % float(student.weight),
                today_counts.get(student.sid, 0),
                total_counts.get(student.sid, 0),
                _local_text(last_seen.get(student.sid)),
            ]
        )
    return rows


def build_csv(rows):
    """返回 CSV 文本（带 BOM 由调用方决定，这里给纯文本便于测试）。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(HEADERS)
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def export_csv(path, room, progresses):
    """写文件并返回行数。目录不存在会自动创建。"""
    rows = collect_rows(room, progresses)
    folder = os.path.dirname(os.path.abspath(path))
    util.safe_makedirs(folder)
    data = ("\ufeff" + build_csv(rows)).encode("utf-8")
    util.atomic_write_bytes(path, data)
    return len(rows)
