import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

pbd0 = json.loads((root / "probe/decoded/s0/fgimage/00003__5a2c7883340aa71c__40e275089c58f2c9.pbd.json").read_text("utf-8"))
print(f"栞那a_0.pbd.json (len={len(pbd0)}):")
for i, item in enumerate(pbd0):
    print(f"  [{i:02d}] {item}")

# Also check what PNGs exist in fgimage.xp3
pngs = [e.get("fullPath") for e in nm["archives"]["fgimage.xp3"] if (e.get("fullPath") or "").endswith(".png")]
print(f"\nfgimage PNGs ({len(pngs)}):")
for p in pngs[:30]:
    print(" ", p)
