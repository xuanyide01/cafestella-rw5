"""Render 3 side-by-side (Original Reference vs REDMI Watch 5 432x514 UI) comparison images for Stop 2."""
import json
import pathlib
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
OUT_DIR = ROOT / "reports/stop2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

FONT_PATH = ROOT / "src/common/cafestella-text.otf"
SYS_FONT = pathlib.Path(r"C:\Windows\Fonts\msyh.ttc")

def get_font(size: int, cafe: bool = True) -> ImageFont.FreeTypeFont:
    p = FONT_PATH if cafe else (SYS_FONT if SYS_FONT.exists() else FONT_PATH)
    return ImageFont.truetype(str(p), size)

def watch_frame_base() -> Image.Image:
    return Image.new("RGBA", (432, 514), (255, 247, 240, 255))

def draw_pill_btn(canvas: Image.Image, img_path: pathlib.Path, x: int, y: int, w: int, h: int, label: str, color: tuple, font_size: int):
    pill = Image.open(img_path).convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
    canvas.alpha_composite(pill, (x, y))
    draw = ImageDraw.Draw(canvas)
    font = get_font(font_size)
    draw.text((x + w // 2, y + h // 2), label, font=font, fill=color, anchor="mm")

def make_sheet(title_text: str, orig_im: Image.Image, watch_im: Image.Image, out_name: str):
    # Clean side-by-side presentation: left original (520px wide), right Watch 5 (432x514 actual pixel 1:1)
    pad = 28
    header_h = 56
    orig_w = 560
    orig_h = round(orig_im.height * orig_w / orig_im.width)
    orig_scaled = orig_im.convert("RGBA").resize((orig_w, orig_h), Image.Resampling.LANCZOS)

    total_w = pad + orig_w + pad + 432 + pad
    total_h = header_h + max(orig_h, 514) + pad + 32
    sheet = Image.new("RGBA", (total_w, total_h), (32, 26, 24, 255))
    draw = ImageDraw.Draw(sheet)
    hfont = get_font(20, cafe=False)
    sfont = get_font(16, cafe=False)
    draw.text((pad, 18), title_text, font=hfont, fill=(255, 242, 232, 255))

    # Left card: Original
    oy = header_h + (max(orig_h, 514) - orig_h) // 2
    sheet.alpha_composite(orig_scaled, (pad, oy))
    draw.text((pad, oy + orig_h + 10), f"PC 原作素材 ({orig_im.width}×{orig_im.height})", font=sfont, fill=(210, 192, 182, 255))

    # Right card: Watch 5 432x514 1:1 with subtle bezel corners preview
    wx = pad + orig_w + pad
    wy = header_h
    sheet.alpha_composite(watch_im.convert("RGBA"), (wx, wy))
    draw.rounded_rectangle((wx - 2, wy - 2, wx + 433, wy + 515), radius=34, outline=(122, 83, 163, 255), width=2)
    draw.text((wx, wy + 522), "REDMI Watch 5 (432×514 · 1:1 实寸渲染)", font=sfont, fill=(255, 185, 205, 255))

    out_p = OUT_DIR / out_name
    sheet.convert("RGB").save(out_p, format="PNG", optimize=True)
    return out_p

# ---------- Comparison 1: Title Screen (Decorative lower half + 6 left-aligned original English buttons -> Watch 5) ----------
orig_title = Image.open(next((ROOT / "probe/extracted/data_imgs").glob("00127__*")))
w_title = watch_frame_base()
hero = Image.open(ROOT / "src/common/ui/title-hero.jpg").convert("RGBA")
lower_bg = Image.open(ROOT / "src/common/ui/title-lower-bg.jpg").convert("RGBA")
w_title.alpha_composite(hero, (0, 0))
d1 = ImageDraw.Draw(w_title)
d1.rectangle((0, 243, 432, 246), fill=(117, 73, 61, 255))
w_title.alpha_composite(lower_bg, (0, 246))
for idx, btn_name in enumerate(["title-start.png", "title-load.png", "title-flowchart.png", "title-extra.png", "title-system.png", "title-exit.png"]):
    btn_im = Image.open(ROOT / "src/common/ui" / btn_name).convert("RGBA")
    w_title.alpha_composite(btn_im, (24, 258 + idx * 38))
p1 = make_sheet("对照图 1：标题界面（原作英文左对齐竖排按键 + 下半部分装饰 -> Watch 5 432×514）", orig_title, w_title, "comparison_1_title.png")

# ---------- Comparison 2: Top-aligned CG Stage + Seamless Dialogue Box ----------
def decode_chunk(raw):
    out = []
    cur_bg = ""
    cur_sp = []
    for f in raw:
        if f.get("kind") == "op":
            out.append(f)
            continue
        if "b" in f:
            cur_bg = f["b"]
        if "p" in f:
            cur_sp = []
            for s in f["p"]:
                sp = {"src": s[0], "width": s[1], "height": 243, "left": s[2], "top": 4, "opacity": 1 if len(s) < 4 or s[3] is None else s[3]}
                if len(s) >= 13 and s[4]:
                    sp.update(patch=s[4], patchWidth=s[5], patchHeight=s[6], patchLeft=s[7], patchTop=s[8], patchAtlasWidth=s[9], patchAtlasHeight=s[10], patchImageLeft=s[11], patchImageTop=s[12])
                cur_sp.append(sp)
        out.append({"speaker": f.get("s", ""), "text": f.get("t", ""), "art": {"background": cur_bg, "sprites": cur_sp}})
    return out

graph = json.loads((ROOT / "src/common/graph.js").read_text("utf-8").removeprefix("export const graph=").rstrip(";\r\n"))
sample_frame = None
sample_node = None
for nid, n in graph["nodes"].items():
    if not n.get("chunks"):
        continue
    for ch in n["chunks"]:
        arr = decode_chunk(json.loads((ROOT / "src/common/story" / ch["file"]).read_text("utf-8")))
        for fr in arr:
            if fr.get("speaker") == "栞那" and len(fr.get("art", {}).get("sprites", [])) >= 1 and 14 <= len(fr.get("text", "")) <= 45:
                if fr["art"]["sprites"][0].get("patch"):
                    sample_frame = fr
                    sample_node = n
                    break
        if sample_frame:
            break
    if sample_frame:
        break

assert sample_frame is not None
w_play = Image.new("RGBA", (432, 514), (0, 0, 0, 255))
bg_im = Image.open(ROOT / "src" / sample_frame["art"]["background"].lstrip("/")).convert("RGBA")
w_play.alpha_composite(bg_im, ((432 - bg_im.width) // 2, 0))
for sp in sample_frame["art"]["sprites"]:
    body_im = Image.open(ROOT / "src" / sp["src"].lstrip("/")).convert("RGBA").resize((sp["width"], sp["height"]), Image.Resampling.LANCZOS)
    w_play.alpha_composite(body_im, (sp["left"], sp["top"]))
    if sp.get("patch"):
        atlas_im = Image.open(ROOT / "src" / sp["patch"].lstrip("/")).convert("RGBA").resize(
            (sp["patchAtlasWidth"], sp["patchAtlasHeight"]), Image.Resampling.LANCZOS
        )
        sx = -sp["patchImageLeft"]
        sy = -sp["patchImageTop"]
        face_crop = atlas_im.crop((sx, sy, sx + sp["patchWidth"], sy + sp["patchHeight"]))
        w_play.alpha_composite(face_crop, (sp["patchLeft"], sp["patchTop"]))

# Clean 2-color flat dialogue panel directly below 432x243 CG (header #63433a + body #462e26)
d2 = ImageDraw.Draw(w_play)
d2.rectangle((0, 243, 432, 285), fill=(99, 67, 58, 255))
d2.rectangle((0, 285, 432, 514), fill=(70, 46, 38, 255))
d2.text((32, 251), sample_frame["speaker"], font=get_font(22), fill=(255, 159, 180, 255))
d2.text((400, 255), sample_node["title"][:12], font=get_font(16), fill=(230, 207, 192, 255), anchor="ra")
# Simple wrap for preview
txt = sample_frame["text"]
lines = []
cur = ""
for c in txt:
    if c == "\n" or len(cur) >= 15:
        lines.append(cur)
        cur = "" if c == "\n" else c
    else:
        cur += c
if cur:
    lines.append(cur)
for idx, ln in enumerate(lines[:4]):
    d2.text((32, 295 + idx * 34), ln, font=get_font(24), fill=(255, 246, 238, 255))
d2.text((32, 464), "上一句", font=get_font(19), fill=(246, 220, 201, 255))
d2.text((216, 464), "菜单", font=get_font(19), fill=(246, 220, 201, 255), anchor="ma")
d2.text((400, 464), "下一句 ›", font=get_font(19), fill=(246, 220, 201, 255), anchor="ra")

# Reference original Window backdrop collage for side-by-side
win_orig = Image.open(ROOT / "probe/decoded/uipsd_pimg/00150__94d4a97c61498621__82f97f13d9548b19/4782.png").convert("RGBA")
ref2 = Image.new("RGBA", (960, 540), (35, 28, 25, 255))
bg_big = bg_im.resize((960, 540), Image.Resampling.LANCZOS)
ref2.alpha_composite(bg_big, (0, 0))
ref2.alpha_composite(win_orig.resize((960, 180), Image.Resampling.LANCZOS), (0, 360))
p2 = make_sheet("对照图 2：立绘+表情图集与可可羊皮纸对话框（原作 Window.pimg -> Watch 5）", ref2, w_play, "comparison_2_dialogue_portrait.png")

# ---------- Comparison 3: Choice Screen (select_normal chalkboard bars) ----------
choice_node = next(n for n in graph["nodes"].values() if len(n.get("choices", [])) >= 2 and n.get("adult"))
orig_choice_bar = Image.open(next((ROOT / "probe/extracted/data_imgs").glob("00096__*"))).convert("RGBA")
ref3 = Image.new("RGBA", (720, 405), (255, 247, 240, 255))
for idx, opt in enumerate(choice_node["choices"][:2]):
    bar = orig_choice_bar.resize((600, 68), Image.Resampling.LANCZOS)
    ref3.alpha_composite(bar, (60, 110 + idx * 100))

w_choice = watch_frame_base()
d3 = ImageDraw.Draw(w_choice)
d3.text((216, 42), "选择下一步", font=get_font(23), fill=(117, 73, 61, 255), anchor="mm")
for idx, opt in enumerate(choice_node["choices"]):
    draw_pill_btn(w_choice, ROOT / "src/common/ui/choice-bar.png", 32, 92 + idx * 72, 368, 54, opt["text"][:16], (255, 248, 240, 255), 20)
d3.text((216, 466), "打开菜单", font=get_font(19), fill=(122, 83, 163, 255), anchor="mm")
p3 = make_sheet("对照图 3：分支选项条（原作 select_normal.png 粉笔黑板木框 -> Watch 5）", ref3, w_choice, "comparison_3_choices.png")

print(json.dumps({"screenshots": [str(p1), str(p2), str(p3)]}, ensure_ascii=False))
