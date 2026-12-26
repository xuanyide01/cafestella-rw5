"""Pack compiled story nodes into <=24 KiB compact delta chunks + lean src/common/graph.js for CafeStella RW5."""
import json
import os
import pathlib

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
STORY_DIR = ROOT / "src/common/story"
STORY_DIR.mkdir(parents=True, exist_ok=True)
(ROOT / "reports/stop1").mkdir(parents=True, exist_ok=True)

for old in STORY_DIR.rglob("*"):
    if old.is_file():
        old.unlink()

graph = json.loads((ROOT / "converted/graph.json").read_text("utf-8"))
images = json.loads((ROOT / "converted/image-map.json").read_text("utf-8"))

XPOS_FALLBACK = {
    "中": 0, "左接": -240, "右接": 240, "左近": -360, "右近": 360,
    "左中": -480, "右中": 480, "左": -600, "右": 600,
    "左奥": -720, "右奥": 720, "左外": -840, "右外": 840,
    "左大外": -960, "右大外": 960, "左枠外": -1080, "右枠外": 1080,
}
CHUNK_LIMIT = int(os.environ.get("CAFESTELLA_CHUNK_BYTES", "24576"))

def dump(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))

def encode_chunk_frame(f, prev_bg, prev_sp):
    if f.get("kind") == "op":
        return {"kind": "op"}, prev_bg, prev_sp
    bg = f["bg"]
    sp = f["sp"]
    obj = {}
    if f["s"]:
        obj["s"] = f["s"]
    if f["t"]:
        obj["t"] = f["t"]
    if prev_bg is None or bg != prev_bg:
        obj["b"] = bg
    if prev_sp is None:
        if sp:
            obj["p"] = sp
    elif sp != prev_sp:
        obj["p"] = sp
    return obj, bg, sp


def main():
    missing = []
    record_count = 0
    largest = 0
    chunks = 0

    for key, n in graph["nodes"].items():
        raw = json.loads((ROOT / "converted" / f"{key}.json").read_text("utf-8"))
        frames = []
        for f in raw:
            if f.get("kind") == "op":
                frames.append({"kind": "op"})
                continue
            a = f["art"]
            bg = images.get(a["background"])
            if not bg:
                missing.append(a["background"])
                continue
            raw_sprites = []
            for s in a.get("sprites", []):
                im = images.get(s["asset"])
                if not im:
                    missing.append(s["asset"])
                    continue
                scale = 1.0
                w = round(im["width"] * scale)
                stage_x = float(s["x"]) if "x" in s else float(XPOS_FALLBACK.get(s.get("position"), 0))
                raw_sprites.append((s, im, w, stage_x))

            # Deduplicate overlapping same-character stand layers (keep top-most active expression)
            deduped_sprites = []
            for item in raw_sprites:
                char_file = (item[1].get("original") or {}).get("file")
                sx = item[3]
                if char_file:
                    deduped_sprites = [
                        prev for prev in deduped_sprites
                        if not ((prev[1].get("original") or {}).get("file") == char_file and abs(prev[3] - sx) <= 20.0)
                    ]
                deduped_sprites.append(item)
            raw_sprites = deduped_sprites

            # Balanced watch-screen horizontal layout: compress wide PC multi-portrait spacing so outer characters stay inside 432px
            # Slightly widen 3-character spacing so trio scenes breathe more naturally while keeping outer faces inside watch bounds
            stage_denom = 2600.0 / 1.28 if len(raw_sprites) == 3 else 2600.0
            edge_pad = 22.0 if len(raw_sprites) == 3 else 16.0
            centers = [216.0 + sx * 432.0 / stage_denom for _, _, _, sx in raw_sprites]
            if len(raw_sprites) >= 2:
                safe_l = [max(56.0, w / 2.0 - edge_pad) for _, _, w, _ in raw_sprites]
                safe_r = [min(376.0, 432.0 - w / 2.0 + edge_pad) for _, _, w, _ in raw_sprites]
                mid = (min(centers) + max(centers)) / 2.0
                # Keep scene centered if symmetrical, otherwise keep mild offset while fitting every character cleanly
                if abs(mid - 216.0) < 25.0:
                    mid = 216.0
                k = 1.0
                for c, sl, sr in zip(centers, safe_l, safe_r):
                    dc = c - mid
                    if dc < 0 and c < sl and (mid - sl) > 0:
                        k = min(k, (mid - sl) / (-dc))
                    elif dc > 0 and c > sr and (sr - mid) > 0:
                        k = min(k, (sr - mid) / dc)
                k = max(0.35, min(1.0, k))
                centers = [max(sl, min(sr, mid + (c - mid) * k)) for c, sl, sr in zip(centers, safe_l, safe_r)]
            elif len(raw_sprites) == 1:
                w0 = raw_sprites[0][2]
                sl0 = max(64.0, w0 / 2.0 - 16.0)
                sr0 = min(368.0, 432.0 - w0 / 2.0 + 16.0)
                centers[0] = max(sl0, min(sr0, centers[0]))

            sprites = []
            for (s, im, w, _), center in zip(raw_sprites, centers):
                scale = 1.0
                left = round(center - w / 2.0)
                top = 4
                op_val = round(s.get("opacity", 255) / 255, 3)
                op_compact = None if op_val == 1 else op_val
                if im.get("patch"):
                    x, y, pw, ph = im["patchRect"]
                    atlas = im.get("patchAtlas", [pw, ph, 0, 0])
                    sprites.append([
                        im["src"], w, left, op_compact,
                        im["patch"],
                        round(pw * scale), round(ph * scale),
                        left + round(x * scale), top + round(y * scale),
                        round(atlas[0] * scale), round(atlas[1] * scale),
                        -round(atlas[2] * scale), -round(atlas[3] * scale),
                    ])
                elif op_compact is not None:
                    sprites.append([im["src"], w, left, op_compact])
                else:
                    sprites.append([im["src"], w, left])
            frames.append({
                "s": f.get("speaker", ""),
                "t": f.get("text", ""),
                "bg": bg["src"],
                "sp": sprites,
            })
            record_count += 1

        n["chunks"] = []
        part = []
        size = 2
        prev_bg = None
        prev_sp = None

        def flush():
            nonlocal chunks, largest, part, size, prev_bg, prev_sp
            if not part:
                return
            rel = f"{chunks // 48:02d}/{chunks % 48:02d}.txt"
            out_p = STORY_DIR / rel
            out_p.parent.mkdir(parents=True, exist_ok=True)
            text = dump(part)
            out_p.write_text(text, "utf-8")
            largest = max(largest, len(text.encode("utf-8")))
            n["chunks"].append({"file": rel, "count": len(part)})
            chunks += 1
            part = []
            size = 2
            prev_bg = None
            prev_sp = None

        for f in frames:
            enc, next_bg, next_sp = encode_chunk_frame(f, prev_bg, prev_sp)
            b = len(dump(enc).encode("utf-8")) + 1
            if size + b > CHUNK_LIMIT and part:
                flush()
                enc, next_bg, next_sp = encode_chunk_frame(f, None, None)
                b = len(dump(enc).encode("utf-8")) + 1
            part.append(enc)
            size += b
            prev_bg = next_bg
            prev_sp = next_sp
        flush()

    assert not missing, f"Missing image map entries: {missing[:5]}"

    lean_nodes = {}
    for nid, n in graph["nodes"].items():
        title = "结局" if n["title"] == "エンディング" else n["title"]
        chapter = "结局" if n["chapter"] == "エンディング" else n["chapter"]
        ln = {
            "title": title,
            "chapter": chapter,
            "count": n["count"],
        }
        if n.get("adult"):
            ln["adult"] = True
        if n.get("ops"):
            ln["ops"] = n["ops"]
        if n.get("complete"):
            ln["complete"] = n["complete"]
        if n.get("choices"):
            ln["choices"] = n["choices"]
        if n.get("next"):
            ln["next"] = [
                ({"to": x["to"], "when": x["when"]} if x.get("when") is not None else {"to": x["to"]})
                for x in n["next"]
            ]
        if n.get("chunks"):
            ln["chunks"] = n["chunks"]
        lean_nodes[nid] = ln

    BRANCH_CHAPTER_TITLES = {
        "n170": "CHAPTER 4 · 栞那分歧",
        "n168": "CHAPTER 4 · 凉音分歧",
        "n175": "CHAPTER 4 · 希分歧",
        "n178": "CHAPTER 4 · 爱衣分歧",
        "n172": "CHAPTER 4 · 夏目分歧",
    }
    lean_chapters = []
    for ch in graph.get("chapters", []):
        lc = {"node": ch["node"], "title": BRANCH_CHAPTER_TITLES.get(ch["node"], ch["title"]), "route": ch["route"]}
        if ch.get("adult"):
            lc["adult"] = True
        lean_chapters.append(lc)

    graph_rt = {
        "version": graph.get("version", 1),
        "initial": graph["initial"],
        "adultEnabled": graph.get("adultEnabled", True),
        "flagRules": graph.get("flagRules", {}),
        "chapters": lean_chapters,
        "afterStories": graph.get("afterStories", []),
        "nodes": lean_nodes,
    }

    graph_js = ROOT / "src/common/graph.js"
    graph_js.write_text("export const graph=" + dump(graph_rt) + ";\n", "utf-8")

    report = {
        "nodes": len(graph_rt["nodes"]),
        "textRecords": record_count,
        "chunks": chunks,
        "chunkLimitBytes": CHUNK_LIMIT,
        "maximumChunkBytes": largest,
        "storyBytes": sum(p.stat().st_size for p in STORY_DIR.rglob("*.txt")),
        "graphJsBytes": graph_js.stat().st_size,
    }
    (ROOT / "reports/stop1/story-chunks.json").write_text(json.dumps(report, indent=2), "utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
