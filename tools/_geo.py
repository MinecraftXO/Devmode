# -*- coding: utf-8 -*-
# 逐格重放游戏的位置模型：pos[0]=(0,0)，dir_j = 90 - angle_j（999=中旋 → 沿用上一格的 entryangle），
# 步长恒为 1 格。检查「源谱 vs 成品」的足迹、重合格、缠绕 —— 这决定装饰（绝对尺寸）与轨道的比例。
import os, json, math
from collections import Counter

L = []
def add(s=""):
    L.append(str(s))

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"

def load(p):
    return json.load(open(p, encoding="utf-8"))

def walk(j):
    ad = j.get("angleData") or []
    pts = [(0.0, 0.0)]
    entry = 0.0
    dirs = []
    for v in ad:
        try:
            a = float(v)
        except Exception:
            a = 0.0
        if a >= 999:
            d = entry  # 中旋：沿用上一格的 entryangle
        else:
            d = 90.0 - a
        rad = math.radians(d)
        pts.append((pts[-1][0] + math.cos(rad), pts[-1][1] + math.sin(rad)))
        entry = d + 180.0
        dirs.append(d)
    return pts

def stats(pts, tag):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    w = max(xs) - min(xs); h = max(ys) - min(ys)
    keys = Counter((round(x, 3), round(y, 3)) for x, y in pts)
    dup = sum(n - 1 for n in keys.values() if n > 1)
    # 近距缠绕：除相邻格以外，距离 < 0.6 格的格对
    n = len(pts)
    close = 0
    grid = {}
    for i, (x, y) in enumerate(pts):
        grid.setdefault((int(math.floor(x)), int(math.floor(y))), []).append(i)
    for i in range(n):
        x, y = pts[i]
        gx, gy = int(math.floor(x)), int(math.floor(y))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for k in grid.get((gx + dx, gy + dy), []):
                    if k == i:
                        continue
                    d2 = (pts[k][0] - x) ** 2 + (pts[k][1] - y) ** 2
                    if d2 < 0.36:
                        close += 1
    add("  %-30s 格数=%-5d 足迹 %6.2f x %6.2f  (x[%8.2f,%8.2f] y[%8.2f,%8.2f])  完全重合格=%d  近距(≤0.6格)格对=%d  终点=(%.2f,%.2f)" %
        (tag, n, w, h, min(xs), max(xs), min(ys), max(ys), dup, close // 2, pts[-1][0], pts[-1][1]))
    return w, h

add("=== 轨道足迹对比（游戏位置模型：单位步长 + 方向 90-angle）===")
pairs = [
    (os.path.join(EX, "planets_original_20260924_224106_753.adofai"), "CI-X 源(2球, 773KB)"),
    (os.path.join(W, "CI-X_三球", "main.adofai"), "CI-X 成品(3球)"),
    (os.path.join(W, "CI-X_三球_三球", "main.adofai"), "CI-X 成品_三球(3球)"),
    (os.path.join(W, "CETX-X_三球", "main.adofai"), "CETX-X 成品(3球)"),
    (os.path.join(EX, "planets_original_20260924_223948_145.adofai"), "CETX-X 源(2球, 525KB)"),
]
res = {}
for p, tag in pairs:
    if not os.path.exists(p):
        add("  %-30s NOT FOUND" % tag); continue
    j = load(p)
    pts = walk(j)
    res[tag] = stats(pts, tag)

add("")
add("=== 转角分布（相邻方向之差，模 360）===")
for p, tag in pairs:
    if not os.path.exists(p):
        continue
    j = load(p)
    ad = [float(v) if float(v) < 999 else None for v in (j.get("angleData") or [])]
    turns = Counter()
    prev = None
    for a in ad:
        if a is None:
            prev = None
            continue
        if prev is not None:
            turns[round((prev - a) % 360.0, 3)] += 1
        prev = a
    add("  %-30s %s" % (tag, ", ".join("%g°x%d" % (k, n) for k, n in sorted(turns.items(), key=lambda kv: -kv[1])[:10])))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_geo.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
