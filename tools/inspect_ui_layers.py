import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
uipsd = root / "probe/decoded/uipsd_pimg"

for name, prefix in [("Window.pimg", "00150"), ("title.pimg", "00144"), ("System.pimg", "00143"), ("sys_cn_00153", "00153")]:
    j = next(p for p in uipsd.glob(f"{prefix}__*.json") if not p.name.endswith(".resx.json"))
    d = json.loads(j.read_text("utf-8"))
    print(f"=== {name} ({j.name}) {d.get('width')}x{d.get('height')} ===")
    for l in d.get("layers", []):
        if l.get("width", 0) >= 200 or l.get("layer_id") in (1443, 1485, 1494, 4782, 4783, 4784, 4856, 1967):
            print(f"  id={l.get('layer_id')} type={l.get('layer_type')} op={l.get('opacity')} blend={l.get('type')} vis={l.get('visible')} name={l.get('name')!r} pos=({l.get('left')},{l.get('top')}) size=({l.get('width')},{l.get('height')})")
