"""Measure baseline runtime data/asset metrics for CafeStella RW5 before optimization."""
import json
import pathlib
import statistics

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")

story_dir = ROOT / "src/common/story"
chunk_files = sorted(p for p in story_dir.rglob("*") if p.is_file())
chunk_sizes = [p.stat().st_size for p in chunk_files]

total_frames = 0
same_bg_streak = 0
same_sprites_streak = 0
empty_sprites_count = 0
zero_opacity_or_default_opacity = 0
total_sprites = 0
long_key_bytes = 0

for p in chunk_files:
    arr = json.loads(p.read_text("utf-8"))
    prev_bg = None
    prev_sp = None
    for fr in arr:
        total_frames += 1
        bg = fr.get("art", {}).get("background")
        sps = fr.get("art", {}).get("sprites", [])
        if bg == prev_bg:
            same_bg_streak += 1
        if sps == prev_sp:
            same_sprites_streak += 1
        if not sps:
            empty_sprites_count += 1
        for s in sps:
            total_sprites += 1
            if s.get("opacity") == 1.0 or s.get("opacity") == 1:
                zero_opacity_or_default_opacity += 1
        prev_bg = bg
        prev_sp = sps

graph_js = ROOT / "src/common/graph.js"
gallery_txt = ROOT / "src/common/gallery.txt"
ui_files = sorted((ROOT / "src/common/ui").glob("*"))
audio_files = sorted((ROOT / "src/common").glob("*.opus"))

report = {
    "chunks": len(chunk_files),
    "storyRawBytes": sum(chunk_sizes),
    "chunkMaxBytes": max(chunk_sizes),
    "chunkMedianBytes": int(statistics.median(chunk_sizes)),
    "totalFrames": total_frames,
    "consecutiveSameBgFrames": same_bg_streak,
    "consecutiveSameBgPct": round(same_bg_streak * 100 / total_frames, 2),
    "consecutiveSameSpritesFrames": same_sprites_streak,
    "consecutiveSameSpritesPct": round(same_sprites_streak * 100 / total_frames, 2),
    "framesWithNoSprites": empty_sprites_count,
    "totalSpriteInstances": total_sprites,
    "spritesWithDefaultOpacity1": zero_opacity_or_default_opacity,
    "graphJsBytes": graph_js.stat().st_size,
    "galleryTxtBytes": gallery_txt.stat().st_size,
    "uiFiles": [{ "name": p.name, "bytes": p.stat().st_size } for p in ui_files],
    "audioFiles": [{ "name": p.name, "bytes": p.stat().st_size } for p in audio_files],
}
print(json.dumps(report, ensure_ascii=False, indent=2))
