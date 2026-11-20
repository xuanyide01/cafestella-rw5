"""Copy non-voice adult PSBs/TLGs/PNGs (read-only from DSH) to E:\\Antigravity workspace and decompile PSBs."""
import concurrent.futures
import json
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DSH_ADULT = pathlib.Path(r"D:\DSH\work\port\cafestella-rw5\adult")
FREEMOTE = pathlib.Path(r"E:\Antigravity\tools\downloads\FreeMote\PsbDecompile.exe")

ADULT_PSB_DIR = ROOT / "probe/decoded/adult_psb"
PATCH_ADULT_PSB_DIR = ROOT / "probe/decoded/patch_adult_psb"
ADULT_TLG_DIR = ROOT / "probe/extracted/adult_tlg"
ADULT_PSB_DIR.mkdir(parents=True, exist_ok=True)
PATCH_ADULT_PSB_DIR.mkdir(parents=True, exist_ok=True)
ADULT_TLG_DIR.mkdir(parents=True, exist_ok=True)

def decode_simplecrypt(raw: bytes) -> str:
    if len(raw) >= 5 and raw[:5] == b"\xfe\xfe\x01\xff\xfe":
        data = raw[5:]
        out = bytearray(len(data))
        for i in range(0, len(data) - 1, 2):
            c = data[i] | (data[i + 1] << 8)
            c = ((c & 0x5555) << 1) | ((c & 0xAAAA) >> 1)
            out[i] = c & 0xFF
            out[i + 1] = (c >> 8) & 0xFF
        return bytes(out).decode("utf-16-le", errors="replace")
    return raw.decode("utf-8", errors="replace")

# Decode first 5 txt samples from adult/ to verify what the 2,499 txts are (likely .sli or scripts/lists)
txt_dir = ROOT / "probe/decoded/text/adult"
txt_dir.mkdir(parents=True, exist_ok=True)
adult_txts = sorted((DSH_ADULT / "adult").glob("*.txt"))
for p in adult_txts[:8]:
    dec = decode_simplecrypt(p.read_bytes())
    (txt_dir / p.name).write_text(dec, "utf-8")
    print("txt sample", p.name, "-> first line:", repr(dec.splitlines()[0] if dec.splitlines() else ""))

# Copy 146 adult .psb and 9 patch_adult .psb + 60 .tlg + 2 .png into E:\Antigravity
for src_dir, dst_dir in [
    (DSH_ADULT / "adult", ADULT_PSB_DIR),
    (DSH_ADULT / "patch_adult", PATCH_ADULT_PSB_DIR),
]:
    psbs = sorted(src_dir.glob("*.psb"))
    for p in psbs:
        dst = dst_dir / p.name
        if not dst.exists():
            shutil.copy2(p, dst)

for p in sorted((DSH_ADULT / "adult").glob("*.tlg")) + sorted((DSH_ADULT / "adult").glob("*.png")):
    dst = ADULT_TLG_DIR / p.name
    if not dst.exists():
        shutil.copy2(p, dst)

# Decompile all copied PSBs with PsbDecompile.exe
all_psbs = sorted(ADULT_PSB_DIR.glob("*.psb")) + sorted(PATCH_ADULT_PSB_DIR.glob("*.psb"))
todo = [p for p in all_psbs if not p.with_suffix(".json").exists()]
print(f"Total PSBs: {len(all_psbs)}, to decompile: {len(todo)}")

def decompile_one(p: pathlib.Path):
    res = subprocess.run([str(FREEMOTE), str(p)], capture_output=True, text=True)
    if res.returncode != 0:
        return (p.name, res.returncode, res.stderr[:200])
    return None

failed = []
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
    for i, err in enumerate(ex.map(decompile_one, todo), 1):
        if err:
            failed.append(err)
        if i % 30 == 0 or i == len(todo):
            print(f"Decompiled {i}/{len(todo)} (failed={len(failed)})", flush=True)

print("Done. failed=", failed)
