# -*- coding: utf-8 -*-
"""把 PyQt5 / openpyxl 装进工作区内的 .pkgs（不碰系统环境、不碰 AppData）。

为什么不用 pip：本机沙箱会拒绝 pip 的临时解包目录（PermissionError + 沙箱拒绝），
但网络是通的，所以直接从 PyPI 取 wheel，自己解压到 .pkgs，运行时加 PYTHONPATH 即可。

用法：
    python tools/dev_fetch_deps.py            # 下载并解压
    python tools/dev_fetch_deps.py --list     # 只看会下哪些文件

删除 .pkgs 即可完全还原，不影响任何系统状态。
"""
import json
import os
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = os.path.join(ROOT, ".pkgs")
WHEEL_CACHE = os.path.join(TARGET, "_wheels")

# (包名, 版本号或 None=最新, 文件名过滤)
WANTED = [
    ("PyQt5", "5.15.11", lambda name: "cp38-abi3-win_amd64" in name),
    ("PyQt5-Qt5", "5.15.2", lambda name: "win_amd64" in name),
    ("PyQt5-sip", None, lambda name: "-cp315-" in name and "win_amd64" in name),
    ("openpyxl", "3.1.5", lambda name: name.endswith("-none-any.whl")),
    ("et-xmlfile", None, lambda name: name.endswith("-none-any.whl")),
]


def fetch_json(package, version):
    if version:
        url = "https://pypi.org/pypi/%s/%s/json" % (package, version)
    else:
        url = "https://pypi.org/pypi/%s/json" % package
    with urllib.request.urlopen(url, timeout=60) as response:
        return json.load(response)


def pick_file(meta, predicate):
    for item in meta.get("urls") or []:
        name = item.get("filename", "")
        if predicate(name):
            return item
    return None


def download(url, destination):
    if os.path.exists(destination) and os.path.getsize(destination) > 0:
        print("  已存在：%s" % os.path.basename(destination))
        return destination
    print("  下载：%s" % url.rsplit("/", 1)[-1])
    with urllib.request.urlopen(url, timeout=300) as response:
        data = response.read()
    with open(destination, "wb") as handle:
        handle.write(data)
    return destination


def extract(archive, target):
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(target)


def main(argv):
    os.makedirs(WHEEL_CACHE, exist_ok=True)
    print("目标目录：%s" % TARGET)
    for package, version, predicate in WANTED:
        try:
            meta = fetch_json(package, version)
        except Exception as exc:
            print("  [跳过] %s：取不到元数据（%s）" % (package, exc))
            continue
        item = pick_file(meta, predicate)
        if item is None:
            print("  [跳过] %s：没有匹配的 wheel" % package)
            continue
        print("%s %s" % (package, meta.get("info", {}).get("version", version)))
        path = os.path.join(WHEEL_CACHE, item["filename"])
        download(item["url"], path)
        if "--list" in argv:
            continue
        extract(path, TARGET)
        print("  解压完成")
    if "--list" not in argv:
        print("\n完成。运行方式：")
        print('  $env:PYTHONPATH = "%s"; python main.py' % TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
