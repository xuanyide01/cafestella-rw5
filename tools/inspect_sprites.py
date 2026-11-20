"""Diagnose portrait enter/exit timing in psb/scn and multi-sprite horizontal bounds."""
import collections
import json
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
SCN_DIR = ROOT / "probe/decoded/psb/scn"

showmode_cnt = collections.Counter()
classname_cnt = collections.Counter()
redraw_keys = collections.Counter()
obj_keys = collections.Counter()
action_types = collections.Counter()
line_cmds = collections.Counter()
sample_dict_actions = []
sample_msgwin = []
sample_timeline = []

files = sorted(SCN_DIR.glob("*.json"))
for f in files[:15]:
    data = json.loads(f.read_text("utf-8"))
    for sc in data.get("scenes", []):
        for ln in sc.get("lines") or []:
            if isinstance(ln, list) and ln:
                line_cmds[ln[0]] += 1
        for t in sc.get("texts") or []:
            if len(t) <= 4 or not isinstance(t[4], dict):
                continue
            for item in t[4].get("data") or []:
                if not isinstance(item, list) or len(item) < 3 or not isinstance(item[2], dict):
                    continue
                name, cls, o = item[0], item[1], item[2]
                if cls in ("character", "character2", "stage", "event", "centerlayer"):
                    showmode_cnt[(cls, o.get("showmode"))] += 1
                    for k in o.keys():
                        obj_keys[(cls, k)] += 1
                    rd = o.get("redraw")
                    if isinstance(rd, dict):
                        for k in rd.keys():
                            redraw_keys[(cls, k)] += 1
                        if cls in ("character", "character2"):
                            classname_cnt[(o.get("showmode"), o.get("className"), rd.get("className"), rd.get("posName"))] += 1
                            if (o.get("className") == "msgwin" or rd.get("className") == "msgwin") and len(sample_msgwin) < 5:
                                sample_msgwin.append({"name": name, "o": o})
                    for a in o.get("action") or []:
                        if isinstance(a, list) and len(a) > 1:
                            action_types[(a[0], type(a[1]).__name__)] += 1
                            if isinstance(a[1], dict) and len(sample_dict_actions) < 8:
                                sample_dict_actions.append({"name": name, "cls": cls, "a": a})

# Inspect 1st scene with character entrances/exits in detail (sc["lines"] + t[4])
for f in files[:3]:
    data = json.loads(f.read_text("utf-8"))
    for sc in data.get("scenes", []):
        texts = sc.get("texts") or []
        lines = sc.get("lines") or []
        if len(texts) < 25:
            continue
        # Find character commands in lines vs t[4]
        for idx, ln in enumerate(lines[:60]):
            if isinstance(ln, int):
                t = texts[ln - 1]
                langs = t[1] if len(t) > 1 else []
                cn = langs[2] if len(langs) > 2 else ["", ""]
                env = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
                chars = []
                for it in env.get("data") or []:
                    if isinstance(it, list) and len(it) >= 3 and it[1] in ("character", "character2"):
                        o = it[2]
                        rd = o.get("redraw") or {}
                        chars.append({
                            "n": it[0],
                            "sm": o.get("showmode"),
                            "cn": o.get("className"),
                            "rcn": rd.get("className"),
                            "pos": rd.get("posName"),
                            "act": o.get("action"),
                            "f": (rd.get("imageFile") or {}).get("file"),
                        })
                sample_timeline.append({"idx": idx, "text_i": ln, "sp": cn[0], "tx": (cn[1] or "")[:24], "chars": chars})
            else:
                sample_timeline.append({"idx": idx, "cmd": ln})
        break
    if sample_timeline:
        break

# Multi-sprite overflow stats from current src/common/story chunks
story_dir = ROOT / "src/common/story"
multi_stats = collections.Counter()
overflow_examples = []
for p in sorted(story_dir.rglob("*.txt")):
    raw = json.loads(p.read_text("utf-8"))
    for fr in raw:
        sp = fr.get("p")
        if not sp or len(sp) < 2:
            continue
        multi_stats[len(sp)] += 1
        min_l = min(s[2] for s in sp)
        max_r = max(s[2] + s[1] for s in sp)
        if (min_l < -10 or max_r > 442) and len(overflow_examples) < 12:
            overflow_examples.append({"count": len(sp), "min_l": min_l, "max_r": max_r, "sprites": [(s[1], s[2]) for s in sp]})

print("LINE CMDS:", line_cmds.most_common(25))
print("SHOWMODE:", showmode_cnt.most_common(20))
print("CHAR CLASSNAME/POS:", classname_cnt.most_common(20))
print("OBJ KEYS (char):", [(k, v) for k, v in obj_keys.most_common(40) if k[0] == "character"])
print("REDRAW KEYS (char):", [(k, v) for k, v in redraw_keys.most_common(30) if k[0] == "character"])
print("ACTION TYPES:", action_types.most_common(20))
print("DICT ACTIONS:", json.dumps(sample_dict_actions[:4], ensure_ascii=False))
print("MULTI SPRITE COUNTS:", dict(multi_stats))
print("OVERFLOW EXAMPLES:", json.dumps(overflow_examples[:8], ensure_ascii=False))
print("TIMELINE SAMPLE:")
for row in sample_timeline[:35]:
    print(" ", json.dumps(row, ensure_ascii=False))
