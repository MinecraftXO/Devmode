# -*- coding: utf-8 -*-
"""Per-floor beat length (angle-proportional) around the twirl blocks, source vs product."""
import json

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
MOD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"

# twirl blocks that cover a Twirl (floor, floorCount) from the source
BLOCKS = [(24, 1), (43, 1), (61, 1), (132, 1), (175, 1), (431, 1), (481, 1)]


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def turns(d):
    ad = d["angleData"]
    out = []
    prev = None
    for i, a in enumerate(ad):
        if a == 999:
            out.append(None)
            continue
        if prev is None:
            out.append(None)
        else:
            t = (a - prev) % 360
            if t > 180:
                t -= 360
            out.append(t)
        prev = a
    return out


for path, label in ((SRC, "SOURCE"), (MOD, "PRODUCT")):
    d = load(path)
    t = turns(d)
    print("=" * 74)
    print(label)
    for f, fc in BLOCKS:
        lo = max(0, f - 2)
        hi = min(len(t) - 1, f + 8)
        seg = []
        for i in range(lo, hi + 1):
            dd = t[i]
            seg.append("%d:%s" % (i, "-" if dd is None else "%g" % dd))
        print("  block floor=%-4s covers [%s,%s]  turns -> %s" % (f, f, f + fc, " ".join(seg)))
