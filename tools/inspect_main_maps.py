import json
import pathlib

root = pathlib.Path(r"E:\Antigravity\cafestella-rw5")
nm = json.loads((root / "reports/stop0/name-map.json").read_text("utf-8"))
targets = {
    "cglist_allage_override.csv",
    "imagenamemap.txt",
    "envinit.tjs",
    "imagedressmap.txt",
    "imagemulti.txt",
    "imagepropmap.txt",
    "imageevalmap.csv",
}
for e in nm["archives"]["main.xp3"]:
    fp = e.get("fullPath")
    if fp in targets:
        p = next((root / "probe/main_decoded").glob(f"main.xp3__{e['index']:03d}__*"))
        lines = p.read_text("utf-8", errors="replace").splitlines()
        print(f"=== {fp} ({p.name}, lines={len(lines)}) ===")
        hits = [l for l in lines if any(k in l.lower() for k in ["602", "sd201", "censored", "altstorage", "bar1"])]
        for h in hits[:30]:
            print(" ", h)
        if not hits and len(lines) <= 40:
            for h in lines:
                print(" ", h)
        elif not hits:
            for h in lines[:12]:
                print(" ", h)
