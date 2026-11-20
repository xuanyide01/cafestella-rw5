#!/usr/bin/env python3
"""
Decode all extracted CafeStella non-audio/video resources in E:\\Antigravity\\cafestella-rw5\\probe\\extracted.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

import lz4.block

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EXTRACTED_ROOT = Path(r"E:\Antigravity\cafestella-rw5\probe\extracted")
DECODED_ROOT = Path(r"E:\Antigravity\cafestella-rw5\probe\decoded")
REPORT_ROOT = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0")
PSB_TOOL = Path(r"E:\Antigravity\tools\downloads\FreeMote\PsbDecompile.exe")

MASK32 = 0xFFFFFFFF


def rol32(x: int, n: int) -> int:
    return ((x << n) | (x >> (32 - n))) & MASK32


def chacha8_block(key: bytes, counter: int, nlo: int, nhi: int) -> list[int]:
    s = (
        list(struct.unpack("<4I", b"expand 32-byte k"))
        + list(struct.unpack("<8I", key))
        + [counter & MASK32, counter >> 32, nlo, nhi]
    )
    origin = s[:]

    def qr(a: int, b: int, c: int, d: int) -> None:
        s[a] = (s[a] + s[b]) & MASK32
        s[d] = rol32(s[d] ^ s[a], 16)
        s[c] = (s[c] + s[d]) & MASK32
        s[b] = rol32(s[b] ^ s[c], 12)
        s[a] = (s[a] + s[b]) & MASK32
        s[d] = rol32(s[d] ^ s[a], 8)
        s[c] = (s[c] + s[d]) & MASK32
        s[b] = rol32(s[b] ^ s[c], 7)

    for _ in range(4):
        for v in (
            (0, 4, 8, 12),
            (1, 5, 9, 13),
            (2, 6, 10, 14),
            (3, 7, 11, 15),
            (0, 5, 10, 15),
            (1, 6, 11, 12),
            (2, 7, 8, 13),
            (3, 4, 9, 14),
        ):
            qr(*v)
    return [(a + b) & MASK32 for a, b in zip(s, origin)]


def decode_tjs_s0(data: bytes) -> Any:
    magic = data[:8]
    if magic not in (b"TJS/ns0\x00", b"TJS/4s0\x00"):
        raise ValueError(f"Unexpected magic: {magic!r}")
    seed, crypt, ivlen = struct.unpack_from("<IHH", data, 8)
    payload = data[16 + ivlen :]

    if crypt == 1:
        assert ivlen == 0, f"Unexpected ivlen={ivlen}"
        h = (seed + 374761393) & MASK32
        h ^= h >> 15
        h = (h * 2246822519) & MASK32
        h ^= h >> 13
        h = (h * 3266489917) & MASK32
        h ^= h >> 16
        fallback = (seed ^ h) or seed or MASK32
        key = hashlib.blake2s(b"", key=struct.pack("<I", seed)).digest()
        framed = bytearray(payload)
        for offset in range(0, len(framed), 1024):
            words = chacha8_block(key, offset // 1024, h, seed)
            for i in range(240):
                x = words[i]
                x ^= (x << 13) & MASK32
                x ^= x >> 17
                x ^= (x << 5) & MASK32
                words.append(x or fallback)
            stream = struct.pack("<256I", *words)
            chunk_len = min(1024, len(framed) - offset)
            for j in range(chunk_len):
                framed[offset + j] ^= stream[j]
        payload = bytes(framed)
    elif crypt != 0:
        raise ValueError(f"Unsupported crypt={crypt}, ivlen={ivlen}")

    if magic == b"TJS/4s0\x00":
        pos = 0
        plain = bytearray()
        while pos < len(payload):
            size = struct.unpack_from("<H", payload, pos)[0]
            pos += 2
            if not size:
                assert not any(payload[pos:]), "Non-zero trailing bytes after 0-len LZ4 block"
                break
            assert pos + size <= len(payload)
            plain.extend(
                lz4.block.decompress(
                    payload[pos : pos + size],
                    uncompressed_size=65536,
                    dict=bytes(plain[-65536:]),
                )
            )
            pos += size
    else:
        plain = bytearray(payload)

    pos = 0
    state = [((seed >> 24) ^ seed) & 255, (seed >> 8) & 255, (seed >> 16) & 255]

    def read_fmt(fmt: str) -> Any:
        nonlocal pos
        sz = struct.calcsize("<" + fmt)
        v = struct.unpack_from("<" + fmt, plain, pos)[0]
        pos += sz
        return v

    def read_str() -> str:
        nonlocal pos
        n = read_fmt("I")
        assert n < 5_000_000 and pos + 2 * n <= len(plain), (n, pos, len(plain))
        s = plain[pos : pos + 2 * n].decode("utf-16-le", errors="surrogatepass")
        pos += 2 * n
        return s

    def read_val(depth: int = 0) -> Any:
        nonlocal pos
        if depth > 256:
            raise RecursionError("Max TJS s0 depth exceeded")
        t = read_fmt("B")
        c = read_fmt("B")
        if t:
            z = (state[0] ^ (state[0] << 1)) & 255
            state[:] = [state[1], state[2], (state[2] ^ (state[2] >> 3) ^ z ^ (z >> 5)) & 255]
            assert c == state[2], f"Type check mismatch at {pos}: t={t:#x} got={c:#x} expected={state[2]:#x}"
        if t == 0:
            return None
        if t == 2:
            return read_str()
        if t == 3:
            n = read_fmt("I")
            b = bytes(plain[pos : pos + n])
            pos += n
            return {"__octet_hex__": b.hex()}
        if t == 4:
            return read_fmt("q")
        if t == 5:
            return read_fmt("d")
        n = read_fmt("I")
        if t == 0x81:
            return [read_val(depth + 1) for _ in range(n)]
        if t == 0xC1:
            res: dict[str, Any] = {}
            for _ in range(n):
                k = read_str()
                res[k] = read_val(depth + 1)
            return res
        raise ValueError(f"Unsupported TJS s0 variant type {t:#x} at pos={pos}")

    root = read_val()
    trailer = read_fmt("I")
    assert pos == len(plain), f"Trailing unconsumed bytes: pos={pos}, len={len(plain)}, trailer={trailer}"
    return root


def decode_krkr_text(data: bytes) -> str:
    if data.startswith(b"\xfe\xfe"):
        mode = data[2]
        assert data[3:5] == b"\xff\xfe", f"Unexpected SimpleCrypt BOM: {data[:5].hex()}"
        raw = data[5:]
        if len(raw) % 2 == 1:
            raw = raw[:-1]
        u16s = struct.unpack(f"<{len(raw)//2}H", raw)
        out = []
        for c in u16s:
            if mode == 0:
                if c >= 0x20:
                    c = c ^ (((c & 0xFE) << 8) ^ 1)
            elif mode == 1:
                c = ((c & 0xAAAA) >> 1) | ((c & 0x5555) << 1)
            elif mode == 2:
                if c >= 0x20:
                    c = (c - 1) & 0xFFFF
            out.append(c)
        txt = struct.pack(f"<{len(out)}H", *out).decode("utf-16-le", errors="replace")
        return txt.replace("\r\n", "\n").replace("\r", "\n")
    if data.startswith(b"\xff\xfe"):
        return data[2:].decode("utf-16-le", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    for enc in ("utf-8", "cp932", "gbk"):
        try:
            return data.decode(enc).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")


def parse_tjs2_strings(data: bytes) -> list[str]:
    assert data.startswith(b"TJS2100\x00") and data[12:16] == b"DATA"
    pos = 20
    b_cnt = struct.unpack_from("<I", data, pos)[0]
    pos = ((pos + 4 + b_cnt) + 3) & ~3
    s_cnt = struct.unpack_from("<I", data, pos)[0]
    pos = ((pos + 4 + s_cnt * 2) + 3) & ~3
    l_cnt = struct.unpack_from("<I", data, pos)[0]
    pos += 4 + l_cnt * 4
    q_cnt = struct.unpack_from("<I", data, pos)[0]
    pos += 4 + q_cnt * 8
    d_cnt = struct.unpack_from("<I", data, pos)[0]
    pos += 4 + d_cnt * 8
    str_cnt = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    strings: list[str] = []
    for _ in range(str_cnt):
        slen = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        raw = data[pos : pos + slen * 2]
        pos += slen * 2
        pos = (pos + 3) & ~3
        strings.append(raw.decode("utf-16-le", errors="replace"))
    return strings


def extract_printable_strings(data: bytes) -> list[str]:
    res = []
    for m in re.finditer(rb"[\x20-\x7e]{4,}", data):
        res.append(m.group(0).decode("ascii", errors="ignore"))
    for m in re.finditer(rb"(?:[\x20-\x7e]\x00|[\x00-\xff][\x30-\x9f]){3,}", data):
        try:
            s = m.group(0).decode("utf-16-le")
            res.append(s)
        except UnicodeDecodeError:
            pass
    return res


def main() -> None:
    DECODED_ROOT.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "textDecoded": 0,
        "ns0Decoded": 0,
        "pbdDecoded": 0,
        "tjs2Decoded": 0,
        "psbDecompiled": 0,
        "mdfDecompressed": 0,
        "binBreakdown": {},
        "specialBinDetails": [],
        "ns0Samples": [],
    }
    bin_refine_map: dict[str, str] = {}

    for arc_dir in sorted(p for p in EXTRACTED_ROOT.iterdir() if p.is_dir()):
        arc = arc_dir.name
        bin_counts = Counter()
        tjs2_map: dict[str, list[str]] = {}
        psb_inputs: list[Path] = []

        for f in sorted(arc_dir.iterdir()):
            if not f.is_file():
                continue
            raw = f.read_bytes()
            suf = f.suffix.lower()

            if suf == ".txt":
                txt = decode_krkr_text(raw)
                out = DECODED_ROOT / "text" / arc / (f.stem + ".txt")
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(txt, encoding="utf-8")
                summary["textDecoded"] += 1

            elif suf == ".pbd":
                obj = decode_tjs_s0(raw)
                tag = "ns0" if raw.startswith(b"TJS/ns0\x00") else "pbd"
                out = DECODED_ROOT / "s0" / arc / f"{f.stem}.{tag}.json"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
                if tag == "ns0":
                    summary["ns0Decoded"] += 1
                else:
                    summary["pbdDecoded"] += 1

            elif suf == ".tjs":
                if raw.startswith(b"TJS2100\x00"):
                    tjs2_map[f.name] = parse_tjs2_strings(raw)
                    summary["tjs2Decoded"] += 1
                else:
                    txt = decode_krkr_text(raw)
                    out = DECODED_ROOT / "text" / arc / (f.stem + ".tjs.txt")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(txt, encoding="utf-8")
                    summary["textDecoded"] += 1

            elif suf == ".psb":
                psb_inputs.append(f)

            elif suf == ".bin":
                if raw.startswith(b"TJS/ns0\x00"):
                    bin_counts["TJS_NS0"] += 1
                    bin_refine_map[str(f)] = "TJS_NS0"
                    obj = decode_tjs_s0(raw)
                    out = DECODED_ROOT / "s0" / arc / (f.stem + ".ns0.json")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
                    summary["ns0Decoded"] += 1
                elif raw.startswith(b"TJS/4s0\x00"):
                    bin_counts["TJS4s0"] += 1
                    bin_refine_map[str(f)] = "TJS4s0"
                    obj = decode_tjs_s0(raw)
                    out = DECODED_ROOT / "s0" / arc / (f.stem + ".4s0.json")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
                    summary["pbdDecoded"] += 1
                elif raw.startswith(b"mdf\x00"):
                    bin_counts["MDF_PSB"] += 1
                    bin_refine_map[str(f)] = "MDF_PSB"
                    uncomp_len = struct.unpack_from("<I", raw, 4)[0]
                    inner = zlib.decompress(raw[8:])
                    assert len(inner) == uncomp_len, (len(inner), uncomp_len)
                    mdf_out = DECODED_ROOT / "mdf_psb" / arc / (f.stem + ".psb")
                    mdf_out.parent.mkdir(parents=True, exist_ok=True)
                    mdf_out.write_bytes(inner)
                    psb_inputs.append(mdf_out)
                    summary["mdfDecompressed"] += 1
                elif raw.startswith(b"AJPM"):
                    bin_counts["AJPM"] += 1
                    bin_refine_map[str(f)] = "AJPM"
                elif raw.startswith(b"TVP pre-rendered font"):
                    bin_counts["TFT_FONT"] += 1
                    bin_refine_map[str(f)] = "TFT_FONT"
                else:
                    bin_counts["OTHER_BIN"] += 1
                    bin_refine_map[str(f)] = "OTHER_BIN"
                    summary["specialBinDetails"].append(
                        {"arc": arc, "file": f.name, "kind": "OTHER_BIN", "size": len(raw), "head32": raw[:32].hex()}
                    )

        if bin_counts:
            summary["binBreakdown"][arc] = dict(bin_counts)

        if tjs2_map:
            out_tjs2 = DECODED_ROOT / "tjs2" / f"{arc}_strings.json"
            out_tjs2.parent.mkdir(parents=True, exist_ok=True)
            out_tjs2.write_text(json.dumps(tjs2_map, ensure_ascii=False, indent=2), encoding="utf-8")

        if psb_inputs:
            psb_out_dir = DECODED_ROOT / "psb" / arc
            psb_out_dir.mkdir(parents=True, exist_ok=True)
            missing = [p for p in psb_inputs if not (psb_out_dir / (p.stem + ".json")).exists()]
            for i in range(0, len(missing), 25):
                batch = missing[i : i + 25]
                cmd = [str(PSB_TOOL), "-o", str(psb_out_dir), *[str(p) for p in batch]]
                res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if res.returncode != 0:
                    print(f"[WARN] PsbDecompile batch failed in {arc}: rc={res.returncode}\n{res.stdout}\n{res.stderr}")
            done_jsons = [p for p in psb_inputs if (psb_out_dir / (p.stem + ".json")).exists()]
            summary["psbDecompiled"] += len(done_jsons)

    (REPORT_ROOT / "bin_refine_map.json").write_text(json.dumps(bin_refine_map, indent=2), encoding="utf-8")
    (REPORT_ROOT / "decode_extracted_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
