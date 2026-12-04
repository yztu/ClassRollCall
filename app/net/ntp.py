# -*- coding: utf-8 -*-
"""极简 SNTP 客户端（只用标准库）。

只做一件事：问出"本机时钟比标准时间快/慢了多少秒"。绝不修改系统时间，
改时间属于百宝箱里的提权操作（tools/elevated_ops.py）。

报文格式见 RFC 4330：48 字节，首字节 0x1B => LI=0, VN=3, Mode=3(客户端)。
"""
import socket
import struct
import time
from typing import List, Optional, Tuple

NTP_PORT = 123
NTP_PACKET_SIZE = 48
# NTP 纪元(1900-01-01) 与 Unix 纪元(1970-01-01) 相差的秒数
NTP_UNIX_DELTA = 2208988800

# 国内可达的公共 NTP（不依赖任何第三方库，也不写入注册表）
DEFAULT_HOSTS = (
    "ntp.aliyun.com",
    "cn.pool.ntp.org",
    "time.windows.com",
)


def _to_unix(seconds, fraction):
    # type: (int, int) -> float
    return float(seconds - NTP_UNIX_DELTA) + float(fraction) / 4294967296.0


def query(host, timeout=1.5, port=NTP_PORT):
    # type: (str, float, int) -> Tuple[Optional[float], str]
    """问一次时间，返回 (偏移秒数, 错误信息)。偏移 = 标准时间 - 本机时间。"""
    packet = b"\x1b" + 47 * b"\0"
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(timeout)
    try:
        # 先完成 DNS 解析，避免把解析耗时算进包往返时间
        addr_info = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_DGRAM)
        if not addr_info:
            return None, "无法解析主机地址"
        target_addr = addr_info[0][4]
        sent = time.time()
        client.sendto(packet, target_addr)
        data, _address = client.recvfrom(1024)
        received = time.time()
    except (socket.timeout, OSError) as error:
        return None, str(error)
    finally:
        client.close()

    if len(data) < NTP_PACKET_SIZE:
        return None, "回包太短"

    # 字段偏移：接收时间戳 32、发送时间戳 40，各 8 字节（秒 + 小数）
    receive_seconds, receive_fraction = struct.unpack("!II", data[32:40])
    transmit_seconds, transmit_fraction = struct.unpack("!II", data[40:48])
    if transmit_seconds == 0 or receive_seconds == 0:
        return None, "服务器没给时间戳"

    server_receive = _to_unix(receive_seconds, receive_fraction)
    server_transmit = _to_unix(transmit_seconds, transmit_fraction)

    # 标准的 NTP 偏移公式；扣除服务器处理耗时的影响
    offset = ((server_receive - sent) + (server_transmit - received)) / 2.0
    return offset, ""


def best_offset(hosts=None, timeout=1.5, port=NTP_PORT):
    # type: (Optional[List[str]], float, int) -> Tuple[Optional[float], str]
    """依次问几个服务器，取第一个成功的。全部失败返回 (None, 最后的错误)。"""
    targets = list(hosts or DEFAULT_HOSTS)
    last_error = ""
    for host in targets:
        offset, error = query(host, timeout=timeout, port=port)
        if offset is not None:
            return offset, host
        last_error = "%s: %s" % (host, error)
    return None, last_error or "所有时间服务器都没有响应"


def apply_offset(offset):
    # type: (float) -> None
    """把偏移量交给 util，让后续日志时间戳都用校准后的 UTC。"""
    from app import util

    util.set_clock_offset(offset)


def sync(timeout=1.5, hosts=None, port=NTP_PORT):
    # type: (float, Optional[List[str]], int) -> dict
    """后台校时入口：问时间 -> 记到 util。返回结果字典便于写日志。"""
    started = time.time()
    offset, detail = best_offset(hosts=hosts, timeout=timeout, port=port)
    elapsed_ms = int((time.time() - started) * 1000)
    if offset is None:
        return {
            "ok": False,
            "offset": 0.0,
            "source": "",
            "error": detail,
            "elapsed_ms": elapsed_ms,
        }
    apply_offset(offset)
    return {
        "ok": True,
        "offset": offset,
        "source": detail,
        "error": "",
        "elapsed_ms": elapsed_ms,
    }
