# -*- coding: utf-8 -*-
"""SetSpeed + bpm comparison, source vs product."""
import json

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
MOD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


for path, label in ((SRC, "SOURCE"), (MOD, "PRODUCT")):
    d = load(path)
    s = d.get("settings", {})
    print("=" * 74)
    print(label)
    print("  settings bpm      :", s.get("bpm"), " offset:", s.get("offset"))
    for k in ("song", "artist"):
        print("  %-18s: %s" % (k, s.get(k)))
    ss = [a for a in d["actions"] if a.get("eventType") == "SetSpeed"]
    print("  SetSpeed count    :", len(ss))
    for a in sorted(ss, key=lambda x: x["floor"])[:20]:
        print("     floor=%-5s speedType=%-12s bpmMultiplier=%-10s beatsPerMinute=%s"
              % (a["floor"], a.get("speedType"), a.get("bpmMultiplier"), a.get("beatsPerMinute")))
    mp = [a for a in d["actions"] if a.get("eventType") == "MultiPlanet"]
    print("  MultiPlanet       :", mp)
    # event types that could be scaled-time carriers
    print("  MoveCamera durs   :", sorted({a.get("duration") for a in d["actions"] if a.get("eventType") == "MoveCamera"})[:12])
