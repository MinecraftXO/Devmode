# -*- coding: utf-8 -*-
"""按「重合邻居条数阈值」扫描判密覆盖，挑一个既治 oyasmy 又不误伤其它谱的档位。"""
import io, json, math, re, os, sys

SKIP = 2
RADIUS = 1.25
OVERLAP = 0.9
CROWD_CAP = 16
ANGLE_DENSITY = 50.0
ANGLE_WINDOW = 8
MIN_RUN = 24

LEVELS = [
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3530458498_三球\main.adofai",
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai",
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\AR-X_三球\main.adofai",
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3540508961_三球\main.adofai",
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球\main.adofai",
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\MN-X_三球\main.adofai",
]


def load(path):
    text = io.open(path, "rb").read().decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text), strict=False)


def walk(a):
    n = len(a)
    xs, ys = [0.0] * n, [0.0] * n
    x = y = 0.0
    prev = 0.0
    for i in range(1, n):
        v = prev if a[i] >= 998.5 else a[i]
        x += math.sin(math.radians(v))
        y += math.cos(math.radians(v))
        xs[i], ys[i] = x, y
        prev = v
    return xs, ys


def density(a):
    n = len(a)
    win = max(4, ANGLE_WINDOW)
    turns = [0.0] * n
    prev = 0.0
    for i in range(1, n):
        v = prev if a[i] >= 998.5 else a[i]
        t = ((v - prev + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
        turns[i] = abs(t)
        prev = v
    out = [0.0] * n
    for i in range(n):
        lo, hi = max(1, i - win // 2), min(n - 1, i + win // 2)
        out[i] = sum(turns[lo:hi + 1]) / (hi - lo + 1)
    return out


def overlaps(xs, ys):
    n = len(xs)
    or2 = OVERLAP ** 2
    cell = RADIUS
    grid = {}
    for i in range(n):
        grid.setdefault((math.floor(xs[i] / cell), math.floor(ys[i] / cell)), []).append(i)
    cnt = [0] * n
    for i in range(n):
        cx, cy = math.floor(xs[i] / cell), math.floor(ys[i] / cell)
        k = 0
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= SKIP:
                        continue
                    if (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2 < or2:
                        k += 1
        cnt[i] = k
    return cnt


def runs_of(pred, n):
    runs = []
    s = -1
    for i in range(n + 1):
        d = i < n and pred(i)
        if d:
            if s < 0:
                s = i
            continue
        if s >= 0:
            if i - s >= max(4, min(MIN_RUN, max(4, ANGLE_WINDOW))):
                runs.append((s, i - 1))
            s = -1
    return runs


def main():
    data = []
    for p in LEVELS:
        if not os.path.exists(p):
            continue
        lv = load(p)
        a = [float(v) for v in (lv.get("angleData") or [])]
        if not a:
            continue
        xs, ys = walk(a)
        dens = density(a)
        ov = overlaps(xs, ys)
        data.append((os.path.basename(os.path.dirname(p)), len(a), dens, ov))

    thresholds = [0, 1, 2, 3, 4, 6]
    print("阈值 = 需要几条重合邻居才算密格（0 = 现状，不看重合）")
    print("%-18s %5s |" % ("关卡", "格数") + "".join("%9s" % ("T>=%d" % t) for t in thresholds))
    for name, n, dens, ov in data:
        row = []
        base = None
        for t in thresholds:
            runs = runs_of(lambda i: dens[i] >= ANGLE_DENSITY or ov[i] >= t if t > 0 else dens[i] >= ANGLE_DENSITY, n)
            c = sum(b - x + 1 for x, b in runs)
            if t == 0:
                base = c
            row.append("%9s" % ("%d(%+d%%)" % (c, round(100.0 * (c - base) / max(1, base)))))
        print("%-18s %5d |" % (name, n) + "".join(row))


if __name__ == "__main__":
    main()
