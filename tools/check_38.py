# -*- coding: utf-8 -*-
"""3.8 语法门禁：必须在 Python 3.8.10 上跑得起来。

为什么要自己写
--------------
vermin 主要看 AST 里"需要哪个版本"的特征，`list[str]`、`X | None` 这类
**运行时才报错**的写法它不一定抓得到（实测 `x: list[str]` + `.removeprefix()`
被判成 3.6，等于没拦）。而 CI 里真正能保命的是两件事：

1. `compileall` —— 3.8 解释器读不懂的语法（match、海象以外的新语法）直接红；
2. 这个脚本 —— 用 AST 找 3.9+ 才有的写法，不做正则，避免把注释里的
   `list[str]` 当成代码。

检查项
------
- 注解里用内置泛型：list[...] / dict[...] / set[...] / tuple[...] / type[...]
- 注解里用联合运算符：X | None（3.10 的写法，3.9 也不能用）
- str.removeprefix / str.removesuffix（3.9+）
- functools.cache（3.9+，cache 是 lru_cache(maxsize=None) 的简写）
- import zoneinfo / graphlib（3.9+）

用法：python tools/check_38.py [路径...]  默认检查 app tools main.py
"""

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TARGETS = ["app", "tools", "main.py"]

BUILTIN_GENERICS = {"list", "dict", "set", "tuple", "type", "frozenset", "deque"}
NEW_MODULES = {"zoneinfo", "graphlib"}
REMOVED_STR_METHODS = {"removeprefix", "removesuffix"}


def _ensure_utf8_output():
    """GitHub 的 Windows runner 上，Python 3.8 的 stdout 是 cp1252。

    直接 print 中文会抛 UnicodeEncodeError（连错误信息本身都打不出来），
    所以先把输出流改成 utf-8；改不了就退回英文，宁可难看也不能崩。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001 —— 老环境没有 reconfigure 时忽略
            pass


def _iter_python_files(targets):
    for target in targets:
        path = target if os.path.isabs(target) else os.path.join(ROOT, target)
        if os.path.isfile(path) and path.endswith(".py"):
            yield path
            continue
        for folder, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in {"__pycache__", ".pkgs", ".git", "dist", "build"}]
            for name in files:
                if name.endswith(".py"):
                    yield os.path.join(folder, name)


def _describe(node):
    try:
        return ast.unparse(node)
    except Exception:  # noqa: BLE001 —— 3.8 没有 unparse，退化成类型名
        return type(node).__name__


def _check_annotation(node, problems, path, context):
    if node is None:
        return
    for child in ast.walk(node):
        if isinstance(child, ast.Subscript):
            base = child.value
            if isinstance(base, ast.Name) and base.id in BUILTIN_GENERICS:
                problems.append(
                    (path, child.lineno, "%s 里的 %s 需要 3.9（用 typing.%s 代替）"
                     % (context, _describe(child), base.id.capitalize()))
                )
        elif isinstance(child, ast.BinOp) and isinstance(child.op, ast.BitOr):
            problems.append(
                (path, child.lineno, "%s 里的 X | Y 联合类型需要 3.10（用 typing.Optional/Union）"
                 % context)
            )


class _Visitor(ast.NodeVisitor):
    def __init__(self, path):
        self.path = path
        self.problems = []

    def _annotations(self, node):
        for arg in list(node.args.args) + list(node.args.kwonlyargs) + list(node.args.posonlyargs):
            _check_annotation(arg.annotation, self.problems, self.path, "函数参数 %s" % arg.arg)
        if node.args.vararg is not None:
            _check_annotation(node.args.vararg.annotation, self.problems, self.path, "*args")
        if node.args.kwarg is not None:
            _check_annotation(node.args.kwarg.annotation, self.problems, self.path, "**kwargs")
        _check_annotation(node.returns, self.problems, self.path, "返回值")

    def visit_FunctionDef(self, node):
        self._annotations(node)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        self._annotations(node)
        self.generic_visit(node)

    def visit_AnnAssign(self, node):
        _check_annotation(node.annotation, self.problems, self.path, "变量注解")
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr in REMOVED_STR_METHODS:
            self.problems.append(
                (self.path, node.lineno, ".%s() 需要 3.9" % node.attr)
            )
        if node.attr == "cache" and isinstance(node.value, ast.Name) and node.value.id == "functools":
            self.problems.append(
                (self.path, node.lineno, "functools.cache 需要 3.9（用 lru_cache 代替）")
            )
        self.generic_visit(node)

    def visit_Import(self, node):
        for alias in node.names:
            if alias.name.split(".")[0] in NEW_MODULES:
                self.problems.append(
                    (self.path, node.lineno, "import %s 需要 3.9" % alias.name)
                )

    def visit_ImportFrom(self, node):
        module = (node.module or "").split(".")[0]
        if module in NEW_MODULES:
            self.problems.append(
                (self.path, node.lineno, "from %s import ... 需要 3.9" % module)
            )
        for alias in node.names:
            if module == "functools" and alias.name == "cache":
                self.problems.append(
                    (self.path, node.lineno, "functools.cache 需要 3.9（用 lru_cache 代替）")
                )


def main(argv):
    _ensure_utf8_output()
    targets = argv[1:] or DEFAULT_TARGETS
    problems = []
    checked = 0

    for path in _iter_python_files(targets):
        relative = os.path.relpath(path, ROOT)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=relative)
        except SyntaxError as error:
            problems.append((relative, error.lineno or 0, "语法错误：%s" % error.msg))
            continue
        except OSError as error:
            problems.append((relative, 0, "读不了文件：%s" % error))
            continue
        visitor = _Visitor(relative)
        visitor.visit(tree)
        problems.extend(visitor.problems)
        checked += 1

    if problems:
        print("发现 %d 处 3.9+ 写法（Python 3.8.10 上会报错）：" % len(problems))
        for path, line, message in problems:
            print("  %s:%d  %s" % (path, line, message))
        return 1

    print("通过：%d 个文件都只用 3.8 及以下语法" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
