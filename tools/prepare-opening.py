"""Extract CafeStella Simplified Chinese OP (video.xp3 #1) into 6 fps watch JPEG frames + timeline."""
import json
import pathlib
import subprocess
from PIL import Image

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
FFMPEG = pathlib.Path(r"D:\codex\2026-09-06\g\work\libs\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe")
OP_MP4 = ROOT / "probe/extracted/video/00001__94d4a97c61498621__2a29159618e4847d.mp4"

RAW_DIR = ROOT / "probe/opening_raw"
DEST_DIR = ROOT / "src/common/opening"
CONV_DIR = ROOT / "converted/opening"
RAW_DIR.mkdir(parents=True, exist_ok=True)
DEST_DIR.mkdir(parents=True, exist_ok=True)
CONV_DIR.mkdir(parents=True, exist_ok=True)
(ROOT / "reports/stop1").mkdir(parents=True, exist_ok=True)

for old in RAW_DIR.glob("*.png"):
    old.unlink()
for old in DEST_DIR.rglob("*"):
    if old.is_file():
        old.unlink()

FPS = 5
WIDTH = 224
HEIGHT = 126
JPEG_QUALITY = 30

# Probe exact duration via ffmpeg stderr
probe = subprocess.run([str(FFMPEG), "-i", str(OP_MP4)], capture_output=True, text=True)
import re
m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", probe.stderr)
duration_s = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 95.46
duration_ms = round(duration_s * 1000)

# Extract raw PNG frames at 6 fps, 224x126 cleanly, then optimize JPEGs with Pillow
subprocess.run(
    [
        str(FFMPEG),
        "-y",
        "-i",
        str(OP_MP4),
        "-vf",
        f"fps={FPS},scale={WIDTH}:{HEIGHT}:flags=lanczos",
        str(RAW_DIR / "f_%04d.png"),
    ],
    check=True,
    capture_output=True,
)

raw_frames = sorted(RAW_DIR.glob("f_*.png"))
total_bytes = 0
timeline_frames = []

for i, fp in enumerate(raw_frames):
    rel = f"{i // 48:02d}/{i % 48:02d}.jpg"
    out_p = DEST_DIR / rel
    out_p.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(fp).convert("RGB")
    im.save(out_p, format="JPEG", optimize=True, quality=JPEG_QUALITY, subsampling=2)
    sz = out_p.stat().st_size
    total_bytes += sz
    timeline_frames.append({
        "index": i,
        "atMs": round(i * 1000 / FPS),
        "src": "/common/opening/" + rel,
        "bytes": sz,
    })

timeline = {
    "sourceArchive": "video.xp3#1",
    "variant": "sc (Simplified Chinese)",
    "fps": FPS,
    "width": WIDTH,
    "height": HEIGHT,
    "durationMs": duration_ms,
    "frameCount": len(timeline_frames),
    "totalBytes": total_bytes,
    "jpegQuality": JPEG_QUALITY,
    "frames": timeline_frames,
}
(CONV_DIR / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), "utf-8")
(ROOT / "reports/stop1/opening.json").write_text(
    json.dumps({k: v for k, v in timeline.items() if k != "frames"}, ensure_ascii=False, indent=2),
    "utf-8",
)
print(json.dumps({k: v for k, v in timeline.items() if k != "frames"}, ensure_ascii=False, indent=2))
