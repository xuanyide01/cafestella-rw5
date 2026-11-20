"""Prepare watch-sized CafeStella original UI assets from data.xp3 and uipsd.xp3."""
import json
import pathlib
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
DATA_IMGS = ROOT / "probe/extracted/data_imgs"
UIPSD = ROOT / "probe/decoded/uipsd_pimg"
OUT = ROOT / "src/common/ui"
OUT.mkdir(parents=True, exist_ok=True)
(ROOT / "reports/stop1").mkdir(parents=True, exist_ok=True)

for old in OUT.glob("*"):
    if old.is_file():
        old.unlink()

# Exact source files from data.xp3 and uipsd.xp3
TITLE_BG_CN = next(DATA_IMGS.glob("00127__*"))       # image/sys/title_bg_cn.png (1920x1080)
TITLE_BG2_CN = next(DATA_IMGS.glob("00104__*"))      # image/sys/title_bg2_cn.png (1920x1080)
TITLE_BG3_KAN = next(DATA_IMGS.glob("00108__*"))     # image/sys/title_bg3_kan_cn.png
TITLE_BG3_NAT = next(DATA_IMGS.glob("00116__*"))     # image/sys/title_bg3_nat_cn.png
TITLE_BG3_NOZ = next(DATA_IMGS.glob("00120__*"))     # image/sys/title_bg3_noz_cn.png
TITLE_BG3_MEI = next(DATA_IMGS.glob("00112__*"))     # image/sys/title_bg3_mei_cn.png
TITLE_BG4_CN = next(DATA_IMGS.glob("00124__*"))      # image/sys/title_bg4_cn.png
EXTRA_BG = next(DATA_IMGS.glob("00084__*"))         # image/sys/extra_standbg.png
SELECT_NORM = next(DATA_IMGS.glob("00096__*"))       # image/sys/select_normal.png (1106x122)

TITLE_DIR = UIPSD / "00144__94d4a97c61498621__375a11da0dcdf644"
TITLE_TEXT_EN_DIR = UIPSD / "00153__94d4a97c61498621__acb427bddeb073e9"
WINDOW_DIR = UIPSD / "00150__94d4a97c61498621__82f97f13d9548b19"
CHIBI_DIR = UIPSD / "00015__94d4a97c61498621__59d1688e6c39d789"
BTN_OFF = TITLE_DIR / "1443.png"                     # 384x61 purple parchment pill
FILIGREE_L = WINDOW_DIR / "4856.png"                 # 167x79 filigree corner L
FILIGREE_R = WINDOW_DIR / "1967.png"                 # 167x79 filigree corner R

manifest = []

def save_jpg(im: Image.Image, name: str, size: tuple[int, int], quality: int = 55):
    im2 = im.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    p = OUT / name
    im2.save(p, format="JPEG", optimize=True, quality=quality, subsampling=2)
    manifest.append({"name": name, "path": "/common/ui/" + name, "size": list(size), "bytes": p.stat().st_size})

def save_png(im: Image.Image, name: str, size: tuple[int, int], colors: int = 128):
    im2 = im.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
    if colors:
        im2 = im2.quantize(colors=colors, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    p = OUT / name
    im2.save(p, format="PNG", optimize=True)
    manifest.append({"name": name, "path": "/common/ui/" + name, "size": list(size), "bytes": p.stat().st_size})

# 1. Title hero arts (432x243, all 7 official SC title CGs) + 192x192 circular app icon
bg_cn = Image.open(TITLE_BG_CN).convert("RGBA")
save_jpg(bg_cn, "title-hero.jpg", (432, 243), quality=55)
save_jpg(Image.open(TITLE_BG2_CN), "title-bg-2.jpg", (432, 243), quality=55)
save_jpg(Image.open(TITLE_BG3_KAN), "title-bg-kan.jpg", (432, 243), quality=55)
save_jpg(Image.open(TITLE_BG3_NAT), "title-bg-nat.jpg", (432, 243), quality=55)
save_jpg(Image.open(TITLE_BG3_NOZ), "title-bg-noz.jpg", (432, 243), quality=55)
save_jpg(Image.open(TITLE_BG3_MEI), "title-bg-mei.jpg", (432, 243), quality=55)
save_jpg(Image.open(TITLE_BG4_CN), "title-bg-4.jpg", (432, 243), quality=55)

# Circular 192x192 lossless app icon cropped directly from Natsume original source layers (a142: ナツメ.stand 私服 pose=2 face=32 表情/は？) over softly blurred 喫茶_バックヤードd
FG_NATSUME = ROOT / "probe/decoded/fg_layers/2_ナツメ"
BG_BACKYARD = next((ROOT / "probe/extracted/bgimage_all").glob("00071__*"))  # 喫茶_バックヤードd.png (2120x1280)
nat_layers = [
    (FG_NATSUME / "ナツメa_0_4133.png", 639, 761),  # 私服腕差分 (508x1732)
    (FG_NATSUME / "ナツメa_0_3333.png", 823, 850),  # 表情/は？/16a (eye shadow)
    (FG_NATSUME / "ナツメa_0_3774.png", 817, 863),  # 表情/は？/16b (eyes/brows/mouth)
    (FG_NATSUME / "ナツメa_0_3231.png", 817, 920),  # 前髪かぶせ
]
nat_canvas = Image.new("RGBA", (508, 900), (0, 0, 0, 0))
for lp, lx, ly in nat_layers:
    nat_canvas.alpha_composite(Image.open(lp).convert("RGBA"), (lx - 639, ly - 761))
cx, cy, half = 260, 198, 232
bg_full = Image.open(BG_BACKYARD).convert("RGBA")
bg_crop = bg_full.crop((460, 120, 1460, 1120))
bg_sq = bg_crop.resize((half * 2, half * 2), Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(radius=4))
sp_sq = Image.new("RGBA", (half * 2, half * 2), (0, 0, 0, 0))
sp_sq.alpha_composite(nat_canvas, (half - cx, half - cy))
bg_sq.alpha_composite(sp_sq, (0, 0))
hi_sz = 192 * 4
hi = bg_sq.resize((hi_sz, hi_sz), Image.Resampling.LANCZOS)
mask_hi = Image.new("L", (hi_sz, hi_sz), 0)
ImageDraw.Draw(mask_hi).ellipse((8, 8, hi_sz - 9, hi_sz - 9), fill=255)
icon_hi = Image.new("RGBA", (hi_sz, hi_sz), (0, 0, 0, 0))
icon_hi.paste(hi, (0, 0), mask_hi)
ImageDraw.Draw(icon_hi).ellipse((6, 6, hi_sz - 7, hi_sz - 7), outline=(122, 83, 163, 255), width=16)
icon = icon_hi.resize((192, 192), Image.Resampling.LANCZOS)
icon_p = ROOT / "src/common/logo.png"
icon.save(icon_p, format="PNG", optimize=True)
manifest.append({"name": "logo.png", "path": "/common/logo.png", "size": [192, 192], "bytes": icon_p.stat().st_size})

# 2. 6 original English title buttons on uniform purple parchment pill (208x33)
pill_off = Image.open(BTN_OFF).convert("RGBA")
TITLE_BTNS = [
    ("title-start.png", "3277.png", 130, 16),      # New Game
    ("title-load.png", "3276.png", 167, 16),       # Load
    ("title-flowchart.png", "3274.png", 132, 15),  # Flowchart
    ("title-extra.png", "3273.png", 161, 17),      # Extra
    ("title-system.png", "3271.png", 150, 16),     # System
    ("title-exit.png", "3270.png", 168, 17),       # Quit
]
for out_name, glyph_file, rx, ry in TITLE_BTNS:
    btn_im = pill_off.copy()
    glyph = Image.open(TITLE_TEXT_EN_DIR / glyph_file).convert("RGBA")
    btn_im.alpha_composite(glyph, (rx, ry))
    save_png(btn_im, out_name, (208, 33), colors=128)

# 2b. Decorative lower-half title backdrop (432x268): cream parchment + soft petal-sparkle tint + filigree corners + cafe chibi cluster
lower = Image.new("RGBA", (432, 268), (255, 247, 240, 255))
sparkle = Image.open(EXTRA_BG).convert("RGBA").crop((960, 420, 1920, 1080)).resize((432, 268), Image.Resampling.LANCZOS)
sparkle.putalpha(64)
lower.alpha_composite(sparkle, (0, 0))
ldraw = ImageDraw.Draw(lower)
# Soft right decorative medallion card behind chibis
ldraw.rounded_rectangle((244, 18, 418, 222), radius=24, fill=(252, 241, 234, 228), outline=(188, 160, 198, 255), width=2)
ldraw.rounded_rectangle((249, 23, 413, 217), radius=20, outline=(228, 206, 218, 255), width=1)
# Tinted CafeStella filigree corners cleanly framing the lower title area
fl = Image.open(FILIGREE_L).convert("RGBA").resize((76, 36), Image.Resampling.LANCZOS)
fr = Image.open(FILIGREE_R).convert("RGBA").resize((76, 36), Image.Resampling.LANCZOS)
for corner, pos in [
    (fl.transpose(Image.Transpose.FLIP_TOP_BOTTOM), (8, 6)),
    (fl, (28, 226)),
    (fr, (432 - 104, 226)),
]:
    tinted = Image.new("RGBA", corner.size, (122, 83, 163, 255))
    tinted.putalpha(corner.getchannel("A").point(lambda a: a * 125 // 255))
    lower.alpha_composite(tinted, pos)
# Official CafeStella SD Chibi cafe stamps arranged cleanly on right medallion
chibi_layout = [
    ("1989.png", (68, 73), (256, 28)),   # Suzune top-left
    ("1992.png", (59, 78), (344, 25)),   # Natsume top-right
    ("1991.png", (66, 71), (255, 134)),  # Mei bottom-left
    ("1990.png", (71, 76), (336, 130)),  # Nozomi bottom-right
    ("1988.png", (82, 90), (290, 74)),   # Kanna center focal
]
for fname, sz, xy in chibi_layout:
    ch = Image.open(CHIBI_DIR / fname).convert("RGBA").resize(sz, Image.Resampling.LANCZOS)
    lower.alpha_composite(ch, xy)
save_jpg(lower, "title-lower-bg.jpg", (432, 268), quality=62)

# 3. Choice bar (1106x122 -> 400x44)
save_png(Image.open(SELECT_NORM), "choice-bar.png", (400, 44), colors=128)

ui_meta = {
    "palette": {
        "win": "#75493d",
        "owin": "#423d75",
        "hwin": "#ee6480",
        "panelBg": "#2a1b17",
        "creamText": "#fff6ee",
        "accentPurple": "#7a53a3",
        "accentRose": "#ee6480",
        "chalkboardTeal": "#1d454c",
    },
    "assets": manifest,
    "totalBytes": sum(x["bytes"] for x in manifest),
}
(ROOT / "converted/ui-assets.json").write_text(json.dumps(ui_meta, ensure_ascii=False, indent=2), "utf-8")
(ROOT / "reports/stop1/ui.json").write_text(json.dumps(ui_meta, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps({"assetCount": len(manifest), "totalBytes": ui_meta["totalBytes"]}, ensure_ascii=False))
