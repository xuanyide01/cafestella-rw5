import json
import pathlib
from PIL import Image

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

print("=== data.xp3 image/sys & アイキャッチ dimensions ===")
for e in nm["archives"]["data.xp3"]:
    fp = e.get("fullPath") or ""
    if e["kind"] == "PNG" and (
        fp.startswith("image/sys/")
        or fp.startswith("image/アイキャッチ/")
        or fp in ("image/bar1.png", "image/bar2.png", "image/回想枠.png")
    ):
        if any(fp.endswith(x) for x in ("_en.png", "_tw.png")):
            continue
        p = next((root / "probe/extracted/data_imgs").glob(f"{e['index']:05d}__*"))
        im = Image.open(p)
        print(f"  {e['index']:05d} {fp:45s} size={im.size} file={p.name}")

print("\n=== uipsd_pimg key JSONs ===")
for idx in [141, 142, 143, 144, 150, 152, 153]:
    e = nm["archives"]["uipsd.xp3"][idx]
    j_cands = [x for x in (root / "probe/decoded/uipsd_pimg").glob(f"{idx:05d}__*.json") if not x.name.endswith(".resx.json")]
    d = json.loads(j_cands[0].read_text("utf-8"))
    layers = [l for l in d.get("layers", []) if l.get("layer_type", 0) == 0]
    print(f"  {idx:05d} {e.get('fullPath') or e['fileHash'][:16]:30s} canvas=({d.get('width')},{d.get('height')}) leafLayers={len(layers)}")
    for l in layers[:12]:
        print(f"     id={l.get('layer_id')} name={l.get('name')!r} pos=({l.get('left')},{l.get('top')}) size=({l.get('width')},{l.get('height')})")
