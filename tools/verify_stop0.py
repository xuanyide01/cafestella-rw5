#!/usr/bin/env python3
"""
Stop 0 reproducible verification:
  1. Verifies data.xp3's decoy startup.tjs (TJS2100 bytecode + Adler-32).
  2. Randomly selects 20 real encrypted entries across CafeStella archives (deterministic seed),
     decrypts them directly from G:\\SteamLibrary\\steamapps\\common\\CafeStella,
     verifies Adler-32 checksum == XP3 expected Adler-32, and validates readable/magic headers
     (including decoding SimpleCrypt text, PSB JSON/header, PNG dimensions, TLG5 dimensions, Ogg Opus).
"""
from __future__ import annotations

import json
import random
import struct
import sys
import zlib
from pathlib import Path
from typing import Any

from decrypt_all_hxv4_indices import HxCipherEngine
from decode_all_extracted import decode_krkr_text, decode_tjs_s0, parse_tjs2_strings
from hxv4_crypto import get_cafestella_derived

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

GAME_DIR = Path(r"G:\SteamLibrary\steamapps\common\CafeStella")
REPORTS_DIR = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0")
SAMPLES_DIR = Path(r"E:\Antigravity\cafestella-rw5\probe\stop0_samples")

OWNED_ARCHIVES = [
    "data.xp3",
    "main.xp3",
    "evimage.xp3",
    "bgimage.xp3",
    "fgimage.xp3",
    "scn.xp3",
    "uipsd.xp3",
    "patch.xp3",
    "bgm.xp3",
    "video.xp3",
]


def read_decrypted_entry(xp3_path: Path, raw_ent: dict[str, Any], hx_item: dict[str, Any] | None, engine: HxCipherEngine) -> bytes:
    segments = raw_ent["segments"]
    entry_flags = raw_ent.get("flags", 0)
    with xp3_path.open("rb") as f:
        if entry_flags == 0 or hx_item is None:
            parts = []
            for sflag, soff, sorig, spack in segments:
                f.seek(soff)
                b = f.read(spack)
                if (sflag & 7) == 1:
                    b = zlib.decompress(b)
                parts.append(b)
            return b"".join(parts)

        # Decrypt using HxCipherEngine
        ek = hx_item["key"] & 0xFFFFFFFFFFFFFFFF
        if (hx_item["id"] & 0x100000000) == 0:
            ek ^= engine.filter_key
        hdr_seed = (~ek) & 0xFFFFFFFFFFFFFFFF
        k0 = engine.execute_xcode(ek & 0xFFFFFFFF)
        fk0 = k0[0] | (k0[1] << 32)
        k1 = engine.execute_xcode((ek >> 32) & 0xFFFFFFFF)
        fk1 = k1[0] | (k1[1] << 32)
        split_pos = (engine.offset + ((ek >> 16) & engine.mask)) & 0xFFFFFFFF

        k3 = engine.execute_xcode(hdr_seed & 0xFFFFFFFF)
        v5 = (~(k3[0] | (k3[1] << 32))) & 0xFFFFFFFFFFFFFFFF
        hdr_part1 = v5.to_bytes(8, "big")
        k3b = engine.execute_xcode(v5 & 0xFFFFFFFF)
        v5b = (~(k3b[0] | (k3b[1] << 32))) & 0xFFFFFFFFFFFFFFFF
        header_key = hdr_part1 + v5b.to_bytes(8, "big")

        def make_span_params(fk: int):
            dk = (fk >> 8) & 0xFFFF
            fdk = fk & 0xFF
            if fdk == 0:
                fdk = 0xA5
            pos0 = (fk >> 48) & 0xFFFF
            pos1 = (fk >> 32) & 0xFFFF
            if pos0 == pos1:
                pos1 = (pos1 + 1) & 0xFFFFFFFFFFFFFFFF
            return fdk, dk & 0xFF, (dk >> 8) & 0xFF, pos0, pos1

        sp0 = make_span_params(fk0)
        sp1 = make_span_params(fk1)

        def decrypt_span(buf: bytearray, start_off: int, length: int, base_idx: int, sp):
            fdk, k_a, k_b, pos0, pos1 = sp
            if fdk != 0:
                if fdk:
                    # Fast XOR via bytes translation table
                    tbl = bytes(b ^ fdk for b in range(256))
                    buf[base_idx:base_idx + length] = buf[base_idx:base_idx + length].translate(tbl)
            if k_a != 0 and start_off <= pos0 < start_off + length:
                buf[base_idx + (pos0 - start_off)] ^= k_a
            if k_b != 0 and start_off <= pos1 < start_off + length:
                buf[base_idx + (pos1 - start_off)] ^= k_b

        out_parts = []
        pos = 0
        for sflag, soff, sorig, spack in segments:
            f.seek(soff)
            raw_seg = f.read(spack)
            if (sflag & 7) == 1:
                dec_buf = bytearray(zlib.decompress(raw_seg))
            else:
                dec_buf = bytearray(raw_seg)
            assert len(dec_buf) == sorig
            if pos < 16:
                end_h = min(pos + sorig, 16)
                for p_i in range(pos, end_h):
                    dec_buf[p_i - pos] ^= header_key[p_i]
            if pos + sorig <= split_pos:
                decrypt_span(dec_buf, pos, sorig, 0, sp0)
            elif pos >= split_pos:
                decrypt_span(dec_buf, pos, sorig, 0, sp1)
            else:
                s_idx = split_pos - pos
                decrypt_span(dec_buf, pos, s_idx, 0, sp0)
                decrypt_span(dec_buf, split_pos, sorig - s_idx, s_idx, sp1)
            out_parts.append(bytes(dec_buf))
            pos += sorig
        return b"".join(out_parts)


def inspect_payload(data: bytes) -> dict[str, Any]:
    res: dict[str, Any] = {"size": len(data), "headHex": data[:16].hex()}
    if data.startswith(b"TJS2100\x00"):
        res["format"] = "TJS2100"
        res["stringsPreview"] = parse_tjs2_strings(data)[:8]
    elif data.startswith(b"\xfe\xfe"):
        res["format"] = f"SimpleCrypt_mode_{data[2]}"
        txt = decode_krkr_text(data)
        res["textPreview"] = txt[:160].replace("\n", "\\n")
    elif data.startswith(b"PSB\x00"):
        res["format"] = "PSB"
        res["psbVersion"] = struct.unpack_from("<H", data, 4)[0]
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        res["format"] = "PNG"
        if len(data) >= 24 and data[12:16] == b"IHDR":
            w, h = struct.unpack_from(">II", data, 16)
            res["dimensions"] = f"{w}x{h}"
    elif data.startswith(b"TLG5.0"):
        res["format"] = "TLG5.0"
        w, h = struct.unpack_from("<II", data, 12)
        res["dimensions"] = f"{w}x{h}"
    elif data.startswith(b"TJS/4s0\x00"):
        res["format"] = "TJS/4s0"
        obj = decode_tjs_s0(data)
        res["decodedLen"] = len(obj) if isinstance(obj, (list, dict)) else 1
    elif data.startswith(b"OggS"):
        res["format"] = "OGG_OPUS" if b"OpusHead" in data[:64] else "OGG_VORBIS"
    elif data.startswith(b"\xff\xd8\xff"):
        res["format"] = "JPEG"
    elif data[4:8] == b"ftyp":
        res["format"] = "MP4"
    elif data[:4] == b"\x30\x26\xb2\x75":
        res["format"] = "WMV_ASF"
    else:
        try:
            txt = data[:200].decode("utf-8")
            res["format"] = "TEXT_UTF8"
            res["textPreview"] = txt[:120].replace("\n", "\\n")
        except UnicodeDecodeError:
            res["format"] = "BINARY"
    return res


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    cs = get_cafestella_derived()
    engine = HxCipherEngine(cs)
    name_map = json.loads((REPORTS_DIR / "name-map.json").read_text(encoding="utf-8"))
    hxv4_tables = json.loads((REPORTS_DIR / "hxv4_decrypted_tables.json").read_text(encoding="utf-8"))

    results: dict[str, Any] = {"startupTjs": None, "random20": [], "passedCount": 0, "totalCount": 0}

    # 1. Verify startup.tjs in data.xp3
    data_raw = json.loads((REPORTS_DIR / "data.xp3.raw_entries.json").read_text(encoding="utf-8"))
    startup_idx = next(i for i, e in enumerate(data_raw) if e["name"] == "startup.tjs")
    startup_ent = data_raw[startup_idx]
    startup_bytes = read_decrypted_entry(GAME_DIR / "data.xp3", startup_ent, None, engine)
    startup_adler = zlib.adler32(startup_bytes) & 0xFFFFFFFF
    startup_ok = (startup_adler == startup_ent["adler"])
    (SAMPLES_DIR / "data__startup.tjs").write_bytes(startup_bytes)
    results["startupTjs"] = {
        "archive": "data.xp3",
        "index": startup_idx,
        "name": "startup.tjs",
        "adlerExpected": f"{startup_ent['adler']:#010x}",
        "adlerActual": f"{startup_adler:#010x}",
        "adlerOk": startup_ok,
        "inspection": inspect_payload(startup_bytes),
    }

    # 2. Pick 20 random real entries (2 from each of the 10 owned archives, capped at <= 150 MB so video.xp3 is also included)
    rng = random.Random(20261119)
    chosen: list[tuple[str, int]] = []
    for arc in OWNED_ARCHIVES:
        arc_raw = json.loads((REPORTS_DIR / f"{arc}.raw_entries.json").read_text(encoding="utf-8"))
        hx_by_u = {it["unicode_name"]: it for it in hxv4_tables[arc]}
        candidates = [
            i for i, e in enumerate(arc_raw)
            if e["name"] in hx_by_u and not hx_by_u[e["name"]]["is_garbage"] and e["original"] <= 150 * 1024 * 1024
        ]
        picks = rng.sample(candidates, min(2, len(candidates)))
        for idx in picks:
            chosen.append((arc, idx))
    assert len(chosen) == 20, f"Expected 20 entries, got {len(chosen)}"

    for arc, idx in chosen:
        arc_raw = json.loads((REPORTS_DIR / f"{arc}.raw_entries.json").read_text(encoding="utf-8"))
        hx_by_u = {it["unicode_name"]: it for it in hxv4_tables[arc]}
        re_ent = arc_raw[idx]
        hx_it = hx_by_u[re_ent["name"]]
        nm_ent = name_map["archives"][arc][idx]

        plain = read_decrypted_entry(GAME_DIR / arc, re_ent, hx_it, engine)
        calc_adler = zlib.adler32(plain) & 0xFFFFFFFF
        ok = (calc_adler == re_ent["adler"])
        insp = inspect_payload(plain)

        # Save small samples (< 2 MB) for manual inspection
        if len(plain) <= 2 * 1024 * 1024:
            safe_fn = (nm_ent.get("filename") or f"idx_{idx}").replace("/", "_")
            (SAMPLES_DIR / f"{arc}__{idx:05d}__{safe_fn}").write_bytes(plain)

        rec = {
            "archive": arc,
            "index": idx,
            "rawName": re_ent["name"],
            "resolvedFullPath": nm_ent.get("fullPath"),
            "resolved": nm_ent.get("resolved"),
            "adlerExpected": f"{re_ent['adler']:#010x}",
            "adlerActual": f"{calc_adler:#010x}",
            "adlerOk": ok,
            "inspection": insp,
        }
        results["random20"].append(rec)
        results["totalCount"] += 1
        if ok:
            results["passedCount"] += 1
        print(
            f"[{arc:13s} #{idx:4d}] ok={ok} fmt={insp['format']:18s} size={insp['size']:9d} "
            f"name={nm_ent.get('fullPath') or nm_ent.get('fallbackId')}"
        )

    out_path = REPORTS_DIR / "verification_20_entries.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nstartup.tjs ok={startup_ok}; random20 passed={results['passedCount']}/{results['totalCount']}")


if __name__ == "__main__":
    main()
