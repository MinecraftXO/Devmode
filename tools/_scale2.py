# -*- coding: utf-8 -*-
import os, json, time, math
from collections import Counter

L = []
def add(s=""):
    L.append(str(s))

def load(p):
    return json.load(open(p, encoding="utf-8"))

def angle_hist(j, tag):
    ad = j.get("angleData") or []
    c = Counter()
    mid = 0
    for v in ad:
        if isinstance(v, str) and v.strip() == "NaN":
            mid += 1
            continue
        try:
            f = float(v)
        except Exception:
            mid += 1
            continue
        if f >= 999:
            mid += 1
        else:
            c[round(f, 4)] += 1
    add("  [%s] angleData=%d  midspin=%d  distinct=%d" % (tag, len(ad), mid, len(c)))
    add("     top 16: " + ", ".join("%g x%d" % (k, n) for k, n in sorted(c.items(), key=lambda kv: -kv[1])[:16]))

def positions(ad):
    """按 ADOFAI 常规：angleData[i] 是第 i 格「入边方向」的补角；位置按 unit step 累加。"""
    # 游戏里的约定：angle 字段 = 90 - 出边方向? 这里用两种口径都算，看哪种给出「源/成品同形状」
    pass

def brute_positions(ad, mode):
    """两种累加口径，返回坐标列表"""
    pos = [(0.0, 0.0)]
    ang = 0.0
    pts = []
    for v in ad:
        try:
            a = float(v)
        except Exception:
            a = 0.0
        if a >= 999:
            a = 0.0
        if mode == 0:
            d = a  # 直接当方向
        else:
            d = 90.0 - a  # 补角口径
        rad = math.radians(d)
        x = pos[-1][0] + math.cos(rad)
        y = pos[-1][1] + math.sin(rad)
        pos.append((x, y))
    return pos

def bbox(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return (min(xs), max(xs), min(ys), max(ys))

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
G = r"D:\steam\steamapps\common\A Dance of Fire and Ice"

targets = [
    (os.path.join(G, "CI-X"), "SRC official bare CI-X"),
    (os.path.join(W, "CI-X_三球", "main.adofai"), "PROD CI-X_三球"),
    (os.path.join(W, "CI-X_三球_三球", "main.adofai"), "PROD CI-X_三球_三球"),
    (os.path.join(W, "CETX-X_三球", "main.adofai"), "PROD CETX-X_三球"),
]
js = {}
add("=== angle histograms ===")
for p, tag in targets:
    if not os.path.exists(p):
        add("  %s NOT FOUND" % tag); continue
    j = load(p); js[tag] = j
    angle_hist(j, tag)

add("")
add("=== path bbox (mode0: 方向=angle 原值 / mode1: 方向=90-angle) ===")
for p, tag in targets:
    if tag not in js: continue
    ad = js[tag].get("angleData") or []
    for m in (0, 1):
        pts = brute_positions(ad, m)
        b = bbox(pts)
        add("  %-24s mode%d  x[%9.2f,%9.2f] y[%9.2f,%9.2f]  end=(%.2f,%.2f)" %
            (tag, m, b[0], b[1], b[2], b[3], pts[-1][0], pts[-1][1]))

add("")
add("=== 逐格角度对比：源 vs 成品 ===")
gd = (js.get("SRC official bare CI-X") or {}).get("angleData") or []
pd = (js.get("PROD CI-X_三球") or {}).get("angleData") or []
if gd and pd and len(gd) == len(pd):
    diff = 0
    samples = []
    for i, (a, b) in enumerate(zip(gd, pd)):
        try:
            fa = float(a); fb = float(b)
        except Exception:
            continue
        pred = (fa * 2.0 / 3.0 + 60.0) % 360.0
        if abs((fb - pred + 180.0) % 360.0 - 180.0) > 1e-3:
            diff += 1
            if len(samples) < 12:
                samples.append((i, fa, fb, pred))
    add("  格数=%d  与「x*2/3+60」不符的格数=%d" % (len(gd), diff))
    for s in samples:
        add("    floor %4d: 源 %8.3f  成品 %8.3f  预期 %8.3f" % s)

# 资产定位
add("")
add("=== 找官谱素材夹（Documents 下含 REINCARNATION / CI 的目录）===")
D = r"C:\Users\miden\Documents"
for dp, dn, fn in os.walk(D):
    if dp.count(os.sep) - D.count(os.sep) > 4:
        dn[:] = []
        continue
    base = os.path.basename(dp).lower()
    if "reincarnation" in base or base in ("ci-x", "ci-tx"):
        add("  DIR %s (%d files)" % (dp, len(fn)))

add("")
add("=== 成品夹 CI-X_三球 内容（按大小）===")
p = os.path.join(W, "CI-X_三球")
fs = []
for f in os.listdir(p):
    fp = os.path.join(p, f)
    if os.path.isfile(fp):
        fs.append((os.path.getsize(fp), f))
fs.sort(reverse=True)
add("  total=%d" % len(fs))
for sz, f in fs[:40]:
    add("   %9d  %s" % (sz, f))
add("  --- 最小的 15 个 ---")
for sz, f in fs[-15:]:
    add("   %9d  %s" % (sz, f))

# 装饰引用到的贴图
add("")
add("=== 成品装饰引用到的贴图名 ===")
prod = js.get("PROD CI-X_三球") or {}
names = Counter()
for dec in (prod.get("decorations") or []):
    if isinstance(dec, dict):
        names[dec.get("decorationImage") or "?"] += 1
for k, n in sorted(names.items(), key=lambda kv: -kv[1]):
    exists = os.path.exists(os.path.join(p, k)) if k and k != "?" else False
    add("   %-40s x%-4d inFolder=%s" % (k, n, exists))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_scale2.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
