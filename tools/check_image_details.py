import json
import pathlib
from PIL import Image

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

# Check bar1.png and other non-ev/bg data requests
for e in nm["archives"]["data.xp3"]:
    fp = e.get("fullPath") or ""
    if "bar1" in fp.lower() or "normal_end" in fp.lower():
        p = next((root / "probe/extracted/data_imgs").glob(f"{e['index']:05d}__*"))
        im = Image.open(p)
        print("data img:", fp, im.size, im.mode)

# Check multi-part seton specs in imagediffmap for requested EVs
reqs = json.loads((root / "converted/image-requests.json").read_text("utf-8"))
req_files = {v["file"].lower() for v in reqs.values() if not v["file"].lower().endswith(".stand")}
diffmap = {}
for line in (root / "probe/main_decoded/main.xp3__016__092b4c129bf7.txt").read_text("utf-8").splitlines():
    parts = [x.strip() for x in line.split(",")]
    if len(parts) >= 4 and parts[0]:
        diffmap[parts[0].lower()] = parts

multi = [diffmap[f] for f in req_files if f in diffmap and ":" in diffmap[f][3]]
colons = sorted({parts[3].count(":") for parts in diffmap.values() if len(parts) >= 4})
print("imagediffmap colon counts:", colons)
for m in multi[:8]:
    print(" ", m)
extra_parts = [parts for parts in diffmap.values() if len(parts) > 4]
print("imagediffmap len>4:", len(extra_parts), extra_parts[:5])

# Sample a few portraits to check upper-body crop & face patch sizes at h=272
plans = json.loads((root / "reports/stop1/portrait-plan.json").read_text("utf-8"))
by_char = {}
for aid, pl in plans.items():
    ch = pl["base"]
    if ch not in by_char:
        by_char[ch] = pl
print(f"Unique character bases ({len(by_char)}):", sorted(by_char))
for ch, pl in sorted(by_char.items()):
    layers = pl["layers"]
    box = (
        min(l["left"] for l in layers),
        min(l["top"] for l in layers),
        max(l["left"] + l["width"] for l in layers),
        max(l["top"] + l["height"] for l in layers),
    )
    crop_h = min(box[3] - box[1], round(pl["canvas"][0] * 2 / 3))
    w272 = max(1, round((box[2] - box[0]) * 272 / crop_h))
    faces = [l for l in layers if l["face"]]
    if faces:
        fx0 = min(l["left"] for l in faces) - box[0]
        fy0 = min(l["top"] for l in faces) - box[1]
        fx1 = max(l["left"] + l["width"] for l in faces) - box[0]
        fy1 = max(l["top"] + l["height"] for l in faces) - box[1]
        pw = round((fx1 - fx0) * 272 / crop_h)
        ph = round((fy1 - fy0) * 272 / crop_h)
    else:
        pw, ph = 0, 0
    print(f"  {ch:10s}: canvas={pl['canvas']} rawBoxW={box[2]-box[0]} cropH={crop_h} -> watch=({w272},272) facePatch~({pw},{ph})")
