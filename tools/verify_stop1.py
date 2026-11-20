"""Verify all Stop 1 deliverables: graph, story chunks, images, atlases, UI, OP frames, audio, font, and budget."""
import io
import json
import pathlib
from PIL import Image
from fontTools.ttLib import TTFont

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
COMMON = ROOT / "src/common"

# 1. Check graph & story chunks
graph = json.loads((ROOT / "converted/graph.json").read_text("utf-8"))
assert len(graph["nodes"]) == 923, len(graph["nodes"])
assert graph.get("adultEnabled") is True
assert len(graph.get("afterStories", [])) == 5
assert (COMMON / "graph.js").exists()
story_files = list((COMMON / "story").rglob("*.txt"))
assert story_files, "No story chunk files"
max_chunk_bytes = max(p.stat().st_size for p in story_files)
assert max_chunk_bytes <= 24576, f"Chunk too large: {max_chunk_bytes}"

# Verify every node referenced in graph & graph.js chunks
graph_js_txt = (COMMON / "graph.js").read_text("utf-8")
assert graph_js_txt.startswith("export const graph=")
graph_rt = json.loads(graph_js_txt.removeprefix("export const graph=").rstrip(";\r\n"))
for nid, meta in graph["nodes"].items():
    raw = json.loads((ROOT / "converted" / f"{nid}.json").read_text("utf-8"))
    rt_chunks = graph_rt["nodes"][nid].get("chunks", [])
    assert sum(c["count"] for c in rt_chunks) == len(raw), (nid, len(raw), rt_chunks)
    for c in rt_chunks:
        assert (COMMON / "story" / c["file"]).exists(), c["file"]

# 2. Check image-map & image-failures
failures = json.loads((ROOT / "reports/stop1/image-failures.json").read_text("utf-8"))
assert len(failures) == 0, f"Image failures: {failures[:5]}"
reqs = json.loads((ROOT / "converted/image-requests.json").read_text("utf-8"))
imap = json.loads((ROOT / "converted/image-map.json").read_text("utf-8"))
assert len(imap) == len(reqs), (len(imap), len(reqs))

# Verify every referenced image & patch exists and obeys watch bounds
checked_imgs = set()
for aid, v in imap.items():
    for key in ("src", "patch"):
        rel = v.get(key)
        if not rel or rel in checked_imgs:
            continue
        checked_imgs.add(rel)
        p = ROOT / "src" / rel.lstrip("/")
        assert p.exists(), f"Missing file: {p}"
        with Image.open(p) as im:
            im.load()
            assert im.width <= 432 and im.height <= 286, (rel, im.size)

# 3. Check logo.png (192x192 RGBA with transparent corners)
logo = Image.open(COMMON / "logo.png")
assert logo.size == (192, 192) and logo.mode == "RGBA", (logo.size, logo.mode)
assert all(logo.getpixel(pt)[3] == 0 for pt in [(0, 0), (191, 0), (0, 191), (191, 191)]), "Logo corners not transparent"

# 4. Check UI assets
for p in (COMMON / "ui").iterdir():
    if p.is_file():
        with Image.open(p) as im:
            im.load()
            assert im.width <= 432 and im.height <= 286, (p.name, im.size)

# 5. Check OP timeline & frames
tl = json.loads((ROOT / "converted/opening/timeline.json").read_text("utf-8"))
assert tl["frameCount"] == len(tl["frames"]) and tl["frameCount"] > 0
for fr in tl["frames"]:
    fp = ROOT / "src" / fr["src"].lstrip("/")
    assert fp.exists(), fp
with Image.open(ROOT / "src" / tl["frames"][0]["src"].lstrip("/")) as im:
    assert im.size == (224, 126), im.size

# 6. Check Audio tracks
audio_rep = json.loads((ROOT / "reports/stop1/audio.json").read_text("utf-8"))
for tr in audio_rep["tracks"]:
    fp = ROOT / "src" / tr["path"].lstrip("/")
    assert fp.exists() and fp.stat().st_size == tr["bytes"]
    assert fp.read_bytes()[:4] == b"OggS", f"Not valid Ogg/Opus header: {fp}"

# 7. Check subset OTF covers all story chunk strings & UI strings
font_p = COMMON / "cafestella-text.otf"
cmap = set(TTFont(font_p).getBestCmap())
font_rep = json.loads((ROOT / "reports/stop1/text-font.json").read_text("utf-8"))
assert font_rep["desubroutinize"] is True and font_rep["hinting"] is False
assert len(font_rep["missingChars"]) == 0

checked_strings = 0
def check_obj(obj):
    global checked_strings
    if isinstance(obj, str):
        checked_strings += 1
        for ch in obj:
            if not ch.isspace() and ord(ch) >= 32 and ch != "\ufeff":
                assert ord(ch) in cmap, f"Missing glyph {ch!r} (U+{ord(ch):04X})"
    elif isinstance(obj, list):
        for x in obj:
            check_obj(x)
    elif isinstance(obj, dict):
        for x in obj.values():
            check_obj(x)

for sf in story_files:
    check_obj(json.loads(sf.read_text("utf-8")))
check_obj(json.loads((COMMON / "gallery.txt").read_text("utf-8")))

# 8. Check budget bounds
budget = json.loads((ROOT / "reports/stop1/budget.json").read_text("utf-8"))
assert budget["stop1Measured"]["zipBytes"] < 25000000
assert budget["stop1Measured"]["entries"] <= 4100

summary = {
    "status": "PASS",
    "nodes": len(graph["nodes"]),
    "storyChunks": len(story_files),
    "maxChunkBytes": max_chunk_bytes,
    "imageMapCount": len(imap),
    "checkedImageFiles": len(checked_imgs),
    "opFrames": tl["frameCount"],
    "audioTracks": len(audio_rep["tracks"]),
    "fontStringsVerified": checked_strings,
    "zipBytes": budget["stop1Measured"]["zipBytes"],
    "entries": budget["stop1Measured"]["entries"],
    "headroomBytes": budget["headroomForDeepSeek"]["remainingZipBytes"],
    "headroomEntries": budget["headroomForDeepSeek"]["remainingEntries"],
}
(ROOT / "reports/stop1/verification.json").write_text(json.dumps(summary, indent=2), "utf-8")
print(json.dumps(summary, indent=2))
