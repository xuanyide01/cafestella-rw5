import json
import pathlib
from PIL import Image

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

# Print title.ini & check patch #46 hash
for e in nm["archives"]["uipsd.xp3"]:
    fp = e.get("fullPath") or ""
    if "title" in fp.lower() or e["index"] in (144, 152, 153, 154, 155):
        print(f"uipsd {e['index']:05d}: {fp or e['fileHash']}")

for p in sorted((root / "probe/decoded/text/uipsd").glob("*")):
    if "00124__" in p.name:
        print("=== title.ini ===")
        print(p.read_text("utf-8")[:2000])

# Inspect 00144 (title.pimg) layers & 00153 layer names/sizes around title buttons (pos=(196,434) etc)
for idx in ["00144", "00152", "00153", "00154", "00155"]:
    j = next(p for p in (root / "probe/decoded/uipsd_pimg").glob(f"{idx}__*.json") if not p.name.endswith(".resx.json"))
    d = json.loads(j.read_text("utf-8"))
    print(f"\n=== {idx} ({j.name}) {d.get('width')}x{d.get('height')} ===")
    hits = [l for l in d.get("layers", []) if l.get("layer_type", 0) == 0 and (10 <= l.get("height", 0) <= 70 and 60 <= l.get("width", 0) <= 400)][:25]
    for l in hits:
        print(f"  id={l.get('layer_id')} name={l.get('name')!r} pos=({l.get('left')},{l.get('top')}) size=({l.get('width')},{l.get('height')})")
