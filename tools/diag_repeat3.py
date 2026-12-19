# -*- coding: utf-8 -*-
"""Full comparison of rotation-related events between source and converted product."""
import json
from collections import Counter

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
MOD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


src = load(SRC)
mod = load(MOD)

for label, d in (("SOURCE", src), ("PRODUCT", mod)):
    print("=" * 74)
    print("%s  angleData=%d actions=%d" % (label, len(d.get("angleData") or []), len(d["actions"])))
    hist = Counter(a.get("eventType") for a in d["actions"])
    for t, c in sorted(hist.items(), key=lambda kv: (-kv[1], str(kv[0]))):
        print("   %-24s %d" % (t, c))

print()
print("=" * 74)
print("event type histogram diff (source -> product)")
hs = Counter(a.get("eventType") for a in src["actions"])
hm = Counter(a.get("eventType") for a in mod["actions"])
for t in sorted(set(hs) | set(hm), key=str):
    if hs[t] != hm[t]:
        print("   %-24s %5d -> %-5d  (%+d)" % (t, hs[t], hm[t], hm[t] - hs[t]))

print()
print("=" * 74)
print("rotation-ish events, raw")
for label, d in (("SOURCE", src), ("PRODUCT", mod)):
    for t in ("Twirl", "SetPlanetRotation", "RepeatEvents"):
        ev = [a for a in d["actions"] if a.get("eventType") == t]
        print("%-8s %-18s %d" % (label, t, len(ev)))
    sp = [a for a in d["actions"] if a.get("eventType") == "SetPlanetRotation"]
    if sp:
        print("   SetPlanetRotation detail:", json.dumps(sp[:6], ensure_ascii=False))

print()
print("=" * 74)


def rep_key(a):
    return (a["floor"], a.get("floorCount"), a.get("interval"), a.get("repeatType"))


rs = {}
for a in src["actions"]:
    if a.get("eventType") == "RepeatEvents":
        rs[rep_key(a)] = rs.get(rep_key(a), []) + [a]
rm = {}
for a in mod["actions"]:
    if a.get("eventType") == "RepeatEvents":
        rm[rep_key(a)] = rm.get(rep_key(a), []) + [a]

print("RepeatEvents keys only in SOURCE: %d, only in PRODUCT: %d, both: %d"
      % (len(set(rs) - set(rm)), len(set(rm) - set(rs)), len(set(rs) & set(rm))))
for k in sorted(set(rs) & set(rm)):
    for i, (a, b) in enumerate(zip(rs[k], rm[k])):
        if a.get("repetitions") != b.get("repetitions"):
            print("   floor=%-5s interval=%-5s srcReps=%-8s prodReps=%s"
                  % (k[0], k[2], a.get("repetitions"), b.get("repetitions")))

print()
print("all RepeatEvents key fields identical? ",
      all(
          (a.get("floorCount"), a.get("interval"), a.get("repeatType"))
          == (b.get("floorCount"), b.get("interval"), b.get("repeatType"))
          for k in set(rs) & set(rm) for a, b in zip(rs[k], rm[k])
      ))
