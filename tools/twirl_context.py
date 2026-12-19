# -*- coding: utf-8 -*-
"""For each Twirl floor, show the surrounding angleData and the local turn, in two levels."""
import json
import sys

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
MOD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def norm(x):
    d = x % 360.0
    return round(d, 2)


def report(path, label):
    d = load(path)
    a = [float(x) for x in d["angleData"]]
    tw = sorted(x["floor"] for x in d["actions"] if x.get("eventType") == "Twirl")
    print("=" * 60)
    print(label, path)
    print("twirls:", len(tw))
    for f in tw:
        if f == 0:
            print("  f=%-4d (floor 0)" % f)
            continue
        t_here = norm(a[f] - a[f - 1])
        t_next = norm(a[f + 1] - a[f]) if f + 1 < len(a) else None
        print("  f=%-4d a[f-1]=%-7s a[f]=%-7s a[f+1]=%-7s  turn_in=%-8s turn_out=%-8s"
              % (f, a[f - 1], a[f], a[f + 1] if f + 1 < len(a) else None, t_here, t_next))


report(SRC, "SOURCE(2ball)")
report(MOD, "PRODUCT(3ball)")
