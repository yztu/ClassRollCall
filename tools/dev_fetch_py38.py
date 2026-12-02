# -*- coding: utf-8 -*-
"""把 32 位 / cp38 的依赖装进 D:\\code\\tooling\\py38-32（绿色，不碰系统环境）。

本机没有管理员权限装 Python 3.8，也不允许 pip 用系统临时目录，
所以：用 python.org 的 embeddable zip（无安装器、无注册表）+ 直接解 wheel。
"""

import json
import os
import sys
import urllib.request
import zipfile

TARGET = r"D:\code\tooling\py38-32"
SITE = os.path.join(TARGET, "Lib", "site-packages")
CACHE = r"D:\code\tooling\downloads\wheels32"

# (包名, 版本范围说明, 文件名过滤)
SPECS = [
    ("PyQt5", (5, 15, 11), lambda n: "cp38-abi3-win32" in n),
    ("PyQt5-Qt5", (5, 15, 2), lambda n: n.endswith("-py3-none-win32.whl")),
    ("PyQt5-sip", None, lambda n: "win32" in n and ("cp38" in n or "abi3" in n)),
    ("openpyxl", (3, 1, 5), lambda n: n.endswith("-none-any.whl")),
    ("et-xmlfile", None, lambda n: n.endswith("-none-any.whl")),
    ("pyinstaller", (6, 11, 1), lambda n: n.endswith("-py3-none-win32.whl")),
    ("pyinstaller-hooks-contrib", None, lambda n: n.endswith("-none-any.whl")),
    ("altgraph", None, lambda n: n.endswith("-none-any.whl")),
    ("pefile", None, lambda n: n.endswith("-none-any.whl")),
    ("pywin32-ctypes", None, lambda n: n.endswith("-none-any.whl")),
    # packaging 26 用了 3.9+ 的 X | Y 运行时语法，3.8 上必须用 24.0
    ("packaging", (24, 0), lambda n: n.endswith("-none-any.whl")),
    # PyInstaller 6 在 3.8 上要 importlib_metadata 的后移植版本
    # （3.8 的 importlib.metadata 还没有 packages_distributions）
    ("importlib-metadata", (7, 2, 1), lambda n: n.endswith("-none-any.whl")),
    ("zipp", (3, 19, 2), lambda n: n.endswith("-none-any.whl")),
]


def _json(package, version=None):
    url = "https://pypi.org/pypi/%s/json" % package
    if version:
        url = "https://pypi.org/pypi/%s/%s/json" % (package, version)
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def _pick(package, version, filt):
    if version:
        data = _json(package, ".".join(str(part) for part in version))
        files = data["urls"]
    else:
        data = _json(package)
        files = []
        for release in data["releases"].values():
            files.extend(release)
    candidates = [f for f in files if f["filename"].endswith(".whl") and filt(f["filename"])]
    if not candidates:
        raise SystemExit("找不到 wheel：%s %s" % (package, version))
    # 版本号大的优先
    candidates.sort(key=lambda f: f.get("upload_time", ""))
    return candidates[-1]


def main():
    os.makedirs(SITE, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    for package, version, filt in SPECS:
        chosen = _pick(package, version, filt)
        path = os.path.join(CACHE, chosen["filename"])
        if not os.path.exists(path):
            with urllib.request.urlopen(chosen["url"], timeout=180) as response:
                with open(path, "wb") as handle:
                    handle.write(response.read())
        with zipfile.ZipFile(path) as archive:
            archive.extractall(SITE)
        print("ok  %s" % chosen["filename"])

    # embeddable 版靠 ._pth 决定 sys.path，默认不含 site-packages
    pth = os.path.join(TARGET, "python38._pth")
    with open(pth, "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write("python38.zip\n")
        handle.write(".\n")
        handle.write("Lib\\site-packages\n")
        handle.write("\n")
        handle.write("import site\n")
    print("patched", pth)


if __name__ == "__main__":
    sys.exit(main())
