#!/usr/bin/env python3
"""
Decrypt all 14 CafeStella Hxv4 index chunks in E:/Antigravity/cafestella-rw5/probe/hxv4_chunks,
cross-match with raw XP3 entry lists, and verify HxFilter stream decryption + Adler-32 on main.xp3.
"""
from __future__ import annotations

import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from hxv4_crypto import (
    calculate_path_hash,
    decrypt_hxv4_index_blob,
    get_cafestella_derived,
)

CHUNKS_DIR = Path(r"E:\Antigravity\cafestella-rw5\probe\hxv4_chunks")
REPORTS_DIR = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0")


class HxSplitMix64:
    def __init__(self, seed: int):
        self.state = seed & 0xFFFFFFFFFFFFFFFF

    def next_u64(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
        return (z ^ (z >> 31)) & 0xFFFFFFFFFFFFFFFF


def _rotl64(x: int, k: int) -> int:
    x &= 0xFFFFFFFFFFFFFFFF
    return ((x << k) & 0xFFFFFFFFFFFFFFFF) | (x >> (64 - k))


class Xoroshiro128PlusPlus:
    def __init__(self, s0: int, s1: int):
        self.s0 = s0 & 0xFFFFFFFFFFFFFFFF
        self.s1 = s1 & 0xFFFFFFFFFFFFFFFF

    def next_u64(self) -> int:
        s0, s1 = self.s0, self.s1
        res = (_rotl64((s0 + s1) & 0xFFFFFFFFFFFFFFFF, 17) + s0) & 0xFFFFFFFFFFFFFFFF
        s1 ^= s0
        self.s0 = (_rotl64(s0, 49) ^ s1 ^ ((s1 << 21) & 0xFFFFFFFFFFFFFFFF)) & 0xFFFFFFFFFFFFFFFF
        self.s1 = _rotl64(s1, 28)
        return res


class Xoroshiro128StarStar:
    def __init__(self, s0: int, s1: int):
        self.s0 = s0 & 0xFFFFFFFFFFFFFFFF
        self.s1 = s1 & 0xFFFFFFFFFFFFFFFF

    def next_u64(self) -> int:
        s0, s1 = self.s0, self.s1
        res = (_rotl64((s0 * 5) & 0xFFFFFFFFFFFFFFFF, 7) * 9) & 0xFFFFFFFFFFFFFFFF
        s1 ^= s0
        self.s0 = (_rotl64(s0, 24) ^ s1 ^ ((s1 << 16) & 0xFFFFFFFFFFFFFFFF)) & 0xFFFFFFFFFFFFFFFF
        self.s1 = _rotl64(s1, 37)
        return res


class HxVmProgram:
    MAX_LEN = 0x80

    def __init__(self, seed: int, ctrl_inv: list[int], random_type: int):
        self.ctrl_inv = ctrl_inv
        self.code: list[tuple[str, int]] = []
        self.length = 0
        init_seed = (seed & 0xFFFFFFFF) | (((~(seed & 0xFFFFFFFF)) & 0xFFFFFFFF) << 32)
        sm = HxSplitMix64(init_seed)
        s0 = sm.next_u64()
        s1 = sm.next_u64()
        self.rng = Xoroshiro128PlusPlus(s0, s1) if random_type == 0 else Xoroshiro128StarStar(s0, s1)

    def clear(self) -> None:
        self.code.clear()
        self.length = 0

    def get_random(self) -> int:
        return self.rng.next_u64() & 0xFFFFFFFF

    def emit_nop(self, count: int) -> bool:
        if self.length + count > self.MAX_LEN:
            return False
        self.length += count
        return True

    def emit(self, op: str, byte_len: int, imm: int = 0) -> bool:
        if self.length + byte_len > self.MAX_LEN:
            return False
        self.code.append((op, imm & 0xFFFFFFFF))
        self.length += byte_len
        return True

    def emit_u32_for_prev(self, val: int) -> bool:
        if self.length + 4 > self.MAX_LEN:
            return False
        op, _ = self.code[-1]
        self.code[-1] = (op, val & 0xFFFFFFFF)
        self.length += 4
        return True

    def execute(self, arg: int) -> int:
        eax = 0
        ebx = 0
        ecx = 0
        edi = 0
        stack: list[int] = []
        ctrl = self.ctrl_inv
        for op, imm in self.code:
            if op == "MovEdiArg":
                edi = arg & 0xFFFFFFFF
            elif op == "PushEbx":
                stack.append(ebx)
            elif op == "PopEbx":
                ebx = stack.pop()
            elif op == "PushEcx":
                stack.append(ecx)
            elif op == "PopEcx":
                ecx = stack.pop()
            elif op == "MovEbxEax":
                ebx = eax
            elif op == "MovEaxEdi":
                eax = edi
            elif op == "MovEcxEbx":
                ecx = ebx
            elif op == "MovEaxEbx":
                eax = ebx
            elif op == "AndEcx0F":
                ecx &= 0x0F
            elif op == "ShrEbx1":
                ebx >>= 1
            elif op == "ShlEax1":
                eax = (eax << 1) & 0xFFFFFFFF
            elif op == "ShrEaxCl":
                eax = (eax >> (ecx & 0x1F)) & 0xFFFFFFFF
            elif op == "ShlEaxCl":
                eax = (eax << (ecx & 0x1F)) & 0xFFFFFFFF
            elif op == "OrEaxEbx":
                eax |= ebx
            elif op == "NotEax":
                eax = (~eax) & 0xFFFFFFFF
            elif op == "NegEax":
                eax = (-eax) & 0xFFFFFFFF
            elif op == "DecEax":
                eax = (eax - 1) & 0xFFFFFFFF
            elif op == "IncEax":
                eax = (eax + 1) & 0xFFFFFFFF
            elif op == "AddEaxEbx":
                eax = (eax + ebx) & 0xFFFFFFFF
            elif op == "SubEaxEbx":
                eax = (eax - ebx) & 0xFFFFFFFF
            elif op == "ImulEaxEbx":
                eax = (eax * ebx) & 0xFFFFFFFF
            elif op == "AddEaxImmed":
                eax = (eax + imm) & 0xFFFFFFFF
            elif op == "SubEaxImmed":
                eax = (eax - imm) & 0xFFFFFFFF
            elif op == "AndEbxImmed":
                ebx &= imm
            elif op == "AndEaxImmed":
                eax &= imm
            elif op == "XorEaxImmed":
                eax ^= imm
            elif op == "MovEaxImmed":
                eax = imm
            elif op == "MovEaxIndirect":
                eax = (~ctrl[eax]) & 0xFFFFFFFF
            elif op == "Retn":
                assert not stack
                return eax & 0xFFFFFFFF
            else:
                raise RuntimeError(f"Unknown op {op}")
        raise RuntimeError("Missing Retn")


class HxCipherEngine:
    def __init__(self, derived: dict[str, Any]):
        self.mask = derived["mask"]
        self.offset = derived["offset"]
        self.filter_key = derived["filter_key"]
        self.prolog_order = derived["prolog_order"]
        self.odd_order = derived["odd_branch_order"]
        self.even_order = derived["even_branch_order"]
        self.ctrl_inv = derived["control_block_u32_inv"]
        self.random_type = derived["random_type"]
        self.programs = [self._generate_program(seed) for seed in range(0x80)]

    def _generate_program(self, seed: int) -> HxVmProgram:
        prog = HxVmProgram(seed, self.ctrl_inv, self.random_type)
        for stage in range(5, 0, -1):
            if (
                prog.emit_nop(5)
                and prog.emit("MovEdiArg", 4)
                and self._emit_body(prog, stage)
                and prog.emit_nop(5)
                and prog.emit("Retn", 1)
            ):
                return prog
            prog.clear()
        raise RuntimeError(f"Failed to generate program for seed {seed}")

    def _emit_body(self, p: HxVmProgram, stage: int) -> bool:
        if stage == 1:
            return self._emit_prolog(p)
        if not p.emit("PushEbx", 1):
            return False
        if (p.get_random() & 1) != 0:
            if not self._emit_body(p, stage - 1):
                return False
        else:
            if not self._emit_body2(p, stage - 1):
                return False
        if not p.emit("MovEbxEax", 2):
            return False
        if (p.get_random() & 1) != 0:
            if not self._emit_body(p, stage - 1):
                return False
        else:
            if not self._emit_body2(p, stage - 1):
                return False
        return self._emit_odd(p) and p.emit("PopEbx", 1)

    def _emit_body2(self, p: HxVmProgram, stage: int) -> bool:
        if stage == 1:
            return self._emit_prolog(p)
        if (p.get_random() & 1) != 0:
            ok = self._emit_body(p, stage - 1)
        else:
            ok = self._emit_body2(p, stage - 1)
        return ok and self._emit_even(p)

    def _emit_prolog(self, p: HxVmProgram) -> bool:
        case = self.prolog_order[p.get_random() % 3]
        if case == 2:
            if not (p.emit_nop(5) and p.emit("MovEaxImmed", 2)):
                return False
            rnd = p.get_random() & 0x3FF
            return p.emit_u32_for_prev(rnd) and p.emit("MovEaxIndirect", 0)
        elif case == 1:
            return p.emit("MovEaxEdi", 2)
        elif case == 0:
            if not p.emit("MovEaxImmed", 1):
                return False
            rnd = p.get_random()
            return p.emit_u32_for_prev(rnd)
        return True

    def _emit_even(self, p: HxVmProgram) -> bool:
        case = self.even_order[p.get_random() & 7]
        if case == 0:
            return p.emit("NotEax", 2)
        if case == 1:
            return p.emit("DecEax", 1)
        if case == 2:
            return p.emit("NegEax", 2)
        if case == 3:
            return p.emit("IncEax", 1)
        if case == 4:
            return (
                p.emit_nop(5)
                and p.emit("AndEaxImmed", 1)
                and p.emit_u32_for_prev(0x3FF)
                and p.emit("MovEaxIndirect", 3)
            )
        if case == 5:
            return (
                p.emit("PushEbx", 1)
                and p.emit("MovEbxEax", 2)
                and p.emit("AndEbxImmed", 2)
                and p.emit_u32_for_prev(0xAAAAAAAA)
                and p.emit("AndEaxImmed", 1)
                and p.emit_u32_for_prev(0x55555555)
                and p.emit("ShrEbx1", 2)
                and p.emit("ShlEax1", 2)
                and p.emit("OrEaxEbx", 2)
                and p.emit("PopEbx", 1)
            )
        if case == 6:
            if not p.emit("XorEaxImmed", 1):
                return False
            return p.emit_u32_for_prev(p.get_random())
        if case == 7:
            op = "AddEaxImmed" if (p.get_random() & 1) != 0 else "SubEaxImmed"
            if not p.emit(op, 1):
                return False
            return p.emit_u32_for_prev(p.get_random())
        return True

    def _emit_odd(self, p: HxVmProgram) -> bool:
        case = self.odd_order[p.get_random() % 6]
        if case == 0:
            return (
                p.emit("PushEcx", 1)
                and p.emit("MovEcxEbx", 2)
                and p.emit("AndEcx0F", 3)
                and p.emit("ShrEaxCl", 2)
                and p.emit("PopEcx", 1)
            )
        if case == 1:
            return (
                p.emit("PushEcx", 1)
                and p.emit("MovEcxEbx", 2)
                and p.emit("AndEcx0F", 3)
                and p.emit("ShlEaxCl", 2)
                and p.emit("PopEcx", 1)
            )
        if case == 2:
            return p.emit("AddEaxEbx", 2)
        if case == 3:
            return p.emit("NegEax", 2) and p.emit("AddEaxEbx", 2)
        if case == 4:
            return p.emit("ImulEaxEbx", 3)
        if case == 5:
            return p.emit("SubEaxEbx", 2)
        return True

    def execute_xcode(self, h: int) -> tuple[int, int]:
        h &= 0xFFFFFFFF
        seed = h & 0x7F
        h >>= 7
        prog = self.programs[seed]
        return prog.execute(h), prog.execute((~h) & 0xFFFFFFFF)

    def decrypt_entry_bytes(self, xp3_bytes: bytes, segments: list[list[int]], entry_id: int, entry_key: int) -> bytes:
        ek = entry_key & 0xFFFFFFFFFFFFFFFF
        if (entry_id & 0x100000000) == 0:
            ek ^= self.filter_key
        hdr_seed = (~ek) & 0xFFFFFFFFFFFFFFFF

        k0 = self.execute_xcode(ek & 0xFFFFFFFF)
        fk0 = k0[0] | (k0[1] << 32)
        k1 = self.execute_xcode((ek >> 32) & 0xFFFFFFFF)
        fk1 = k1[0] | (k1[1] << 32)
        split_pos = (self.offset + ((ek >> 16) & self.mask)) & 0xFFFFFFFF

        k3 = self.execute_xcode(hdr_seed & 0xFFFFFFFF)
        v5 = (~(k3[0] | (k3[1] << 32))) & 0xFFFFFFFFFFFFFFFF
        hdr_part1 = v5.to_bytes(8, "big")
        k3b = self.execute_xcode(v5 & 0xFFFFFFFF)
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
                for idx in range(base_idx, base_idx + length):
                    buf[idx] ^= fdk
            if k_a != 0 and start_off <= pos0 < start_off + length:
                buf[base_idx + (pos0 - start_off)] ^= k_a
            if k_b != 0 and start_off <= pos1 < start_off + length:
                buf[base_idx + (pos1 - start_off)] ^= k_b

        out_parts: list[bytes] = []
        for seg_flags, seg_start, orig_size, packed_size in segments:
            compressed = (seg_flags & 7) == 1
            raw_seg = xp3_bytes[seg_start:seg_start + packed_size]
            if compressed:
                dec_buf = bytearray(zlib.decompress(raw_seg))
            else:
                dec_buf = bytearray(raw_seg)
            assert len(dec_buf) == orig_size

            pos = sum(len(p) for p in out_parts)
            if pos < 16:
                end_h = min(pos + orig_size, 16)
                for p_i in range(pos, end_h):
                    dec_buf[p_i - pos] ^= header_key[p_i]

            if pos + orig_size <= split_pos:
                decrypt_span(dec_buf, pos, orig_size, 0, sp0)
            elif pos >= split_pos:
                decrypt_span(dec_buf, pos, orig_size, 0, sp1)
            else:
                s_idx = split_pos - pos
                decrypt_span(dec_buf, pos, s_idx, 0, sp0)
                decrypt_span(dec_buf, split_pos, orig_size - s_idx, s_idx, sp1)

            out_parts.append(bytes(dec_buf))

        return b"".join(out_parts)


def main() -> None:
    cs = get_cafestella_derived()
    meta = json.loads((CHUNKS_DIR / "hxv4_chunks_meta.json").read_text(encoding="utf-8"))

    all_path_hashes: Counter[str] = Counter()
    all_file_hashes: Counter[str] = Counter()
    index_summary: dict[str, Any] = {}
    decrypted_maps: dict[str, dict[str, dict[str, Any]]] = {}

    for arc_name, m in meta.items():
        blob = Path(m["blobPath"]).read_bytes()
        items = decrypt_hxv4_index_blob(blob, m["flags"], cs)
        raw_entries = json.loads((REPORTS_DIR / f"{arc_name}.raw_entries.json").read_text(encoding="utf-8"))

        by_uname = {it["unicode_name"]: it for it in items}
        decrypted_maps[arc_name] = by_uname

        matched = 0
        unmatched_raw = []
        garbage_count = sum(1 for it in items if it["is_garbage"])
        id_hi_counts = Counter(it["id_hi"] for it in items)
        path_counts = Counter(it["path_hash"] for it in items if not it["is_garbage"])

        for re_ent in raw_entries:
            if re_ent["name"] in by_uname:
                matched += 1
            else:
                unmatched_raw.append(re_ent["name"])

        for it in items:
            if not it["is_garbage"]:
                all_path_hashes[it["path_hash"]] += 1
                all_file_hashes[it["file_hash"]] += 1

        index_summary[arc_name] = {
            "hxv4Flags": m["flags"],
            "rawEntryCount": len(raw_entries),
            "hxv4ItemCount": len(items),
            "garbageCount": garbage_count,
            "realHxv4Count": len(items) - garbage_count,
            "matchedRawEntries": matched,
            "unmatchedRawEntries": unmatched_raw,
            "idHiCounts": {str(k): v for k, v in id_hi_counts.items()},
            "uniquePathHashes": len(path_counts),
            "pathHashDistribution": dict(path_counts),
        }
        print(
            f"{arc_name:20s}: raw={len(raw_entries):5d} hxv4={len(items):5d} "
            f"(garbage={garbage_count}, real={len(items)-garbage_count:5d}) "
            f"matched={matched:5d} unmatched={unmatched_raw} paths={len(path_counts)}"
        )

    print(f"\nTotal unique path hashes across all 14 archives: {len(all_path_hashes)}")
    for ph, cnt in all_path_hashes.most_common():
        root_tag = " [ROOT '']" if ph == calculate_path_hash("") else ""
        print(f"  path_hash {ph}: {cnt:6d} files{root_tag}")

    engine = HxCipherEngine(cs)
    out_probe = Path(r"E:\Antigravity\cafestella-rw5\probe\main_decrypted")
    out_probe.mkdir(parents=True, exist_ok=True)
    print("\nTesting HxFilter decryption + Adler-32 verification on main.xp3:")
    xp3_bytes = (CHUNKS_DIR / "main.xp3").read_bytes()
    raw_entries = json.loads((REPORTS_DIR / "main.xp3.raw_entries.json").read_text(encoding="utf-8"))
    by_uname = decrypted_maps["main.xp3"]
    adler_pass = 0
    adler_fail = 0
    for idx, re_ent in enumerate(raw_entries):
        uname = re_ent["name"]
        it = by_uname.get(uname)
        if not it or it["is_garbage"]:
            continue
        plain = engine.decrypt_entry_bytes(xp3_bytes, re_ent["segments"], it["id"], it["key"])
        calc_adler = zlib.adler32(plain) & 0xFFFFFFFF
        ok = (calc_adler == re_ent["adler"])
        if ok:
            adler_pass += 1
        else:
            adler_fail += 1
        out_f = out_probe / f"main.xp3__{idx:03d}__{it['file_hash'][:12]}.bin"
        out_f.write_bytes(plain)
        if idx <= 10 or not ok:
            head_hex = plain[:24].hex()
            preview = plain[:60].decode("utf-8", errors="replace").replace("\r", "\\r").replace("\n", "\\n")
            print(
                f"  main.xp3 [{idx:2d}] size={len(plain):6d} adler_ok={ok} "
                f"(exp={re_ent['adler']:#010x}, got={calc_adler:#010x}) "
                f"head={head_hex[:24]} preview={preview!r}"
            )
    print(f"main.xp3 Adler-32 summary: pass={adler_pass}, fail={adler_fail}")

    (REPORTS_DIR / "hxv4_index_summary.json").write_text(
        json.dumps(index_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    all_tables = {arc: list(m.values()) for arc, m in decrypted_maps.items()}
    (REPORTS_DIR / "hxv4_decrypted_tables.json").write_text(
        json.dumps(all_tables, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
