# -*- coding: utf-8 -*-
"""v2.50.74 对拍：段级聚合（v2.50.73）vs 格级聚合（v2.50.74）。

判密口径与 src/TrackDensityAnimator.cs 一致（成品谱已是换算后数据，用 50×2/3 ≈ 33.3）：
  判密 = 角度密度(滑窗 8 格平均每格转角) >= 33.3  OR  真重合(非相邻中心距 < 0.9)
  段长门槛 required = max(4, min(MinRun, max(4, AngleWindow))) = 8
  旧口径(段级) = 段内含任一重合格 ⇒ 整段聚合
  新口径(格级) = 只有该格自身真重合才聚合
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
ANGLE_WINDOW = 8
MIN_RUN = 24
RATE = 2.0 / 3.0
ANGLE_DENSITY = 50.0
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def load(path):
    text = io.open(path, "rb").read().decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text), strict=False)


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
        dens[i] = sum(turns[lo:hi + 1]) / (hi - lo + 1)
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
    angles = [float(x) for x in (lv.get("angleData") or [])]
    n = len(angles)
    if n < 8:
        return None
    xs, ys = walk(angles)
    dens = angle_density(angles)
    ovl, ovl_n = geometry(xs, ys)
    thr = ANGLE_DENSITY * RATE
    runs = runs_of(lambda i: dens[i] >= thr or ovl[i], n)

    return dict(
        name=name, n=n, runs=len(runs),
        ovl_tiles=sum(1 for o in ovl if o),
        # 旧口径：段内含任一重合格 ⇒ 整段聚合
        old_asm_tiles=sum(b - a + 1 for a, b in runs if any(ovl[t] for t in range(a, b + 1))),
        old_asm_runs=sum(1 for a, b in runs if any(ovl[t] for t in range(a, b + 1))),
        # 新口径：逐格
        new_asm_tiles=sum(1 for i in range(n) if ovl[i]),
        new_segs=len(runs_of(lambda i: ovl[i], n)),
    )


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

    print("%-30s %6s %10s %10s" % ("成品谱", "格数", "旧:聚合覆盖", "新:聚合覆盖"))
    for r in rows:
        print("%-30s %6d %6d(%3.0f%%) %6d(%3.0f%%)" % (
            r["name"], r["n"],
            r["old_asm_tiles"], 100.0 * r["old_asm_tiles"] / r["n"],
            r["new_asm_tiles"], 100.0 * r["new_asm_tiles"] / r["n"]))
    on = sum(r["n"] for r in rows)
    oo = sum(r["old_asm_tiles"] for r in rows)
    nn = sum(r["new_asm_tiles"] for r in rows)
    print("-" * 64)
    print("合计 %d 张 / %d 格：聚合覆盖 旧 %.0f%% → 新 %.0f%%（淡入 %.0f%% → %.0f%%）" % (
        len(rows), on, 100.0 * oo / max(1, on), 100.0 * nn / max(1, on),
        100.0 * (on - oo) / max(1, on), 100.0 * (on - nn) / max(1, on)))


if __name__ == "__main__":
    main()
