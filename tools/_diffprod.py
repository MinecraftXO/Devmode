# -*- coding: utf-8 -*-
"""逐格对比：源谱 / 09-23 01:35 旧成品(节奏正确) / 09-24 22:01 v2.49.5 成品"""
import os, sys, json, codecs
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _clock import simulate

OUT = []
def add(s=""): OUT.append(str(s))

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
SRC = os.path.join(EX, "planets_original_20260924_220155_179.adofai")
GOOD = os.path.join(W, "main.adofai.bak_20260923_014447")
NEW = os.path.join(W, "main.adofai")

def L(p):
    with codecs.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)

src, good, new = L(SRC), L(GOOD), L(NEW)
sa = [float(v) for v in src["angleData"]]
ga = [float(v) for v in good["angleData"]]
na = [float(v) for v in new["angleData"]]
add("格数: src=%d good=%d new=%d" % (len(sa), len(ga), len(na)))

for tag, lv in (("src(2球)", src), ("good 0135(3球)", good), ("new 2201(3球)", new)):
    r = simulate(lv, 2 if "src" in tag else 3, None)
    add("%-16s 拍=%9.3f 时长=%8.3f s ta=%3d" % (tag, r["beats"], r["time"], r["turnarounds"]))

add("")
add("=== 角度直方图对比（前 12）===")
for tag, arr in (("src", sa), ("good0135", ga), ("new2201", na)):
    c = Counter(round(v, 3) for v in arr if v != 999.0)
    add(" %-9s : %s" % (tag, ", ".join("%g:x%d" % (k, v) for k, v in sorted(c.items(), key=lambda kv: -kv[1])[:12])))

add("")
add("=== good 与 new 的逐格差异 ===")
diff = []
for i in range(min(len(ga), len(na))):
    if abs(ga[i] - na[i]) > 1e-6:
        diff.append((i, sa[i], ga[i], na[i]))
add("  不同格数 = %d / %d" % (len(diff), len(ga)))
c = Counter()
for i, s, g, n in diff:
    c[(s, g, n)] += 1
add("  模式统计 (src角度 -> good -> new) :")
for (s, g, n), k in sorted(c.items(), key=lambda kv: -kv[1]):
    add("     src=%8.3f -> good=%8.3f -> new=%8.3f   x%d" % (s, g, n, k))

add("")
add("=== good 成品 是否等于 src*2/3 ? / 是否等于 snap(src*2/3+60) ? ===")
c2 = Counter()
for i in range(len(ga)):
    if ga[i] == 999.0:
        continue
    s = sa[i]
    base = s * (2.0 / 3.0) % 360.0
    off = (ga[i] - base) % 360.0
    c2[round(off, 3)] += 1
add("  good - src*2/3 (模360) 的分布: %s" % ", ".join("%g:x%d" % (k, v) for k, v in sorted(c2.items(), key=lambda kv: -kv[1])[:10]))

c3 = Counter()
for i in range(len(na)):
    if na[i] == 999.0:
        continue
    s = sa[i]
    base = s * (2.0 / 3.0) % 360.0
    off = (na[i] - base) % 360.0
    c3[round(off, 3)] += 1
add("  new  - src*2/3 (模360) 的分布: %s" % ", ".join("%g:x%d" % (k, v) for k, v in sorted(c3.items(), key=lambda kv: -kv[1])[:10]))

add("")
add("=== 只看 good 成品的角度是否都在 30 度网格上 ===")
offgrid = sum(1 for v in ga if v != 999.0 and abs((v / 30.0) - round(v / 30.0)) > 1e-6)
add("  good 非网格格数 = %d" % offgrid)
offgrid2 = sum(1 for v in na if v != 999.0 and abs((v / 30.0) - round(v / 30.0)) > 1e-6)
add("  new  非网格格数 = %d" % offgrid2)

with open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_diffprod.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("ok")
