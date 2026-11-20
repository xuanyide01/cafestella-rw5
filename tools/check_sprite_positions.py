import json
import pathlib
import re

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
pos_set = set()
for p in (root / "converted").glob("n*.json"):
    if p.name == "node-id-map.json":
        continue
    for f in json.loads(p.read_text("utf-8")):
        for s in f.get("art", {}).get("sprites", []):
            pos_set.add(s.get("position"))
print("Used sprite positions:", sorted(pos_set, key=lambda x: str(x)))

env = (root / "probe/main_decoded/main.xp3__011__1028c8cc9ff9.txt").read_text("utf-8")
for ln in env.splitlines():
    if "xpos" in ln or any(f'"{p}"' in ln for p in pos_set if p):
        if "xpos" in ln:
            print(" ", ln.strip())
