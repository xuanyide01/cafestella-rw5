#!/usr/bin/env python3
"""
Pure-Python implementation of Kirikiri Hxv4 key derivation, index decryption,
and filename/path hashing (BLAKE2s-256 + SipHash-2-4) for CafeStella [Steam].
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import zlib
from pathlib import Path
from typing import Any


def _rotr64(x: int, n: int) -> int:
    return ((x >> n) | ((x << (64 - n)) & 0xFFFFFFFFFFFFFFFF)) & 0xFFFFFFFFFFFFFFFF


def _f_blamka(x: int, y: int) -> int:
    m = 0xFFFFFFFF
    xy = (x & m) * (y & m)
    return (x + y + 2 * xy) & 0xFFFFFFFFFFFFFFFF


def _g_round(v: list[int], a: int, b: int, c: int, d: int) -> None:
    v[a] = _f_blamka(v[a], v[b])
    v[d] = _rotr64(v[d] ^ v[a], 32)
    v[c] = _f_blamka(v[c], v[d])
    v[b] = _rotr64(v[b] ^ v[c], 24)
    v[a] = _f_blamka(v[a], v[b])
    v[d] = _rotr64(v[d] ^ v[a], 16)
    v[c] = _f_blamka(v[c], v[d])
    v[b] = _rotr64(v[b] ^ v[c], 63)


def _argon2_compress(x: list[int], y: list[int]) -> list[int]:
    r = [x[i] ^ y[i] for i in range(128)]
    z = list(r)
    for row in range(8):
        base = row * 16
        w = z[base:base + 16]
        _g_round(w, 0, 4, 8, 12)
        _g_round(w, 1, 5, 9, 13)
        _g_round(w, 2, 6, 10, 14)
        _g_round(w, 3, 7, 11, 15)
        _g_round(w, 0, 5, 10, 15)
        _g_round(w, 1, 6, 11, 12)
        _g_round(w, 2, 7, 8, 13)
        _g_round(w, 3, 4, 9, 14)
        z[base:base + 16] = w
    for col in range(8):
        idx = [row * 16 + col * 2 + k for row in range(8) for k in (0, 1)]
        w = [z[i] for i in idx]
        _g_round(w, 0, 4, 8, 12)
        _g_round(w, 1, 5, 9, 13)
        _g_round(w, 2, 6, 10, 14)
        _g_round(w, 3, 7, 11, 15)
        _g_round(w, 0, 5, 10, 15)
        _g_round(w, 1, 6, 11, 12)
        _g_round(w, 2, 7, 8, 13)
        _g_round(w, 3, 4, 9, 14)
        for j, i in enumerate(idx):
            z[i] = w[j]
    return [z[i] ^ r[i] for i in range(128)]


def _blake2b_long(data: bytes, out_len: int) -> bytes:
    prefix = struct.pack("<I", out_len) + data
    if out_len <= 64:
        return hashlib.blake2b(prefix, digest_size=out_len).digest()
    r = (out_len + 31) // 32 - 2
    v = hashlib.blake2b(prefix, digest_size=64).digest()
    chunks = [v[:32]]
    for _ in range(1, r):
        v = hashlib.blake2b(v, digest_size=64).digest()
        chunks.append(v[:32])
    rem = out_len - 32 * r
    v = hashlib.blake2b(v, digest_size=rem).digest()
    chunks.append(v)
    return b"".join(chunks)


def argon2i_v13(password: bytes, salt: bytes, m_kib: int = 8, t_cost: int = 3, p: int = 1, tag_len: int = 64) -> bytes:
    assert p == 1 and m_kib >= 8
    SLICE_COUNT = 4
    q = m_kib
    segment_len = q // SLICE_COUNT

    parts = [
        struct.pack("<IIIIII", p, tag_len, m_kib, t_cost, 0x13, 1),
        struct.pack("<I", len(password)), password,
        struct.pack("<I", len(salt)), salt,
        struct.pack("<I", 0),
        struct.pack("<I", 0),
    ]
    h0 = hashlib.blake2b(b"".join(parts), digest_size=64).digest()

    blocks: list[list[int]] = [[0] * 128 for _ in range(q)]
    for j in (0, 1):
        blk_bytes = _blake2b_long(h0 + struct.pack("<II", j, 0), 1024)
        blocks[j] = list(struct.unpack("<128Q", blk_bytes))

    zero_block = [0] * 128

    for pass_num in range(t_cost):
        for sl in range(SLICE_COUNT):
            addr_blocks: list[int] = []
            num_addr_blocks = (segment_len + 127) // 128
            for ctr in range(1, num_addr_blocks + 1):
                inp = [pass_num, 0, sl, q, t_cost, 1, ctr] + [0] * 121
                tmp = _argon2_compress(zero_block, inp)
                out = _argon2_compress(zero_block, tmp)
                addr_blocks.extend(out)

            start_idx = 2 if (pass_num == 0 and sl == 0) else 0
            for idx in range(start_idx, segment_len):
                j_cur = sl * segment_len + idx
                j_prev = (j_cur - 1) % q
                pseudo = addr_blocks[idx]
                j1 = pseudo & 0xFFFFFFFF
                if pass_num == 0:
                    w_size = sl * segment_len + idx - 1
                    ref_start = 0
                else:
                    w_size = q - segment_len + idx - 1
                    ref_start = ((sl + 1) % SLICE_COUNT) * segment_len
                x_val = (j1 * j1) >> 32
                y_val = (w_size * x_val) >> 32
                zz = w_size - 1 - y_val
                j_ref = (ref_start + zz) % q

                new_blk = _argon2_compress(blocks[j_prev], blocks[j_ref])
                if pass_num == 0:
                    blocks[j_cur] = new_blk
                else:
                    blocks[j_cur] = [blocks[j_cur][k] ^ new_blk[k] for k in range(128)]

    final_bytes = struct.pack("<128Q", *blocks[q - 1])
    return _blake2b_long(final_bytes, tag_len)


def _rotl32(v: int, c: int) -> int:
    return ((v << c) & 0xFFFFFFFF) | (v >> (32 - c))


def _chacha_quarter(s: list[int], a: int, b: int, c: int, d: int) -> None:
    s[a] = (s[a] + s[b]) & 0xFFFFFFFF; s[d] = _rotl32(s[d] ^ s[a], 16)
    s[c] = (s[c] + s[d]) & 0xFFFFFFFF; s[b] = _rotl32(s[b] ^ s[c], 12)
    s[a] = (s[a] + s[b]) & 0xFFFFFFFF; s[d] = _rotl32(s[d] ^ s[a], 8)
    s[c] = (s[c] + s[d]) & 0xFFFFFFFF; s[b] = _rotl32(s[b] ^ s[c], 7)


def _chacha20_rounds(state: list[int]) -> list[int]:
    w = list(state)
    for _ in range(10):
        _chacha_quarter(w, 0, 4, 8, 12)
        _chacha_quarter(w, 1, 5, 9, 13)
        _chacha_quarter(w, 2, 6, 10, 14)
        _chacha_quarter(w, 3, 7, 11, 15)
        _chacha_quarter(w, 0, 5, 10, 15)
        _chacha_quarter(w, 1, 6, 11, 12)
        _chacha_quarter(w, 2, 7, 8, 13)
        _chacha_quarter(w, 3, 4, 9, 14)
    return w


def hchacha20(key32: bytes, nonce16: bytes) -> bytes:
    const = struct.unpack("<4I", b"expand 32-byte k")
    k = struct.unpack("<8I", key32)
    n = struct.unpack("<4I", nonce16)
    state = list(const + k + n)
    w = _chacha20_rounds(state)
    return struct.pack("<8I", w[0], w[1], w[2], w[3], w[12], w[13], w[14], w[15])


def chacha20_legacy_xor(key32: bytes, nonce8: bytes, data: bytes, initial_counter: int = 1) -> bytes:
    const = struct.unpack("<4I", b"expand 32-byte k")
    k = struct.unpack("<8I", key32)
    n = struct.unpack("<2I", nonce8[:8])
    out = bytearray(len(data))
    counter = initial_counter
    for off in range(0, len(data), 64):
        c_lo = counter & 0xFFFFFFFF
        c_hi = (counter >> 32) & 0xFFFFFFFF
        state = list(const + k + (c_lo, c_hi) + n)
        w = _chacha20_rounds(state)
        ks = struct.pack("<16I", *((w[i] + state[i]) & 0xFFFFFFFF for i in range(16)))
        chunk = data[off:off + 64]
        for j, b in enumerate(chunk):
            out[off + j] = b ^ ks[j]
        counter += 1
    return bytes(out)


def siphash24(data: bytes, k0: int = 0, k1: int = 0) -> int:
    v0 = 0x736F6D6570736575 ^ k0
    v1 = 0x646F72616E646F6D ^ k1
    v2 = 0x6C7967656E657261 ^ k0
    v3 = 0x7465646279746573 ^ k1

    def rotl64(x: int, b: int) -> int:
        return ((x << b) & 0xFFFFFFFFFFFFFFFF) | (x >> (64 - b))

    def sipround() -> None:
        nonlocal v0, v1, v2, v3
        v0 = (v0 + v1) & 0xFFFFFFFFFFFFFFFF
        v1 = rotl64(v1, 13) ^ v0
        v0 = rotl64(v0, 32)
        v2 = (v2 + v3) & 0xFFFFFFFFFFFFFFFF
        v3 = rotl64(v3, 16) ^ v2
        v0 = (v0 + v3) & 0xFFFFFFFFFFFFFFFF
        v3 = rotl64(v3, 21) ^ v0
        v2 = (v2 + v1) & 0xFFFFFFFFFFFFFFFF
        v1 = rotl64(v1, 17) ^ v2
        v2 = rotl64(v2, 32)

    length = len(data)
    end = length - (length % 8)
    for off in range(0, end, 8):
        m = struct.unpack_from("<Q", data, off)[0]
        v3 ^= m
        sipround()
        sipround()
        v0 ^= m

    b_last = (length & 0xFF) << 56
    rem = data[end:]
    for i, byte_val in enumerate(rem):
        b_last |= byte_val << (8 * i)

    v3 ^= b_last
    sipround()
    sipround()
    v0 ^= b_last
    v2 ^= 0xFF
    sipround()
    sipround()
    sipround()
    sipround()
    return (v0 ^ v1 ^ v2 ^ v3) & 0xFFFFFFFFFFFFFFFF


def calculate_path_hash(pathname: str, salt: str = "xp3hnp") -> str:
    raw = (pathname.lower() + salt).encode("utf-16le")
    val = siphash24(raw, 0, 0)
    return val.to_bytes(8, "little").hex()


def calculate_file_hash(filename: str, salt: str = "xp3hnp") -> str:
    raw = (filename.lower() + salt).encode("utf-16le")
    return hashlib.blake2s(raw, digest_size=32).hexdigest()


def triple32(v: int) -> int:
    v &= 0xFFFFFFFF
    v ^= v >> 17
    v = (v * 0xED5AD4BB) & 0xFFFFFFFF
    v ^= v >> 11
    v = (v * 0xAC4C1B51) & 0xFFFFFFFF
    v ^= v >> 15
    v = (v * 0x31848BAB) & 0xFFFFFFFF
    v ^= v >> 14
    return v & 0xFFFFFFFF


def fnv_blake(data: bytes, fnvbase: int) -> bytes:
    hash_value = ((0x811C9DC5 ^ (fnvbase & 0xFFFFFFFF)) * 0x01000193) & 0xFFFFFFFF
    out = bytearray(32)
    for i, b in enumerate(data):
        hash_value = triple32(hash_value ^ b)
        offset = (i * 4) % 32
        hb = hash_value.to_bytes(4, "little")
        for j in range(4):
            out[offset + j] ^= hb[j]
    h = hashlib.blake2s(digest_size=32)
    h.update(data)
    h.update(out)
    return h.digest()


DEFAULT_SEED = bytes([0xCE, 0xEA, 0xAF, 0x2C, 0xEF, 0xBE, 0xAD, 0xDE])


def derive_hxv4_keys(
    bootstrap: str,
    warning: str,
    params_bytes: bytes,
    archive_unique_key: str,
    upper_key_bytes: bytes | None = None,
) -> dict[str, Any]:
    if upper_key_bytes is None or struct.unpack("<Q", upper_key_bytes)[0] == 0:
        seed8 = DEFAULT_SEED
    else:
        seed8 = upper_key_bytes

    assert len(params_bytes) == 22
    even_perm = list(params_bytes[0:8])
    odd_perm = list(params_bytes[8:14])
    prolog_perm = list(params_bytes[14:17])
    flags = params_bytes[17]
    mask, offset = struct.unpack_from("<HH", params_bytes, 18)

    b_utf16 = bootstrap.encode("utf-16le")
    w_utf16 = warning.encode("utf-16le")
    u_utf16 = archive_unique_key.encode("utf-16le")
    bw = b_utf16 + w_utf16

    params_hash = hashlib.sha3_224(params_bytes).digest()[:16]
    lower_key_full = argon2i_v13(bw, params_hash, m_kib=8, t_cost=3, p=1, tag_len=64)
    lower_key = lower_key_full[:32]

    fnvbase = struct.unpack_from("<I", seed8, 0)[0]
    upper_derived = fnv_blake(seed8, fnvbase)
    b0 = fnv_blake(bw, 0)
    b1 = fnv_blake(params_bytes, 1)
    b2 = fnv_blake(u_utf16, 2)
    key_buffer = bytearray(b0 + b1 + b2)

    for i in range(64):
        key_buffer[i] ^= lower_key[i % 32]
    for i in range(32):
        key_buffer[64 + i] ^= upper_derived[i]

    shake_out = hashlib.shake_256(lower_key_full).digest(0x2000)
    ctrlblk_pa = bytearray(shake_out[:0x1000])
    ctrlblk_pb = shake_out[0x1000:0x2000]
    if (flags & 1) == 1:
        for i in range(0x1000):
            ctrlblk_pa[i] ^= ctrlblk_pb[i]

    raw_key = bytes(key_buffer[0:32])
    nonce_a = bytes(key_buffer[32:64])
    nonce_b = bytes(key_buffer[64:96])
    filter_bytes = bytes(key_buffer[64:72])
    filter_key = struct.unpack("<Q", filter_bytes)[0]

    s3 = [0, 1, 2]
    s6 = [2, 5, 3, 4, 1, 0]
    s8 = [0, 2, 3, 1, 5, 6, 7, 4]
    if sorted(prolog_perm) == [0, 1, 2] and sorted(odd_perm) == [0, 1, 2, 3, 4, 5] and sorted(even_perm) == [0, 1, 2, 3, 4, 5, 6, 7]:
        o3 = [0] * 3
        o6 = [0] * 6
        o8 = [0] * 8
        for i in range(3):
            o3[prolog_perm[i]] = s3[i]
        for i in range(6):
            o6[odd_perm[i]] = s6[i]
        for i in range(8):
            o8[even_perm[i]] = s8[i]
    else:
        o3, o6, o8 = prolog_perm, odd_perm, even_perm

    subkey_a = hchacha20(raw_key, nonce_a[:16])
    subnonce_a = nonce_a[16:32]
    subkey_b = hchacha20(raw_key, nonce_b[:16])
    subnonce_b = nonce_b[16:32]

    ctrl_u32_raw = list(struct.unpack("<1024I", ctrlblk_pa))
    ctrl_u32_inv = [(~x) & 0xFFFFFFFF for x in ctrl_u32_raw]

    return {
        "raw_key": raw_key,
        "nonce_a": nonce_a,
        "nonce_b": nonce_b,
        "index_key1": {"key": subkey_a, "nonce": subnonce_a},
        "index_key2": {"key": subkey_b, "nonce": subnonce_b},
        "filter_key": filter_key,
        "random_type": 1 if (flags & 0x80) != 0 else 0,
        "flags": flags,
        "mask": mask,
        "offset": offset,
        "prolog_order": o3,
        "odd_branch_order": o6,
        "even_branch_order": o8,
        "control_block_bytes": bytes(ctrlblk_pa),
        "control_block_u32_inv": ctrl_u32_inv,
    }


class _BufReader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def read(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise EOFError("Unexpected EOF in TjsValue")
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def read_u8(self) -> int:
        b = self.data[self.pos]
        self.pos += 1
        return b

    def read_u32_be(self) -> int:
        val = struct.unpack_from(">I", self.data, self.pos)[0]
        self.pos += 4
        return val

    def read_i64_be(self) -> int:
        val = struct.unpack_from(">q", self.data, self.pos)[0]
        self.pos += 8
        return val

    def read_f64_be(self) -> float:
        val = struct.unpack_from(">d", self.data, self.pos)[0]
        self.pos += 8
        return val

    def read_str_utf16(self) -> str:
        length = self.read_u32_be()
        raw = self.read(length * 2)
        return raw.decode("utf-16le")


def unpack_tjs_value(r: _BufReader) -> Any:
    typ = r.read_u8()
    if typ in (0, 1):
        return None
    if typ == 2:
        return r.read_str_utf16()
    if typ == 3:
        n = r.read_u32_be()
        return r.read(n)
    if typ == 4:
        return r.read_i64_be()
    if typ == 5:
        return r.read_f64_be()
    if typ == 0x81:
        n = r.read_u32_be()
        return [unpack_tjs_value(r) for _ in range(n)]
    if typ == 0xC1:
        n = r.read_u32_be()
        d = {}
        for _ in range(n):
            k = r.read_str_utf16()
            v = unpack_tjs_value(r)
            d[k] = v
        return d
    raise ValueError(f"Unknown TjsValue type: 0x{typ:02x}")


def get_unicode_name(entry_id: int) -> str:
    h = entry_id & 0xFFFFFFFF
    chars = []
    while True:
        chars.append(chr((h & 0x3FFF) + 0x5000))
        h >>= 14
        if h == 0:
            break
    return "".join(chars)


def decrypt_hxv4_index_blob(blob: bytes, hxv4_flags: int, derived: dict[str, Any]) -> list[dict[str, Any]]:
    if hxv4_flags == 0:
        ik = derived["index_key2"]
    elif hxv4_flags == 1:
        ik = derived["index_key1"]
    else:
        raise ValueError(f"Unsupported Hxv4 flags: {hxv4_flags}")

    decrypted = chacha20_legacy_xor(ik["key"], ik["nonce"][:8], blob[16:], initial_counter=1)
    uncompressed_hint = struct.unpack_from("<I", decrypted, 0)[0]
    raw_tjs = zlib.decompress(decrypted[4:])
    reader = _BufReader(raw_tjs)
    root = unpack_tjs_value(reader)
    assert reader.pos == len(raw_tjs), f"Trailing bytes: {len(raw_tjs) - reader.pos}"
    assert isinstance(root, list)

    garbage_hash = calculate_file_hash(
        "$$$ This is a protected archive. $$$ 著作者はこのアーカイブが正規の利用方法以外の方法で展開されることを望んでいません。 "
        "$$$ This is a protected archive. $$$ 著作者はこのアーカイブが正規の利用方法以外の方法で展開されることを望んでいません。 "
        "$$$ This is a protected archive. $$$ 著作者はこのアーカイブが正規の利用方法以外の方法で展開されることを望んでいません。 "
        "$$$ Warning! Extracting this archive may infringe on author's rights. "
        "警告 このアーカイブを展開することにより、あなたは著作者の権利を侵害するおそれがあります。.txt"
    )

    items: list[dict[str, Any]] = []
    for i in range(0, len(root), 2):
        path_bytes = root[i]
        dir_arr = root[i + 1]
        path_hash = path_bytes.hex()
        for j in range(0, len(dir_arr), 2):
            file_bytes = dir_arr[j]
            entry_arr = dir_arr[j + 1]
            file_hash = file_bytes.hex()
            entry_id = entry_arr[0] & 0xFFFFFFFFFFFFFFFF
            entry_key = entry_arr[1] & 0xFFFFFFFFFFFFFFFF
            uname = get_unicode_name(entry_id & 0xFFFFFFFF)
            items.append({
                "path_hash": path_hash,
                "file_hash": file_hash,
                "id": entry_id,
                "id_u32": entry_id & 0xFFFFFFFF,
                "id_hi": entry_id >> 32,
                "key": entry_key,
                "unicode_name": uname,
                "is_garbage": (file_hash == garbage_hash),
                "uncompressed_index_hint": uncompressed_hint,
            })
    return items


CAFESTELLA_PARAMS = {
    "game": "Café Stella to Shinigami no Chou [Steam]",
    "bootStrap": "Cafe Stella and the Reapers Butterflies (C)YUZUSOFT/JUNOS INC. All Rights Reserved.",
    "warning": "Warning! Extracting this game data may infringe on author's rights.",
    "paramsHex": "060301020500070405020400010301020001e6016500",
    "archiveUniqueKey": "{Kanna+Natsume+Nozomi+Mei+Suzune}",
    "upperKeyHex": "79d53d8b5f13ab6d",
}


def get_cafestella_derived() -> dict[str, Any]:
    return derive_hxv4_keys(
        CAFESTELLA_PARAMS["bootStrap"],
        CAFESTELLA_PARAMS["warning"],
        bytes.fromhex(CAFESTELLA_PARAMS["paramsHex"]),
        CAFESTELLA_PARAMS["archiveUniqueKey"],
        bytes.fromhex(CAFESTELLA_PARAMS["upperKeyHex"]),
    )


if __name__ == "__main__":
    cs = get_cafestella_derived()
    out_scheme = {
        "game": CAFESTELLA_PARAMS["game"],
        "bootStrap": CAFESTELLA_PARAMS["bootStrap"],
        "warning": CAFESTELLA_PARAMS["warning"],
        "paramsHex": CAFESTELLA_PARAMS["paramsHex"],
        "archiveUniqueKey": CAFESTELLA_PARAMS["archiveUniqueKey"],
        "upperKeyHex": CAFESTELLA_PARAMS["upperKeyHex"],
        "mask": cs["mask"],
        "offset": cs["offset"],
        "flags": cs["flags"],
        "randomType": cs["random_type"],
        "filterKey": str(cs["filter_key"]),
        "filterKeyHex": f"{cs['filter_key']:016x}",
        "prologOrder": cs["prolog_order"],
        "oddBranchOrder": cs["odd_branch_order"],
        "evenBranchOrder": cs["even_branch_order"],
        "indexKey1": {
            "keyHex": cs["index_key1"]["key"].hex(),
            "nonceHex": cs["index_key1"]["nonce"].hex(),
            "keyB64": base64.b64encode(cs["index_key1"]["key"]).decode(),
            "nonceB64": base64.b64encode(cs["index_key1"]["nonce"]).decode(),
        },
        "indexKey2": {
            "keyHex": cs["index_key2"]["key"].hex(),
            "nonceHex": cs["index_key2"]["nonce"].hex(),
            "keyB64": base64.b64encode(cs["index_key2"]["key"]).decode(),
            "nonceB64": base64.b64encode(cs["index_key2"]["nonce"]).decode(),
        },
        "controlBlockB64": base64.b64encode(cs["control_block_bytes"]).decode(),
        "controlBlockInvU32": cs["control_block_u32_inv"],
    }
    out_path = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0\cafestella_hxv4_scheme.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out_scheme, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved CafeStella Hxv4 scheme to {out_path}")
    print("mask:", cs["mask"], "offset:", cs["offset"], "randomType:", cs["random_type"], "filterKey:", hex(cs["filter_key"]))
