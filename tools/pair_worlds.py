# -*- coding: utf-8 -*-
"""把 Mods/devmode/exports 里的源谱副本与 Worlds 下的三球关卡夹配对（用于批量修正）。

配对依据（两项都满足才认）：
  1) 源谱副本的写入时间早于关卡夹 main.adofai 的写入时间，且相差在 180 秒内（同一次换算会话）；
  2) 两边的 angleData 格数相同（换算不改格数）。
"""
import json
import os
import time

EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def tiles(p):
    try:
        return len(load(p).get("angleData") or [])
    except Exception:
        return -1


def frac_reps(p):
    try:
        d = load(p)
    except Exception:
        return -1
    return sum(1 for a in d["actions"] if a.get("eventType") == "RepeatEvents"
               and isinstance(a.get("repetitions"), float)
               and abs(a["repetitions"] - round(a["repetitions"])) > 1e-9)


orig = []
for name in os.listdir(EXPORTS):
    if name.startswith("planets_original_") and name.endswith(".adofai"):
        p = os.path.join(EXPORTS, name)
        orig.append((os.path.getmtime(p), name, p))
orig.sort()
print("exports 里的源谱副本：")
for mt, name, p in orig:
    print("   %s  %s  格数=%d" % (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mt)), name, tiles(p)))

print()
print("Worlds 下各关卡夹：")
for wname in sorted(os.listdir(WORLDS)):
    wdir = os.path.join(WORLDS, wname)
    main = os.path.join(wdir, "main.adofai")
    if not os.path.isdir(wdir) or not os.path.isfile(main):
        continue
    mt = os.path.getmtime(main)
    t = tiles(main)
    fr = frac_reps(main)
    cands = [o for o in orig if 0 <= mt - o[0] <= 180 and tiles(o[2]) == t]
    print("   %-34s main=%s 格数=%-5d 小数reps=%-4d 候选源谱=%s"
          % (wname, time.strftime("%m-%d %H:%M:%S", time.localtime(mt)), t, fr,
             [c[1] for c in cands] or "无"))
