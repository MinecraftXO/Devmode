# -*- coding: utf-8 -*-
"""Diff source vs converted main vs editor-written backup: Twirl floors + RepeatEvents repetitions."""
import json

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
MAIN = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"
BAK = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\backup.adofai"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def info(path, label):
    d = load(path)
    acts = d["actions"]
    tw = sorted(a["floor"] for a in acts if a.get("eventType") == "Twirl")
    rep = [a for a in acts if a.get("eventType") == "RepeatEvents"]
    print("=" * 74)
    print(label)
    print("  actions=%d twirls(%d)=%s" % (len(acts), len(tw), tw))
    print("  非整数 repetitions:", sum(1 for a in rep if isinstance(a.get("repetitions"), float)
                                    and abs(a["repetitions"] - round(a["repetitions"])) > 1e-9))
    return d, tw, rep


ds, tws, reps = info(SRC, "SOURCE")
dm, twm, repm = info(MAIN, "MAIN (mod product)")
db, twb, repb = info(BAK, "BACKUP (editor save)")


def key(a):
    return (a["floor"], a.get("floorCount"), a.get("interval"), a.get("repeatType"))


def map_by_key(rep):
    out = {}
    for a in rep:
        out.setdefault(key(a), []).append(a)
    return out


print()
print("=" * 74)
print("Twirl floors:  main-only = %s ; backup-only = %s" % (sorted(set(twm) - set(twb)), sorted(set(twb) - set(twm))))
ms, mb = map_by_key(repm), map_by_key(repb)
ks, kb = map_by_key(reps), map_by_key(repb)
print("RepeatEvents key sets: source==backup? %s (source %d keys, backup %d keys)"
      % (set(ks) == set(kb), len(ks), len(kb)))
print()
print("repetitions per block:  source -> main -> backup")
for k in sorted(set(ks) | set(kb) | set(ms) | set(mb)):
    sv = [a.get("repetitions") for a in ks.get(k, [])]
    mv = [a.get("repetitions") for a in ms.get(k, [])]
    bv = [a.get("repetitions") for a in mb.get(k, [])]
    if sv != bv or sv != mv:
        print("   floor=%-5s iv=%-9s type=%-6s src=%-10s main=%-24s bak=%s" % (k[0], k[2], k[3], sv, mv, bv))
print()
# how many blocks changed between main and backup
chg = sum(1 for k in set(ms) & set(mb)
          for a, b in zip(ms[k], mb[k]) if a.get("repetitions") != b.get("repetitions"))
print("blocks whose repetitions differ main->backup:", chg)
