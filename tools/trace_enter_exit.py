"""Find exact character enter & exit transitions in scn: compare sc['lines'] envupdate vs t[4] vs SNAP."""
import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
SCN = next((ROOT / "probe/decoded/psb/scn").glob("00001__*"))
d = json.loads(SCN.read_text("utf-8"))
sc = next(s for s in d["scenes"] if s["label"] == "*chapter0-0")
texts = sc["texts"]
lines = sc["lines"]

def chars_of(env):
    out = []
    if not isinstance(env, dict):
        return out
    for x in env.get("data") or []:
        if isinstance(x, list) and len(x) >= 3 and x[1] in ("character", "character2") and isinstance(x[2], dict):
            o = x[2]
            rd = o.get("redraw") if isinstance(o.get("redraw"), dict) else {}
            out.append((x[0], o.get("showmode"), rd.get("disp"), rd.get("posName")))
    return out

# Find transitions where character count or showmode==3 set changes between consecutive texts!
prev_vis = None
transitions = []
for i, l in enumerate(lines):
    if isinstance(l, int):
        t = texts[l - 1]
        env = t[4] if len(t) > 4 else None
        vis = tuple(c[0] for c in chars_of(env) if c[1] in (1, 3))
        if prev_vis is not None and vis != prev_vis:
            transitions.append((i, l, prev_vis, vis))
        prev_vis = vis

print(f"Found {len(transitions)} visibility transitions in *chapter0-0")
for t_idx, (line_i, text_num, v0, v1) in enumerate(transitions[:8]):
    print(f"\n--- TRANSITION {t_idx}: line_i={line_i} TEXT {text_num}: {v0} -> {v1} ---")
    for j in range(max(0, line_i - 12), min(len(lines), line_i + 10)):
        l = lines[j]
        if isinstance(l, int):
            t = texts[l - 1]
            cn = t[1][2] if len(t) > 1 and len(t[1]) > 2 else ["", ""]
            env = t[4] if len(t) > 4 else None
            print(f"  {j:4d} TEXT {l:3d}: {cn[0]}: {(cn[1] or '')[:26]} | t4={chars_of(env)}")
        elif isinstance(l, list) and l:
            if isinstance(l[0], int):
                env = l[1] if len(l) > 1 and isinstance(l[1], dict) else None
                print(f"  {j:4d} SNAP {l[0]:3d}: chars={chars_of(env)}")
            elif l[0] in ("envupdate", "delayrun", "wait", "msgoff"):
                s = json.dumps(l, ensure_ascii=False)
                if l[0] in ("wait", "msgoff") or any(k in s for k in ("character", "showmode", "del", "stage", "event")):
                    print(f"  {j:4d} {l[0].upper()}: {s[:240]}")
