#!/usr/bin/env python3
"""
Iterative, multi-pass Hxv4 path_hash & file_hash resolver for CafeStella XP3 archives.
Outputs name-map.json (per-archive index -> resolved metadata + fallback addressing)
and unmatched_diagnostic.json.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from hxv4_crypto import calculate_file_hash, calculate_path_hash

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DECODED = Path(r"E:\Antigravity\cafestella-rw5\probe\decoded")
REPORTS = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0")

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

ALL_ARCHIVES = OWNED_ARCHIVES + [
    "adult.xp3",
    "patch_adult.xp3",
    "video2.xp3",
    "voice.xp3",
]


def harvest_strings(obj: Any, out: set[str]) -> None:
    if isinstance(obj, str):
        if 1 <= len(obj) <= 180:
            out.add(obj)
    elif isinstance(obj, list):
        for x in obj:
            harvest_strings(x, out)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if 1 <= len(k) <= 180:
                out.add(k)
            harvest_strings(v, out)


def main() -> None:
    bin_refine = json.loads((REPORTS / "bin_refine_map.json").read_text(encoding="utf-8"))
    hxv4_tables = json.loads((REPORTS / "hxv4_decrypted_tables.json").read_text(encoding="utf-8"))

    raw_by_arc: dict[str, list[dict[str, Any]]] = {}
    hx_by_arc_uname: dict[str, dict[str, dict[str, Any]]] = {}
    probed_by_arc: dict[str, dict[int, dict[str, Any]]] = {}

    target_paths: set[str] = set()
    target_files: set[str] = set()

    for arc in ALL_ARCHIVES:
        raw_entries = json.loads((REPORTS / f"{arc}.raw_entries.json").read_text(encoding="utf-8"))
        raw_by_arc[arc] = raw_entries
        hx_list = hxv4_tables[arc]
        hx_by_arc_uname[arc] = {it["unicode_name"]: it for it in hx_list}
        for it in hx_list:
            if not it.get("is_garbage"):
                target_paths.add(it["path_hash"])
                target_files.add(it["file_hash"])

        p_path = REPORTS / f"{arc}.probed_entries.json"
        if p_path.exists():
            p_items = json.loads(p_path.read_text(encoding="utf-8"))
            for it in p_items:
                ef = it.get("extractedFile")
                if it.get("kind") == "BINARY" and ef and ef in bin_refine:
                    it["refinedKind"] = bin_refine[ef]
                else:
                    it["refinedKind"] = it.get("kind")
            probed_by_arc[arc] = {it["index"]: it for it in p_items}
        else:
            probed_by_arc[arc] = {}

    matched_p: dict[str, str] = {}
    matched_f: dict[str, str] = {}

    def try_path(p: str) -> None:
        p = p.strip().replace("\\", "/").lstrip("/")
        if p and not p.endswith("/"):
            p += "/"
        h = calculate_path_hash(p)
        if h in target_paths and h not in matched_p:
            matched_p[h] = p

    def try_file(f: str) -> bool:
        f = f.strip().replace("\\", "/").split("/")[-1]
        if not f or len(f) > 180:
            return False
        h = calculate_file_hash(f)
        if h in target_files:
            if h not in matched_f:
                matched_f[h] = f
            return True
        return False

    try_path("")

    raw_tokens: set[str] = set()
    voice_stems: set[str] = set()
    scn_names: set[str] = set()
    pbd_layers_by_file: list[tuple[Path, list[int]]] = []
    ns0_packbases: set[str] = set()
    cg_names: set[str] = set()

    # 1. Harvest from decoded text files
    for tf in (DECODED / "text").rglob("*.txt"):
        txt = tf.read_text(encoding="utf-8", errors="ignore")
        for line in txt.splitlines():
            ls = line.strip()
            if ls and len(ls) <= 160:
                raw_tokens.add(ls)
            for tok in re.findall(r"[A-Za-z0-9_!\-./\u3000-\u30ff\u4e00-\u9fff\uff00-\uffef]+", line):
                if 1 <= len(tok) <= 160:
                    raw_tokens.add(tok)
            for q in re.findall(r'["\']([^"\']{1,160})["\']', line):
                raw_tokens.add(q)
            for cell in re.split(r"[\t,|]+", line):
                cs = cell.strip().lstrip("*")
                if 1 <= len(cs) <= 80:
                    raw_tokens.add(cs)
                    if re.match(r"^(?:ev|thum_ev)", cs, re.I):
                        cg_names.add(cs)

    # 2. Harvest from decoded s0 (.pbd.json and .ns0.json)
    for sf in (DECODED / "s0").rglob("*.json"):
        obj = json.loads(sf.read_text(encoding="utf-8"))
        harvest_strings(obj, raw_tokens)
        if isinstance(obj, list):
            lids = [int(r["layer_id"]) for r in obj if isinstance(r, dict) and "layer_id" in r]
            pbd_layers_by_file.append((sf, lids))
        elif isinstance(obj, dict):
            pb = obj.get("packbase")
            if isinstance(pb, str) and pb:
                ns0_packbases.add(pb.split("__")[0])

    # 3. Harvest from decoded TJS2 string pools
    for jf in (DECODED / "tjs2").rglob("*.json"):
        harvest_strings(json.loads(jf.read_text(encoding="utf-8")), raw_tokens)

    # 4. Harvest from decoded PSB JSONs
    def collect_psb_specifics(obj: Any) -> None:
        if isinstance(obj, dict):
            if "voice" in obj and isinstance(obj["voice"], str) and obj["voice"]:
                voice_stems.add(obj["voice"])
            if "scenes" in obj and "name" in obj and isinstance(obj["name"], str):
                scn_names.add(obj["name"])
            for v in obj.values():
                collect_psb_specifics(v)
        elif isinstance(obj, list):
            for x in obj:
                collect_psb_specifics(x)

    for pf in (DECODED / "psb").rglob("*.json"):
        if pf.name.endswith(".resx.json"):
            continue
        obj = json.loads(pf.read_text(encoding="utf-8"))
        harvest_strings(obj, raw_tokens)
        collect_psb_specifics(obj)

    # 5. Harvest GARbro-Mod GameData/*.lst & senren-rw5 resolved-index.json
    gd = Path(r"E:\Antigravity\tools\downloads\GARbro-Mod\GameData")
    for lst in gd.glob("*.lst"):
        for line in lst.read_text(encoding="utf-8", errors="ignore").splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                kl, vs = k.strip().lower(), v.strip()
                if len(kl) == 16 and kl in target_paths and kl not in matched_p:
                    matched_p[kl] = vs
                elif len(kl) == 64 and kl in target_files and kl not in matched_f:
                    matched_f[kl] = vs
                raw_tokens.add(vs)
            elif line.strip():
                raw_tokens.add(line.strip())

    ri_path = Path(r"D:\codex\移植项目\senren-rw5\源码\reports\resolved-index.json")
    if not ri_path.exists():
        ri_path = Path(r"D:\codex\2026-10-26\senren-rw5\reports\resolved-index.json")
    if ri_path.exists():
        harvest_strings(json.loads(ri_path.read_text(encoding="utf-8")), raw_tokens)

    # Known KiriKiri / Yuzusoft directory candidates
    known_dirs = [
        "", "system", "scenario", "scenario/scripts", "scn", "script", "scripts",
        "bgimage", "evimage", "evimage/sd", "evimage/sd/en", "evimage/sd/cn", "evimage/sd/tw",
        "sd", "sd/en", "sd/cn", "sd/tw", "_nude", "systrans",
        "fgimage", "fgimage/1_栞那", "fgimage/2_ナツメ", "fgimage/3_希", "fgimage/4_愛衣",
        "fgimage/5_涼音", "fgimage/6_ミカド", "fgimage/7_宏人", "fgimage/8_和史", "fgimage/9_ケットシー",
        "1_栞那", "2_ナツメ", "3_希", "4_愛衣", "5_涼音", "6_ミカド", "7_宏人", "8_和史", "9_ケットシー",
        "fgimage/_nude", "fgimage/愛衣の友人", "fgimage/大家", "fgimage/入院患者",
        "fgimage/蝶の客", "fgimage/結菜", "fgimage/結菜の母", "fgimage/緑郎",
        "fgimage/モブ", "fgimage/その他", "fgimage/サブ", "fgimage/sub",
        "image", "image/sys", "image/アイキャッチ", "image/演出小物", "image/cutin", "image/effect",
        "thum", "thum/bgthum", "thum/cgthum", "bgm", "sound", "se", "rule", "mask",
        "uipsd", "uipsd/ini", "uipsd/func", "uipsd/en", "uipsd/cn", "uipsd/tw",
        "font", "fonts", "video", "movie", "sdmotion", "motion", "motion/other",
        "others", "others/krmovie_h264", "plugin", "main", "data",
        "voice", "voice/system", "voice/loop", "voice/回想",
    ]
    for kd in known_dirs:
        try_path(kd)

    for sz in (56, 48, 39, 32, 26, 20, 14, 10):
        try_file(f"font1_{sz}.tft")
    for sz in (10, 12, 15, 16, 18, 20, 24, 30):
        try_file(f"sysfont_{sz}.tft")
    for sz in (20, 24, 30, 36):
        try_file(f"headfont_{sz}.tft")
    for lic in ("MTL_NOTICE.txt", "SourceHanSansAndSerif-LICENSE.txt", "LETS.txt", "faqover.ini", "faq_over.ini", "faqtext.ini", "208.ナツメ08（初Ｈ）.ks.scn", "208.ナツメ08（初H）.ks.scn", "208.ナツメ08（初H）ver1.01.ks.scn"):
        try_file(lic)

    common_exts = [
        "", ".png", ".tlg", ".jpg", ".jpeg", ".bmp", ".psb", ".pimg", ".scn", ".ks.scn", ".mfl",
        ".pbd", ".sinfo", ".stand", ".stage", ".event", ".asd", ".func", ".lip",
        ".txt", ".csv", ".ini", ".tjs", ".ks", ".ogg", ".ogg.sli", ".sli", ".opus", ".opus.sli", ".wav",
        ".wmv", ".mp4", ".mpg", ".apng", ".ajp", ".mng",
        ".ttf", ".otf", ".tft", ".bdf", ".vert", ".frag", ".glsl", ".hlsl", ".fx", ".dll", ".ico",
    ]

    stems: set[str] = set()
    for tok in raw_tokens:
        t = tok.strip().replace("\\", "/")
        if not t:
            continue
        if ">" in t:
            for sub in t.split(">"):
                sub = sub.strip()
                if sub:
                    try_path(sub)
                    try_file(sub)
        if "/" in t:
            try_path(t)
            parts = [p for p in t.split("/") if p]
            if not parts:
                continue
            for i in range(1, len(parts) + 1):
                try_path("/".join(parts[:i]))
            for p in parts:
                stems.add(p.split(".")[0])
            try_file(parts[-1])
        else:
            if len(t) <= 100 and not any(ch in t for ch in " \t\n「」。、！？『』（）()[]{}<>\"':;,="):
                try_path(t)
                try_file(t)
                if "." in t:
                    stems.add(t.rsplit(".", 1)[0])
                    stems.add(t.split(".")[0])
                else:
                    stems.add(t)
                if "__" in t:
                    stems.add(t.split("__")[0])

    # Scenario .ks.scn files
    for sn in scn_names:
        try_file(sn + ".scn")
        if not sn.endswith(".ks"):
            try_file(sn + ".ks.scn")
        stems.add(sn.removesuffix(".ks"))

    # UI / system packbases
    for pb in list(ns0_packbases) + [
        "title", "backlog", "bgmtitle", "cgmode", "scenemode", "soundmode", "extra",
        "afterstory", "information", "dialog", "yesnodialog", "okdialog", "nocfchkdialog",
        "save", "load", "saveload", "file", "game_window", "game_qmenu", "voice", "voicemode",
        "config", "config_1display", "config_2system", "config_3text", "config_4sound",
        "config_5dialog", "config_6touch", "config_7shortcut", "scnchart", "scnchartdata",
        "tips", "help", "flowchart", "chart", "custom", "Config", "Initialize", "startup",
        "append_init", "kagex_init", "envinit", "cglist", "scnlist", "scenelist", "charinfo",
    ]:
        stems.add(pb)
        for lang in ("", "_jp", "_en", "_cn", "_tw"):
            stems.add(pb + lang)
            for ext in (".pbd", ".psb", ".func", ".txt", ".csv", ".ini", ".tjs", ".png"):
                try_file(pb + lang + ext)

    # Clean stems x common_exts
    clean_stems = [
        s for s in stems if 1 <= len(s) <= 80 and not any(ch in s for ch in " \t\n「」。、！？『』（）()[]{}<>\"':;,=")
    ]
    for s in clean_stems:
        for ext in common_exts:
            try_file(s + ext)

    # Character stand names & PBD layer IDs
    # Note: In CafeStella fgimage.xp3, character folders have 1_栞那, etc.
    # Let's discover PBD stems from known character names / tokens!
    char_names = [
        "栞那", "ナツメ", "希", "愛衣", "涼音", "ミカド", "宏人", "和史", "ケットシー",
        "愛衣の友人", "大家", "入院患者", "蝶の客", "結菜", "結菜の母", "緑郎",
        "kanna", "natsume", "nozomi", "mei", "suzune", "mikado", "hiroto", "kazushi", "caitsith",
        "kan", "nat", "noz", "mei", "suz",
    ]
    for cn in char_names:
        for suf in ("", "_xs", "_s", "_m", "_l", "_ll", "_xl", "_nude", "a", "b", "c", "2", "_2"):
            for ext in (".pbd", ".sinfo", ".stand", ".txt", ".tlg", ".png"):
                try_file(f"{cn}{suf}{ext}")
                try_file(f"{cn}{suf}_nude{ext}")
            for mid in ("_a", "_b", "_c", "_1", "_2", "_3", "_nude", "_sd"):
                for ext in (".pbd", ".sinfo", ".stand", ".txt"):
                    try_file(f"{cn}{mid}{suf}{ext}")

    # Match PBD layer IDs to resolved .pbd filenames!
    fh_to_pbd_lids: dict[str, list[int]] = {}
    for sf, lids in pbd_layers_by_file:
        m = re.match(r"^\d+__[0-9a-f]{16}__([0-9a-f]{16})\.(?:pbd|4s0|ns0)\.json$", sf.name)
        if m:
            fh_to_pbd_lids[m.group(1)] = lids

    for arc in ("fgimage.xp3", "data.xp3", "patch.xp3"):
        for hx in hxv4_tables[arc]:
            fn = matched_f.get(hx["file_hash"])
            lids = fh_to_pbd_lids.get(hx["file_hash"][:16])
            if fn and lids is not None:
                pbd_stem = fn.rsplit(".", 1)[0]
                for lid in lids:
                    try_file(f"{pbd_stem}_{lid}.tlg")
                    try_file(f"{pbd_stem}_{lid}.png")
                    try_file(f"{lid}.tlg")
                    try_file(f"{lid}.png")

    # CGs from cglist & sweeps (ev101..ev699, thum_ev*, sdcom*)
    for cn in cg_names:
        c_low = cn.lower()
        for ext in (".png", ".pimg", ".psb", ".asd", ".jpg", "l.png", "_bg.png"):
            try_file(c_low + ext)
            try_file(c_low + "_nude" + ext)

    for prefix_num in range(1, 7):
        for idx in range(1, 30):
            base = f"ev{prefix_num}{idx:02d}"
            try_file(f"thum_{base}.png")
            for a in "abcdefghijklm":
                for b in ("", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t"):
                    for m_mid in ("", "_", "m"):
                        cand = f"{base}{m_mid}{a}{b}"
                        try_file(cand + ".png")
                        try_file(cand + ".psb")
                        try_file(cand + ".pimg")
                try_file(f"{base}_{a}.png")
                try_file(f"{base}{a}.pimg")
                try_file(f"{base}{a}.psb")
                try_file(f"{base}{a}.png")

    # BG sweep: bg001..bg100
    for i in range(0, 100):
        bb = f"bg{i:03d}"
        for bm in ("", "a", "b", "c", "d", "e", "f", "g", "h", "n", "t", "m", "y", "r", "s", "w",
                   "ab", "ac", "ba", "bc", "da", "db", "dc", "ea", "eb", "ec", "na", "nb", "nc", "ta", "tb", "tc",
                   "a1", "a2", "b1", "b2", "c1", "c2", "d1", "d2", "e1", "e2", "n1", "n2", "t1", "t2"):
            for bt in ("", "l", "ll", "_bg", "_mask", "_2", "2", "2l"):
                for ext in (".png", ".jpg", ".asd", ".psb", ".pimg"):
                    try_file(f"{bb}{bm}{bt}{ext}")

    # BGM sweep
    for i in range(0, 80):
        for fmt in (f"bgm{i:02d}", f"bgm{i:03d}"):
            for suf in ("", "a", "b", "c", "_loop", "_inst", "_org", "_short"):
                for ext in (".ogg", ".opus", ".ogg.sli", ".opus.sli", ".sli", ".png"):
                    try_file(fmt + suf + ext)
    for b in ("op", "op_inst", "ed", "ed_inst", "ed1", "ed2", "title", "title_bgm", "op_short", "op_full"):
        for ext in (".ogg", ".opus", ".ogg.sli", ".opus.sli", ".sli", ".wmv", ".mp4", ".mpg"):
            try_file(b + ext)

    # Video sweep
    for v in ("op", "op_jp", "op_en", "op_cn", "op_tw", "op_steam", "ed", "ed1", "ed2", "ed3", "ed4", "ed5",
              "pv", "pv1", "pv2", "demo", "trailer", "movie01", "movie02", "logo", "brand", "yuzusoft"):
        for ext in (".wmv", ".mp4", ".mpg", ".avi", ".mkv", ".ogv"):
            try_file(v + ext)

    # Sweep SE numbers
    for n in range(0, 600):
        for fmt in (f"se{n:03d}", f"se{n:04d}", f"se_{n:03d}", f"sysse{n:02d}", f"sysse{n:03d}"):
            for let in ("", "a", "b", "c", "l", "_1", "_2"):
                for ext in (".ogg", ".opus", ".ogg.sli", ".sli"):
                    try_file(fmt + let + ext)

    # Suffix expansion on all matched stems
    known_stems = {fn.rsplit(".", 1)[0] for fn in matched_f.values() if "." in fn}
    for ks in list(known_stems):
        for suf in (
            ".ogg.sli", ".opus.sli", ".sli", ".asd", ".png", ".tlg", ".psb", ".pimg", ".pbd",
            ".txt", ".csv", ".ini", ".ks", ".ks.scn", ".tjs", ".stand", ".sinfo",
            "l.png", "_l.png", "_m.png", "_s.png", "_ll.png", "_bg.png", "_en.ogg",
            "_jp.png", "_en.png", "_cn.png", "_tw.png", "_info.txt",
        ):
            try_file(ks + suf)

    # Build name-map.json across ALL 14 archives
    name_map: dict[str, Any] = {
        "scheme": "Kirikiri Z CxdecV2 + Hxv4 (Café Stella to Shinigami no Chou [Steam])",
        "pathHashing": "SipHash-2-4(k0=0, k1=0) over UTF-16LE(lowercase(dir_with_trailing_slash) + 'xp3hnp')",
        "fileHashing": "BLAKE2s-256 over UTF-16LE(lowercase(filename) + 'xp3hnp')",
        "fallbackAddressingScheme": {
            "primary": "archive + raw_entry_index (e.g. fgimage.xp3#42)",
            "o1_hash_lookup": "Given any runtime path 'dir/file', compute calculate_path_hash(dir) and calculate_file_hash(file) to locate the exact XP3 entry in O(1) even if unenumerated in static wordlist.",
            "pbd_layer_addressing": "Character sprite layer <layer_id> inside <stem>.pbd resolves directly via calculate_file_hash(f'{stem}_{layer_id}.tlg') or calculate_file_hash(f'{layer_id}.tlg').",
        },
        "summary": {
            "uniquePathHashesMatched": len(matched_p),
            "uniquePathHashesTotal": len(target_paths),
            "uniqueFileHashesMatched": len(matched_f),
            "uniqueFileHashesTotal": len(target_files),
            "perArchive": {},
        },
        "archives": {},
    }

    unmatched_diag: dict[str, Any] = {}

    for arc in ALL_ARCHIVES:
        raw_entries = raw_by_arc[arc]
        hx_map = hx_by_arc_uname[arc]
        probed_map = probed_by_arc[arc]
        arc_entries: list[dict[str, Any]] = []
        tot_real = 0
        hit_count = 0
        kind_tot = Counter()
        kind_hit = Counter()
        unmatched_samples = defaultdict(list)

        for idx, re_ent in enumerate(raw_entries):
            uname = re_ent["name"]
            hx = hx_map.get(uname)
            pr = probed_map.get(idx, {})
            is_garbage = bool(hx and hx.get("is_garbage"))
            kind = pr.get("refinedKind") or pr.get("kind") or ("GARBAGE_DUMMY" if is_garbage else ("PLAINTEXT" if re_ent.get("flags", 0) == 0 else "UNKNOWN"))

            rec: dict[str, Any] = {
                "index": idx,
                "rawName": uname,
                "original": re_ent["original"],
                "adler": re_ent.get("adler"),
                "kind": kind,
                "isGarbage": is_garbage,
            }

            if hx is None:
                # e.g. decoy startup.tjs in data.xp3
                rec["inHxv4"] = False
                rec["resolved"] = True
                rec["path"] = ""
                rec["filename"] = uname
                rec["fullPath"] = uname
            elif is_garbage:
                rec["inHxv4"] = True
                rec["pathHash"] = hx["path_hash"]
                rec["fileHash"] = hx["file_hash"]
                rec["resolved"] = True
                rec["path"] = ""
                rec["filename"] = "<GARBAGE_DUMMY>"
                rec["fullPath"] = "<GARBAGE_DUMMY>"
            else:
                tot_real += 1
                kind_tot[kind] += 1
                ph = hx["path_hash"]
                fh = hx["file_hash"]
                p_str = matched_p.get(ph)
                f_str = matched_f.get(fh)
                resolved = (f_str is not None)
                if resolved:
                    hit_count += 1
                    kind_hit[kind] += 1
                else:
                    if len(unmatched_samples[f"{p_str or '<' + ph + '>'}::{kind}"]) < 8:
                        unmatched_samples[f"{p_str or '<' + ph + '>'}::{kind}"].append({
                            "index": idx,
                            "fileHash16": fh[:16],
                            "size": re_ent["original"],
                            "width": pr.get("width"),
                            "height": pr.get("height"),
                        })
                rec.update({
                    "inHxv4": True,
                    "pathHash": ph,
                    "fileHash": fh,
                    "hxId": hx["id"],
                    "resolved": resolved,
                    "path": p_str,
                    "filename": f_str,
                    "fullPath": (f"{'' if p_str == '' else (p_str if p_str is not None else '<' + ph + '>/')}{f_str}" if f_str else None),
                    "fallbackId": f"{arc}#{idx}",
                })
            arc_entries.append(rec)

        pct = (100.0 * hit_count / tot_real) if tot_real else 100.0
        name_map["summary"]["perArchive"][arc] = {
            "rawCount": len(raw_entries),
            "realHxv4Count": tot_real,
            "resolvedCount": hit_count,
            "resolvedPct": round(pct, 2),
            "byKind": {k: {"hit": kind_hit[k], "total": kind_tot[k]} for k in sorted(kind_tot)},
        }
        name_map["archives"][arc] = arc_entries
        if hit_count < tot_real:
            unmatched_diag[arc] = dict(unmatched_samples)
        print(f"{arc:18s}: {hit_count:5d}/{tot_real:5d} ({pct:6.2f}%)")

    print(f"\nPath hashes matched: {len(matched_p)}/{len(target_paths)}")
    for ph in sorted(target_paths):
        cnt = sum(1 for a in ALL_ARCHIVES for it in hxv4_tables[a] if not it.get("is_garbage") and it["path_hash"] == ph)
        print(f"  {ph}: {cnt:6d} -> {matched_p.get(ph, '<UNRESOLVED>')}")

    (REPORTS / "name-map.json").write_text(json.dumps(name_map, ensure_ascii=False, indent=2), encoding="utf-8")
    (REPORTS / "unmatched_diagnostic.json").write_text(json.dumps(unmatched_diag, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved name-map.json ({(REPORTS / 'name-map.json').stat().st_size} bytes)")


if __name__ == "__main__":
    main()
