# -*- coding: utf-8 -*-
"""阶段 5 自检：显卡判定 / 内存读取 / Aero / 环境合成 / NTP / 日志。

不需要联网：NTP 用本地回环上的假服务器验证偏移计算。
"""
import os
import re
import shutil
import socket
import struct
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import logging_setup, perf, util  # noqa: E402
from app.net import ntp  # noqa: E402
from app.win32 import aero, gpu, mem  # noqa: E402

PASSED = 0
FAILED = 0


def check(label, condition, detail=""):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print("  ok   %s" % label)
    else:
        FAILED += 1
        print("  FAIL %s %s" % (label, detail))


def section(title):
    print("\n[%s]" % title)


# --------------------------------------------------------------------- 显卡判定
def check_gpu():
    section("显卡判定（合成名称，不依赖真实硬件）")
    weak = [
        "Intel(R) HD Graphics",
        "Intel(R) HD Graphics 3000",
        "Intel(R) HD Graphics 4000",
        "Intel(R) HD Graphics 530",
        "Intel(R) UHD Graphics 605",
        "Intel(R) HD Graphics Family",
        "NVIDIA GeForce GT 610",
        "NVIDIA GeForce GT 710",
        "Microsoft Basic Display Adapter",
        "标准 VGA 图形适配器",
    ]
    fine = [
        "Intel(R) HD Graphics 620",
        "Intel(R) UHD Graphics",
        "Intel(R) UHD Graphics 630",
        "Intel(R) Iris(R) Xe Graphics",
        "Intel(R) Arc(TM) A770 Graphics",
        "AMD Radeon HD 7850",
        "NVIDIA GeForce RTX 3060",
        "NVIDIA GeForce GTX 1650",
    ]
    for name in weak:
        check("弱：%s" % name, gpu.is_weak_adapter(name), "判定为可用")
    for name in fine:
        check("强：%s" % name, not gpu.is_weak_adapter(name), "被误判为弱")

    check("软渲染识别", gpu.is_software_renderer("Microsoft Basic Display Adapter"))
    check("描述包含提示", "（" in gpu.describe("Microsoft Basic Display Adapter"))

    adapters = gpu.enumerate_adapters()
    check("能枚举到显卡", isinstance(adapters, list), repr(adapters))
    if adapters:
        check("显卡有名字", bool(adapters[0].get("name")), repr(adapters[0]))
    result = gpu.needs_light_render()
    check("needs_light_render 返回字典", isinstance(result, dict) and "light" in result)


# --------------------------------------------------------------------- 内存
def check_memory():
    section("内存")
    status = mem.memory_status()
    check("总内存 > 0", status.get("total", 0) > 0, str(status))
    check("可用内存 >= 0", status.get("available", 0) >= 0, str(status))
    installed = mem.installed_memory()
    check("物理内存容量可读（KB->字节）", installed == 0 or installed > 1024 * 1024, str(installed))
    before = mem.own_memory_mb()
    ok = mem.empty_working_set()
    after = mem.own_memory_mb()
    check("自身工作集瘦身成功", ok is True, str(ok))
    check("读取自身内存占用", after >= 0 and before >= 0, "%s -> %s" % (before, after))
    light = mem.needs_light_render()
    check("内存判定结构", isinstance(light, dict) and "light" in light, repr(light))


# --------------------------------------------------------------------- Aero
def check_aero():
    section("Aero / 系统版本")
    version = aero.windows_version()
    check("能读系统版本", isinstance(version, tuple) and len(version) == 2, repr(version))
    check("Win7 判定不抛异常", isinstance(aero.is_windows_7(), bool))
    check("合成状态可查询", isinstance(aero.composition_enabled(), bool))
    result = aero.needs_light_render()
    check("Aero 判定结构", isinstance(result, dict) and "light" in result, repr(result))


# --------------------------------------------------------------------- 环境合成
def check_perf():
    section("环境合成（app/perf.py）")
    perf.reset_cache()
    report = perf.detect()
    for key in ("light", "reasons", "fps", "gpu", "memory_total_mb"):
        check("字段 %s" % key, key in report, repr(report))
    check("帧率在允许区间", report["fps"] in (perf.theme.FPS_MIN, perf.theme.FPS_DEFAULT), str(report["fps"]))
    if report["light"]:
        check("轻量模式帧率取最小值", report["fps"] == perf.theme.FPS_MIN, str(report["fps"]))
        check("轻量模式有原因", bool(report["reasons"]), repr(report["reasons"]))
    cached = perf.detect()
    check("探测结果有缓存", cached is report or cached.get("fps") == report.get("fps"))


# --------------------------------------------------------------------- NTP
class FakeNtpServer(threading.Thread):
    """本地假 NTP：回包里的时间戳比本机快 offset 秒。"""

    def __init__(self, offset):
        threading.Thread.__init__(self)
        self.daemon = True
        self.offset = offset
        self.port = 0
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.bind(("127.0.0.1", 0))
        self.port = self._socket.getsockname()[1]
        self._stop = False

    def run(self):
        self._socket.settimeout(2.0)
        while not self._stop:
            try:
                _data, address = self._socket.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                return
            now = time.time() + self.offset
            seconds = int(now) + ntp.NTP_UNIX_DELTA
            fraction = int((now - int(now)) * 4294967296)
            header = b"\x1b" + 31 * b"\0"  # 前 32 字节：LI/VN/Mode + 各种字段
            stamp = struct.pack("!II", seconds, fraction)
            # 32-39 是接收时间戳，40-47 是发送时间戳，两个都填同一个时间
            packet = header + stamp + stamp
            try:
                self._socket.sendto(packet, address)
            except OSError:
                return

    def stop(self):
        self._stop = True
        try:
            self._socket.close()
        except OSError:
            pass


def check_ntp():
    section("NTP 偏移计算")
    server = FakeNtpServer(offset=3.25)
    server.start()
    offset, error = ntp.query("127.0.0.1", timeout=2.0, port=server.port)
    server.stop()
    check("查询成功", offset is not None, error)
    if offset is not None:
        check("偏移计算正确（期望 ~3.25s）", abs(offset - 3.25) < 0.2, "实际 %.3f" % offset)

    util.set_clock_offset(0.0)
    bad = ntp.query("127.0.0.1", timeout=0.2, port=9)
    check("连不上时返回错误而不是抛异常", bad[0] is None and bool(bad[1]), repr(bad))

    offset, source = ntp.best_offset(["127.0.0.1"], timeout=0.2, port=9)
    check("全部失败返回 None", offset is None and bool(source), repr((offset, source)))


# --------------------------------------------------------------------- 日志
def check_logging():
    section("日志（UTC 时间戳 + 按天文件）")
    data_dir = os.path.join(ROOT, "ClassData", "_selftest_logs")
    if os.path.isdir(data_dir):
        shutil.rmtree(data_dir, ignore_errors=True)
    util.set_clock_offset(0.0)
    logger = logging_setup.setup(data_dir, echo=False)
    logger.info("抽选完成", count=3, mode="weighted")
    logger.warning("时钟校准失败", error="timeout")

    log_dir = os.path.join(data_dir, "logs")
    files = [name for name in os.listdir(log_dir) if name.endswith(".log")]
    check("按天生成日志文件", len(files) == 1, repr(files))

    if files:
        path = os.path.join(log_dir, files[0])
        content = open(path, "r", encoding="utf-8").read()
        lines = [line for line in content.splitlines() if line.strip()]
        check("写入了两行", len(lines) == 2, repr(lines))
        pattern = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z \[INFO\]")
        check("时间戳是 ISO-8601 UTC", bool(pattern.match(lines[0])), lines[0] if lines else "")
        check("字段被记录", "count=3" in lines[0] and "mode=weighted" in lines[0], lines[0] if lines else "")
        check("日志里没有学生姓名", "同学" not in content and "学生" not in content)

    util.set_clock_offset(0.0)
    time.sleep(0.01)
    check("默认日志对象可用", logging_setup.get() is not None)


def main():
    check_gpu()
    check_memory()
    check_aero()
    check_perf()
    check_ntp()
    check_logging()
    print("\n通过 %d 项，失败 %d 项。" % (PASSED, FAILED))
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    import app.perf as perf_module  # noqa: F401  保证 perf 已被导入

    sys.exit(main())
