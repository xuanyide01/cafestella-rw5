"""Simulate KAGEX sc['lines'] envupdate+delayrun execution and compare active characters at every TEXT vs t[4]."""
import collections
import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DEC = ROOT / "probe/decoded"

stats = collections.Counter()
samples = []

for src in (DEC / "psb/scn", DEC / "psb/patch", DEC / "adult_psb", DEC / "patch_adult_psb"):
    if not src.exists():
        continue
    for f in sorted(src.glob("*.json")):
        if f.name.endswith(".resx.json"):
            continue
        d = json.loads(f.read_text("utf-8"))
        for sc in d.get("scenes") or []:
            texts = sc.get("texts") or []
            lines = sc.get("lines") or []
            # Walk lines; check all envupdates & delayruns between text i-1 and text i
            pending_char_ops = []
            for ln in lines:
                if isinstance(ln, list) and ln:
                    if ln[0] == "envupdate" and len(ln) > 2 and isinstance(ln[2], list):
                        for u in ln[2]:
                            if isinstance(u, dict) and u.get("name") not in ("face", "bgm", "se", "lse", "stage", "ev", "bar_top", "bar_und", "refrain", "bl_effect", "ch_effect", None):
                                if u.get("class") != "msgwin" and ("showmode" in u or "redraw" in u):
                                    pending_char_ops.append(("env", u.get("name"), u.get("showmode"), (u.get("redraw") or {}).get("posName") if isinstance(u.get("redraw"), dict) else None))
                    elif ln[0] == "delayrun" and len(ln) > 4 and ln[2] == "envupdate" and isinstance(ln[4], list):
                        for u in ln[4]:
                            if isinstance(u, dict) and u.get("name") not in ("face", "bgm", "se", "lse", "stage", "ev", "bar_top", "bar_und", "refrain", "bl_effect", "ch_effect", None):
                                if u.get("class") != "msgwin" and u.get("showmode") in (1, 2, 0):
                                    pending_char_ops.append(("delay", u.get("name"), u.get("showmode"), (u.get("redraw") or {}).get("posName") if isinstance(u.get("redraw"), dict) else None))
                elif isinstance(ln, int) and 1 <= ln <= len(texts):
                    t = texts[ln - 1]
                    t4 = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
                    t4_chars = {}
                    for it in (t4.get("data") or []):
                        if isinstance(it, list) and len(it) >= 3 and it[1] in ("character", "character2") and isinstance(it[2], dict):
                            t4_chars[it[0]] = it[2].get("showmode")
                    # Check if any pending env/delay op disagrees with t4_chars!
                    last_op = {}
                    for kind, nm, sm, pos in pending_char_ops:
                        if sm is not None:
                            last_op[nm] = (kind, sm, pos)
                    for nm, (kind, sm, pos) in last_op.items():
                        t4_sm = t4_chars.get(nm)
                        want_vis = sm in (1, 3)
                        t4_vis = t4_sm in (1, 3)
                        if want_vis != t4_vis:
                            stats[(kind, sm, t4_sm)] += 1
                            if len(samples) < 20:
                                cn = t[1][2] if len(t) > 1 and len(t[1]) > 2 else ["", ""]
                                samples.append({
                                    "file": f.name[:5], "sc": sc["label"], "text": ln,
                                    "sp": cn[0], "tx": (cn[1] or "")[:24],
                                    "kind": kind, "char": nm, "op_sm": sm, "pos": pos, "t4_sm": t4_sm,
                                })
                    pending_char_ops = []

print("DISAGREEMENT STATS (kind, op_sm, t4_sm):", stats.most_common(20))
for s in samples[:15]:
    print(" ", json.dumps(s, ensure_ascii=False))
