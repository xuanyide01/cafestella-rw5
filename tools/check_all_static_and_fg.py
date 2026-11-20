import json
import hashlib
import pathlib
import re

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))
reqs = json.loads((root / "converted/image-requests.json").read_text("utf-8"))

# Build lookup from extracted files by archive
def build_arc_index(arc_name, folder_name):
    folder = root / "probe/extracted" / folder_name
    by_idx = {}
    for p in folder.rglob("*"):
        if p.is_file():
            m = re.match(r"^(\d{5})__", p.name)
            if m:
                by_idx[int(m.group(1))] = p
    by_path = {}
    by_stem = {}
    for e in nm["archives"][arc_name]:
        idx = e["index"]
        p = by_idx.get(idx)
        fp = e.get("fullPath")
        if fp and p:
            fp_norm = fp.replace("\\", "/").lower()
            by_path[fp_norm] = (e, p)
            stem = pathlib.Path(fp_norm).stem
            by_stem.setdefault(stem, []).append((fp_norm, e, p))
    return by_idx, by_path, by_stem

fg_idx, fg_path, fg_stem = build_arc_index("fgimage.xp3", "fgimage_all")
bg_idx, bg_path, bg_stem = build_arc_index("bgimage.xp3", "bgimage_all")
ev_idx, ev_path, ev_stem = build_arc_index("evimage.xp3", "evimage_all")
data_idx, data_path, data_stem = build_arc_index("data.xp3", "data_imgs")
patch_idx, patch_path, patch_stem = build_arc_index("patch.xp3", "patch_all")

# Also load decoded text paths for fgimage (.stand, .sinfo) and s0 (.pbd.json)
def build_decoded_index(arc_name, sub_dir, suffix):
    folder = root / "probe/decoded" / sub_dir
    by_idx = {}
    for p in folder.iterdir():
        if p.is_file():
            m = re.match(r"^(\d{5})__", p.name)
            if m:
                by_idx[int(m.group(1))] = p
    res = {}
    for e in nm["archives"][arc_name]:
        fp = e.get("fullPath")
        if fp and e["index"] in by_idx:
            res[fp.replace("\\", "/").lower()] = by_idx[e["index"]]
    return res

fg_txt = build_decoded_index("fgimage.xp3", "text/fgimage", ".txt")
fg_pbd = build_decoded_index("fgimage.xp3", "s0/fgimage", ".pbd.json")

# Check imagediffmap.csv
diffmap_p = root / "probe/main_decoded/main.xp3__016__092b4c129bf7.txt"
diffmap = {}
for line in diffmap_p.read_text("utf-8").splitlines():
    parts = [x.strip() for x in line.split(",")]
    if len(parts) >= 2 and parts[0]:
        diffmap[parts[0].lower()] = parts

# Check evimage_pimg dirs
ev_pimg_by_stem = {}
for e in nm["archives"]["evimage.xp3"]:
    fp = e.get("fullPath") or ""
    if fp.lower().endswith(".pimg"):
        pimg_dir = None
        for d in (root / "probe/decoded/evimage_pimg").iterdir():
            if d.is_dir() and d.name.startswith(f"{e['index']:05d}__"):
                pimg_dir = d
                break
        if pimg_dir:
            stem = pathlib.Path(fp).stem.lower()
            ev_pimg_by_stem[stem] = (pimg_dir, fp)

# Search envinit.tjs in decoded/text/data
envinit_matches = []
for e in nm["archives"]["data.xp3"]:
    fp = (e.get("fullPath") or "").lower()
    if "envinit" in fp:
        print("envinit:", e["index"], fp)

# Check static non-stand requests
non_stand = sorted({v["file"] for v in reqs.values() if not v["file"].lower().endswith(".stand")})
print(f"Unique non-stand files: {len(non_stand)}")

unresolved = []
resolved_counts = {"bg": 0, "ev_png": 0, "ev_pimg_direct": 0, "ev_diffmap": 0, "data": 0, "solid": 0, "sd": 0}
for name in non_stand:
    low = name.lower()
    if low in ("画面_黒", "画面_白", "暗転", "黒画面", "白画面"):
        resolved_counts["solid"] += 1
    elif low in bg_stem:
        resolved_counts["bg"] += 1
    elif low in ev_stem:
        resolved_counts["ev_png"] += 1
    elif low in diffmap:
        base_stem = diffmap[low][1].lower()
        if base_stem in ev_pimg_by_stem or base_stem in ev_stem:
            resolved_counts["ev_diffmap"] += 1
        else:
            unresolved.append((name, f"diffmap base missing: {diffmap[low]}"))
    elif low in data_stem:
        resolved_counts["data"] += 1
    else:
        # check direct pimg pattern or sd
        unresolved.append((name, "not found directly"))

print("Static resolution summary:", resolved_counts)
print(f"Unresolved non-stand ({len(unresolved)}):")
for u in unresolved[:40]:
    print(" ", u)
if len(unresolved) > 40:
    print("  ... last 10:", unresolved[-10:])
