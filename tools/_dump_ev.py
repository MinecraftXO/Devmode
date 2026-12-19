# -*- coding: utf-8 -*-
"""Dump SetSpeed / MoveDecorations / decorations for a source-product pair, verbatim."""
import json, os, sys, collections

EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\AppData\Local\Temp\dump_ev.txt"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def dump(path, tag, L):
    d = load(path)
    acts = [a for a in (d.get("actions") or []) if isinstance(a, dict)]
    L.append("-" * 70)
    L.append("[%s] %s" % (tag, os.path.basename(path)))
    L.append("  decorations block: %d entries" % len((d.get("decorations") or {})))
    ss = [a for a in acts if a.get("eventType") == "SetSpeed"]
    L.append("  SetSpeed x%d :" % len(ss))
    for a in sorted(ss, key=lambda x: x.get("floor", 0)):
        L.append("     floor %-5s %s" % (a.get("floor"), json.dumps(
            {k: v for k, v in a.items() if k not in ("floor", "eventType", "angleOffset")},
            ensure_ascii=False, sort_keys=True)))
    md = [a for a in acts if a.get("eventType") == "MoveDecorations"]
    L.append("  MoveDecorations x%d :" % len(md))
    keys = collections.Counter()
    for a in md:
        for k, v in a.items():
            if k not in ("floor", "eventType"):
                keys[k] += 1
    L.append("     field coverage: " + ", ".join("%s=%d" % kv for kv in keys.most_common()))
    for a in sorted(md, key=lambda x: x.get("floor", 0))[:6]:
        L.append("     floor %-5s %s" % (a.get("floor"), json.dumps(
            {k: v for k, v in a.items() if k not in ("floor", "eventType")},
            ensure_ascii=False, sort_keys=True)[:200]))
    # decorations: which ones the MoveDecorations tags point at
    deco = d.get("decorations") or {}
    tags = collections.Counter(a.get("tag") for a in md)
    missing = [t for t in tags if t and t not in deco]
    L.append("  MoveDecorations tags: %d distinct; tags absent from decorations block: %d %s"
             % (len(tags), len(missing), missing[:8]))
    vis = [a for a in md if "visible" in a]
    L.append("  MoveDecorations that set 'visible': %d ; 'positionOffset': %d ; 'scale': %d ; 'rotationOffset': %d"
             % (len(vis),
                len([a for a in md if "positionOffset" in a]),
                len([a for a in md if "scale" in a]),
                len([a for a in md if "rotationOffset" in a])))


def main():
    L = []
    pairs = [
        ("SOURCE 2-ball", os.path.join(EXPORTS, "planets_original_20260924_195128_003.adofai")),
        ("PRODUCT 3-ball", os.path.join(WORLDS, "CETX-X_三球", "main.adofai")),
        ("PRODUCT 3-ball", os.path.join(WORLDS, "CE-TX Dramatic Entrance!_三球", "main.adofai")),
        ("CONTROL src CI-X", os.path.join(EXPORTS, "planets_original_20260924_191614_055.adofai")),
        ("CONTROL prod CI-X", os.path.join(WORLDS, "CI-X_三球", "main.adofai")),
    ]
    for tag, p in pairs:
        if os.path.exists(p):
            dump(p, tag, L)
        else:
            L.append("MISSING %s" % p)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("wrote", OUT, len(L))


if __name__ == "__main__":
    main()
