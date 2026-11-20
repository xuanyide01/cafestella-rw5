"""Build embedded subset OTF font for CafeStella RW5 (desubroutinize=True, hinting=False)."""
import json
import pathlib
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
SOURCE = ROOT / "probe/extracted/data/00031__122c5ca31ef46c1f__8564ebf40dd365d3.otf"
OUT_FONT = ROOT / "src/common/cafestella-text.otf"
OUT_FONT.parent.mkdir(parents=True, exist_ok=True)
(ROOT / "reports/stop1").mkdir(parents=True, exist_ok=True)

chars = set(chr(x) for x in range(32, 127))

def collect(val):
    if isinstance(val, str):
        chars.update(val)
    elif isinstance(val, list):
        for x in val:
            collect(x)
    elif isinstance(val, dict):
        for x in val.values():
            collect(x)

collect(json.loads((ROOT / "converted/text-source.json").read_text("utf-8")))
chars.update((ROOT / "converted/graph.json").read_text("utf-8"))
chars.update((ROOT / "converted/gallery.json").read_text("utf-8"))

flow_cn = ROOT / "probe/decoded/text/data/00239__a97a76b1e13323f2__e20b492b4e25a1fb.txt"
if flow_cn.exists():
    chars.update(flow_cn.read_text("utf-8"))
for p in (ROOT / "probe/decoded/text/patch").glob("00029__*.txt"):
    chars.update(p.read_text("utf-8"))

UI_STRINGS = (
    "星光咖啡馆与死神之蝶星光咖啡馆开始游戏继续阅读章节选择CG画廊系统设置"
    "开场动画返回确认取消存档读档自动快进跳过历史记录全屏成人分支未解锁"
    "已通关全部结局坏结局普通结局明月栞那四季夏目墨染希火打谷爱衣汐山凉音"
    "第页共个快速存档自动存档删除清空重置音量静音无语音文本速度"
    "标题背景跟随通关主视觉咖啡厅全员鉴赏模式流程图新游戏获取存档"
)
chars.update(UI_STRINGS)
index_ux = ROOT / "src/pages/index/index.ux"
if index_ux.exists():
    chars.update(index_ux.read_text("utf-8"))
chars.discard("\ufeff")

font = TTFont(SOURCE)
cmap = font.getBestCmap()
missing = sorted(c for c in chars if not c.isspace() and ord(c) >= 32 and ord(c) not in cmap)
coverage = {ord(c) for c in chars if ord(c) >= 32 and (not c.isspace() or c == " ") and ord(c) in cmap}

options = subset.Options()
options.layout_features = []
options.drop_tables += ["BASE", "GSUB", "GPOS", "VORG", "vhea", "vmtx"]
options.desubroutinize = True
options.hinting = False

subsetter = subset.Subsetter(options=options)
subsetter.populate(unicodes=coverage)
subsetter.subset(font)

for name in font["name"].names:
    if name.nameID in (1, 3, 4, 6, 16):
        name.string = "CafeStellaWatchText".encode(name.getEncoding(), errors="replace")
if "CFF " in font:
    font["CFF "].cff.fontNames = ["CafeStellaWatchText"]

font.save(OUT_FONT)
verify_cmap = set(TTFont(OUT_FONT).getBestCmap())
print("diff cov-out:", coverage - verify_cmap, "out-cov:", verify_cmap - coverage)
assert coverage <= verify_cmap or (coverage - verify_cmap) == set(), "Subset cmap mismatch!"

report = {
    "font": "CafeStellaWatchText",
    "sourceArchive": "data.xp3#31 (font/sourcehansanssc-regular.otf)",
    "desubroutinize": True,
    "hinting": False,
    "codepoints": len(coverage),
    "glyphs": len(font.getGlyphOrder()),
    "missingChars": missing,
    "fontBytes": OUT_FONT.stat().st_size,
    "path": "/common/cafestella-text.otf",
}
(ROOT / "reports/stop1/text-font.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
