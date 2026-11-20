"""Read-only extraction of the 14 Hxv4 index chunks plus main.xp3 into E:/Antigravity/cafestella-rw5/probe/hxv4_chunks."""
import json
import shutil
import struct
from pathlib import Path

GAME_DIR = Path(r"G:\SteamLibrary\steamapps\common\CafeStella")
SUMMARY_PATH = Path(r"E:\Antigravity\cafestella-rw5\reports\stop0\raw_xp3_summary.json")
OUT_DIR = Path(r"E:\Antigravity\cafestella-rw5\probe\hxv4_chunks")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    meta_out = {}

    for info in summary:
        arc_name = info["archive"]
        xp3_path = GAME_DIR / arc_name
        chunks = info.get("nonFileChunks", [])
        hxv4 = next((c for c in chunks if c["tag"] == "Hxv4"), None)
        if not hxv4:
            raise RuntimeError(f"No Hxv4 chunk in {arc_name}")
        raw_hex = bytes.fromhex(hxv4["headHex"])
        offset, size, flags = struct.unpack("<QIH", raw_hex)
        with xp3_path.open("rb") as f:
            f.seek(offset)
            blob = f.read(size)
        if len(blob) != size:
            raise RuntimeError(f"Short read in {arc_name}: got {len(blob)}, expected {size}")
        out_file = OUT_DIR / f"{arc_name}.hxv4.bin"
        out_file.write_bytes(blob)
        meta_out[arc_name] = {
            "offset": offset,
            "size": size,
            "flags": flags,
            "blobPath": str(out_file),
        }
        print(f"{arc_name}: saved Hxv4 chunk offset={offset} size={size} flags={flags}")

    shutil.copyfile(GAME_DIR / "main.xp3", OUT_DIR / "main.xp3")
    print(f"Copied main.xp3 ({(OUT_DIR / 'main.xp3').stat().st_size} bytes)")

    (OUT_DIR / "hxv4_chunks_meta.json").write_text(json.dumps(meta_out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
