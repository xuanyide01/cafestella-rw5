import json
import pathlib
import zlib

ad = pathlib.Path(r"D:\DSH\work\port\cafestella-rw5\adult")
p0 = json.loads((ad / "psb-patch/00001__94d4a97c61498621__8694d75afa7d3d48.json").read_text("utf-8"))
print("patch_adult 00001 keys:", list(p0.keys()), "name:", p0.get("name"), "scenes len:", len(p0.get("scenes", [])))
if p0.get("scenes"):
    sc0 = p0["scenes"][0]
    print("  scene[0] keys:", list(sc0.keys()), "label:", sc0.get("label"), "lines len:", len(sc0.get("lines", [])))
    if sc0.get("lines"):
        print("  line[0..2]:", sc0["lines"][:3])

# Check adult/ .psb, .tlg, .jpg, .png, .txt counts & sample sizes
non_ogg = {}
for p in sorted((ad / "adult").iterdir()):
    ext = p.suffix.lower()
    if ext == ".ogg":
        continue
    non_ogg.setdefault(ext, []).append((p.name, p.stat().st_size))

for ext, items in sorted(non_ogg.items()):
    print(f"adult {ext}: {len(items)} files; sample={items[:5]}")

# Peek at the first ~24 bytes of a few .txt and .psb files in adult/
for p in sorted((ad / "adult").glob("*.txt"))[:5]:
    raw = p.read_bytes()
    print("txt sample:", p.name, "size=", len(raw), "head=", raw[:24])
