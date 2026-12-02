# -*- coding: utf-8 -*-
"""生成幽灵名单摘要，输出可直接粘进 app/engine/ghost.py 的 GHOST_DIGESTS。

用法（在项目根目录）：
    python tools/ghost_hash.py 张三 李四 王五

注意：
  * 输出里不含明文姓名，只有摘要，可以放心贴进源码。
  * 本文件属于"生成工具"，随代码一起发布也无妨——它不含任何名单。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.crypto import ghost_digest  # noqa: E402


def main(argv):
    names = [item for item in argv[1:] if item.strip()]
    if not names:
        print("用法：python tools/ghost_hash.py 姓名1 姓名2 ...")
        return 1

    print("把下面几行粘进 app/engine/ghost.py 的 GHOST_DIGESTS：")
    print("")
    for name in names:
        print('    "%s",' % ghost_digest(name))
    print("")
    print("共 %d 条。提示：摘要不可逆，忘了原名就只能重新生成列表。" % len(names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
