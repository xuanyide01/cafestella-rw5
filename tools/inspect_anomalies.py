"""Inspect delayrun character enter/exit events and z > back_z hidden character cases."""
import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
SCN = ROOT / "probe/decoded/psb/scn"

# 1. Inspect delayrun character enter/exit examples vs t[4] of THAT line and NEXT line
delay_examples = []
for f in sorted(SCN.glob("*.json"))[:10]:
    d = json.loads(f.read_text("utf-8"))
    for sc in d.get("scenes") or []:
        texts = sc.get("texts") or []
        lines = sc.get("lines") or []
        for idx, ln in enumerate(lines):
            if isinstance(ln, list) and len(ln) >= 4 and ln[0] == "delayrun" and ln[2] == "envupdate":
                upds = ln[4] if len(ln) > 4 and isinstance(ln[4], list) else []
                char_upds = [
                    u for u in upds
                    if isinstance(u, dict) and u.get("class") in ("character", "character2", None)
                    and u.get("name") not in ("face", "bgm", "se", "lse", "stage", "ev")
                    and ("showmode" in u or "redraw" in u)
                    and u.get("class") != "msgwin"
                ]
                if not char_upds:
                    continue
                # Find the TEXT right after this delayrun!
                nxt_t = next((lines[j] for j in range(idx + 1, min(len(lines), idx + 15)) if isinstance(lines[j], int)), None)
                if nxt_t is None or nxt_t > len(texts):
                    continue
                t = texts[nxt_t - 1]
                t4 = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
                t4_chars = {
                    it[0]: (it[2].get("showmode"), (it[2].get("redraw") or {}).get("posName") if isinstance(it[2].get("redraw"), dict) else None)
                    for it in (t4.get("data") or [])
                    if isinstance(it, list) and len(it) >= 3 and it[1] in ("character", "character2") and isinstance(it[2], dict)
                }
                # Check if delayrun changes showmode (enter: 1/3, exit: 2/0) compared to t4!
                for u in char_upds:
                    nm = u.get("name")
                    d_sm = u.get("showmode")
                    t4_sm = t4_chars.get(nm, (None, None))[0]
                    if d_sm in (1, 2, 0, 3) and ((d_sm in (1, 3)) != (t4_sm in (1, 3))):
                        delay_examples.append({
                            "file": f.name[:5], "scene": sc["label"], "text": nxt_t,
                            "sp": t[1][2][0], "tx": (t[1][2][1] or "")[:24],
                            "delay_tag": ln[1], "char": nm, "delay_sm": d_sm, "t4_sm": t4_sm,
                            "u": u,
                        })
                        break
            if len(delay_examples) >= 12:
                break
        if len(delay_examples) >= 12:
            break
    if len(delay_examples) >= 12:
        break

print(f"DELAYRUN SHOWMODE MISMATCHES (sample 12): {len(delay_examples)}")
for ex in delay_examples:
    print(" ", json.dumps(ex, ensure_ascii=False)[:260])

# 2. Inspect z > back_z hidden chars in chapter1-1 & chapter1-2
for fn in ("00002__*", "00003__*"):
    f = next(SCN.glob(fn))
    d = json.loads(f.read_text("utf-8"))
    for sc in d.get("scenes") or []:
        for ti, t in enumerate(sc.get("texts") or []):
            env = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
            items = [
                (it[0], it[1], it[2].get("showmode"), (it[2].get("redraw") or {}).get("imageFile"), it[2].get("action"))
                for it in (env.get("data") or [])
                if isinstance(it, list) and len(it) >= 3 and it[1] in ("stage", "event", "centerlayer", "character", "character2") and it[2].get("showmode") in (1, 3)
            ]
            has_ev = any(x[1] in ("event", "centerlayer") for x in items)
            has_ch = any(x[1] in ("character", "character2") for x in items)
            if has_ev and has_ch:
                print("\nEV/CENTERLAYER + CHAR:", f.name[:5], sc["label"], "text", ti + 1, t[1][2][:2])
                for x in items:
                    print("  ", json.dumps(x, ensure_ascii=False)[:220])
                break
