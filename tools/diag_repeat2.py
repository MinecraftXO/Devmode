# -*- coding: utf-8 -*-
"""Properly expand RepeatEvents and count how many Twirl instances really exist."""
import json
import sys

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
MOD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def report(path, label, limit=25):
    d = load(path)
    acts = d["actions"]
    ad = d.get("angleData") or []
    twirl_explicit = sorted({a["floor"] for a in acts if a.get("eventType") == "Twirl"})
    reps = [a for a in acts if a.get("eventType") == "RepeatEvents"]

    # expand: events inside [f, f+fc] get copied to tile+interval*k for k=1..reps
    expanded = set(twirl_explicit)
    covered = []
    for a in reps:
        f = a["floor"]
        fc = a.get("floorCount", 1)
        iv = a.get("interval", 0)
        r = a.get("repetitions", 0)
        rt = a.get("repeatType", "Repeat")
        inside = [t for t in twirl_explicit if f <= t <= f + fc]
        if not inside:
            continue
        try:
            ri = int(round(float(r)))
        except Exception:
            ri = 0
        covered.append((f, fc, iv, r, rt, inside, ri))
        try:
            ivi = int(round(float(iv)))
        except Exception:
            ivi = 0
        for k in range(1, ri + 1):
            for t in inside:
                expanded.add(t + ivi * k)

    print("=" * 74)
    print("%s  angleData=%d  actions=%d" % (label, len(ad), len(acts)))
    print("  explicit Twirl       : %d  floors=%s" % (len(twirl_explicit), twirl_explicit[:limit]))
    print("  RepeatEvents total   : %d" % len(reps))
    print("  repeats covering Twirl: %d" % len(covered))
    for c in covered:
        print("    floor=%-5s floorCount=%-3s interval=%-4s reps=%-8s type=%-6s twirls_in_range=%s"
              % (c[0], c[1], c[2], c[3], c[4], c[5]))
    print("  >> TOTAL Twirl instances after expansion: %d" % len(expanded))
    return len(twirl_explicit), len(expanded), covered


a = report(SRC, "SOURCE")
b = report(MOD, "PRODUCT")
print()
print("delta explicit  = %+d" % (b[0] - a[0]))
print("delta expanded  = %+d" % (b[1] - a[1]))
