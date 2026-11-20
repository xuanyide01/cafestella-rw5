import json
import pathlib
import re

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

# Check fgimage TLG/PNG names for 1_栞那/
kanna_files = []
for e in nm["archives"]["fgimage.xp3"]:
    fp = e.get("fullPath") or ""
    if fp.startswith("1_栞那/"):
        kanna_files.append((e["index"], e["kind"], fp))
print(f"1_栞那 files ({len(kanna_files)}):")
for x in kanna_files[:25]:
    print(" ", x)

# Print 希.stand and 栞那.stand
for fn in ["01940__94d4a97c61498621__0d0b7b5db4f06b40.txt", "01984__94d4a97c61498621__bb35366136c0f90f.txt", "01846__94d4a97c61498621__f3316ac02f51a431.txt"]:
    p = root / "probe/decoded/text/fgimage" / fn
    print(f"\n=== {fn} ===")
    print(p.read_text("utf-8")[:1200])

# Print 1_栞那/栞那a.pbd.json layers (name, layer_id, group_layer_id, type, visible, left, top, width, height)
pbd = json.loads((root / "probe/decoded/s0/fgimage/00001__5a2c7883340aa71c__32a194dff3fa72f0.pbd.json").read_text("utf-8"))
print(f"\n=== 栞那a.pbd.json (len={len(pbd)}) ===")
for item in pbd[:35]:
    print(" ", item)

# Print full 栞那a.sinfo lines
sinfo = (root / "probe/decoded/text/fgimage/00002__5a2c7883340aa71c__4d489ad1c1990a2c.txt").read_text("utf-8").splitlines()
print(f"\n=== 栞那a.sinfo (lines={len(sinfo)}) ===")
for ln in sinfo:
    if ln.strip():
        print(" ", ln)
