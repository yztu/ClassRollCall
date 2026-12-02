# -*- coding: utf-8 -*-
"""名单导入：txt / csv / xlsx / 剪贴板，统一清洗成"干净姓名列表"。

清洗规则（都是踩过的坑，改之前先看测试）：
  1. 去掉 BOM、首尾引号、尾随逗号、制表符、全角空格
  2. 去掉行首序号："1. 张三"、"1、张三"、"1 张三" 都能剥成 "张三"
  3. 去掉括号备注："张三（组长）" -> "张三"
  4. 丢弃表头词（姓名/名字/序号/学号/性别…）、纯数字、性别值、过长的句子
  5. 按归一化后的姓名去重（"张 三" 与 "张三" 视为同一人）

设计上不猜语义：只认"看起来像姓名"的单元，剩下的交给导入预览让老师改。
"""
import csv
import io
import os
import re
from dataclasses import dataclass, field
from typing import List, Optional

from app import crypto

HEADER_WORDS = frozenset((
    "姓名", "名字", "学生姓名", "学生名字", "名称", "学生", "同学",
    "序号", "编号", "学号", "班级", "性别", "备注", "组别", "分数",
    "name", "student", "student name", "no", "id", "index", "sex", "gender",
))

NON_NAME_WORDS = frozenset((
    "男", "女", "男生", "女生", "male", "female", "合计", "小计", "总计",
))

#: 行首序号：1. 1、 1) 1） 1- 1: 1： 1, 1，
_LEADING_NUMBER = re.compile(r"^\s*\d{1,3}\s*[\.、,，:：\)）\-—]\s*")
#: 行首序号 + 空格："1 张三"
_LEADING_NUMBER_SPACE = re.compile(r"^\s*\d{1,3}\s+(?=\S)")
#: 括号备注（中英文括号）
_PAREN_NOTE = re.compile(r"[（(][^（()）]{0,20}[)）]")
#: 用于把一行里用两格以上空白分开的名字拆开（"张三    李四"）
_MULTI_SPACE = re.compile(r"\s{2,}")
#: 说明文字（不是姓名）："以下是60个人名："、"名单如下"、"共61人"、"学生名单"
_PREAMBLE = re.compile(
    r"(人名|名单|如下|以下|下面|共\s*\d+\s*人|\d+\s*个人)"
)
#: 文本分隔符
_FIELD_SPLIT = re.compile(r"[,，;；、\t]+")

STRIP_CHARS = " \u3000\t\r\n\"'“”‘’*·•-—_"

NAME_MIN = 2
NAME_MAX = 24

SUPPORTED_EXTS = (".txt", ".csv", ".xlsx", ".xlsm")


class ImportError_(Exception):
    """导入失败（扩展名不支持、文件读不了、缺少 excel 依赖等）。"""


@dataclass
class ImportResult(object):
    names: List[str] = field(default_factory=list)
    duplicates: int = 0
    skipped: List[str] = field(default_factory=list)
    source: str = ""

    def __len__(self):
        return len(self.names)

    def summary(self):
        return "识别 %d 人，去重 %d，忽略 %d 条（来源：%s）" % (
            len(self.names), self.duplicates, len(self.skipped), self.source
        )


def clean_name(raw) -> Optional[str]:
    """把一格原始文本清洗成姓名；不像姓名就返回 None。"""
    if raw is None:
        return None
    text = str(raw).replace("\ufeff", "").strip(STRIP_CHARS)
    if not text:
        return None

    text = _PAREN_NOTE.sub("", text).strip(STRIP_CHARS)
    text = _LEADING_NUMBER.sub("", text)
    text = _LEADING_NUMBER_SPACE.sub("", text)
    text = crypto.normalize_name(text).strip(STRIP_CHARS)
    if not text:
        return None

    lowered = text.lower()
    if lowered in HEADER_WORDS or text in HEADER_WORDS:
        return None
    if lowered in NON_NAME_WORDS or text in NON_NAME_WORDS:
        return None
    # 说明文字不是姓名："以下是60个人名："、"名单如下"、"共61人"
    if _PREAMBLE.search(text):
        return None
    if text.isdigit():
        return None
    if len(text) < NAME_MIN or len(text) > NAME_MAX:
        return None
    if not _has_word_char(text):
        return None
    return text


def _has_word_char(text):
    for char in text:
        if char.isalpha() or "\u4e00" <= char <= "\u9fff":
            return True
    return False


def split_text_fields(text):
    """把一段文本切成候选字段：先按行，再按分隔符，再按多空格。"""
    fields = []
    for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line.strip():
            continue
        for part in _FIELD_SPLIT.split(line):
            for piece in _MULTI_SPACE.split(part):
                piece = piece.strip()
                if piece:
                    fields.append(piece)
    return fields


def normalize_entries(raw_items, source=""):
    """把候选字段列表清洗、去重成 ImportResult。"""
    result = ImportResult(source=source)
    seen = set()
    for item in raw_items:
        name = clean_name(item)
        if name is None:
            text = str(item).strip()
            if text:
                result.skipped.append(text[:40])
            continue
        key = crypto.normalize_key(name)
        if key in seen:
            result.duplicates += 1
            continue
        seen.add(key)
        result.names.append(name)
    return result


def import_text(text, source="粘贴板"):
    """从纯文本/粘贴内容导入。"""
    return normalize_entries(split_text_fields(text), source=source)


# ----------------------------------------------------------------------
# 文件
# ----------------------------------------------------------------------
def _decode(data):
    """按 UTF-8(BOM) -> UTF-8 -> GB18030 顺序尝试解码。

    GB18030 是 GBK 的超集，优先用它就能同时覆盖 GBK/GB2312 的老文件。
    """
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _read_bytes(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise ImportError_("文件读不了：%s（%s）" % (path, exc))


def import_text_file(path):
    text = _decode(_read_bytes(path))
    return normalize_entries(split_text_fields(text), source=os.path.basename(path))


def import_csv(path):
    text = _decode(_read_bytes(path))
    try:
        sample = text[:4096]
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    fields = []
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        fields.extend(row)
    return normalize_entries(fields, source=os.path.basename(path))


def import_xlsx(path):
    try:
        from openpyxl import load_workbook
    except Exception:
        raise ImportError_(
            "缺少 openpyxl，无法读取 Excel。请用 txt/csv，或安装 openpyxl 后重试。"
        )

    try:
        workbook = load_workbook(filename=path, read_only=True, data_only=True)
    except Exception as exc:
        raise ImportError_("Excel 打不开：%s（%s）" % (os.path.basename(path), exc))

    fields = []
    try:
        sheet = workbook[workbook.sheetnames[0]]
        for row in sheet.iter_rows(values_only=True):
            for cell in row:
                if cell is None:
                    continue
                text = str(cell).strip()
                if text:
                    fields.append(text)
    finally:
        try:
            workbook.close()
        except Exception:
            pass
    return normalize_entries(fields, source=os.path.basename(path))


def import_file(path):
    """按扩展名分发。不支持的格式抛 ImportError_，由界面提示。"""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTS:
        raise ImportError_("不支持的格式：%s（支持 %s）" % (ext or "无扩展名", "/".join(SUPPORTED_EXTS)))
    if ext == ".txt":
        return import_text_file(path)
    if ext == ".csv":
        return import_csv(path)
    return import_xlsx(path)


def build_students(names, group="normal"):
    """把姓名列表变成 Student 对象（sid 由模型层生成）。"""
    from app.models import Student

    return [Student(name=name, group=group) for name in names]


__all__ = [
    "ImportError_",
    "ImportResult",
    "SUPPORTED_EXTS",
    "clean_name",
    "split_text_fields",
    "normalize_entries",
    "import_text",
    "import_file",
    "import_csv",
    "import_xlsx",
    "import_text_file",
    "build_students",
]
