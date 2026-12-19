# -*- coding: utf-8 -*-
"""v2.50.72 对拍：把「真重合」重新纳入判密（角度密度 OR 几何重合）。

镜像 src/TrackDensityAnimator.cs：
  ComputeAngleDensity（滑窗平均每格转角 / midspin 沿用上方向）
  FindDenseRuns 的判密与段长门槛
  Walk / ComputeTiles（x += sin, y += cos）
对照两种口径：
  A 现状：isDense = density >= 50
  B 加强：isDense = density >= 50 or overlap（非相邻中心距 < 0.9）
"""
import io, json, math, re, sys, os

SKIP = 2
RADIUS = 1.25
OVERLAP = 0.9
CROWD_CAP = 16
ANGLE_DENSITY = 50.0
ANGLE_WINDOW = 8
MIN_RUN = 24


def load(path):
    raw = io.open(path, "rb").read()
    text = raw.decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text), strict=False)


def angles_of(lv):
    a = lv.get("angleData") or []
    return [float(x) for x in a]


def walk(angles):
    n = len(angles)
    xs, ys = [0.0] * n, [0.0] * n
    x = y = 0.0
    prev = 0.0
    for i in range(1, n):
        a = prev if angles[i] >= 998.5 else angles[i]
        x += math.sin(math.radians(a))
        y += math.cos(math.radians(a))
        xs[i], ys[i] = x, y
        prev = a
    return xs, ys


def angle_density(angles):
    n = len(angles)
    win = max(4, ANGLE_WINDOW)
    turns = [0.0] * n
    prev = 0.0
    for i in range(1, n):
        a = prev if angles[i] >= 998.5 else angles[i]
        t = ((a - prev + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
        turns[i] = abs(t)
        prev = a
    dens = [0.0] * n
    for i in range(n):
        lo = max(1, i - win // 2)
        hi = min(n - 1, i + win // 2)
        cnt = hi - lo + 1
        dens[i] = sum(turns[lo:hi + 1]) / cnt if cnt > 0 else 0.0
    return dens


def geometry(xs, ys):
    n = len(xs)
    r2, or2 = RADIUS ** 2, OVERLAP ** 2
    cell = RADIUS
    grid = {}
    for i in range(n):
        grid.setdefault((math.floor(xs[i] / cell), math.floor(ys[i] / cell)), []).append(i)
    crowd = [0] * n
    ovl = [False] * n
    ovl_n = [0] * n
    for i in range(n):
        cx, cy = math.floor(xs[i] / cell), math.floor(ys[i] / cell)
        c = 0
        k = 0
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= SKIP:
                        continue
                    d2 = (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2
                    if d2 < or2:
                        k += 1
                        c += 2
                    elif d2 < r2:
                        c += 1
        crowd[i] = min(c, CROWD_CAP)
        ovl[i] = k > 0
        ovl_n[i] = k
    return crowd, ovl, ovl_n


def find_runs(is_dense_fn, n):
    runs = []
    start = -1
    for i in range(n + 1):
        dense = i < n and is_dense_fn(i)
        if dense:
            if start < 0:
                start = i
            continue
        if start >= 0:
            required = max(4, min(MIN_RUN, max(4, ANGLE_WINDOW)))  # = 8
            if i - start >= required:
                runs.append((start, i - 1))
            start = -1
    return runs


def cover(runs):
    return sum(b - a + 1 for a, b in runs)


def report(name, path):
    lv = load(path)
    if isinstance(lv, list):
        lv = lv[0]
    angles = angles_of(lv)
    n = len(angles)
    if n == 0:
        print(name, ": 无 angleData")
        return
    xs, ys = walk(angles)
    dens = angle_density(angles)
    crowd, ovl, ovl_n = geometry(xs, ys)

    ra = find_runs(lambda i: dens[i] >= ANGLE_DENSITY, n)
    rb = find_runs(lambda i: dens[i] >= ANGLE_DENSITY or ovl[i], n)

    print("== %s ==" % name)
    print("  格数 %d | 角度密格(>=50°) %d | 真重合格 %d | 重合格峰值条数 %d" % (
        n, sum(1 for d in dens if d >= ANGLE_DENSITY), sum(1 for o in ovl if o),
        max(ovl_n) if ovl_n else 0))
    print("  A 现状：密段 %2d 段 / 覆盖 %4d 格" % (len(ra), cover(ra)))
    print("  B 加强：密段 %2d 段 / 覆盖 %4d 格" % (len(rb), cover(rb)))
    print("  → 新增覆盖 %d 格（+%.1f%%）" % (
        cover(rb) - cover(ra), 100.0 * (cover(rb) - cover(ra)) / max(1, cover(ra))))
    only_new = [(a, b) for (a, b) in rb if not any(a >= x and b <= y for x, y in ra)]
    print("  → 完全新增的段 %d 个（前 12）：" % len(only_new))
    for a, b in only_new[:12]:
        seg_ovl = sum(1 for t in range(a, b + 1) if ovl[t])
        print("      floor %5d-%-5d len=%-4d 其中重合格 %d" % (a, b, b - a + 1, seg_ovl))
    print()


if __name__ == "__main__":
    targets = sys.argv[1:] or [
        r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3530458498_三球\main.adofai",
        r"D:\steam\steamapps\workshop\content\977950\3530458498\main.adofai",
    ]
    for t in targets:
        report(os.path.basename(os.path.dirname(t)), t)
