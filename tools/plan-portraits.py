"""Plan portrait layer stacks for every .stand request in CafeStella (read-only inputs)."""
import json
import pathlib
import re

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
NAME_MAP = json.loads((ROOT / "reports/stop0/name-map.json").read_text("utf-8"))
REQUESTS = json.loads((ROOT / "converted/image-requests.json").read_text("utf-8"))

FG_RAW_DIR = ROOT / "probe/extracted/fgimage_all"
FG_TXT_DIR = ROOT / "probe/decoded/text/fgimage"
FG_S0_DIR = ROOT / "probe/decoded/s0/fgimage"
DECODED_LAYERS_DIR = ROOT / "probe/decoded/fg_layers"

# Build archive index -> actual extracted/decoded file maps
def index_dir(directory: pathlib.Path) -> dict[int, pathlib.Path]:
    out = {}
    for p in directory.rglob("*"):
        if p.is_file():
            m = re.match(r"^(\d{5})__", p.name)
            if m:
                out[int(m.group(1))] = p
    return out

raw_by_idx = index_dir(FG_RAW_DIR)
txt_by_idx = index_dir(FG_TXT_DIR)
s0_by_idx = index_dir(FG_S0_DIR)

# Map logical fgimage path (lowercase) -> entry + disk paths
fg_entries_by_path: dict[str, dict] = {}
fg_entries_by_stem: dict[str, list[dict]] = {}
for e in NAME_MAP["archives"]["fgimage.xp3"]:
    fp = e.get("fullPath")
    if not fp:
        continue
    norm = fp.replace("\\", "/").lower()
    idx = e["index"]
    rec = {
        "index": idx,
        "fullPath": fp.replace("\\", "/"),
        "norm": norm,
        "raw": raw_by_idx.get(idx),
        "txt": txt_by_idx.get(idx),
        "s0": s0_by_idx.get(idx),
    }
    fg_entries_by_path[norm] = rec
    stem = pathlib.Path(norm).stem
    fg_entries_by_stem.setdefault(stem, []).append(rec)

# TJS dict/list parser for .stand files
from tjs_data import loads as tjs_loads
from hxv4_crypto import calculate_file_hash

# Index uncensored adult TLG layers (override _nude/*.png in fgimage!)
adult_tlg_by_hash: dict[str, pathlib.Path] = {}
ADULT_TLG_DIR = ROOT / "probe/extracted/adult_tlg"
if ADULT_TLG_DIR.exists():
    for p in ADULT_TLG_DIR.glob("*.tlg"):
        idx = int(p.name[:5])
        fh = NAME_MAP["archives"]["adult.xp3"][idx]["fileHash"]
        adult_tlg_by_hash[fh] = p

stand_cache: dict[str, list] = {}
base_cache: dict[str, dict] = {}

def load_stand(stand_filename: str) -> list:
    key = stand_filename.lower()
    if key in stand_cache:
        return stand_cache[key]
    rec = fg_entries_by_path.get(key)
    if rec is None or rec["txt"] is None:
        raise FileNotFoundError(f"Missing stand file: {stand_filename}")
    data = tjs_loads(rec["txt"].read_text("utf-8"))
    stand_cache[key] = data
    return data

def load_base(base: str) -> dict:
    key = base.lower()
    if key in base_cache:
        return base_cache[key]
    # Find .sinfo matching <base>.sinfo
    sinfo_cands = [r for r in fg_entries_by_stem.get(key, []) if r["norm"].endswith(".sinfo")]
    assert len(sinfo_cands) == 1, f"Expected 1 sinfo for {base}, got {sinfo_cands}"
    sinfo_rec = sinfo_cands[0]
    dress: dict[tuple[str, str], list[str]] = {}
    face: dict[str, list[str]] = {}
    for line in sinfo_rec["txt"].read_text("utf-8").splitlines():
        a = line.split("\t")
        if len(a) >= 5 and a[0] == "dress":
            dress.setdefault((a[1], a[3]), []).append(a[4])
        elif len(a) >= 4 and a[0] == "face":
            face.setdefault(a[1], []).append(a[3])

    # Find half-res <base>_0.pbd (matches _0_<layer_id>.tlg!)
    pbd0_cands = [r for r in fg_entries_by_stem.get(key + "_0", []) if r["norm"].endswith(".pbd")]
    if not pbd0_cands:
        pbd0_cands = [r for r in fg_entries_by_stem.get(key, []) if r["norm"].endswith(".pbd")]
    assert len(pbd0_cands) == 1, f"Expected 1 pbd for {base}, got {pbd0_cands}"
    pbd_rec = pbd0_cands[0]
    pbd_data = json.loads(pbd_rec["s0"].read_text("utf-8"))
    header = pbd_data[0]
    canvas = [int(round(header["width"])), int(round(header["height"]))]
    layers = [d for d in pbd_data[1:] if "layer_id" in d]

    byid = {d["layer_id"]: d for d in layers}
    bypath: dict[str, dict] = {}
    bypath_low: dict[str, dict] = {}
    byname: dict[str, dict] = {}

    def layer_path(d: dict) -> str:
        parent = d.get("group_layer_id")
        prefix = (layer_path(byid[parent]) + "/") if parent in byid else ""
        return prefix + d["name"].replace("/", "_")

    for d in layers:
        lp = layer_path(d)
        bypath[lp] = d
        bypath_low[lp.lower()] = d
        if int(d.get("layer_type", 0)) == 0:
            nm_leaf = d["name"].replace("/", "_")
            byname.setdefault(nm_leaf, d)
            byname.setdefault(nm_leaf.lower(), d)

    pbd_dir = str(pathlib.PurePosixPath(pbd_rec["fullPath"]).parent)
    tlg_prefix = pathlib.PurePosixPath(pbd_rec["fullPath"]).stem  # e.g. 栞那a_0

    val = {
        "dress": dress,
        "face": face,
        "layers": layers,
        "bypath": bypath,
        "bypath_low": bypath_low,
        "byname": byname,
        "pbd_dir": pbd_dir,
        "tlg_prefix": tlg_prefix,
        "canvas": canvas,
    }
    base_cache[key] = val
    return val

# Map imagedressmap.txt fallback (e.g. 愛衣 選択眼鏡 -> 制服 when f.glass_flag==0)
DRESS_FALLBACK = {
    ("愛衣.stand", "選択眼鏡"): "制服",
}

plans = {}
missing = []
needed = {}
optional = []

for aid, req in REQUESTS.items():
    fn = req["file"]
    if not fn.lower().endswith(".stand"):
        continue
    try:
        stand = load_stand(fn)
        op = req.get("options") or {}
        pose = str(op.get("pose", "1"))
        dress_name = str(op.get("dress", ""))
        face_name = str(op.get("face", "00"))

        found = None
        for cand_dress in ([dress_name] + ([DRESS_FALLBACK[(fn, dress_name)]] if (fn, dress_name) in DRESS_FALLBACK else [])):
            for item in stand:
                base = item["filename"]
                t = load_base(base)
                key = (cand_dress, pose) if op else next(iter(t["dress"]))
                if key in t["dress"]:
                    found = (base, t, key, item)
                    break
            if found is not None:
                break

        if found is None:
            raise ValueError(f"No matching pose/dress: stand={fn}, pose={pose}, dress={dress_name}")

        base, t, key, item = found
        actual_dress = key[0]
        dress_layers = t["dress"][key]
        face_layers = (
            t["face"].get(f"{face_name}@{actual_dress}")
            or t["face"].get(face_name)
        )
        if face_layers is None:
            raise ValueError(f"Missing face key '{face_name}' in {base} (available sample: {list(t['face'])[:8]})")

        select = dress_layers + face_layers
        face_set = set(face_layers) - set(dress_layers)

        resolved = []
        for lp in select:
            d = (
                t["bypath"].get(lp)
                or t["bypath_low"].get(lp.lower())
                or t["byname"].get(lp)
                or t["byname"].get(lp.lower())
            )
            if d is None:
                raise ValueError(f"Missing layer path '{lp}' in {base}")
            if int(d.get("layer_type", 0)) != 0:
                raise ValueError(f"Unsupported non-leaf layer_type={d.get('layer_type')} for '{lp}' in {base}")

            lid = d["layer_id"]
            tlg_base_name = f"{t['tlg_prefix']}_{lid}.tlg"
            tlg_logical = f"{t['pbd_dir']}/{tlg_base_name}".lower()
            png_nude_logical = f"_nude/{t['tlg_prefix']}_{lid}.png".lower()
            adult_raw = adult_tlg_by_hash.get(calculate_file_hash(tlg_base_name))
            rec = fg_entries_by_path.get(tlg_logical)
            is_png = False
            if adult_raw is not None:
                rec = {"raw": adult_raw}
            elif rec is None or rec["raw"] is None:
                rec = fg_entries_by_path.get(png_nude_logical)
                if rec is not None and rec["raw"] is not None:
                    is_png = True
                elif int(d.get("type", 13)) == 16 or d["name"].endswith("光"):
                    optional.append({"asset": aid, "missingOverlay": lp, "layer": lid})
                    continue
                else:
                    raise ValueError(f"Missing TLG/PNG '{tlg_logical}' (or '{png_nude_logical}')")

            out_rel = pathlib.PurePosixPath(t["pbd_dir"]) / f"{t['tlg_prefix']}_{lid}.png"
            out_path = DECODED_LAYERS_DIR / out_rel
            nid = str(out_rel)
            if not is_png:
                needed[nid] = {
                    "id": nid,
                    "input": str(rec["raw"]),
                    "output": str(out_path),
                    "width": int(round(d["width"])),
                    "height": int(round(d["height"])),
                }
            else:
                needed.setdefault(nid, {
                    "id": nid,
                    "input": str(rec["raw"]),
                    "output": str(out_path),
                    "copyPng": True,
                    "width": int(round(d["width"])),
                    "height": int(round(d["height"])),
                })

            resolved.append({
                "id": nid,
                "left": int(round(d["left"])),
                "top": int(round(d["top"])),
                "width": int(round(d["width"])),
                "height": int(round(d["height"])),
                "type": int(d.get("type", 13)),
                "opacity": int(d.get("opacity", 255)),
                "order": t["layers"].index(d),
                "name": lp,
                "face": lp in face_set,
            })

        plans[aid] = {
            "base": base,
            "canvas": t["canvas"],
            "layers": sorted(resolved, key=lambda x: -x["order"]),
            "original": req,
            "offset": item,
        }
    except Exception as err:
        missing.append({"id": aid, "request": req, "error": str(err)})

out_dir = ROOT / "reports/stop1"
out_dir.mkdir(parents=True, exist_ok=True)
(out_dir / "portrait-plan.json").write_text(json.dumps(plans, ensure_ascii=False, indent=2), "utf-8")
(out_dir / "tlg-plan.json").write_text(json.dumps(list(needed.values()), ensure_ascii=False, indent=2), "utf-8")
(out_dir / "portrait-plan-missing.json").write_text(json.dumps(missing, ensure_ascii=False, indent=2), "utf-8")
(out_dir / "portrait-optional-overlays.json").write_text(json.dumps(optional, ensure_ascii=False, indent=2), "utf-8")

tlg_count = sum(1 for v in needed.values() if not v.get("copyPng"))
png_count = sum(1 for v in needed.values() if v.get("copyPng"))
print(json.dumps({
    "plannedPortraits": len(plans),
    "requiredLayers": len(needed),
    "tlgLayers": tlg_count,
    "nudePngLayers": png_count,
    "optionalSkipped": len(optional),
    "missing": len(missing),
    "examples": [m["error"] + " :: " + str(m["request"]) for m in missing[:8]],
}, ensure_ascii=False, indent=2))
