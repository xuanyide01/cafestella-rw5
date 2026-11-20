import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))
reqs = json.loads((root / "converted/image-requests.json").read_text("utf-8"))

non_stand = []
stand_files = set()
for aid, req in reqs.items():
    fn = req["file"]
    if fn.lower().endswith(".stand"):
        stand_files.add(fn)
    else:
        non_stand.append((aid, req))

print(f"Total reqs: {len(reqs)}, stand unique files: {sorted(stand_files)}, non-stand reqs: {len(non_stand)}")

unique_non_stand = sorted({req["file"] for _, req in non_stand})
print(f"Unique non-stand filenames ({len(unique_non_stand)}):")
for x in unique_non_stand[:60]:
    print(" ", x)
if len(unique_non_stand) > 60:
    print("  ... and", len(unique_non_stand) - 60, "more; last 20:", unique_non_stand[-20:])

print("\n=== data.xp3 image/* ===")
for e in nm["archives"]["data.xp3"]:
    p = e.get("path") or ""
    if p.startswith("image/"):
        print(f"  {e['index']:05d} {e['kind']:8s} {e.get('fullPath') or p + e['fileHash']}")

print("\n=== decoded/uipsd_pimg dirs ===")
uipsd_dir = root / "probe/decoded/uipsd_pimg"
for d in sorted(uipsd_dir.iterdir()):
    if d.is_dir():
        pngs = list(d.rglob("*.png"))
        print(f"  {d.name}: {len(pngs)} pngs, sample={[x.name for x in pngs[:4]]}")
