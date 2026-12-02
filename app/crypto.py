# -*- coding: utf-8 -*-
"""数据层加密（零第三方依赖，故意不用 cryptography）。

定位说明（写给以后的自己，也写给老师）：
    这层加密的目标是"别让同学用记事本直接看到名单"，
    不是密码学意义上的安全存储。主密钥由程序内常量派生，
    能读到源码的人就能解密。因此请勿在此存放真正敏感的信息。

文件格式：
    MAGIC(4) + nonce(16) + tag(32) + ciphertext(N)

算法：
    keystream = HMAC-SHA256(k_enc, nonce || counter) 拼接
    ciphertext = plaintext XOR keystream
    tag = HMAC-SHA256(k_mac, nonce || ciphertext)

之所以自己拼流加密，是因为 32 位 Python 3.8 下装 cryptography 轮子风险高，
而 hashlib/hmac 属于标准库，打包体积为 0。
"""
import hashlib
import hmac
import os

MAGIC = b"CRC1"
NONCE_LEN = 16
TAG_LEN = 32

# 程序内置主口令与 KDF 盐：改动任一常量都会导致旧数据无法解密，
# 发布后请勿再动（真要动必须写迁移代码）。
_APP_SECRET = b"ClassRollCall::portable::v1::2026"
_KDF_SALT = b"ClassRollCall::kdf-salt::v1"
_KDF_ITERATIONS = 60000

# 幽灵保护用盐：与数据加密分离，避免"解密数据就能反推幽灵哈希"。
GHOST_SALT = b"ClassRollCall::ghost::v1"

_master_key_cache = None


class CryptoError(Exception):
    """密文损坏、被截断或密钥不匹配。"""


def _master_key():
    """PBKDF2 派生主密钥，进程内缓存（每次启动只算一次）。"""
    global _master_key_cache
    if _master_key_cache is None:
        _master_key_cache = hashlib.pbkdf2_hmac(
            "sha256", _APP_SECRET, _KDF_SALT, _KDF_ITERATIONS, dklen=32
        )
    return _master_key_cache


def _subkey(label, nonce):
    """按用途与随机数派生子密钥，保证同一个 nonce 下加密钥≠认证钥。"""
    return hmac.new(_master_key(), label + nonce, hashlib.sha256).digest()


def _keystream(key, nonce, length):
    """生成与明文等长的密钥流；按 32 字节一块递增计数器。"""
    if length <= 0:
        return b""
    chunks = []
    produced = 0
    counter = 0
    while produced < length:
        block = hmac.new(key, nonce + counter.to_bytes(8, "big"), hashlib.sha256).digest()
        chunks.append(block)
        produced += len(block)
        counter += 1
    return b"".join(chunks)[:length]


def _xor(data, stream):
    return bytes(byte ^ mask for byte, mask in zip(data, stream))


def encrypt(plain):
    """加密一段字节串，返回可直接落盘的密文。"""
    if not isinstance(plain, (bytes, bytearray)):
        raise TypeError("plain 必须是 bytes")
    plain = bytes(plain)
    nonce = os.urandom(NONCE_LEN)
    key_enc = _subkey(b"enc", nonce)
    key_mac = _subkey(b"mac", nonce)
    cipher = _xor(plain, _keystream(key_enc, nonce, len(plain)))
    tag = hmac.new(key_mac, nonce + cipher, hashlib.sha256).digest()
    return MAGIC + nonce + tag + cipher


def decrypt(blob):
    """校验认证标签并解密；任何不一致都抛 CryptoError，不返回半成品。"""
    if not isinstance(blob, (bytes, bytearray)):
        raise TypeError("blob 必须是 bytes")
    blob = bytes(blob)
    if len(blob) < len(MAGIC) + NONCE_LEN + TAG_LEN:
        raise CryptoError("密文长度不足，文件可能被截断")
    if blob[: len(MAGIC)] != MAGIC:
        raise CryptoError("文件头不匹配，不是本程序的数据文件")

    body = blob[len(MAGIC):]
    nonce = body[:NONCE_LEN]
    tag = body[NONCE_LEN: NONCE_LEN + TAG_LEN]
    cipher = body[NONCE_LEN + TAG_LEN:]

    key_mac = _subkey(b"mac", nonce)
    expected = hmac.new(key_mac, nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise CryptoError("数据校验失败，文件已损坏或被外部修改")

    key_enc = _subkey(b"enc", nonce)
    return _xor(cipher, _keystream(key_enc, nonce, len(cipher)))


def is_encrypted_blob(blob):
    """快速判断一个文件是否像本程序的密文（4 字节魔数 + 最小长度）。"""
    if not blob:
        return False
    return len(blob) >= len(MAGIC) + NONCE_LEN + TAG_LEN and blob[: len(MAGIC)] == MAGIC


def salted_sha256(text, salt=None):
    """加盐 SHA-256 十六进制摘要。

    用途之一：幽灵保护名单只以这种摘要形式出现在代码/数据里，
    明文姓名永远不落盘。
    """
    if isinstance(text, str):
        raw = text.encode("utf-8")
    else:
        raw = bytes(text)
    salt = GHOST_SALT if salt is None else salt
    return hashlib.sha256(salt + raw).hexdigest()


def normalize_name(name):
    """姓名归一化（显示用）：去首尾空白、合并中间空白、全角空格转半角。

    展示与落盘用这个结果；**比对**请用 normalize_key，
    否则"张 三"与"张三"会被当成两个人。
    """
    text = str(name or "")
    text = text.replace("\u3000", " ").replace("\t", " ")
    return " ".join(text.split())


def normalize_key(name):
    """姓名归一化（比对用）：在显示归一化基础上再去掉所有空白。

    中文名里的空格几乎总是录入噪音，去掉后再比对才不会漏判；
    英文名两端同样处理，比对口径一致，不会产生误判。
    """
    return "".join(normalize_name(name).split())


def ghost_digest(name):
    """幽灵保护用的摘要：比对口径归一化后再加盐哈希。"""
    return salted_sha256(normalize_key(name))


__all__ = [
    "CryptoError",
    "GHOST_SALT",
    "encrypt",
    "decrypt",
    "is_encrypted_blob",
    "salted_sha256",
    "normalize_name",
    "normalize_key",
    "ghost_digest",
]
