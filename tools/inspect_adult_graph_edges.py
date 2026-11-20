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

print(f"Base scripts: {len(base_scripts)}, Adult scripts: {len(adult_scripts)}")
overlap = set(base_scripts) & set(adult_scripts)
print("Overlap script names:", overlap)

print("\n=== Base scenes with checkAdult() or x_ edges ===")
for name, sc_obj in sorted(base_scripts.items()):
    for sc in sc_obj["scenes"]:
        raw_nexts = sc.get("nexts") or []
        if any((n.get("eval") or "") == "checkAdult()" or str(n.get("storage", "")).lower().startswith("x_") for n in raw_nexts):
            print(f"  {name} {sc['label']}:")
            for n in raw_nexts:
                print(f"    -> storage={n.get('storage')!r} target={n.get('target')!r} eval={n.get('eval')!r} type={n.get('type')}")

print("\n=== Adult scripts first/last scenes & nexts/selects ===")
for name, sc_obj in sorted(adult_scripts.items()):
    print(f"  [{name}] scenes={len(sc_obj['scenes'])}")
    for sc in sc_obj["scenes"]:
        for n in sc.get("nexts") or []:
            st = n.get("storage") or ""
            ev = n.get("eval") or ""
            if st or ev:
                print(f"    {sc['label']} -> storage={st!r} target={n.get('target')!r} eval={ev!r}")
        for s in sc.get("selects") or []:
            print(f"    {sc['label']} SELECT -> text={s.get('text')!r} storage={s.get('storage')!r} target={s.get('target')!r} exp={s.get('exp')!r}")
