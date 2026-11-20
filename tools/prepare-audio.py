"""Transcode Title BGM and OP Song to 32 kbps Opus for CafeStella RW5 (unified title+menu BGM)."""
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
FFMPEG = pathlib.Path(r"D:\codex\2026-09-06\g\work\libs\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe")
BGM_DIR = ROOT / "probe/extracted/bgm_audio"
DEST = ROOT / "src/common"
DEST.mkdir(parents=True, exist_ok=True)
(ROOT / "reports/stop1").mkdir(parents=True, exist_ok=True)

old_menu = DEST / "menu-bgm.opus"
if old_menu.exists():
    old_menu.unlink()

TRACKS = [
    {
        "id": "title-bgm",
        "title": "Smiling-Swinging!! (TitleVer.)",
        "archiveSource": "bgm.xp3#93 (bgm91.opus)",
        "src": BGM_DIR / "00093__94d4a97c61498621__8531f241d598ff76.opus",
        "dst": DEST / "title-bgm.opus",
        "bitrate": "32k",
    },
    {
        "id": "opening-bgm",
        "title": "Smiling-Swinging!! (OP)",
        "archiveSource": "bgm.xp3#100 (SongOP.opus)",
        "src": BGM_DIR / "00100__94d4a97c61498621__141a7b3580983606.opus",
        "dst": DEST / "opening-bgm.opus",
        "bitrate": "32k",
    },
]

def probe_duration_ms(path: pathlib.Path) -> int:
    res = subprocess.run([str(FFMPEG), "-i", str(path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", res.stderr)
    if not m:
        return 0
    return round((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) * 1000)

report = []
for tr in TRACKS:
    subprocess.run(
        [
            str(FFMPEG),
            "-y",
            "-i",
            str(tr["src"]),
            "-vn",
            "-c:a",
            "libopus",
            "-b:a",
            tr["bitrate"],
            "-vbr",
            "on",
            "-compression_level",
            "10",
            "-application",
            "audio",
            str(tr["dst"]),
        ],
        check=True,
        capture_output=True,
    )
    dur_ms = probe_duration_ms(tr["dst"])
    sz = tr["dst"].stat().st_size
    report.append({
        "id": tr["id"],
        "title": tr["title"],
        "archiveSource": tr["archiveSource"],
        "path": "/common/" + tr["dst"].name,
        "bitrate": tr["bitrate"],
        "durationMs": dur_ms,
        "sourceBytes": tr["src"].stat().st_size,
        "bytes": sz,
    })

out = {
    "tracks": report,
    "totalBytes": sum(r["bytes"] for r in report),
}
(ROOT / "reports/stop1/audio.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
print(json.dumps(out, ensure_ascii=False, indent=2))
