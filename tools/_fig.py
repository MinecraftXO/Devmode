# -*- coding: utf-8 -*-
"""探测「轨道构成规律图形（雪花）」的谱面：
   判据 = 轨道点集绕质心有 k 重旋转对称（k>=3，覆盖率 >= 0.9），且轨道大致闭合。
   走格口径与 tools/untangle.py 的 walk() 完全一致。
"""
import os, re, glob, math, time, collections, json

MIDSPIN = 999.0

def walk(angles):
    pts = [(0.0, 0.0)]
    prev = 0.0
    x = y = 0.0
    for i, v in enumerate(angles):
        if i == 0:
            prev = 0.0 if v == MIDSPIN else v
            continue
        a = prev if v == MIDSPIN else v
        r = math.radians(a)
        x += math.sin(r)
        y += math.cos(r)
        pts.append((x, y))
        prev = a
    return pts

def read_track(path):
    text = open(path, "rb").read().decode("utf-8-sig", errors="replace")
    m = re.search(r'"angleData"\s*:\s*\[', text)
    if not m:
        return None, text
    j = m.end() - 1
    depth = 0
    k = j
    while k < len(text):
        if text[k] == "[":
            depth += 1
        elif text[k] == "]":
            depth -= 1
            if depth == 0:
                break
        k += 1
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text[j + 1:k])]
    return nums, text

def analyse(angles):
    pts = walk(angles)
    n = len(pts)
    if n < 12:
        return None
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    # 网格加速（容差 0.25）
    TOL = 0.25
    CELL = 0.25
    grid = collections.defaultdict(list)
    def key(x, y):
        return (int(math.floor(x / CELL)), int(math.floor(y / CELL)))
    for p in pts:
        grid[key(p[0], p[1])].append(p)

    def has_match(x, y):
        gx, gy = key(x, y)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for q in grid.get((gx + dx, gy + dy), ()):
                    if (q[0] - x) ** 2 + (q[1] - y) ** 2 <= TOL * TOL:
                        return True
        return False

    best = (0, 0.0)
    for kk in range(2, 13):
        th = 2 * math.pi / kk
        c, s = math.cos(th), math.sin(th)
        hit = 0
        for (px, py) in pts:
            ux, uy = px - cx, py - cy
            rx = cx + (ux * c - uy * s)
            ry = cy + (ux * s + uy * c)
            if has_match(rx, ry):
                hit += 1
        cov = hit / n
        if cov > best[1]:
            best = (kk, cov)
    # 闭合度
    closure = math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1])
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    bw = max(xs) - min(xs)
    bh = max(ys) - min(ys)
    return dict(n=n, best_k=best[0], cov=best[1], closure=closure, bw=bw, bh=bh)

L = []
def add(s=""):
    L.append(str(s))

sources = []
sources += glob.glob(r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\*\main.adofai")
sources += glob.glob(r"D:\steam\steamapps\workshop\content\977950\*\main.adofai")
sources += [r"D:\steam\steamapps\common\A Dance of Fire and Ice\CI-X"]
for extra in (r"C:\Users\miden\Downloadeds\CI-TX_REINCARNATION",):
    pass

rows = []
for p in sources:
    ang, text = read_track(p)
    if not ang:
        continue
    a = analyse(ang)
    if not a:
        continue
    song = re.search(r'"song"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
    rows.append((a, os.path.basename(os.path.dirname(p)) or os.path.basename(p),
                 (song.group(1) if song else "")[:34], len(ang)))

add("=== 按「旋转对称覆盖率」降序（覆盖率 >= 0.9 且 k>=3 视为规律图形）===")
rows.sort(key=lambda r: -r[0]["cov"])
for a, name, song, nn in rows:
    flag = "★★规律图形" if (a["cov"] >= 0.9 and a["best_k"] >= 3) else ("闭合" if a["closure"] < 1.5 else "")
    add("  cov=%.3f  k=%-2d  closure=%6.2f  bbox=%5.1fx%-5.1f  n=%-5d  %-42s %s %s" %
        (a["cov"], a["best_k"], a["closure"], a["bw"], a["bh"], a["n"], name[:42], flag, song))

add("")
add("=== 判定为规律图形的清单 ===")
fig = [r for r in rows if r[0]["cov"] >= 0.9 and r[0]["best_k"] >= 3]
add("  共 %d / %d" % (len(fig), len(rows)))
for a, name, song, nn in fig:
    add("   k=%d  cov=%.3f  n=%d  %s  (%s)" % (a["best_k"], a["cov"], a["n"], name, song))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_fig.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok rows=%d" % len(rows))
