import json
import pathlib
from tjs_data import loads

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DECODED = ROOT / "probe/decoded"

chart_path = DECODED / "text/main/00029__94d4a97c61498621__a1f76c7cfba23b72.txt"
chart = loads(chart_path.read_text("utf-8"))
print("chart['flags'] keys:", sorted(chart["flags"].keys()))
for k, v in sorted(chart["flags"].items()):
    if "sel" in k or "glass" in k or "109" in k or "208" in k:
        print(" ", k, "->", v)

adult_scripts = {}
for d in [DECODED / "adult_psb", DECODED / "patch_adult_psb"]:
    for p in sorted(d.glob("*.json")):
        if not p.name.endswith(".resx.json"):
            data = json.loads(p.read_text("utf-8"))
            if "scenes" in data and "name" in data:
                adult_scripts[data["name"]] = data

print("\n=== ALL selects & non-empty evals in 24 adult scripts ===")
for xname, xobj in sorted(adult_scripts.items()):
    for sc in xobj["scenes"]:
        sels = sc.get("selects") or []
        nxts = sc.get("nexts") or []
        if sels or any(n.get("eval") for n in nxts):
            print(f"  {xname} {sc['label']}:")
            for s in sels:
                cn = (s.get("language") or [None]*4)[2]
                print(f"    SELECT text={s.get('text')!r} cn={((cn or {}).get('text'))!r} -> {s.get('target')!r} exp={s.get('exp')!r} selidx={s.get('selidx')}")
            for n in nxts:
                if n.get("eval") or len(nxts) > 1:
                    print(f"    NEXT -> {n.get('storage')!r} {n.get('target')!r} eval={n.get('eval')!r} type={n.get('type')}")
