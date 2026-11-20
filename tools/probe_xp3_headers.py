"""Read-only probe of CafeStella XP3 archive headers, index chunks, tails, and ASCII entries."""
from pathlib import Path
import struct
import zlib
import json
import collections

GAME_ROOT = Path(r"G:\SteamLibrary\steamapps\common\CafeStella")
OUT_DIR = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0")
OUT_DIR.mkdir(parents=True, exist_ok=True)

ARCHIVES = [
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
    "video2.xp3",
    "voice.xp3",
    "adult.xp3",
    "patch_adult.xp3",
]

MAGIC = b"XP3\r\n \n\x1a\x8bg\x01"


def iter_chunks(data: bytes):
    pos = 0
    n = len(data)
    while pos + 12 <= n:
        tag_bytes = data[pos : pos + 4]
        tag = tag_bytes.decode("latin1")
        size = struct.unpack_from("<Q", data, pos + 4)[0]
        if size > n - pos - 12:
            yield ("__TRUNCATED__", data[pos:])
            break
        yield (tag, data[pos + 12 : pos + 12 + size])
        pos += 12 + size


def inspect_archive(xp3_path: Path):
    fsize = xp3_path.stat().st_size
    info = {
        "archive": xp3_path.name,
        "fileSize": fsize,
    }
    with xp3_path.open("rb") as f:
        head = f.read(64)
        info["headerHex"] = head.hex()
        f.seek(max(0, fsize - 128))
        tail = f.read(128)
        info["tailHex"] = tail.hex()
        info["hasHxv4InTail"] = b"Hxv4" in tail

        if head[:11] != MAGIC:
            info["error"] = "Not standard XP3 magic"
            return info

        idx_offset = struct.unpack_from("<Q", head, 11)[0]
        info["initialOffset"] = idx_offset
        if idx_offset == 0x17 or idx_offset >= fsize:
            # TVP XP3 v2 extended header check
            minor_ver = struct.unpack_from("<I", head, 11)[0]
            info["minorVerIfV2"] = minor_ver

        parts = []
        cur_off = idx_offset
        part_meta = []
        end_of_last_index = 0
        for _ in range(32):
            f.seek(cur_off)
            flag_b = f.read(1)
            if not flag_b:
                break
            flag = flag_b[0]
            packed = struct.unpack("<Q", f.read(8))[0]
            raw_len = struct.unpack("<Q", f.read(8))[0] if (flag & 1) else packed
            blob = f.read(packed)
            end_pos = f.tell()
            if end_pos > end_of_last_index:
                end_of_last_index = end_pos
            if flag & 1:
                blob = zlib.decompress(blob)
            assert len(blob) == raw_len, f"{xp3_path.name}: {len(blob)} != {raw_len}"
            if raw_len > 0:
                parts.append(blob)
            part_meta.append({
                "offset": cur_off,
                "flag": flag,
                "packed": packed,
                "raw": raw_len,
                "endPos": end_pos,
            })
            if not (flag & 0x80):
                break
            cur_off = struct.unpack("<Q", f.read(8))[0]

        info["indexParts"] = part_meta
        info["bytesAfterLastIndex"] = fsize - end_of_last_index
        if 0 < fsize - end_of_last_index <= 1024 * 1024:
            f.seek(end_of_last_index)
            after_bytes = f.read(min(128, fsize - end_of_last_index))
            info["afterLastIndexHeadHex"] = after_bytes.hex()

        raw_index = b"".join(parts)
        info["rawIndexBytes"] = len(raw_index)

        top_tags = collections.Counter()
        non_file_chunks = []
        sub_tags = collections.Counter()
        entries = []

        for tag, ch in iter_chunks(raw_index):
            top_tags[tag] += 1
            if tag != "File":
                non_file_chunks.append({
                    "tag": tag,
                    "tagHex": tag.encode("latin1").hex(),
                    "len": len(ch),
                    "headHex": ch[:128].hex(),
                })
                continue
            entry = {"extraSubs": []}
            for stag, sd in iter_chunks(ch):
                sub_tags[stag] += 1
                if stag == "info":
                    flags, orig, packed_sz, nlen = struct.unpack_from("<IQQH", sd, 0)
                    name = sd[22 : 22 + nlen * 2].decode("utf-16-le", errors="replace")
                    rest = sd[22 + nlen * 2 :]
                    entry.update(
                        name=name,
                        nameCodepoints=[ord(c) for c in name[:16]],
                        flags=flags,
                        original=orig,
                        packed=packed_sz,
                        infoRestHex=rest.hex(),
                    )
                elif stag == "segm":
                    entry["segments"] = [
                        list(struct.unpack_from("<IQQQ", sd, i))
                        for i in range(0, len(sd), 28)
                    ]
                elif stag == "adlr":
                    entry["adler"] = struct.unpack_from("<I", sd, 0)[0]
                elif stag == "time":
                    entry["time"] = struct.unpack_from("<Q", sd, 0)[0]
                else:
                    entry["extraSubs"].append({
                        "stag": stag,
                        "stagHex": stag.encode("latin1").hex(),
                        "len": len(sd),
                        "headHex": sd[:64].hex(),
                    })
            entries.append(entry)

        info["topChunkCounts"] = dict(top_tags)
        info["subChunkCounts"] = dict(sub_tags)
        info["nonFileChunks"] = non_file_chunks
        info["entryCount"] = len(entries)
        info["flagCounts"] = dict(collections.Counter(hex(e.get("flags", 0)) for e in entries))
        info["asciiNamedEntries"] = [
            {"idx": i, "name": e["name"], "flags": e["flags"], "original": e["original"], "adler": e.get("adler")}
            for i, e in enumerate(entries)
            if all(32 <= ord(c) < 127 for c in e.get("name", ""))
        ]
        info["sampleEntries"] = entries[:5] + entries[-3:]

        (OUT_DIR / f"{xp3_path.name}.raw_entries.json").write_text(
            json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        # Dump startup.tjs or small ASCII entries, plus first 2 small encrypted entries from main.xp3/data.xp3
        for e in entries:
            if all(32 <= ord(c) < 127 for c in e.get("name", "")) and e["original"] < 1024 * 1024:
                segs = []
                for sflag, soff, sorig, spack in e["segments"]:
                    f.seek(soff)
                    sb = f.read(spack)
                    if sflag & 1:
                        sb = zlib.decompress(sb)
                    segs.append(sb)
                payload = b"".join(segs)
                safe_name = e["name"].replace("/", "__").replace("\\", "__")
                (OUT_DIR / f"{xp3_path.stem}__{safe_name}.bin").write_bytes(payload)

    return info


def main():
    summary = []
    for arc in ARCHIVES:
        p = GAME_ROOT / arc
        res = inspect_archive(p)
        summary.append(res)
        print(json.dumps({
            "archive": res["archive"],
            "fileSize": res["fileSize"],
            "entryCount": res.get("entryCount"),
            "topChunkCounts": res.get("topChunkCounts"),
            "subChunkCounts": res.get("subChunkCounts"),
            "nonFileChunks": [
                {"tag": c["tag"], "len": c["len"], "headHex": c["headHex"][:48]}
                for c in res.get("nonFileChunks", [])
            ],
            "bytesAfterLastIndex": res.get("bytesAfterLastIndex"),
            "hasHxv4InTail": res.get("hasHxv4InTail"),
            "asciiNamedEntries": res.get("asciiNamedEntries"),
            "flagCounts": res.get("flagCounts"),
        }, ensure_ascii=False))
    (OUT_DIR / "raw_xp3_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
