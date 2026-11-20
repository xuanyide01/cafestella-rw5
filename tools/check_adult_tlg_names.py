import json
import pathlib
from hxv4_crypto import calculate_file_hash

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

fg_cands = {}
for e in nm["archives"]["fgimage.xp3"]:
    fp = e.get("fullPath") or ""
    if fp:
        name = pathlib.PurePosixPath(fp).name
        fg_cands[calculate_file_hash(name)] = fp
        if name.endswith(".png"):
            tname = name.removesuffix(".png") + ".tlg"
            fg_cands[calculate_file_hash(tname)] = fp.replace(".png", ".tlg")

# Also add evimage.xp3 names just in case any TLG is EV/CG
for e in nm["archives"]["evimage.xp3"]:
    fp = e.get("fullPath") or ""
    if fp:
        name = pathlib.PurePosixPath(fp).name
        fg_cands[calculate_file_hash(name)] = "evimage:" + fp

# Add adult PIMG layer names from all decoded adult_psb/*.json
for jp in (root / "probe/decoded/adult_psb").glob("*.json"):
    if jp.name.endswith(".resx.json"):
        continue
    d = json.loads(jp.read_text("utf-8"))
    if "layers" in d:
        for l in d["layers"]:
            lid = l.get("layer_id")
            if lid is not None:
                pass

adult_tlg = sorted((root / "probe/extracted/adult_tlg").glob("*"))
matches = []
unmatched = []
for p in adult_tlg:
    idx = int(p.name[:5])
    fh = nm["archives"]["adult.xp3"][idx]["fileHash"]
    m = fg_cands.get(fh)
    if m:
        matches.append((p.name, m))
    else:
        unmatched.append((p.name, fh))

print(f"adult_tlg/png matched: {len(matches)}/{len(adult_tlg)}")
for m in matches[:30]:
    print(" ", m)
print(f"unmatched ({len(unmatched)}):", unmatched[:10])
