import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))

for e in nm["archives"]["fgimage.xp3"]:
    fp = e.get("fullPath") or ""
    idx = e["index"]
    if "ナツメb" in fp and fp.endswith(".sinfo"):
        p = next((root / "probe/decoded/text/fgimage").glob(f"{idx:05d}__*.txt"))
        txt = p.read_text("utf-8")
        print("=== ナツメb.sinfo face keys ===")
        print(sorted({l.split("\t")[1] for l in txt.splitlines() if l.startswith("face\t")}))
    if "ナツメa" in fp and fp.endswith(".sinfo"):
        p = next((root / "probe/decoded/text/fgimage").glob(f"{idx:05d}__*.txt"))
        txt = p.read_text("utf-8")
        print("=== ナツメa.sinfo face 56 ===")
        print([l for l in txt.splitlines() if l.startswith("face\t56")])
    if "愛衣の友人a" in fp and fp.endswith(".sinfo"):
        p = next((root / "probe/decoded/text/fgimage").glob(f"{idx:05d}__*.txt"))
        txt = p.read_text("utf-8")
        print("=== 愛衣の友人a.sinfo face 16 ===")
        print([l for l in txt.splitlines() if l.startswith("face\t16")])
    if "愛衣の友人a" in fp and fp.endswith("_0.pbd"):
        p = next((root / "probe/decoded/s0/fgimage").glob(f"{idx:05d}__*.pbd.json"))
        pbd = json.loads(p.read_text("utf-8"))
        print("=== 愛衣の友人a_0 layers matching 15/16 ===")
        for l in pbd:
            if any(k in str(l.get("name", "")) for k in ["15", "16", "笑顔", "冷たい"]):
                print(" ", l.get("layer_id"), l.get("group_layer_id"), repr(l.get("name")))
