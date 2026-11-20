"""Compute exact Stop 1 byte and entry budget table (raw & ZIP-deflated) for CafeStella RW5."""
import io
import json
import pathlib
import zipfile

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
COMMON = ROOT / "src/common"
OUT_DIR = ROOT / "reports/stop1"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CATEGORIES = [
    ("images_static", "Images: BG / EV CG / SD (JPEG)", lambda p: p.relative_to(COMMON).parts[0] == "images" and p.suffix.lower() == ".jpg"),
    ("images_portraits", "Images: Portrait Bodies (PNG)", lambda p: p.relative_to(COMMON).parts[0] == "images" and p.suffix.lower() == ".png"),
    ("images_faces", "Images: Portrait Expression Atlases (256x256 PNG)", lambda p: p.relative_to(COMMON).parts[0] == "faces"),
    ("images_ui", "Images: CafeStella UI Assets & App Icon", lambda p: p.relative_to(COMMON).parts[0] == "ui" or p.name == "logo.png"),
    ("opening_frames", "Images: OP Video Frames (224x126 JPEG @ 5fps)", lambda p: p.relative_to(COMMON).parts[0] == "opening"),
    ("audio", "Audio: Title BGM + Menu/Directory BGM + OP Song (32k Opus)", lambda p: p.suffix.lower() == ".opus"),
    ("story_chunks", "Text/Data: Story Chunks (<=24 KiB UTF-8 JSON)", lambda p: p.relative_to(COMMON).parts[0] == "story"),
    ("text_other", "Text/Font/Meta: graph.js + gallery.txt + subset OTF", lambda p: p.suffix.lower() in (".js", ".txt", ".otf") and p.relative_to(COMMON).parts[0] not in ("story",)),
]

all_files = sorted(p for p in COMMON.rglob("*") if p.is_file())
classified = set()
rows = []

def zip_size_of(files: list[pathlib.Path]) -> int:
    if not files:
        return 0
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in files:
            rel = "common/" + f.relative_to(COMMON).as_posix()
            # Match rpk packaging: media files stored or deflated cleanly (actually aiot-toolkit deflates everything by default)
            zf.write(f, rel)
    return len(buf.getvalue())

for key, label, pred in CATEGORIES:
    matched = [p for p in all_files if p not in classified and pred(p)]
    classified.update(matched)
    raw_b = sum(p.stat().st_size for p in matched)
    zip_b = zip_size_of(matched)
    rows.append({
        "key": key,
        "label": label,
        "entries": len(matched),
        "rawBytes": raw_b,
        "zipBytes": zip_b,
    })

unclassified = [p for p in all_files if p not in classified]
if unclassified:
    raw_b = sum(p.stat().st_size for p in unclassified)
    rows.append({
        "key": "other",
        "label": "Other",
        "entries": len(unclassified),
        "rawBytes": raw_b,
        "zipBytes": zip_size_of(unclassified),
    })

total_entries = sum(r["entries"] for r in rows)
total_raw = sum(r["rawBytes"] for r in rows)
total_zip = zip_size_of(all_files)

# Grouped rollup (Images vs Audio vs Text+Other)
def group_sum(keys):
    sub = [r for r in rows if r["key"] in keys]
    return {
        "entries": sum(r["entries"] for r in sub),
        "rawBytes": sum(r["rawBytes"] for r in sub),
        "zipBytes": sum(r["zipBytes"] for r in sub),
    }

groups = {
    "imagesTotal": group_sum({"images_static", "images_portraits", "images_faces", "images_ui", "opening_frames"}),
    "audioTotal": group_sum({"audio"}),
    "textFontOtherTotal": group_sum({"story_chunks", "text_other", "other"}),
}

# Reserve estimate for Watch JS/UX code + manifest + app icon (~25 entries, ~120 KB) and DeepSeek adult pack
APP_CODE_EST = {"entries": 25, "zipBytes": 120000}
LIMIT_BYTES = 25000000
LIMIT_ENTRIES = 4100

budget = {
    "limits": {"maxPackageBytes": LIMIT_BYTES, "maxEntries": LIMIT_ENTRIES},
    "stop1Measured": {
        "entries": total_entries,
        "rawBytes": total_raw,
        "zipBytes": total_zip,
    },
    "groups": groups,
    "breakdown": rows,
    "appCodeEstimate": APP_CODE_EST,
    "headroomForDeepSeek": {
        "remainingZipBytes": LIMIT_BYTES - total_zip - APP_CODE_EST["zipBytes"],
        "remainingEntries": LIMIT_ENTRIES - total_entries - APP_CODE_EST["entries"],
    },
}

(OUT_DIR / "budget.json").write_text(json.dumps(budget, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps(budget, ensure_ascii=False, indent=2))
