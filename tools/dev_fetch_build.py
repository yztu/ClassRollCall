# -*- coding: utf-8 -*-
"""把 PyInstaller 及打包期依赖取到 .pkgs（不装系统环境）。

用法：python tools/dev_fetch_build.py
之后：$env:PYTHONPATH=".pkgs"; python -m PyInstaller build.spec --noconfirm
"""
import json
import os
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, ".pkgs")
WHEEL_CACHE = os.path.join(TARGET, "_wheels")

WANTED = [
    ("pyinstaller", None, lambda n: n.endswith("-py3-none-win_amd64.whl")),
    ("pyinstaller-hooks-contrib", None, lambda n: n.endswith("-none-any.whl")),
    ("altgraph", None, lambda n: n.endswith("-none-any.whl")),
    ("packaging", None, lambda n: n.endswith("-none-any.whl")),
    ("pefile", None, lambda n: n.endswith("-none-any.whl") or "win_amd64" in n),
    ("pywin32-ctypes", None, lambda n: n.endswith("-none-any.whl")),
    ("setuptools", None, lambda n: n.endswith("-none-any.whl")),
]


def main():
    os.makedirs(WHEEL_CACHE, exist_ok=True)
    for package, version, predicate in WANTED:
        url = "https://pypi.org/pypi/%s/%s/json" % (package, version) if version else \
            "https://pypi.org/pypi/%s/json" % package
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                meta = json.load(response)
        except Exception as exc:
            print("[跳过] %s：%s" % (package, exc))
            continue
        item = None
        for candidate in meta.get("urls") or []:
            if predicate(candidate.get("filename", "")):
                item = candidate
                break
        if item is None:
            print("[跳过] %s：没有匹配的 wheel" % package)
            continue
        path = os.path.join(WHEEL_CACHE, item["filename"])
        if not (os.path.exists(path) and os.path.getsize(path) > 0):
            print("下载 %s" % item["filename"])
            with urllib.request.urlopen(item["url"], timeout=600) as response:
                data = response.read()
            with open(path, "wb") as handle:
                handle.write(data)
        with zipfile.ZipFile(path) as bundle:
            bundle.extractall(TARGET)
        print("解压 %s" % item["filename"])
    print("完成")


if __name__ == "__main__":
    sys.exit(main())
