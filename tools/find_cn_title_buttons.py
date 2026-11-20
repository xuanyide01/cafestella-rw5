import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
uipsd = root / "probe/decoded/uipsd_pimg"

for idx in ["00152", "00153", "00154", "00155"]:
    j = next(p for p in uipsd.glob(f"{idx}__*.json") if not p.name.endswith(".resx.json"))
    d = json.loads(j.read_text("utf-8"))
    print(f"=== {idx} ({j.name}) ===")
    hits = [l for l in d.get("layers", []) if l.get("name") in ("start", "load", "continue", "flowchart", "extra", "system", "after", "exit")]
    for l in hits[:15]:
        print(" ", l.get("layer_id"), l.get("name"), l.get("left"), l.get("top"), l.get("width"), l.get("height"))
    # check one png sample for opac / page
    sample = next((l for l in d.get("layers", []) if l.get("name") == "page" and l.get("layer_id", -1) > 0), None)
    if sample:
        print("  page png:", j.with_suffix("") / f"{sample['layer_id']}.png")
