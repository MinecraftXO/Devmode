# -*- coding: utf-8 -*-
"""验证两个猜测：
 1) 现有 mir 的实现读的是「已改写」的前一格，转角幅度会失控 → 不是在镜像；
 2) 改用「真镜像」（取反原始转角、幅度不变）后，能不能让 CI-X / CETX-X 的缠绕数下降。
"""
import io, json, os, sys

sys.path.insert(0, r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools")
import untangle  # noqa: E402

MID = 999.0


def mir_old(a, j):
    """现有实现（有缺陷）：读 dst[t-1]（已改写值）"""
    out = list(a)
    cur = out[j]
    for t in range(j + 1, len(out)):
        if out[t] == MID or out[t - 1] == MID:
            continue
        cur = (cur - (out[t] - out[t - 1]) % 360) % 360
        out[t] = cur
    return out


def mir_fixed(a, j):
    """真镜像：取反「原始」转角，幅度严格不变"""
    out = list(a)
    cur = out[j]
    for t in range(j + 1, len(out)):
        if a[t] == MID or a[t - 1] == MID:
            continue
        turn = (a[t] - a[t - 1]) % 360
        cur = (cur - turn) % 360
        out[t] = cur
    return out


def mirseg_fixed(a, j, L):
    """局部真镜像：只取反 (j, j+L] 的原始转角，之后原样接回"""
    out = list(a)
    hi = min(j + L, len(out) - 1)
    cur = out[j]
    for t in range(j + 1, hi + 1):
        if a[t] == MID or a[t - 1] == MID:
            continue
        turn = (a[t] - a[t - 1]) % 360
        cur = (cur - turn) % 360
        out[t] = cur
    for t in range(hi + 1, len(out)):
        if a[t] == MID or a[t - 1] == MID:
            continue
        turn = (a[t] - a[t - 1]) % 360
        cur = (cur + turn) % 360
        out[t] = cur
    return out


def turns_of(a):
    return [round((a[i] - a[i - 1]) % 360, 3) for i in range(1, len(a))
            if a[i] != MID and a[i - 1] != MID]


W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
out = []
for name in ("CI-X_三球", "CETX-X_三球", "CE-X_三球"):
    d = json.load(io.open(os.path.join(W, name, "main.adofai"), "r", encoding="utf-8-sig"))
    a = [float(v) for v in d["angleData"]]
    bad, _, _ = untangle.conflicts(a, 0.95, 2)
    base = len(bad)
    first = min(bad)
    out.append("== %s ==" % name)
    out.append("  base tangle=%d 首缠绕=%d n=%d" % (base, first, len(a)))

    # 幅度是否守恒
    t0 = sorted(turns_of(a))
    t_old = sorted(turns_of(mir_old(a, max(1, first - 20))))
    t_fix = sorted(turns_of(mir_fixed(a, max(1, first - 20))))
    out.append("  mir(旧) 转角多重集是否与源一致: %s" % (t_old == t0))
    out.append("  mir(真) 转角多重集是否与源一致: %s" % (t_fix == t0))
    out.append("  旧 mir 前 8 个转角: %s" % t_old[:8])
    out.append("  真 mir 前 8 个转角: %s" % t_fix[:8])

    best_old, best_fix = [], []
    for j in range(1, first + 1):
        best_old.append((len(untangle.conflicts(mir_old(a, j), 0.95, 2)[0]), j))
        best_fix.append((len(untangle.conflicts(mir_fixed(a, j), 0.95, 2)[0]), j))
    best_old.sort()
    best_fix.sort()
    out.append("  旧 mir 最优前 6: %s" % (best_old[:6],))
    out.append("  真 mir 最优前 6: %s" % (best_fix[:6],))

    # 局部真镜像
    loc = []
    for L in (2, 4, 8, 16, 32, 64, 128, 256):
        bi = None
        for j in range(1, first + 1):
            n = len(untangle.conflicts(mirseg_fixed(a, j, L), 0.95, 2)[0])
            if bi is None or n < bi[0]:
                bi = (n, j)
        loc.append((bi[0], "L=%d" % L, "j=%d" % bi[1]))
    loc.sort()
    out.append("  局部真镜像各段长最优: %s" % (loc,))
    out.append("")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_probe_mir.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
