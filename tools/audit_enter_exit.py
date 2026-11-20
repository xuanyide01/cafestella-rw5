"""Audit all 93 scripts for portrait enter/exit timing bugs: t[4] vs envupdate, visvalue, zpos, offscreen pos, delayrun."""
import collections
import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DEC = ROOT / "probe/decoded"

visvalue_zero_chars = []
offscreen_chars = []
zpos_hidden_chars = []
delayrun_char_changes = 0
t4_vs_pre_env_diffs = []
showmode_vals = collections.Counter()
action_keys = collections.Counter()
cls_vals = collections.Counter()
zpos_stage_vs_char = collections.Counter()

for src in (DEC / "psb/scn", DEC / "psb/patch", DEC / "adult_psb", DEC / "patch_adult_psb"):
    if not src.exists():
        continue
    for f in sorted(src.glob("*.json")):
        if f.name.endswith(".resx.json"):
            continue
        data = json.loads(f.read_text("utf-8"))
        for sc in data.get("scenes") or []:
            texts = sc.get("texts") or []
            lines = sc.get("lines") or []
            # Walk lines tracking last SNAP env and any envupdate/delayrun between SNAP and TEXT!
            last_snap = None
            cmds_after_snap = []
            for ln in lines:
                if isinstance(ln, list) and ln and isinstance(ln[0], int) and len(ln) > 1 and isinstance(ln[1], dict):
                    last_snap = ln[1]
                    cmds_after_snap = []
                elif isinstance(ln, list) and ln and ln[0] in ("envupdate", "delayrun"):
                    cmds_after_snap.append(ln)
                    if ln[0] == "delayrun":
                        s = json.dumps(ln, ensure_ascii=False)
                        if '"character"' in s or '"character2"' in s or '"showmode": 2' in s or '"showmode": 3' in s or '"showmode": 1' in s:
                            if '"msgwin"' not in s:
                                delayrun_char_changes += 1
                elif isinstance(ln, int) and 1 <= ln <= len(texts):
                    t = texts[ln - 1]
                    env = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
                    # Check if any envupdate ran AFTER last_snap and BEFORE this TEXT touching character showmode!
                    if last_snap is not None:
                        def vis_set(e):
                            res = {}
                            for it in (e.get("data") or []):
                                if isinstance(it, list) and len(it) >= 3 and it[1] in ("character", "character2") and isinstance(it[2], dict):
                                    res[it[0]] = (it[2].get("showmode"), (it[2].get("redraw") or {}).get("posName") if isinstance(it[2].get("redraw"), dict) else None)
                            return res
                        v_snap = vis_set(last_snap)
                        v_t4 = vis_set(env)
                        if v_snap != v_t4 and len(t4_vs_pre_env_diffs) < 15:
                            t4_vs_pre_env_diffs.append({
                                "file": f.name, "scene": sc["label"], "text": ln,
                                "v_snap": v_snap, "v_t4": v_t4,
                                "cmds": [c[0] for c in cmds_after_snap],
                                "cmd_snip": json.dumps(cmds_after_snap, ensure_ascii=False)[:220],
                            })

                    # Audit env.data fields
                    stage_z = 999
                    event_z = 999
                    for it in env.get("data") or []:
                        if not isinstance(it, list) or len(it) < 3 or not isinstance(it[2], dict):
                            continue
                        nm, cls, o = it[0], it[1], it[2]
                        cls_vals[cls] += 1
                        if cls in ("character", "character2", "stage", "event", "centerlayer"):
                            showmode_vals[(cls, o.get("showmode"))] += 1
                        ac = {}
                        for a in o.get("action") or []:
                            if isinstance(a, list) and len(a) > 1:
                                action_keys[(cls, a[0])] += 1
                                if isinstance(a[1], (int, float, str)):
                                    ac[a[0]] = a[1]
                        if o.get("showmode") in (1, 3) and o.get("redraw"):
                            z = float(ac.get("zpos", 233 if cls == "stage" else 0))
                            if cls == "stage":
                                stage_z = min(stage_z, z)
                            elif cls in ("event", "centerlayer"):
                                event_z = min(event_z, z)
                    back_z = min(stage_z, event_z)
                    for it in env.get("data") or []:
                        if not isinstance(it, list) or len(it) < 3 or not isinstance(it[2], dict):
                            continue
                        nm, cls, o = it[0], it[1], it[2]
                        if cls not in ("character", "character2"):
                            continue
                        if o.get("showmode") not in (1, 3) or not o.get("redraw"):
                            continue
                        ac = {}
                        for a in o.get("action") or []:
                            if isinstance(a, list) and len(a) > 1 and isinstance(a[1], (int, float, str)):
                                ac[a[0]] = a[1]
                        z = float(ac.get("zpos", 0))
                        pos = (o["redraw"] or {}).get("posName")
                        if ac.get("visvalue") == 0 or ac.get("opacity") == 0:
                            visvalue_zero_chars.append((f.name, sc["label"], ln, nm, ac))
                        if pos in ("左枠外", "右枠外") or abs(float(ac.get("xpos", 0))) >= 960:
                            offscreen_chars.append((f.name, sc["label"], ln, nm, pos, ac.get("xpos")))
                        if z > back_z:
                            zpos_hidden_chars.append((f.name, sc["label"], ln, nm, z, back_z))

print("CLASS VALS:", cls_vals.most_common(15))
print("SHOWMODES:", showmode_vals.most_common(15))
print("CHAR ACTION KEYS:", [(k[1], v) for k, v in action_keys.most_common(40) if k[0] == "character"])
print("visvalue==0 or opacity==0 chars:", len(visvalue_zero_chars), visvalue_zero_chars[:5])
print("offscreen chars (|x|>=960 or 枠外):", len(offscreen_chars), offscreen_chars[:10])
print("z > back_z hidden chars:", len(zpos_hidden_chars), zpos_hidden_chars[:5])
print("delayrun non-msgwin char changes:", delayrun_char_changes)
print("t[4] != last_snap diffs:", len(t4_vs_pre_env_diffs))
for d in t4_vs_pre_env_diffs[:10]:
    print(" ", json.dumps(d, ensure_ascii=False))
