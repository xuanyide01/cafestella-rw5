import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
d144 = json.loads((root / "probe/decoded/uipsd_pimg/00144__94d4a97c61498621__375a11da0dcdf644.json").read_text("utf-8"))
d152 = json.loads((root / "probe/decoded/uipsd_pimg/00152__94d4a97c61498621__1c66db7d3216ec42.json").read_text("utf-8"))

# Reference pill: id=1443 in 00144
pill = next(l for l in d144["layers"] if l.get("layer_id") == 1443)
print("pill 1443:", {k: pill.get(k) for k in ("left", "top", "width", "height", "name")})

for lid in [1752, 1757, 1760, 1763, 1766, 1769, 1772]:
    l = next(x for x in d152["layers"] if x.get("layer_id") == lid)
    rel_x = l["left"] - pill["left"]
    rel_y = l["top"] - pill["top"]
    print(f"  {lid} {l['name']:10s}: pos=({l['left']},{l['top']}) size=({l['width']},{l['height']}) rel=({rel_x},{rel_y})")
