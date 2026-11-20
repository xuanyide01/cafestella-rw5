import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DECODED = ROOT / "probe/decoded"

def load_scripts(dirs):
    out = {}
    for d in dirs:
        for p in sorted(d.glob("*.json")):
            if p.name.endswith(".resx.json"):
                continue
            data = json.loads(p.read_text("utf-8"))
            if "scenes" in data and "name" in data:
                out[data["name"]] = data
    return out

base_scripts = load_scripts([DECODED / "psb/scn", DECODED / "psb/patch"])
adult_scripts = load_scripts([DECODED / "adult_psb", DECODED / "patch_adult_psb"])

# Compare scene counts and non-trivial evals/targets
print("=== Comparing x_* vs corresponding base script ===")
for xname, xobj in sorted(adult_scripts.items()):
    bname = xname[2:]  # strip 'x_'
    bobj = base_scripts.get(bname)
    if bobj is None:
        # try matching by prefix e.g. x_107.
        pref = bname.split(".")[0]
        bname2 = next((k for k in base_scripts if k.startswith(pref + ".")), None)
        bobj = base_scripts.get(bname2) if bname2 else None
    else:
        bname2 = bname
    print(f"  {xname} (scenes={len(xobj['scenes'])}) <-> {bname2} (scenes={len(bobj['scenes']) if bobj else 'NONE'})")
    for sc in xobj["scenes"]:
        for n in sc.get("nexts") or []:
            st = n.get("storage") or ""
            if st and st != xname:
                print(f"    out-edge: {sc['label']} -> {st} {n.get('target')} eval={n.get('eval')!r}")
            if n.get("eval") and n.get("eval") not in ("", None):
                print(f"    eval-edge: {sc['label']} eval={n.get('eval')!r} -> {st} {n.get('target')}")

# Check if anything in scnchartdata references x_* or after stories
chart_path = DECODED / "text/main/00029__94d4a97c61498621__a1f76c7cfba23b72.txt"
from tjs_data import loads
chart = loads(chart_path.read_text("utf-8"))
print("\n=== Checking scnchartdata for after / x_ / H ===")
ROUTE_CODES = ["common", "kanna", "natsume", "nozomi", "mei", "suzune"]
for r_idx, items in enumerate(chart["items"]):
    for item in items:
        st = str(item.get("storage", ""))
        cm = str(item.get("comment", ""))
        if any(k in st for k in ["113", "214", "012", "414", "506", "x_"]) or "アフター" in cm or "おまけ" in cm or "Ｈ" in cm or "after" in cm.lower():
            print(" ", ROUTE_CODES[r_idx], item)
