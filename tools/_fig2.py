# -*- coding: utf-8 -*-
"""同上，但把只有 pathData 的旧格式谱面也纳入（用已验证的 MigratePathData 镜像先迁移）。"""
import os, re, glob, math, collections

MIDSPIN = 999.0
CHAR2ANG = {
    'R': 0.0, 'E': 45.0, 'U': 90.0, 'Q': 135.0, 'L': 180.0, 'Z': 225.0,
    'D': 270.0, 'C': 315.0, 'B': 300.0, 'T': 60.0, 'G': 120.0, 'F': 240.0,
    'J': 30.0, 'H': 150.0, 'N': 210.0, 'M': 330.0, 'p': 15.0, 'o': 75.0,
    'q': 105.0, 'W': 165.0, 'x': 195.0, 'V': 255.0, 'Y': 285.0, 'A': 345.0,
    '!': 999.0,
}
REL = {'5': 72.0, '6': -72.0, '7': 52.0, '8': -52.0, '9': -30.0,
       'h': 120.0, 'j': -120.0, 't': 60.0, 'y': 300.0}

def migrate(pd):
    out = []
    num = 0.0
    for c in pd:
        angle = CHAR2ANG[c] if c in CHAR2ANG else num + REL.get(c, 0.0)
        out.append(angle)
        num = angle
    return out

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

def analyse(angles):
    pts = walk(angles)
    n = len(pts)
    if n < 12:
        return None
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    TOL, CELL = 0.25, 0.25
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
            if has_match(cx + ux * c - uy * s, cy + ux * s + uy * c):
                hit += 1
        cov = hit / n
        if cov > best[1]:
            best = (kk, cov)
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return dict(n=n, best_k=best[0], cov=best[1],
                closure=math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]),
                bw=max(xs) - min(xs), bh=max(ys) - min(ys))

L = []
def add(s=""):
    L.append(str(s))

WS = r"D:\steam\steamapps\workshop\content\977950"
rows = []
for d in sorted(glob.glob(os.path.join(WS, "*"))):
    if not os.path.isdir(d):
        continue
    fp = os.path.join(d, "main.adofai")
    if not os.path.isfile(fp):
        continue
    text = open(fp, "rb").read().decode("utf-8-sig", errors="replace")
    song = re.search(r'"song"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
    song = song.group(1) if song else ""
    ang = None
    if re.search(r'"angleData"\s*:\s*\[', text):
        m = re.search(r'"angleData"\s*:\s*\[', text)
        j = m.end() - 1; depth = 0; k = j
        while k < len(text):
            if text[k] == "[":
                depth += 1
            elif text[k] == "]":
                depth -= 1
                if depth == 0:
                    break
            k += 1
        ang = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text[j + 1:k])]
        src = "angleData"
    else:
        pm = re.search(r'"pathData"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
        if not pm:
            continue
        ang = migrate(pm.group(1))
        src = "pathData迁移"
    a = analyse(ang)
    if not a:
        continue
    rows.append((a, os.path.basename(d), song[:36], src))

add("=== 含旧格式（pathData 迁移后）全部 124 张：按对称覆盖率降序前 25 ===")
rows.sort(key=lambda r: -r[0]["cov"])
for a, name, song, src in rows[:25]:
    flag = "★★" if (a["cov"] >= 0.85 and a["best_k"] >= 3) else ""
    add("  cov=%.3f k=%-2d closure=%7.2f bbox=%6.1fx%-6.1f n=%-5d %-32s %-10s %s %s" %
        (a["cov"], a["best_k"], a["closure"], a["bw"], a["bh"], a["n"], name, src, flag, song))

add("")
fig = [r for r in rows if r[0]["cov"] >= 0.85 and r[0]["best_k"] >= 3]
add("=== 覆盖率>=0.85 且 k>=3 的：%d / %d ===" % (len(fig), len(rows)))
for a, name, song, src in fig:
    add("   k=%d cov=%.3f n=%d %s (%s)" % (a["best_k"], a["cov"], a["n"], name, song))

add("")
add("=== 覆盖率最高的 5 张的详细对称谱（k=2..12 各自覆盖率）===")
for a, name, song, src in rows[:5]:
    add("  -- %s (%s) n=%d --" % (name, song, a["n"]))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_fig2.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok rows=%d" % len(rows))
