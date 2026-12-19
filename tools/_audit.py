# -*- coding: utf-8 -*-
"""逐格审计：源谱 vs 2.49.5 成品，并现算「若用旧规则会得到什么」。"""
import os, math, json, sys, glob, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _clock import load, simulate, getmod, build

OUT = []
def add(s=""): OUT.append(str(s))

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
SRC = os.path.join(EX, "planets_original_20260924_220155_179.adofai")
PROD = os.path.join(W, "main.adofai")

src = load(SRC)
prod = load(PROD)
sa = [float(v) for v in src["angleData"]]
pa = [float(v) for v in prod["angleData"]]
n = len(sa)

add("源谱格=%d  成品格=%d" % (n, len(pa)))
rs = simulate(src, 2, None)
rp = simulate(prod, 3, None)
add("源谱(2球):   拍=%.3f  时长=%.3f s  turnaround=%d" % (rs["beats"], rs["time"], rs["turnarounds"]))
add("成品(3球):   拍=%.3f  时长=%.3f s  turnaround=%d   <- v2.49.5 已部署产物" % (rp["beats"], rp["time"], rp["turnarounds"]))
add("差异:        %+.3f s (%+.2f%%)" % (rp["time"] - rs["time"], (rp["time"] / rs["time"] - 1) * 100))

add("")
add("=== 成品角度直方图 (top 15) ===")
from collections import Counter
c = Counter(round(v, 4) for v in pa if v != 999.0)
for k, kk in sorted(c.items(), key=lambda kv: -kv[1])[:15]:
    add("   %8.3f  x%d" % (k, kk))

# ---- 逐格：从源谱现算 nosnap / 旧规则 / 新规则，和成品比 ----
LAT = 30.0
INV = 60.0
add("")
add("=== 逐格审计（源角 -> 不吸附 -> 三种吸附, 与成品实际值对比）===")
stat = Counter()
diff_old_new = 0
mismatch_real = 0
examples = []
for i in range(n):
    a = sa[i]
    if a == 999.0:
        stat["midspin"] += 1
        if pa[i] != 999.0:
            stat["midspin_mismatch"] += 1
        continue
    nosnap = getmod(a * (2.0 / 3.0) + 60.0, 360.0)
    def snap_even(d):
        k = round(d / LAT)  # banker's
        return getmod(k * LAT, 360.0)
    def snap_away(d):
        r = d / LAT
        k = math.floor(r + 0.5)
        return getmod(k * LAT, 360.0)
    so = snap_even(nosnap)
    sn = snap_away(nosnap)
    if abs(so - sn) > 1e-6:
        diff_old_new += 1
    pv = pa[i]
    if abs(so - pv) < 1e-6: stat["match_old"] += 1
    elif abs(sn - pv) < 1e-6: stat["match_new"] += 1
    elif abs(getmod(nosnap, 360.0) - pv) < 1e-6: stat["match_nosnap"] += 1
    else:
        mismatch_real += 1
        stat["match_neither"] += 1
        if len(examples) < 12:
            examples.append("    src=%8.3f nosnap=%8.3f old=%8.3f new=%8.3f prod=%8.3f" % (a, nosnap, so, sn, pv))
add("  旧规则==新规则的格数(不涉及中点) : %d" % (n - diff_old_new))
add("  旧规则!=新规则的格数(中点被改)   : %d   <<< 这是 2.49.5 相较 2.49.4 的实际改动面" % diff_old_new)
for k in ("match_old", "match_new", "match_nosnap", "match_neither", "midspin", "midspin_mismatch"):
    add("  %-18s : %d" % (k, stat[k]))
add("  与成品对不上的格(可能被 Hold/区间改写或事件影响): %d" % mismatch_real)
for e in examples:
    add(e)

# ---- 现算三种规则的总时长 ----
add("")
add("=== 从源谱现算 3 球结果的总时长（同一输入，只换吸附规则）===")
for tag, s in (("不吸附(理想时长)", None), ("v2.49.4 旧规则 even", 'even'),
               ("v2.49.5 新规则 away", 'away'), ("even+避退化角 guard", 'guard')):
    r = simulate(src, 3, s)
    add("  %-22s 拍=%9.3f 时长=%8.3f s turnaround=%4d 吸附=%4d guard=%4d" %
        (tag, r["beats"], r["time"], r["turnarounds"], r["snapped"], r["guard"]))

# ---- 用成品自身角度清单，分别替换成 旧/新/不吸附 后计时 ----
add("")
add("=== 直接改写成品的角度清单后计时（保留成品的 bpm/事件，只换成对应的吸附值）===")
def rewrite(rule):
    out = []
    for i in range(n):
        a = sa[i]
        if a == 999.0 or i >= len(pa):
            out.append(pa[i] if i < len(pa) else a)
            continue
        nosnap = getmod(a * (2.0 / 3.0) + 60.0, 360.0)
        if rule is None:
            out.append(nosnap)
        else:
            r0 = nosnap / LAT
            k = round(r0) if rule == 'even' else math.floor(r0 + 0.5)
            out.append(getmod(k * LAT, 360.0))
    return out
for tag, rule in (("旧规则 even", 'even'), ("新规则 away", 'away'), ("不吸附", None)):
    lv = dict(prod)
    lv["angleData"] = rewrite(rule)
    r = simulate(lv, 3, None)
    add("  %-14s 拍=%9.3f 时长=%8.3f s turnaround=%3d" % (tag, r["beats"], r["time"], r["turnarounds"]))

# ---- 旧成品 bak 的历史 ----
add("")
add("=== 历史成品（bak）时长对比 ===")
for f in sorted(glob.glob(os.path.join(W, "main.adofai*"))):
    try:
        L2 = load(f)
        r = simulate(L2, 3, None)
        add("  %-46s %s 格=%4d 拍=%9.3f 时长=%8.3f s ta=%3d" %
            (os.path.basename(f), time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(f))),
             r["n"], r["beats"], r["time"], r["turnarounds"]))
    except Exception as e:
        add("  %-46s ERR %s" % (os.path.basename(f), e))

with open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_audit.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("ok")
