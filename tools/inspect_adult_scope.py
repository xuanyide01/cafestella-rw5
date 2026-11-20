import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

for arc in ["adult.xp3", "patch_adult.xp3"]:
    entries = nm["archives"][arc]
    kinds = {}
    exts = {}
    for e in entries:
        k = e.get("kind", "?")
        kinds[k] = kinds.get(k, 0) + 1
        fn = e.get("fullPath") or ""
        ext = pathlib.Path(fn).suffix.lower() if fn else "(unresolved)"
        exts[ext] = exts.get(ext, 0) + 1
    print(f"=== {arc}: count={len(entries)} ===")
    print("  kinds:", kinds)
    print("  exts:", exts)
    if arc == "patch_adult.xp3":
        for e in entries:
            print(f"  {e['index']:05d} {e['kind']:14s} orig={e['original']:8d} {e.get('fullPath') or e.get('path','')+e['fileHash']}")
    else:
        scns = [e for e in entries if (e.get("fullPath") or "").endswith(".scn") or e.get("kind") == "PSB"]
        print(f"  adult PSBs ({len(scns)}):")
        for e in scns[:30]:
            print(f"    {e['index']:05d} {e.get('fullPath') or e.get('fileHash')[:16]}")
        if len(scns) > 30:
            print("    ... and", len(scns) - 30, "more")

adult_dir = pathlib.Path(r"D:\DSH\work\port\cafestella-rw5\adult")
if adult_dir.exists():
    top = sorted(p.name for p in adult_dir.iterdir())
    print("\nD:\\DSH\\...\\adult top entries:", len(top), top[:25])
    # count extensions
    d_exts = {}
    for p in adult_dir.rglob("*"):
        if p.is_file():
            d_exts[p.suffix.lower()] = d_exts.get(p.suffix.lower(), 0) + 1
    print("adult dir file exts:", d_exts)
