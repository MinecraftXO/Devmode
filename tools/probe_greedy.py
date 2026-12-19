# -*- coding: utf-8 -*-
"""用「保幅手法」贪心整理：真镜像 mir + 局部真镜像 mirseg（转角幅度严格不变 → 节奏不变）。
看能把 CI-X / CETX-X / CE-X 的缠绕数/重合格压到多少。"""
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


def magnitudes(a):
    return sorted(round(min(x, 360 - x), 3) for x in
                  [(a[i] - a[i - 1]) % 360 for i in range(1, len(a)) if a[i] != MID and a[i - 1] != MID])


MOVES = [("mir", lambda a, j: mir_fixed(a, j))]
for L in (2, 4, 8, 16, 32, 64, 128, 256):
    MOVES.append(("mirseg%d" % L, lambda a, j, L=L: mirseg_fixed(a, j, L)))


def greedy(a, window, max_edits):
    cur = list(a)
    bad, _, _ = untangle.conflicts(cur, 0.95, 2)
    n = len(bad)
    edits = []
    tried = set()
    while bad and len(edits) < max_edits:
        first = min(bad)
        best = None
        for j in range(first, max(0, first - window) - 1, -1):
            if j < 1:
                break
            for name, fn in MOVES:
                if (j, name) in tried:
                    continue
                cand = fn(cur, j)
                c = len(untangle.conflicts(cand, 0.95, 2)[0])
                if best is None or c < best[0]:
                    best = (c, j, name, cand)
        if best is None or best[0] >= n:
            break
        n, j, name, cand = best
        cur = cand
        edits.append("%d:%s" % (j, name))
        tried.add((j, name))
        bad, _, _ = untangle.conflicts(cur, 0.95, 2)
    return cur, edits, n


W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
out = []
for name in ("CI-X_三球", "CETX-X_三球", "CE-X_三球", "CE-TX Dramatic Entrance!_三球", "XS-X_三球"):
    p = os.path.join(W, name, "main.adofai")
    d = json.load(io.open(p, "r", encoding="utf-8-sig"))
    a = [float(v) for v in d["angleData"]]
    m0 = untangle.metrics(a)
    t0 = time.time()
    cur, edits, left = greedy(a, 40, 400)
    m1 = untangle.metrics(cur)
    out.append("== %s ==" % name)
    out.append("  前: dup=%d tangle=%d" % (m0["dup"], m0["tangle"]))
    out.append("  后: dup=%d tangle=%d   接缝 %d 处，用时 %.0fs" % (m1["dup"], m1["tangle"], len(edits), time.time() - t0))
    out.append("  保幅校验（转角幅度多重集与源一致）: %s" % (magnitudes(cur) == magnitudes(a)))
    out.append("  接缝明细: %s" % (edits[:40],))
    out.append("")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_probe_greedy.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
