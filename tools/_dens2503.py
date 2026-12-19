# -*- coding: utf-8 -*-
"""v2.50.3 密度淡出新规则对拍：真重合判据 + 密度拍数 0.5~5 + 作者段级合并。

镜像 src/TrackDensityAnimator.cs 的 FindDenseRuns / BeatsForPeak / Run 的段级作者合并逻辑。
"""
import io, json, math, re, glob, os

SKIP = 2
RADIUS = 1.25
OVERLAP = 0.9
MIN_CROWD = 3
MIN_RUN = 24
CROWD_CAP = 16
BEATS_MIN, BEATS_MAX = 0.5, 5.0


def load(path):
    raw = io.open(path, "rb").read()
    text = raw.decode("utf-8-sig")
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
        a = prev if angles[i] == 999 else angles[i]
        x += math.sin(math.radians(a))
        y += math.cos(math.radians(a))
        xs[i], ys[i] = x, y
        prev = a
    return xs, ys


def analyze(xs, ys):
    n = len(xs)
    r2, or2 = RADIUS ** 2, OVERLAP ** 2
    cell = RADIUS
    grid = {}
    for i in range(n):
        grid.setdefault((math.floor(xs[i] / cell), math.floor(ys[i] / cell)), []).append(i)
    crowd = [0] * n
    overlap = [False] * n
    for i in range(n):
        cx, cy = math.floor(xs[i] / cell), math.floor(ys[i] / cell)
        c = 0
        t = False
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= SKIP:
                        continue
                    d2 = (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2
                    if d2 < or2:
                        t = True
                        c += 2  # 重合按 ×2 权重计入拥挤度
                    elif d2 < r2:
                        c += 1
        crowd[i] = min(c, CROWD_CAP)
        overlap[i] = t
    runs = []
    start = -1
    pk = 0
    ro = False
    for i in range(n + 1):
        dense = i < n and (crowd[i] >= MIN_CROWD or overlap[i])
        if dense:
            if start < 0:
                start, pk, ro = i, 0, False
            if overlap[i]:
                ro = True
            pk = max(pk, crowd[i])
            continue
        if start >= 0:
            required = max(4, MIN_RUN // 4) if ro else MIN_RUN
            if i - start >= required:
                runs.append((start, i - 1, pk, ro))
            start = -1
    return runs


def beats_for_peak(peak):
    t = min(max((peak - MIN_CROWD) / (CROWD_CAP - MIN_CROWD), 0.0), 1.0)
    return BEATS_MAX - t * (BEATS_MAX - BEATS_MIN)


def report(name, path):
    lv = load(path)
    if isinstance(lv, list):
        lv = lv[0]
    angles = lv.get("angleData", [])
    if not angles:
        print(name, ": 无 angleData，跳过")
        return
    xs, ys = walk(angles)
    runs = analyze(xs, ys)
    authors = sorted(a.get("floor", 0) for a in lv.get("actions", []) if a.get("eventType") == "AnimateTrack")
    overlap_runs = sum(1 for r in runs if r[3])
    beats = [beats_for_peak(r[2]) for r in runs]
    skipped = sum(1 for r in runs if any(r[0] <= f <= r[1] + 1 for f in authors))
    covered = sum(r[1] - r[0] + 1 for r in runs if not any(r[0] <= f <= r[1] + 1 for f in authors))
    print("%s" % name)
    print("  格数 %d | 作者 AnimateTrack %d 个 (floor %s)" % (len(angles), len(authors), authors[:12]))
    print("  密区 %d 段（其中真重合 %d 段）| 归作者跳过 %d 段 | 实插 %d 段覆盖 %d 格" % (
        len(runs), overlap_runs, skipped, len(runs) - skipped, covered))
    if beats:
        kept = [b for r, b in zip(runs, beats) if not any(r[0] <= f <= r[1] + 1 for f in authors)]
        if kept:
            print("  实插段拍数范围 %.2f ~ %.2f 拍（越密越快）" % (min(kept), max(kept)))
    for r in runs[:10]:
        conflict = any(r[0] <= f <= r[1] + 1 for f in authors)
        print("    floor %5d-%-5d len=%-4d peak=%-2d %s beats=%.2f%s" % (
            r[0], r[1], r[1] - r[0] + 1, r[2], "重合" if r[3] else "拥挤", beats_for_peak(r[2]),
            "  [归作者]" if conflict else ""))
    print()


W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
targets = [os.path.join(W, "CI-X_三球", "main.adofai")]
for p in sorted(glob.glob(os.path.join(W, "*_三球", "main.adofai"))):
    if p not in targets:
        targets.append(p)
for p in targets:
    try:
        report(os.path.basename(os.path.dirname(p)), p)
    except Exception as e:
        print(p, "ERROR", type(e).__name__, e)
