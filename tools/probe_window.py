# -*- coding: utf-8 -*-
"""诊断：CI-X 卡死是不是「候选接缝窗口太小」造成的？
把 1..首个缠绕点 的**所有**接缝 × 全部手法都试一遍，看全局最优能到什么程度。"""
import io, json, os, sys, time

sys.path.insert(0, r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools")
import untangle  # noqa: E402

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
out = []
for name in ("CI-X_三球", "CETX-X_三球"):
    p = os.path.join(W, name, "main.adofai")
    d = json.load(io.open(p, "r", encoding="utf-8-sig"))
    a = [float(v) for v in d["angleData"]]
    bad, _, _ = untangle.conflicts(a, 0.95, 2)
    first = min(bad)
    base = len(bad)
    plans = untangle.candidates(60.0, 3)
    t0 = time.time()
    res = []
    for j in range(1, first + 1):
        for nm, fn in plans:
            cand = fn(a, j)
            res.append((len(untangle.conflicts(cand, 0.95, 2)[0]), j, nm))
    res.sort()
    tail = [r for r in res if r[2].startswith(("rot", "mir"))]
    seg = [r for r in res if r[2].startswith("seg")]
    out.append("== %s ==" % name)
    out.append("  base tangle=%d  首缠绕=%d  评估=%d 处接缝×手法（%.0fs）"
               % (base, first, len(res), time.time() - t0))
    out.append("  全局最优前 12: %s" % (res[:12],))
    out.append("  尾旋族最优前 6: %s" % (tail[:6],))
    out.append("  分段族最优前 6: %s" % (seg[:6],))
    # 严格下降（< base）的接缝有多少
    better = [r for r in res if r[0] < base]
    out.append("  能严格下降的候选数=%d" % len(better))
    out.append("")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_probe_window.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
