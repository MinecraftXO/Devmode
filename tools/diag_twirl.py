# -*- coding: utf-8 -*-
"""Compare twirl / rotation events between a source level and its converted product.

Usage:
  python tools/diag_twirl.py <source.adofai> <product.adofai>
"""
import json
import sys
import collections


def load(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def summarize(label, path):
    data = load(path)
    print("=" * 70)
    print("FILE  :", label)
    print("PATH  :", path)
    print("KEYS  :", sorted(data.keys()))
    actions = data.get("actions", [])
    decorations = data.get("decorations", [])
    angle = data.get("angleData", [])
    print("actions      :", len(actions))
    print("decorations  :", len(decorations))
    print("angleData    :", len(angle))

    hist = collections.Counter()
    for a in actions:
        hist[a.get("eventType", "?")] += 1
    print("-- event histogram (desc) --")
    for name, count in hist.most_common():
        print("   %-22s %d" % (name, count))

    # Twirl specifics
    twirls = [a for a in actions if a.get("eventType") == "Twirl"]
    print("-- Twirl (%d) --" % len(twirls))
    for a in twirls[:60]:
        print("   floor=%-6s clockwise=%s" % (a.get("floor"), a.get("clockwise")))

    # any event carrying a 'rotation' key
    print("-- events whose data has 'rotation' --")
    rot = [a for a in actions if "rotation" in a]
    print("   count:", len(rot))
    rc = collections.Counter(a.get("eventType") for a in rot)
    for name, count in rc.most_common():
        print("   %-22s %d" % (name, count))

    # SetPlanetRotation / MultiPlanet / ScalePlanets
    for et in ("SetPlanetRotation", "MultiPlanet", "ScalePlanets"):
        items = [a for a in actions if a.get("eventType") == et]
        if items:
            print("-- %s (%d) --" % (et, len(items)))
            for a in items[:40]:
                extra = {k: v for k, v in a.items() if k not in ("floor", "eventType")}
                print("   floor=%-6s %s" % (a.get("floor"), extra))

    return data


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    summarize("SOURCE", sys.argv[1])
    summarize("PRODUCT", sys.argv[2])
    return 0


if __name__ == "__main__":
    sys.exit(main())
