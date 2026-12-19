# -*- coding: utf-8 -*-
"""CI-X 死活下不去，试试：允许「平台步」（等分不增，最多连续 patience 步）逃出局部极小。
手法仍只用保幅族（真镜像 mir + 局部真镜像 mirseg），从而节奏严格不变。"""
import io, json, os, sys, time

sys.path.insert(0, r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools")
import untangle  # noqa: E402

MID = 999.0


def mir_fixed(a, j):
    out = list(a)
    cur = out[j]
    for t in range(j + 1, len(out)):
        if a[t] == MID or a[t - 1] == MID:
            continue
        cur = (cur - (a[t] - a[t - 1]) % 360) % 360
        out[t] = cur
    return out


def mirseg_fixed(a, j, L):
    out = list(a)
    hi = min(j + L, len(out) - 1)
    cur = out[j]
    for t in range(j + 1, hi + 1):
        if a[t] == MID or a[t - 1] == MID:
            continue
        cur = (cur - (a[t] - a[t - 1]) % 360) % 360
        out[t] = cur
    for t in range(hi + 1, len(out)):
        if a[t] == MID or a[t - 1] == MID:
            continue
        cur = (cur + (a[t] - a[t - 1]) % 360) % 360
        out[t] = cur
    return out


def mags(a):
    return sorted(round(min(x, 360 - x), 3) for x in
                  [(a[i] - a[i - 1]) % 360 for i in range(1, len(a)) if a[i] != MID and a[i - 1] != MID])


MOVES = [("mir", lambda a, j: mir_fixed(a, j))]
for L in (2, 4, 8, 16, 32, 64, 128, 256):
    MOVES.append(("mirseg%d" % L, lambda a, j, L=L: mirseg_fixed(a, j, L)))


def cnt(a):
    return len(untangle.conflicts(a, 0.95, 2)[0])


def greedy_plateau(a, window, max_edits, patience):
    cur = list(a)
    n = cnt(cur)
    edits = []
    tried = set()
    stuck = 0
    trace = [n]
    for _ in range(max_edits):
        if n == 0:
            break
        bad, _, _ = untangle.conflicts(cur, 0.95, 2)
        first = min(bad)
        best = None
        for j in range(first, max(0, first - window) - 1, -1):
            if j < 1:
                break
            for name, fn in MOVES:
                if (j, name) in tried:
                    continue
                cand = fn(cur, j)
                c = cnt(cand)
                key = (c, -j, len(name))
                if best is None or key < best[0]:
                    best = (key, j, name, cand)
        if best is None:
            break
        key, j, name, cand = best
        c = key[0]
        if c > n:
            break
        if c == n:
            stuck += 1
            if stuck > patience:
                break
        else:
            stuck = 0
            tried.clear()
        cur = cand
        n = c
        edits.append("%d:%s" % (j, name))
        tried.add((j, name))
        trace.append(n)
    return cur, edits, n, trace


W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
out = []
for name in ("CI-X_三球", "CETX-X_三球"):
    d = json.load(io.open(os.path.join(W, name, "main.adofai"), "r", encoding="utf-8-sig"))
    a = [float(v) for v in d["angleData"]]
    m0 = untangle.metrics(a)
    t0 = time.time()
    cur, edits, left, trace = greedy_plateau(a, 120, 150, 25)
    m1 = untangle.metrics(cur)
    out.append("== %s ==" % name)
    out.append("  前: dup=%d tangle=%d" % (m0["dup"], m0["tangle"]))
    out.append("  后: dup=%d tangle=%d  接缝 %d 处  用时 %.0fs" % (m1["dup"], m1["tangle"], len(edits), time.time() - t0))
    out.append("  保幅校验: %s" % (mags(cur) == mags(a)))
    out.append("  缠绕轨迹: %s" % (trace[:60],))
    out.append("  接缝: %s" % (edits[:60],))
    out.append("")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_probe_plateau.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
