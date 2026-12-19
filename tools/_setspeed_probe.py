import json, os

paths = [
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai",
    r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_225456_884.adofai",
]
for p in paths:
    if not os.path.exists(p):
        print("MISSING", p); continue
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    acts = d.get("actions", [])
    print("===", os.path.basename(p), "actions:", len(acts))
    print("    settings.bpm:", (d.get("settings") or {}).get("bpm"))
    print("    settings keys:", sorted((d.get("settings") or {}).keys())[:20])
    ss = [a for a in acts if isinstance(a, dict) and a.get("eventType") == "SetSpeed"]
    print("    SetSpeed count:", len(ss))
    for a in ss[:12]:
        print("      ", json.dumps(a, ensure_ascii=False))
    mp = [a for a in acts if isinstance(a, dict) and a.get("eventType") == "MultiPlanet"]
    print("    MultiPlanet count:", len(mp))
    for a in mp[:6]:
        print("      ", json.dumps(a, ensure_ascii=False))
