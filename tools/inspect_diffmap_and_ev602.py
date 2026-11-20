import json
import pathlib
import re

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")

# 1. Check where ev602 appears in converted/n*.json
graph = json.loads((root / "converted/graph.json").read_text("utf-8"))
nodes_by_id = graph["nodes"]
reqs = json.loads((root / "converted/image-requests.json").read_text("utf-8"))
ev602_aids = {aid for aid, v in reqs.items() if "ev602" in v["file"].lower()}
print("ev602 aids:", {aid: reqs[aid] for aid in sorted(ev602_aids)})

for nf in sorted((root / "converted").glob("n*.json")):
    if nf.name == "node-id-map.json":
        continue
    d = json.loads(nf.read_text("utf-8"))
    txt = nf.read_text("utf-8")
    for aid in ev602_aids:
        if f'"{aid}"' in txt:
            nid = nf.stem
            print(f"Found {aid} ({reqs[aid]['file']}) in {nid}, meta={nodes_by_id.get(nid)}")

# 2. Inspect imagediffmap.csv command patterns
diff_lines = (root / "probe/main_decoded/main.xp3__016__092b4c129bf7.txt").read_text("utf-8").splitlines()
ops = {}
sample_ops = {}
for ln in diff_lines:
    ln = ln.strip()
    if not ln or ln.startswith("#"):
        continue
    parts = [x.strip() for x in ln.split(",")]
    op = parts[2] if len(parts) > 2 else ""
    ops[op] = ops.get(op, 0) + 1
    if op not in sample_ops:
        sample_ops[op] = parts
    if len(parts) > 4:
        sample_ops.setdefault("len>4", []).append(parts) if isinstance(sample_ops.get("len>4"), list) else sample_ops.setdefault("len>4", [parts])
print("\nimagediffmap ops:", ops)
for k, v in sample_ops.items():
    print(" ", k, "->", v[:5] if isinstance(v, list) and k == "len>4" else v)

# 3. Inspect one evimage_pimg json
pimg_sample = next((root / "probe/decoded/evimage_pimg").glob("*/"))
jsons = list(pimg_sample.glob("*.json"))
print("\npimg sample dir:", pimg_sample.name, "files:", [x.name for x in jsons])
for j in jsons:
    if not j.name.endswith(".resx.json"):
        data = json.loads(j.read_text("utf-8"))
        print("keys:", list(data.keys()), "w/h:", data.get("width"), data.get("height"))
        for l in data.get("layers", [])[:15]:
            print(" ", {k: l.get(k) for k in ("layer_id", "name", "layer_type", "group_layer_id", "left", "top", "width", "height", "opacity", "type", "visible", "same_image")})
