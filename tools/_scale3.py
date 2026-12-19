# -*- coding: utf-8 -*-
import os, json
from collections import Counter

L = []
def add(s=""):
    L.append(str(s))

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
G = r"D:\steam\steamapps\common\A Dance of Fire and Ice"

def load(p):
    return json.load(open(p, encoding="utf-8"))

def brief(p, tag):
    if not os.path.exists(p):
        add("  %-40s NOT FOUND" % tag); return None
    j = load(p)
    st = j.get("settings", {}) or {}
    add("  %-40s size=%-8d floors=%-5d decs=%-5d acts=%-5d tileShape=%s zoom=%s song=%s" % (
        tag, os.path.getsize(p), len(j.get("angleData") or []), len(j.get("decorations") or []),
        len(j.get("actions") or []), st.get("tileShape"), st.get("zoom"), (st.get("song") or "")[:34]))
    return j

add("=== 候选源/成品 一览 ===")
cands = [
    (os.path.join(EX, "planets_original_20260924_224106_753.adofai"), "EXPORT 22:41:06 (源快照)"),
    (os.path.join(EX, "planets_original_20260924_223948_145.adofai"), "EXPORT 22:39:48"),
    (os.path.join(EX, "planets_original_20260924_220155_179.adofai"), "EXPORT 22:01:55"),
    (os.path.join(EX, "planets_original_20260924_191626_848.adofai"), "EXPORT 19:16:26"),
    (os.path.join(W, "CI-X_三球", "main.adofai"), "PROD CI-X_三球"),
    (os.path.join(W, "CI-X_三球_三球", "main.adofai"), "PROD CI-X_三球_三球"),
    (os.path.join(G, "CI-X"), "GAMEROOT CI-X"),
    (os.path.join(W, "CETX-X_三球", "main.adofai"), "PROD CETX-X_三球"),
]
js = {}
for p, tag in cands:
    js[tag] = brief(p, tag)

def ad(j):
    out = []
    for v in (j.get("angleData") or []):
        try:
            out.append(round(float(v), 4))
        except Exception:
            out.append(None)
    return out

src = js.get("EXPORT 22:41:06 (源快照)")
prod = js.get("PROD CI-X_三球")
if src and prod:
    a, b = ad(src), ad(prod)
    add("")
    add("=== 22:41 源快照 vs 成品 CI-X_三球 ===")
    add("  floors: %d vs %d" % (len(a), len(b)))
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        add("  angleData 不同格数 = %d" % len(diff))
        for i in diff[:10]:
            add("     floor %4d: 源 %s  成品 %s" % (i, a[i], b[i]))
    # 事件级差异
    sa = Counter()
    sb = Counter()
    for x in (src.get("actions") or []):
        sa[x.get("eventType")] += 1
    for x in (prod.get("actions") or []):
        sb[x.get("eventType")] += 1
    add("  actions 差异（成品 - 源）：")
    for k in sorted(set(sa) | set(sb)):
        if sa.get(k, 0) != sb.get(k, 0):
            add("     %-24s %d -> %d" % (k, sa.get(k, 0), sb.get(k, 0)))
    add("  decorations 是否逐项相同: %s" % (json.dumps(src.get("decorations"), sort_keys=True) == json.dumps(prod.get("decorations"), sort_keys=True)))
    add("  settings 是否相同: %s" % (json.dumps(src.get("settings"), sort_keys=True) == json.dumps(prod.get("settings"), sort_keys=True)))

    # MultiPlanet / ScalePlanets 事件
    add("")
    add("  --- 关键事件（源快照）---")
    for x in (src.get("actions") or []):
        if x.get("eventType") in ("MultiPlanet", "ScalePlanets", "SetSpeed", "SetPlanetRotation"):
            add("    floor %-5s %-18s %s" % (x.get("floor"), x.get("eventType"),
                json.dumps({k: v for k, v in x.items() if k not in ("eventType", "floor")}, ensure_ascii=False)))

# 源里的 MC 事件（MoveCamera）对比：源快照 vs 成品
if src and prod:
    add("")
    add("  --- MoveCamera 头 6 条（源快照）---")
    n = 0
    for x in (src.get("actions") or []):
        if x.get("eventType") == "MoveCamera" and n < 6:
            add("    floor %-5s %s" % (x.get("floor"), json.dumps({k: v for k, v in x.items() if k not in ("eventType", "floor")}, ensure_ascii=False)))
            n += 1
    add("  --- MoveCamera 头 6 条（成品）---")
    n = 0
    for x in (prod.get("actions") or []):
        if x.get("eventType") == "MoveCamera" and n < 6:
            add("    floor %-5s %s" % (x.get("floor"), json.dumps({k: v for k, v in x.items() if k not in ("eventType", "floor")}, ensure_ascii=False)))
            n += 1

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_scale3.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
