import json
from pathlib import Path

d = Path(r"E:\Antigravity\cafestella-rw5\probe\decoded")
scns = {}
for src in (d / "psb/scn", d / "psb/patch"):
    for p in sorted(src.glob("*.json")):
        if p.name.endswith(".resx.json"):
            continue
        o = json.loads(p.read_text(encoding="utf-8"))
        if "scenes" in o and "name" in o:
            scns[o["name"]] = o

report = {
    "scriptCount": len(scns),
    "selects": [],
    "adultOrXRefs": [],
    "movies": [],
    "endings": [],
    "allNexts": [],
}

for name, o in sorted(scns.items()):
    for sc in o["scenes"]:
        lbl = sc.get("label")
        if sc.get("selects"):
            report["selects"].append({"script": name, "label": lbl, "selects": sc["selects"]})
        if sc.get("postevals"):
            s = json.dumps(sc["postevals"], ensure_ascii=False)
            if any(k in s.lower() for k in ("clear", "end", "adult", "x_")):
                report["endings"].append({"script": name, "label": lbl, "postevals": sc["postevals"]})
        for nx in sc.get("nexts", []):
            report["allNexts"].append({"script": name, "label": lbl, "next": nx})
            s = json.dumps(nx, ensure_ascii=False)
            if "x_" in s or "adult" in s.lower() or "append" in s.lower() or "checkadult" in s.lower():
                report["adultOrXRefs"].append({"script": name, "label": lbl, "kind": "next", "data": nx})
        for ln in sc.get("lines", []):
            if not isinstance(ln, list) or not ln:
                continue
            tag = ln[0] if isinstance(ln[0], str) else ""
            if tag in ("sysmovie", "opmovie", "edmovie", "beforemovie", "call", "jump", "sflag", "eval") or any(
                isinstance(x, str) and ("x_" in x or "adult" in x.lower() or "checkadult" in x.lower() or "clear_" in x.lower())
                for x in ln
            ):
                s = json.dumps(ln, ensure_ascii=False)
                if tag in ("sysmovie", "opmovie", "edmovie", "beforemovie"):
                    report["movies"].append({"script": name, "label": lbl, "line": ln})
                if "x_" in s or "adult" in s.lower() or "append" in s.lower():
                    report["adultOrXRefs"].append({"script": name, "label": lbl, "kind": "line", "data": ln})
                if "clear_" in s.lower() or "end" in tag.lower():
                    report["endings"].append({"script": name, "label": lbl, "line": ln})

out = Path(r"E:\Antigravity\cafestella-rw5\reports\stop1_story_probe.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("selects:", len(report["selects"]), "adultOrXRefs:", len(report["adultOrXRefs"]), "movies:", len(report["movies"]), "endings:", len(report["endings"]))
