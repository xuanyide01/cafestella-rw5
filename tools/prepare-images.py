"""Build watch-sized base images (BG, EV CG, SD, portrait bodies & face patches) for CafeStella RW5."""
import hashlib
import io
import json
import os
import pathlib
import re
from PIL import Image, ImageChops, ImageDraw
from hxv4_crypto import calculate_file_hash

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
NAME_MAP = json.loads((ROOT / "reports/stop0/name-map.json").read_text("utf-8"))
REQUESTS = json.loads((ROOT / "converted/image-requests.json").read_text("utf-8"))
PORTRAIT_PLAN = json.loads((ROOT / "reports/stop1/portrait-plan.json").read_text("utf-8"))
TLG_PLAN = json.loads((ROOT / "reports/stop1/tlg-plan.json").read_text("utf-8"))

DEST = ROOT / "src/common/images"
DEST.mkdir(parents=True, exist_ok=True)
(ROOT / "converted").mkdir(parents=True, exist_ok=True)
(ROOT / "reports/stop1").mkdir(parents=True, exist_ok=True)

# Clean existing generated images to avoid stale entries across re-runs
for old in DEST.rglob("*"):
    if old.is_file():
        old.unlink()
backup_atlas = ROOT / "reports/stop1/image-map-before-atlas.json"
if backup_atlas.exists():
    backup_atlas.unlink()

JPEG_QUALITY = int(os.environ.get("CAFESTELLA_JPEG_QUALITY", "20"))
PORTRAIT_COLORS = int(os.environ.get("CAFESTELLA_PORTRAIT_COLORS", "256"))

# Decoded portrait layer lookup: relative logical id -> png Path
decoded_layers: dict[str, pathlib.Path] = {
    d["id"]: pathlib.Path(d["output"]) for d in TLG_PLAN
}

# Build index -> extracted file lookups
def build_stem_map(arc_name: str, folder: pathlib.Path, exts=(".png", ".jpg", ".jpeg")):
    by_idx = {}
    for p in folder.rglob("*"):
        if p.is_file():
            m = re.match(r"^(\d{5})__", p.name)
            if m:
                by_idx[int(m.group(1))] = p
    normal = {}
    cn = {}
    for e in NAME_MAP["archives"][arc_name]:
        fp = e.get("fullPath")
        p = by_idx.get(e["index"])
        if not fp or not p or pathlib.Path(fp).suffix.lower() not in exts:
            continue
        stem = pathlib.Path(fp).stem.lower()
        if stem.endswith("_cn") or "/cn/" in fp.replace("\\", "/").lower():
            base_stem = stem.removesuffix("_cn")
            cn[base_stem] = (fp, p)
        else:
            normal.setdefault(stem, (fp, p))
    return cn, normal

ev_cn, ev_norm = build_stem_map("evimage.xp3", ROOT / "probe/extracted/evimage_all")
bg_cn, bg_norm = build_stem_map("bgimage.xp3", ROOT / "probe/extracted/bgimage_all")
data_cn, data_norm = build_stem_map("data.xp3", ROOT / "probe/extracted/data_imgs")

# Prefer CN -> EV -> BG -> DATA
static_pngs: dict[str, tuple[str, pathlib.Path]] = {}
for src_map in (data_norm, ev_norm, bg_norm, data_cn, bg_cn, ev_cn):
    static_pngs.update(src_map)

# Load evimage_pimg JSONs & layer PNG folders, then override/extend with uncensored adult_psb PIMGs
pimg_rigs: dict[str, tuple[pathlib.Path, dict]] = {}
for e in NAME_MAP["archives"]["evimage.xp3"]:
    fp = e.get("fullPath") or ""
    if not fp.lower().endswith(".pimg"):
        continue
    stem = pathlib.Path(fp).stem.lower()
    matches = list((ROOT / "probe/decoded/evimage_pimg").glob(f"{e['index']:05d}__*.json"))
    main_jsons = [m for m in matches if not m.name.endswith(".resx.json")]
    if main_jsons:
        jpath = main_jsons[0]
        pimg_rigs[stem] = (jpath.with_suffix(""), json.loads(jpath.read_text("utf-8")))

# Map adult.xp3 Hxv4 fileHash -> candidate evXXX*.pimg stems
pimg_hash_to_stem: dict[str, str] = {}
for n in range(100, 1000):
    for suf in ("a", "b", "c", "_a", "_b", "_c", "a_censored"):
        fn = f"ev{n}{suf}.pimg"
        pimg_hash_to_stem[calculate_file_hash(fn)] = f"ev{n}{suf}"

adult_idx_to_hash = {e["index"]: e["fileHash"] for e in NAME_MAP["archives"]["adult.xp3"]}
for jpath in sorted((ROOT / "probe/decoded/adult_psb").glob("*.json")):
    if jpath.name.endswith(".resx.json"):
        continue
    idx = int(jpath.name.split("__")[0])
    fh = adult_idx_to_hash.get(idx, "")
    stem = pimg_hash_to_stem.get(fh)
    if not stem:
        continue
    data = json.loads(jpath.read_text("utf-8"))
    if "layers" in data and "width" in data:
        pimg_rigs[stem.lower()] = (jpath.with_suffix(""), data)

# Parse envinit.tjs altStorage
envinit_txt = (ROOT / "probe/main_decoded/main.xp3__011__1028c8cc9ff9.txt").read_text("utf-8")
alt_storage: dict[str, str] = {}
for m in re.finditer(r'"([^"]+)"\s*,\s*%\[[^\n]*?altStorage\s*:\s*"([^"]+)"', envinit_txt):
    alt_storage[m.group(1).lower()] = m.group(2).lower()

# Parse imagenamemap.txt (_allage censored overrides)
name_map_allage: dict[str, str] = {}
inm_txt = (ROOT / "probe/main_decoded/main.xp3__020__8bd46b6de957.txt").read_text("utf-8")
for ln in inm_txt.splitlines():
    parts = [x.strip() for x in ln.split("\t") if x.strip()]
    if len(parts) >= 3 and not ln.lstrip().startswith("#") and parts[2] == "_allage":
        name_map_allage[parts[0].lower()] = parts[1].lower()

# Parse imagediffmap.csv (seton/diff rules)
diff_map: dict[str, tuple[str, str, str]] = {}
for ln in (ROOT / "probe/main_decoded/main.xp3__016__092b4c129bf7.txt").read_text("utf-8").splitlines():
    ln = ln.strip()
    if not ln or ln.startswith("#"):
        continue
    parts = [x.strip() for x in ln.split(",")]
    if len(parts) >= 4:
        diff_map[parts[0].lower()] = (parts[1].lower(), parts[2].lower(), parts[3])

layer_img_cache: dict[str, Image.Image] = {}
def opened(path: pathlib.Path) -> Image.Image:
    k = str(path)
    if k not in layer_img_cache:
        if len(layer_img_cache) > 160:
            layer_img_cache.clear()
        layer_img_cache[k] = Image.open(path).convert("RGBA")
    return layer_img_cache[k]

def overlay(canvas: Image.Image, part: Image.Image, xy: tuple[int, int], kind: int = 13, opacity: int = 255):
    if opacity != 255:
        part = part.copy()
        part.putalpha(part.getchannel("A").point(lambda n: n * opacity // 255))
    if kind == 16:
        x, y = xy
        under = canvas.crop((x, y, x + part.width, y + part.height))
        blend = ImageChops.overlay(under.convert("RGB"), part.convert("RGB")).convert("RGBA")
        blend.putalpha(part.getchannel("A"))
        canvas.alpha_composite(blend, xy)
    else:
        canvas.alpha_composite(part, xy)

def render_portrait(aid: str):
    plan = PORTRAIT_PLAN[aid]
    selected = [(l, opened(decoded_layers[l["id"]])) for l in plan["layers"]]
    box = (
        min(l["left"] for l, _ in selected),
        min(l["top"] for l, _ in selected),
        max(l["left"] + im.width for l, im in selected),
        max(l["top"] + im.height for l, im in selected),
    )
    # Match original PC 1920x1080 framing above textbox (~844px bust-to-waist on 1875x2656 canvas); keep half-scale mascots intact
    if plan["canvas"][0] >= 1200:
        height = min(box[3] - box[1], round(plan["canvas"][0] * 0.45))
    else:
        height = box[3] - box[1]
    box = (box[0], box[1], box[2], box[1] + height)
    canvas = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
    body = canvas.copy()
    for l, im in selected:
        xy = (l["left"] - box[0], l["top"] - box[1])
        overlay(canvas, im, xy, l["type"], l["opacity"])
        if not l["face"]:
            overlay(body, im, xy, l["type"], l["opacity"])
    target_h = 243
    w = min(432, max(1, round(canvas.width * target_h / canvas.height)))
    canvas = canvas.resize((w, target_h), Image.Resampling.LANCZOS)
    body = body.resize((w, target_h), Image.Resampling.LANCZOS)
    diff = ImageChops.difference(canvas, body)
    bands = diff.split()
    mask = bands[0]
    for band in bands[1:]:
        mask = ImageChops.lighter(mask, band)
    patchbox = mask.getbbox()
    patch = canvas.crop(patchbox) if patchbox else None
    return body, patch, patchbox, box

def resolve_pimg_layers(rig_dir: pathlib.Path, rig: dict, layer_names: list[str]) -> Image.Image:
    by_name = {}
    for l in rig["layers"]:
        if l.get("layer_type", 0) == 0 and l.get("name"):
            by_name[l["name"].lower()] = l
    canvas = Image.new("RGBA", (rig["width"], rig["height"]))
    for lname in layer_names:
        l = by_name.get(lname.lower())
        if l is None:
            raise ValueError(f"Missing layer '{lname}' in {rig_dir.name}")
        lid = l.get("same_image") or l["layer_id"]
        part_p = rig_dir / f"{lid}.png"
        if not part_p.exists():
            raise ValueError(f"Missing PIMG layer PNG: {part_p}")
        part = opened(part_p)
        overlay(
            canvas,
            part,
            (int(l.get("left", 0)), int(l.get("top", 0))),
            int(l.get("type", 13)),
            int(l.get("opacity", 255)),
        )
    return canvas

adult_pending = []

def render_static(file: str):
    low = file.lower()
    if low in ("画面_黒", "暗転", "黒画面"):
        return Image.new("RGBA", (1920, 1080), (0, 0, 0, 255)), {"source": "solid black"}
    if low in ("画面_白", "白画面"):
        return Image.new("RGBA", (1920, 1080), (255, 255, 255, 255)), {"source": "solid white"}
    if low in static_pngs:
        fp, p = static_pngs[low]
        return opened(p).copy(), {"source": fp}
    if ("モブ_" + low) in static_pngs:
        fp, p = static_pngs["モブ_" + low]
        return opened(p).copy(), {"source": fp, "mobFallback": True}
    if low in alt_storage and alt_storage[low] in static_pngs:
        alt = alt_storage[low]
        fp, p = static_pngs[alt]
        return opened(p).copy(), {"source": fp, "altStorage": alt}
    if low in diff_map:
        base_stem, op, spec = diff_map[low]
        if base_stem not in pimg_rigs and base_stem in name_map_allage and name_map_allage[base_stem] in pimg_rigs:
            base_stem = name_map_allage[base_stem]
        if base_stem in pimg_rigs:
            rig_dir, rig = pimg_rigs[base_stem]
            # seton spec e.g. 'Ab:Aa' means base Aa then Ab on top
            parts = [s.strip() for s in spec.split(":") if s.strip()]
            draw_order = list(reversed(parts)) if op == "seton" else parts
            im = resolve_pimg_layers(rig_dir, rig, draw_order)
            return im, {"source": f"{base_stem}.pimg", "layers": draw_order}
        raise ValueError(f"Missing PIMG rig for {file}: expected {base_stem}.pimg")
    raise ValueError(f"Unresolved static resource: {file}")

byhash: dict[str, str] = {}
next_serial = 0
bytes_total = 0

def store(im: Image.Image, fmt: str) -> str:
    global next_serial, bytes_total
    if fmt == "PNG":
        im = im.quantize(colors=PORTRAIT_COLORS, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    b = io.BytesIO()
    if fmt == "JPEG":
        im.save(b, format="JPEG", optimize=True, quality=JPEG_QUALITY, subsampling=2)
    else:
        im.save(b, format="PNG", optimize=True)
    raw = b.getvalue()
    h = hashlib.sha256(raw).hexdigest()
    if h not in byhash:
        n = next_serial
        next_serial += 1
        rel = f"{n // 48:02d}/{n % 48:02d}" + (".png" if fmt == "PNG" else ".jpg")
        out_p = DEST / rel
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(raw)
        byhash[h] = rel
        bytes_total += len(raw)
    return "/common/images/" + byhash[h]

mapping = {}
failures = []
max_patch_w = 0
max_patch_h = 0

for i, (aid, req) in enumerate(REQUESTS.items()):
    try:
        isportrait = req["file"].lower().endswith(".stand")
        if isportrait:
            im, patch, patchbox, box = render_portrait(aid)
            fmt = "PNG"
            detail = {"source": "stand composition", "crop": box}
            if patch is not None:
                max_patch_w = max(max_patch_w, patch.width)
                max_patch_h = max(max_patch_h, patch.height)
                detail["patch"] = store(patch, "PNG")
                detail["patchRect"] = [patchbox[0], patchbox[1], patch.width, patch.height]
        else:
            im, detail = render_static(req["file"])
            im.thumbnail((432, 286), Image.Resampling.LANCZOS)
            bg_color = (255, 255, 255) if req["file"].lower() in ("画面_白", "白画面") else (0, 0, 0)
            back = Image.new("RGB", im.size, bg_color)
            back.paste(im, mask=im.getchannel("A"))
            im = back
            fmt = "JPEG"
        mapping[aid] = {
            "src": store(im, fmt),
            "width": im.width,
            "height": im.height,
            "portrait": isportrait,
            "original": req,
            **detail,
        }
    except Exception as err:
        failures.append({"asset": aid, "request": req, "error": str(err)})
    if i % 500 == 0:
        print(f"IMAGES {i}/{len(REQUESTS)} unique={len(byhash)} bytes={bytes_total}", flush=True)

(ROOT / "converted/image-map.json").write_text(json.dumps(mapping, ensure_ascii=False, separators=(",", ":")), "utf-8")
(ROOT / "reports/stop1/image-failures.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2), "utf-8")
(ROOT / "reports/stop1/adult-pending-images.json").write_text(
    json.dumps(
        [
            {"asset": aid, **v}
            for aid, v in mapping.items()
            if v.get("adultPending") or v.get("censoredAllAges")
        ],
        ensure_ascii=False,
        indent=2,
    ),
    "utf-8",
)

# Build gallery.json using cglist.csv section structure + mapped src
src_by_file = {}
for aid, v in mapping.items():
    if not v["portrait"]:
        src_by_file[v["original"]["file"].lower()] = v

cglist_lines = (ROOT / "probe/main_decoded/main.xp3__002__08ed7ee1e117.txt").read_text("utf-8").splitlines()
section = "etc"
gallery_groups = []
for ln in cglist_lines:
    ln = ln.strip()
    if not ln or ln.startswith("#"):
        continue
    if ln.startswith(":,"):
        section = ln[2:].strip()
        continue
    parts = [x.strip() for x in ln.split(",") if x.strip()]
    if not parts:
        continue
    thumb = parts[0]
    variants = []
    seen_src = set()
    has_pending = False
    for name in parts[1:]:
        v = src_by_file.get(name.lower())
        if v and v["src"] not in seen_src:
            seen_src.add(v["src"])
            variants.append({
                "name": name,
                "src": v["src"],
                "adultPending": bool(v.get("adultPending")),
                "censoredAllAges": bool(v.get("censoredAllAges")),
            })
            if v.get("adultPending") or v.get("censoredAllAges"):
                has_pending = True
    if variants:
        gallery_groups.append({
            "id": thumb.removeprefix("thum_").lower(),
            "thumb": thumb,
            "section": section,
            "adult": False,
            "hasPending": has_pending,
            "variants": variants,
        })

(ROOT / "converted/gallery.json").write_text(json.dumps(gallery_groups, ensure_ascii=False, indent=2), "utf-8")
compact_gallery = [
    {"id": g["id"], "section": g["section"], "variants": [x["src"] for x in g["variants"]]}
    for g in gallery_groups
]
(ROOT / "src/common/gallery.txt").write_text(json.dumps(compact_gallery, ensure_ascii=False, separators=(",", ":")), "utf-8")

report = {
    "requested": len(REQUESTS),
    "mapped": len(mapping),
    "uniqueFilesBeforeAtlas": len(byhash),
    "imageBytesBeforeAtlas": bytes_total,
    "unresolved": len(failures),
    "adultPendingPlaceholders": sum(1 for v in mapping.values() if v.get("adultPending")),
    "censoredAllAges": sum(1 for v in mapping.values() if v.get("censoredAllAges")),
    "galleryGroups": len(gallery_groups),
    "maxPatchSize": [max_patch_w, max_patch_h],
    "jpegQuality": JPEG_QUALITY,
    "portraitColors": PORTRAIT_COLORS,
}
(ROOT / "reports/stop1/images.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
