# -*- coding: utf-8 -*-
"""v2.50.73 对拍：把 v2.50.72 的判密段按「段内是否含真重合」分成两类 ——
  含真重合 = 仍用聚合（聚拢）Assemble；不含 = 改走 Fade 淡入（用户口径
  「有淡出的话就不必要聚拢了，如果重叠才聚拢」）。

口径与 src/TrackDensityAnimator.cs 一致：
  判密 = 角度密度(滑窗 8 格平均每格转角) >= 50°×rate  OR  真重合(非相邻中心距 < 0.9)
  段长门槛 required = max(4, min(MinRun, max(4, AngleWindow))) = 8
  rate 取原版 1.0（这份脚本直接吃成品谱，成品已是换算后数据；v2.50.72 的阈值缩放
  已在换算期把成品谱判密还原到原版口径，这里用 50 近似即可做相对比较）。
"""
import io
import json
import math
import os
import re
import sys

SKIP = 2
RADIUS = 1.25
OVERLAP = 0.9
CROWD_CAP = 16
ANGLE_DENSITY = 50.0
ANGLE_WINDOW = 8
MIN_RUN = 24
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def load(path):
    raw = io.open(path, "rb").read()
    text = raw.decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text), strict=False)


def angles_of(lv):
    return [float(x) for x in (lv.get("angleData") or [])]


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
    ovl = [False] * n
    ovl_n = [0] * n
    for i in range(n):
        cx, cy = math.floor(xs[i] / cell), math.floor(ys[i] / cell)
        k = 0
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= SKIP:
                        continue
                    d2 = (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2
                    if d2 < or2:
                        k += 1
        ovl[i] = k > 0
        ovl_n[i] = k
    return ovl, ovl_n


def runs_of(pred, n):
    runs = []
    start = -1
    for i in range(n + 1):
        dense = i < n and pred(i)
        if dense:
            if start < 0:
                start = i
            continue
        if start >= 0:
            required = max(4, min(MIN_RUN, max(4, ANGLE_WINDOW)))
            if i - start >= required:
                runs.append((start, i - 1))
            start = -1
    return runs


def analyze(name, path):
    lv = load(path)
    if isinstance(lv, list):
        lv = lv[0]
    angles = angles_of(lv)
    n = len(angles)
    if n < 8:
        return None
    xs, ys = walk(angles)
    dens = angle_density(angles)
    ovl, ovl_n = geometry(xs, ys)
    runs = runs_of(lambda i: dens[i] >= ANGLE_DENSITY or ovl[i], n)
    asm = [r for r in runs if any(ovl[t] for t in range(r[0], r[1] + 1))]
    fad = [r for r in runs if not any(ovl[t] for t in range(r[0], r[1] + 1))]
    tiles = sum(b - a + 1 for a, b in runs)
    return dict(name=name, n=n, tiles=tiles, runs=len(runs),
                asm=len(asm), fad=len(fad),
                asm_tiles=sum(b - a + 1 for a, b in asm),
                fad_tiles=sum(b - a + 1 for a, b in fad),
                ovl_tiles=sum(1 for o in ovl if o),
                ovl_peak=max(ovl_n) if ovl_n else 0)


def main():
    targets = sys.argv[1:]
    if not targets:
        targets = []
        for d in sorted(os.listdir(WORLDS)):
            p = os.path.join(WORLDS, d, "main.adofai")
            if os.path.isfile(p) and ("三球" in d or d.endswith("-X")):
                targets.append(p)
    rows = []
    for t in targets:
        try:
            r = analyze(os.path.basename(os.path.dirname(t)), t)
        except Exception as ex:
            print("  !! %s: %s" % (t, ex))
            continue
        if r:
            rows.append(r)
    print("%-26s %6s %6s %6s %8s %10s %10s" % (
        "成品谱", "格数", "密段", "聚合段", "淡入段", "聚合覆盖格", "淡入覆盖格"))
    for r in rows:
        print("%-26s %6d %6d %6d %8d %10d %10d" % (
            r["name"], r["n"], r["runs"], r["asm"], r["fad"], r["asm_tiles"], r["fad_tiles"]))
    tot_runs = sum(r["runs"] for r in rows)
    tot_asm = sum(r["asm"] for r in rows)
    tot_fad = sum(r["fad"] for r in rows)
    print("-" * 84)
    print("合计：密段 %d 段 → 聚合（聚拢）%d 段，改走淡入 %d 段（%.0f%%）" % (
        tot_runs, tot_asm, tot_fad, 100.0 * tot_fad / max(1, tot_runs)))


if __name__ == "__main__":
    main()
