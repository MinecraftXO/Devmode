# -*- coding: utf-8 -*-
"""标定「轨道密度」判据：扫描真实关卡，看各种阈值下会命中多少段、多长。

判据（与 LevelUntangler 的 tangle 同源）：
  某格 i 的「拥挤度」= 满足 |i-j| > Skip 且 距离 < R 的格数。
  拥挤度 >= K 视为「密格」；连续密格 >= MinRun 构成一段，段首插 AnimateTrack(Fade)。
"""
import io
import json
import math
import os
import glob
import re
from collections import Counter

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def load(path):
    raw = io.open(path, "rb").read()
    text = raw.decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        text2 = re.sub(r",(\s*[}\]])", r"\1", text)
        return json.loads(text2, strict=False)


def walk(angles):
    n = len(angles)
    xs = [0.0] * n
    ys = [0.0] * n
    x = y = 0.0
    prev = 0.0
    for i in range(1, n):
        a = prev if angles[i] == 999 else angles[i]
        x += math.sin(math.radians(a))
        y += math.cos(math.radians(a))
        xs[i] = x
        ys[i] = y
        prev = a
    return xs, ys


def crowd_counts(xs, ys, skip, radius):
    n = len(xs)
    r2 = radius * radius
    counts = [0] * n
    for i in range(n):
        c = 0
        for j in range(n):
            if abs(i - j) <= skip:
                continue
            dx = xs[i] - xs[j]
            dy = ys[i] - ys[j]
            if dx * dx + dy * dy < r2:
                c += 1
        counts[i] = c
    return counts


def runs_of(counts, k, min_run):
    out = []
    start = -1
    for i, c in enumerate(counts):
        if c >= k:
            if start < 0:
                start = i
        else:
            if start >= 0:
                if i - start >= min_run:
                    out.append((start, i - 1))
                start = -1
    if start >= 0 and len(counts) - start >= min_run:
        out.append((start, len(counts) - 1))
    return out


def main():
    files = []
    for p in glob.glob(os.path.join(WORLDS, "*", "*.adofai")):
        files.append(p)
    print("Worlds 谱面文件：%d" % len(files))

    rows = []
    for p in sorted(files):
        try:
            d = load(p)
        except Exception:
            continue
        ang = d.get("angleData") or []
        if len(ang) < 20:
            continue
        has_anim = any(str(a.get("eventType", "")) == "AnimateTrack" for a in (d.get("actions") or []))
        xs, ys = walk(ang)
        rows.append((p, ang, xs, ys, has_anim))

    print("可用（含 angleData 且 >= 20 格）：%d" % len(rows))
    print("其中已有作者 AnimateTrack 的：%d" % sum(1 for r in rows if r[4]))
    print("")

    for radius in (1.0, 1.25):
        for k in (1, 3, 5, 8):
            for min_run in (12, 24):
                total_runs = 0
                covered = 0
                total_floors = 0
                touched = 0
                for p, ang, xs, ys, _ in rows:
                    counts = crowd_counts(xs, ys, 2, radius)
                    rr = runs_of(counts, k, min_run)
                    total_runs += len(rr)
                    covered += sum(b - a + 1 for a, b in rr)
                    total_floors += len(ang)
                    if rr:
                        touched += 1
                print("R=%.2f K=%d minRun=%-3d -> 段落 %-4d 覆盖 %-6d/%-6d 格 (%.1f%%) 命中关卡 %d/%d"
                      % (radius, k, min_run, total_runs, covered, total_floors,
                         100.0 * covered / max(1, total_floors), touched, len(rows)))
        print("")

    # 明细：默认档位下每张谱的段数
    print("=== 明细 R=1.00 K=3 minRun=24 ===")
    for p, ang, xs, ys, has_anim in rows:
        counts = crowd_counts(xs, ys, 2, 1.0)
        rr = runs_of(counts, 3, 24)
        name = os.path.basename(os.path.dirname(p))
        if rr:
            print("  %-28s %5d 格  %2d 段  最长 %s" % (
                name, len(ang), len(rr), max(b - a + 1 for a, b in rr)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
