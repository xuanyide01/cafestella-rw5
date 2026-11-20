"""Inspect ALL centerlayer files, ALL non-msgwin delayrun commands, and check if t[4] misses any envupdate or delayrun."""
import collections
import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DEC = ROOT / "probe/decoded"

center_files = collections.Counter()
delay_samples = []
delay_char_enter_exit = []
ev_over_char = collections.Counter()
stage2_files = collections.Counter()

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
            for ti, t in enumerate(texts):
                env = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
                for it in env.get("data") or []:
                    if not isinstance(it, list) or len(it) < 3 or not isinstance(it[2], dict):
                        continue
                    nm, cls, o = it[0], it[1], it[2]
                    rd = o.get("redraw") if isinstance(o.get("redraw"), dict) else {}
                    fn = (rd.get("imageFile") or {}).get("file") if isinstance(rd.get("imageFile"), dict) else None
                    if cls == "centerlayer" and o.get("showmode") in (1, 3):
                        center_files[(nm, fn)] += 1
                    if cls == "stage2" and o.get("showmode") in (1, 3):
                        stage2_files[(nm, fn)] += 1

            # Inspect delayrun commands in lines
            for idx, ln in enumerate(lines):
                if not (isinstance(ln, list) and len(ln) >= 4 and ln[0] == "delayrun"):
                    continue
                s = json.dumps(ln, ensure_ascii=False)
                if '"msgwin"' in s and '"character"' not in s and '"showmode": 2' not in s:
                    continue
                # Find updates inside delayrun
                if ln[2] == "envupdate" and len(ln) > 4 and isinstance(ln[4], list):
                    for u in ln[4]:
                        if isinstance(u, dict) and u.get("name") not in ("face", "bgm", "se", "lse", "stage", "ev", None):
                            if u.get("class") == "msgwin":
                                continue
                            if len(delay_samples) < 15:
                                delay_samples.append({"file": f.name[:5], "sc": sc["label"], "tag": ln[1], "u": u})
                            if u.get("showmode") in (1, 2, 0) or (u.get("redraw") and u.get("redraw").get("posName")):
                                # Compare with THIS text's t[4] and NEXT text's t[4]
                                cur_t = next((lines[j] for j in range(idx + 1, min(len(lines), idx + 15)) if isinstance(lines[j], int)), None)
                                if cur_t and cur_t <= len(texts):
                                    t4 = texts[cur_t - 1][4] if len(texts[cur_t - 1]) > 4 and isinstance(texts[cur_t - 1][4], dict) else {}
                                    t4_map = {it[0]: it[2].get("showmode") for it in (t4.get("data") or []) if isinstance(it, list) and len(it) >= 3 and it[1] in ("character", "character2")}
                                    if u.get("name") in t4_map:
                                        delay_char_enter_exit.append({
                                            "file": f.name[:5], "sc": sc["label"], "text": cur_t,
                                            "char": u.get("name"), "delay_sm": u.get("showmode"),
                                            "t4_sm": t4_map[u.get("name")],
                                            "pos": (u.get("redraw") or {}).get("posName") if isinstance(u.get("redraw"), dict) else None,
                                            "hideact": bool(u.get("hideact")),
                                        })

print("CENTERLAYER FILES:", center_files.most_common(20))
print("STAGE2 FILES:", stage2_files.most_common(20))
print("DELAY CHAR ENTER/EXIT COUNT:", len(delay_char_enter_exit))
mismatch = [x for x in delay_char_enter_exit if (x["delay_sm"] in (1, 3)) != (x["t4_sm"] in (1, 3))]
print("DELAY CHAR SHOWMODE != T4 COUNT:", len(mismatch))
for x in mismatch[:15]:
    print("  MISMATCH:", json.dumps(x, ensure_ascii=False))
print("DELAY SAMPLES:")
for x in delay_samples[:10]:
    print(" ", json.dumps(x, ensure_ascii=False)[:220])
