import json
import pathlib
import re
from hxv4_crypto import calculate_file_hash, calculate_path_hash

ROOT = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
NM = json.loads((ROOT / "reports/stop0/name-map.json").read_text("utf-8"))

# Build hash -> candidate filename map from all known game tables + decoded adult texts
cands = set()

# 1. From imagediffmap.csv & cglist.csv & scenelist.csv (decoded earlier in main_decoded or adult)
for fn in ["main.xp3__016__092b4c129bf7.txt", "main.xp3__002__08ed7ee1e117.txt", "main.xp3__027__c546e100a2bf.txt"]:
    p = ROOT / "probe/main_decoded" / fn
    if p.exists():
        for m in re.findall(r"[A-Za-z0-9_.\-\u3000-\u9fff]+", p.read_text("utf-8", errors="replace")):
            cands.add(m)
            cands.add(m + ".pimg")
            cands.add(m + ".jpg")
            cands.add(m + ".png")
            cands.add(m + ".tlg")
            cands.add(m + ".ks")
            cands.add(m + ".ks.scn")

# 2. Check all decoded adult txts (except 4-digit voice scripts? Actually let's decode the first ~300 adult txts < 100KB cleanly to harvest strings)
# Also from adult_psb & patch_adult_psb strings + evXXXa.pimg guesses
for x in range(100, 999):
    for suf in ["a", "b", "c", "_a", "_b", "a_censored"]:
        cands.add(f"ev{x}{suf}.pimg")
        cands.add(f"thum_ev{x}.psb")
        cands.add(f"thum_ev{x}.jpg")
        cands.add(f"ev{x}aa.jpg")
        cands.add(f"ev{x}a.png")
for x in range(1, 700):
    cands.add(f"thum_sd{x:03d}.psb")
    cands.add(f"thum_sd{x:03d}.jpg")

# 3. Also all .stand/.pbd leaf TLG names from fgimage (inc. x_? / _0_<lid>.tlg)
for p in (ROOT / "probe/decoded/s0/fgimage").glob("*.pbd.json"):
    pass
for e in NM["archives"]["fgimage.xp3"]:
    fp = e.get("fullPath") or ""
    if fp:
        base = pathlib.PurePosixPath(fp).name
        cands.add(base)
        cands.add(base.replace(".png", ".tlg"))
        if base.startswith("_") or "_" in base:
            cands.add(base)

# Precompute hash -> filename
hash_to_name = {}
for c in cands:
    h = calculate_file_hash(c)
    hash_to_name.setdefault(h, c)

# Classify all 146 adult_psb + 9 patch_adult_psb
for label, arc_name, psb_dir in [
    ("patch_adult", "patch_adult.xp3", ROOT / "probe/decoded/patch_adult_psb"),
    ("adult", "adult.xp3", ROOT / "probe/decoded/adult_psb"),
]:
    idx_to_entry = {e["index"]: e for e in NM["archives"][arc_name]}
    scenarios = []
    pimgs = []
    other_psb = []
    for jp in sorted(psb_dir.glob("*.json")):
        if jp.name.endswith(".resx.json"):
            continue
        idx = int(jp.name.split("__")[0])
        ent = idx_to_entry[idx]
        fhash = ent["fileHash"]
        resolved = ent.get("fullPath") or hash_to_name.get(fhash)
        d = json.loads(jp.read_text("utf-8"))
        if "scenes" in d:
            scenarios.append((idx, resolved or fhash[:16], d.get("name"), len(d["scenes"])))
        elif "layers" in d and "width" in d:
            pimgs.append((idx, resolved or fhash[:16], d.get("width"), d.get("height"), len(d["layers"])))
        else:
            other_psb.append((idx, resolved or fhash[:16], list(d.keys())[:6]))
    print(f"=== {label} ===")
    print(f"  Scenarios ({len(scenarios)}):")
    for s in scenarios:
        print("   ", s)
    print(f"  PIMGs ({len(pimgs)}), resolved={sum(1 for x in pimgs if not x[1].endswith(tuple('0123456789abcdef')) or '.' in str(x[1]))}:")
    for p in pimgs[:15]:
        print("   ", p)
    print("  Unresolved PIMG sample:", [p for p in pimgs if "." not in str(p[1])][:15])
    print(f"  Other PSBs ({len(other_psb)}):", other_psb[:10])
