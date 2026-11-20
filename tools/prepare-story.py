"""Compile CafeStella FULL edition (base + adult + patch_adult) into watch graph.json, scene JSONs, and image-requests.json."""
from pathlib import Path
import json
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from tjs_data import loads
from story_text import normalize_dialogue

ROOT = Path(r"E:\Antigravity\cafestella-rw5")
DEC = ROOT / "probe" / "decoded"
OUT = ROOT / "converted"
REPORTS = ROOT / "reports" / "stop1"
OUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

# Clean old n*.json before compiling full edition
for old in OUT.glob("n*.json"):
    if old.name != "node-id-map.json":
        old.unlink()

def compact(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))

chart_path = DEC / "text/main/00029__94d4a97c61498621__a1f76c7cfba23b72.txt"
chart = loads(chart_path.read_text("utf-8"))

# Add synthetic flagRules for legacy f.sel109_flag, f.sel208_flag, f.glass_flag used by x_* scripts
chart_flags = dict(chart["flags"])
chart_flags["sel109_flag"] = [["s109*part_109_sel1", 2, 1]]
chart_flags["sel208_flag"] = [["s208*part_208_sel1", 2, 1]]
chart_flags["glass_flag"] = [["s410*part_410_sel1", 1, 1]]

flow_cn_path = DEC / "text/data/00239__a97a76b1e13323f2__e20b492b4e25a1fb.txt"
translations = {}
for line in flow_cn_path.read_text("utf-8").splitlines():
    if not line or line.startswith("#"):
        continue
    parts = re.split(r"\t+", line)
    if len(parts) >= 2:
        translations[parts[0].strip()] = parts[1].strip()

# Supplement simplified Chinese labels for adult H-chapters/after stories if needed
ROUTE_AFTER_TITLES = {
    "x_113.栞那13（アフターh）ver1.00.ks": ("栞那后日谈", "kanna"),
    "x_214.ナツメ14（アフター）ver1.00.ks": ("夏目后日谈", "natsume"),
    "x_300.墨染希ルート012おまけルート - ver4.0.ks": ("希后日谈", "nozomi"),
    "x_414.愛衣√アフター.ks": ("爱衣后日谈", "mei"),
    "x_506.涼音（アフター）.ks": ("凉音后日谈", "suzune"),
}

def local(s):
    return translations.get(s, s).replace("\u3000", " ").strip()

# Load 69 base scripts (patch overrides scn) + 24 adult scripts (patch_adult overrides adult)
scripts = {}
for src in (DEC / "psb/scn", DEC / "psb/patch", DEC / "adult_psb", DEC / "patch_adult_psb"):
    for p in sorted(src.glob("*.json")):
        if p.name.endswith(".resx.json"):
            continue
        d = json.loads(p.read_text("utf-8"))
        if "scenes" in d and "name" in d:
            scripts[d["name"]] = d

assert len(scripts) == 93, f"Expected 93 scripts (69 base + 24 adult), got {len(scripts)}"

def script_sort_key(name: str):
    is_x = 1 if name.lower().startswith("x_") else 0
    core = name[2:] if is_x else name
    m = re.match(r"(\d+)(?:.*?(\d{3}))?", core)
    n1 = int(m.group(1)) if m else 9999
    n2 = int(m.group(2)) if (m and m.group(2)) else 0
    return (is_x, n1, n2, name)

ordered_scripts = sorted(scripts.keys(), key=script_sort_key)

# Temporary graph resolution pass: identify reachable scenes when checkAdult() ALWAYS takes x_*!
raw_by_low = {}
for name in ordered_scripts:
    for sc in scripts[name]["scenes"]:
        raw_by_low[(name.lower(), sc["label"].lower())] = (name, sc)

entry_label_by_low = {name.lower(): scripts[name]["scenes"][0]["label"].lower() for name in ordered_scripts}

def resolve_pair(storage: str, target: str, cur_script: str, prefer_adult: bool = True):
    st = (storage or cur_script)
    if not st.lower().endswith(".ks"):
        st = st.replace(".ks.scn", ".ks")
    if st.lower() == "start.ks":
        return ("@end", "")
    tg = (target or entry_label_by_low[st.lower()]).lower()
    if prefer_adult and not st.lower().startswith("x_"):
        x_st = "x_" + st.lower()
        if (x_st, tg) in raw_by_low:
            return (x_st, tg)
    assert (st.lower(), tg) in raw_by_low, f"Missing scene {(st, tg)}"
    return (st.lower(), tg)

def pick_nexts(sc_obj, cur_script):
    raw_nexts = sc_obj.get("nexts") or []
    adult_edges = [n for n in raw_nexts if (n.get("eval") or "").strip() == "checkAdult()" or str(n.get("storage", "")).lower().startswith("x_")]
    if adult_edges:
        n = adult_edges[0]
        return [{"to": resolve_pair(n.get("storage", ""), n.get("target", ""), cur_script), "eval": ""}]
    out = []
    for n in raw_nexts:
        cond = (n.get("eval") or "").strip()
        if cond.startswith("f.sel10_flag") or "sf.clear_kan" in cond or (
            cur_script.startswith("014.") and sc_obj["label"] in ("*part_suzu_root", "*014_chara_root") and cond.startswith("f.")
        ):
            continue
        if n.get("type") == 1 and not n.get("storage"):
            continue
        out.append({"to": resolve_pair(n.get("storage", ""), n.get("target", ""), cur_script), "eval": cond})
    return out

# Compute reachability from initial, all chart entries (redirected to x_* if applicable), and after stories
roots = [
    ("001.始まりver1.07.ks", "*part_001"),
]
for name in ROUTE_AFTER_TITLES:
    roots.append((name.lower(), entry_label_by_low[name.lower()]))
for items in chart["items"]:
    for item in items:
        if item.get("type") == "section":
            st, tg = resolve_pair(item["storage"], item["target"], item["storage"], prefer_adult=True)
            roots.append((st, tg))

reachable = set()
stack = list(roots)
while stack:
    node = stack.pop()
    if node[0] == "@end" or node in reachable:
        continue
    reachable.add(node)
    name, sc = raw_by_low[node]
    for nxt in pick_nexts(sc, name):
        stack.append(nxt["to"])
    for opt in sc.get("selects") or []:
        stack.append(resolve_pair(opt.get("storage", ""), opt.get("target", ""), name))

# Assign deterministic node IDs ONLY to reachable scenes (keeps graph clean, drops bypassed censored stubs)
ordered_active = []
for name in ordered_scripts:
    for sc in scripts[name]["scenes"]:
        key = (name.lower(), sc["label"].lower())
        if key in reachable:
            ordered_active.append((key, name, sc))

scene_ids = {key: f"n{i}" for i, (key, _, _) in enumerate(ordered_active)}
entry_nodes = {}
for name in ordered_scripts:
    first_key = (name.lower(), scripts[name]["scenes"][0]["label"].lower())
    if first_key in scene_ids:
        entry_nodes[name] = scene_ids[first_key]

def dest(storage: str, target: str = "", cur_script: str = "", prefer_adult: bool = True):
    pair = resolve_pair(storage, target, cur_script, prefer_adult=prefer_adult)
    if pair[0] == "@end":
        return "@end"
    return scene_ids[pair]

# ---------- Image request collector ----------
images = {}
requests = {}

def request(file: str, options=None):
    key = compact([file, options or {}])
    if key not in requests:
        aid = f"a{len(requests)}"
        requests[key] = aid
        images[aid] = {"file": file, "options": options or {}}
    return requests[key]

def action(o):
    out = {}
    for a in o.get("action", []) or []:
        if a and isinstance(a, list) and len(a) > 1 and isinstance(a[1], (int, float, str)):
            out[a[0]] = a[1]
    return out

XPOS_BY_POS = {
    "中": 0, "左接": -240, "右接": 240, "左近": -360, "右近": 360,
    "左中": -480, "右中": 480, "左": -600, "右": 600,
    "左奥": -720, "右奥": 720, "左外": -840, "右外": 840,
    "左大外": -960, "右大外": 960, "左枠外": -1080, "右枠外": 1080,
}
OVERLAY_EFFECT_NAMES = {"bar_top", "bar_und", "refrain", "bl_effect", "bl_effect1", "bl_effect2", "ch_effect", "bg_effect", "ev_effect", "ef_movie"}
OVERLAY_EFFECT_FILES = {"bar1", "bar2", "回想枠", "画面_黒_カットイン"}

def art(env):
    if not isinstance(env, dict):
        return {"background": request("画面_黒", {}), "sprites": []}
    active = []
    for item in env.get("data", []) or []:
        if not isinstance(item, list) or len(item) < 3:
            continue
        name, cls, o = item[0], item[1], item[2]
        if not isinstance(o, dict):
            continue
        # centerlayer (bar_top/bar_und letterbox bars, refrain flashback border) are decorative overlays, never backgrounds
        if cls not in ["stage", "event", "character", "character2"]:
            continue
        if o.get("showmode") not in [1, 3] or not isinstance(o.get("redraw"), dict):
            continue
        rd = o["redraw"]
        pos_name = rd.get("posName")
        disp = rd.get("disp")
        if cls in ["character", "character2"]:
            if disp in (3, 4) or pos_name in ("消", "無"):
                continue
        f = rd.get("imageFile") or {}
        file = f.get("file")
        if not file:
            continue
        if cls == "event" and (name in OVERLAY_EFFECT_NAMES or file in OVERLAY_EFFECT_FILES):
            continue
        ac = action(o)
        if ac.get("opacity", 255) == 0 or ac.get("visvalue", 100) == 0:
            continue
        active.append({
            "name": name,
            "file": file,
            "options": f.get("options") or {},
            "class": cls,
            "position": pos_name,
            "action": ac,
            "z": ac.get("zpos", 233 if cls == "stage" else 0),
        })
    backs = [o for o in active if o["class"] in ["stage", "event"]]
    back = min(backs, key=lambda o: o["z"]) if backs else {"file": "画面_黒", "options": {}, "z": 999}
    bg = request(back["file"], back["options"])
    sprites = []
    for o in sorted(active, key=lambda o: -float(o["z"])):
        if o["class"] not in ["character", "character2"] or o["z"] > back["z"]:
            continue
        ac = o["action"]
        a = request(o["file"], o["options"])
        x_val = ac["xpos"] if "xpos" in ac else XPOS_BY_POS.get(o["position"], 0)
        sprites.append({
            "asset": a,
            "position": o["position"],
            "x": x_val,
            "y": ac.get("ypos", 0),
            "zx": ac.get("zoomx", 100),
            "zy": ac.get("zoomy", 100),
            "z": o["z"],
            "opacity": ac.get("opacity", 255),
        })
    return {"background": bg, "sprites": sprites}

def script_tag_prefix(name: str) -> str:
    core = name[2:] if name.lower().startswith("x_") else name
    m = re.match(r"(\d+)", core)
    num = int(m.group(1))
    if num == 300:
        m2 = re.search(r"ルート(\d+)", core)
        return f"s{300 + int(m2.group(1)):03d}"
    return f"s{num:03d}"

def title_of(x, scene):
    if x["name"] in ROUTE_AFTER_TITLES:
        after_cn, _ = ROUTE_AFTER_TITLES[x["name"]]
        return after_cn
    t = scene.get("title", "")
    if isinstance(t, list):
        t = t[2] or t[0]
    if t:
        return local(t)
    tag = script_tag_prefix(x["name"]) + scene["label"]
    cap = chart["captions"].get(tag)
    if cap:
        return " · ".join(local(v) for v in cap)
    tag_part = script_tag_prefix(x["name"]) + "*part_" + script_tag_prefix(x["name"])[1:]
    cap2 = chart["captions"].get(tag_part)
    if cap2:
        return " · ".join(local(v) for v in cap2)
    return scene["label"].lstrip("*")

def route_of(name: str) -> str:
    core = name[2:] if name.lower().startswith("x_") else name
    num = int(re.match(r"(\d+)", core).group(1))
    if num < 100:
        return "common"
    if num < 200:
        return "kanna"
    if num < 300:
        return "natsume"
    if num < 400:
        return "nozomi"
    if num < 500:
        return "mei"
    return "suzune"

SELECT_EXP = re.compile(r'SetBranchFlags\("([^"]+)",\s*(\d+)\)')
FLAG_TEST = re.compile(r'(!?)CheckBranchFlags\("(.+)"\)')
F_FLAG_EQ = re.compile(r'f\.(\w+)\s*==\s*(\d+)')

nodes = {}
frames_total = 0
choices_total = 0
warnings = []
alltexts = []
maxsprites = 0
ops_nodes = []
omitted = []
bgm_refs = set()
adult_nodes_count = 0

for key_pair, name, sc in ordered_active:
    x = scripts[name]
    is_adult_script = name.lower().startswith("x_")
    if is_adult_script:
        adult_nodes_count += 1
    route = route_of(name)
    key = scene_ids[key_pair]
    frames = []
    ops = []
    texts = sc.get("texts", []) or []
    ints = [l for l in sc["lines"] if isinstance(l, int)]
    if ints != list(range(1, len(texts) + 1)):
        warnings.append({"scene": key, "issue": "line/text index mismatch", "ints": len(ints), "texts": len(texts)})

    for line in sc["lines"]:
        if isinstance(line, int):
            if line - 1 >= len(texts):
                warnings.append({"scene": key, "issue": "out of range text index", "index": line})
                continue
            t = texts[line - 1]
            langs = t[1] if len(t) > 1 and isinstance(t[1], list) else []
            cn = langs[2] if len(langs) > 2 and isinstance(langs[2], list) else None
            if cn is None:
                warnings.append({"scene": key, "issue": "missing chinese text", "index": line})
                continue
            speaker = cn[0] or ""
            text = normalize_dialogue(cn[1] or "")
            env = t[4] if len(t) > 4 and isinstance(t[4], dict) else {}
            for item in env.get("data", []) or []:
                if isinstance(item, list) and len(item) >= 3 and item[1] == "bgm":
                    rep = (item[2] or {}).get("replay") or {}
                    if rep.get("filename"):
                        bgm_refs.add(rep["filename"])
            a = art(env)
            maxsprites = max(maxsprites, len(a["sprites"]))
            show_ch = (env.get("showdate") or {}).get("date") or title_of(x, sc)
            frames.append({
                "speaker": speaker,
                "text": text,
                "art": a,
                "chapter": local(str(show_ch)),
            })
            frames_total += 1
            alltexts.append([speaker, text])
        elif isinstance(line, list) and line[0] == "sysmovie":
            mfile = line[2] if len(line) > 2 else ""
            if str(mfile).upper() == "OP":
                ops.append(len(frames))
                frames.append({"kind": "op"})
            else:
                omitted.append({"scene": key, "file": mfile, "order": len(frames)})

    choices = []
    for opt in sc.get("selects") or []:
        exp = opt.get("exp", "") or ""
        m = SELECT_EXP.fullmatch(exp.replace(" ", ""))
        cn_obj = (opt.get("language") or [None] * 4)[2]
        label = (cn_obj or {}).get("text") or opt.get("text") or ""
        label = local(label.strip())
        effect = [m.group(1), int(m.group(2))] if m else None
        if effect is None:
            effect = [f"flavor_{key}", int(opt.get("selidx", len(choices)))]
        choices.append({
            "text": label,
            "to": dest(opt.get("storage", ""), opt.get("target", ""), name),
            "effect": effect,
        })
        choices_total += 1

    nexts = []
    seen_edges = set()
    for n in pick_nexts(sc, name):
        pair = n["to"]
        to_id = "@end" if pair[0] == "@end" else scene_ids[pair]
        cond = n["eval"]
        test = None
        if cond:
            fm = FLAG_TEST.fullmatch(cond)
            sm = F_FLAG_EQ.fullmatch(cond)
            if fm:
                test = [fm.group(2), bool(fm.group(1))]
            elif sm:
                test = [f"{sm.group(1)} == {sm.group(2)}", False]
            else:
                warnings.append({"scene": key, "issue": "unparsed next condition", "eval": cond})
        edge_sig = (to_id, json.dumps(test))
        if edge_sig in seen_edges:
            continue
        seen_edges.add(edge_sig)
        nexts.append({"to": to_id, "when": test})

    complete = []
    if any(n["to"] == "@end" for n in nexts):
        if name in ROUTE_AFTER_TITLES:
            complete = [ROUTE_AFTER_TITLES[name][1] + "_after"]
        elif route == "common":
            if name.startswith("003.") and sc["label"] == "*dummy3":
                complete = ["bad"]
            else:
                complete = ["normal"]
        else:
            complete = [route]

    node_title = title_of(x, sc)
    nodes[key] = {
        "title": node_title,
        "chapter": node_title,
        "route": route,
        "adult": is_adult_script,
        "after": name in ROUTE_AFTER_TITLES,
        "count": len(frames),
        "ops": ops,
        "next": nexts,
        "choices": choices,
        "complete": complete,
        "source": [x["name"], sc["label"]],
    }
    if ops:
        ops_nodes.append(key)
    (OUT / f"{key}.json").write_text(compact(frames), "utf-8")

# Chapters directory (redirecting to adult x_* entry when present)
ROUTE_CODES = ["common", "kanna", "natsume", "nozomi", "mei", "suzune"]
chapters = []
for r_idx, items in enumerate(chart["items"]):
    r_code = ROUTE_CODES[r_idx]
    cur_chap = ""
    for item in items:
        if item.get("type") == "chapter":
            cur_chap = local(item["name"])
            continue
        if item.get("type") != "section":
            continue
        st = item["storage"]
        tg = item["target"]
        nid = dest(st, tg, st, prefer_adult=True)
        label = local(item.get("comment", ""))
        chapters.append({
            "node": nid,
            "title": f"{cur_chap} · {label}" if cur_chap else label,
            "chapter": cur_chap,
            "route": r_code,
            "adult": nodes[nid]["adult"],
            "source": nodes[nid]["source"],
        })

after_stories = [
    {
        "title": title,
        "node": entry_nodes[name],
        "requires": req_route,
        "route": "after",
        "adult": True,
        "source": [name, "*start"],
    }
    for name, (title, req_route) in ROUTE_AFTER_TITLES.items()
    if name in entry_nodes
]

initial = dest("001.始まりver1.07.ks", "*part_001")
graph = {
    "initial": initial,
    "adultEnabled": True,
    "nodes": nodes,
    "flagRules": chart_flags,
    "chapters": chapters,
    "afterStories": after_stories,
    "entryNodes": entry_nodes,
    "endings": ["bad", "normal", "kanna", "natsume", "nozomi", "mei", "suzune"],
    "version": 2,
    "content": "cafestella-full-adult",
}

(OUT / "graph.json").write_text(compact(graph), "utf-8")
(OUT / "node-id-map.json").write_text(
    json.dumps({f"{k[0]}::{k[1]}": v for k, v in scene_ids.items()}, ensure_ascii=False, indent=2),
    "utf-8",
)
(OUT / "image-requests.json").write_text(compact(images), "utf-8")
(OUT / "text-source.json").write_text(compact(alltexts), "utf-8")

report = {
    "loadedScripts": len(scripts),
    "activeScripts": len(entry_nodes),
    "nodes": len(nodes),
    "adultNodes": adult_nodes_count,
    "afterStories": len(after_stories),
    "texts": frames_total,
    "choiceOptions": choices_total,
    "imageRequests": len(images),
    "maxVisibleSprites": maxsprites,
    "openingNodes": ops_nodes,
    "omittedEndingMovies": omitted,
    "chaptersCount": len(chapters),
    "warnings": warnings[:50],
    "warningCount": len(warnings),
}
(REPORTS / "story-compile-report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), "utf-8"
)
print(json.dumps(report, ensure_ascii=False, indent=2))
