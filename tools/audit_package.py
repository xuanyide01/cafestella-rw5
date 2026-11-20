"""Audit the signed CafeStella Watch 5 RPK against all packaging, asset, signature, and font specs."""
import io
import json
import zipfile
from pathlib import Path
from PIL import Image
from fontTools.ttLib import TTFont
from rpk_signature import audit

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "src/manifest.json").read_text("utf-8"))
pkg_path = ROOT / "dist" / f"{manifest['package']}.debug.{manifest['versionName']}.rpk"

report = audit(pkg_path)
assert report["bytes"] < 25000000, f"Package too large: {report['bytes']}"
assert report["entries"] <= 4100, f"Too many ZIP entries: {report['entries']}"

z = zipfile.ZipFile(pkg_path)
assert json.loads(z.read("manifest-watch.json")) == manifest
assert manifest["package"] == "com.antigravity.cafestella.rw5"
assert manifest["name"] == "星光咖啡馆"

images = 0
for name in z.namelist():
    if name.endswith("/"):
        continue
    if name.startswith("common/"):
        assert z.read(name) == (ROOT / "src" / name).read_bytes(), f"Modified during pack: {name}"
    if name.lower().endswith((".png", ".jpg", ".jpeg")):
        im = Image.open(io.BytesIO(z.read(name)))
        im.load()
        images += 1
        if name.startswith("common/opening/"):
            assert im.size == (224, 126), (name, im.size)
        else:
            assert im.width <= 432 and im.height <= 286, (name, im.size)

icon = Image.open(io.BytesIO(z.read("common/logo.png")))
assert icon.size == (192, 192) and icon.mode == "RGBA"
assert all(icon.getpixel(q)[3] == 0 for q in [(0, 0), (191, 0), (0, 191), (191, 191)])

font_cmap = set(TTFont(io.BytesIO(z.read("common/cafestella-text.otf"))).getBestCmap())
strings = []

def visit(v):
    if isinstance(v, str):
        strings.append(v)
    elif isinstance(v, list):
        for x in v:
            visit(x)
    elif isinstance(v, dict):
        for x in v.values():
            visit(x)

for n in z.namelist():
    if n.startswith("common/") and n.endswith(".txt"):
        visit(json.loads(z.read(n)))

for s in strings:
    assert all(c.isspace() or ord(c) < 32 or ord(c) in font_cmap or c == "\ufeff" for c in s), repr(s)

gallery_rows = json.loads(z.read("common/gallery.txt"))
report.update(
    commonFilesMatchSource=True,
    decodedImages=images,
    fontCoverageStrings=len(strings),
    circularIcon=True,
    galleryGroups=len(gallery_rows),
    galleryImages=sum(len(g["variants"]) for g in gallery_rows),
    physicalDeviceTested=False,
)
(ROOT / "reports/package-audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
