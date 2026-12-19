# -*- coding: utf-8 -*-
"""体检 CI-X（及其它关卡）：定位缠绕楼层、连续段分布，判断需要多远的接缝才能修。"""
import io, json, os, sys

sys.path.insert(0, r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools")
import untangle  # noqa: E402

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
NAMES = ["CI-X_三球", "CE-X_三球", "CETX-X_三球", "CE-TX Dramatic Entrance!_三球", "XS-X_三球"]

out = []
for name in NAMES:
    p = os.path.join(W, name, "main.adofai")
    if not os.path.isfile(p):
        out.append("%s : MISSING" % name)
        continue
    d = json.load(io.open(p, "r", encoding="utf-8-sig"))
    a = [float(v) for v in d["angleData"]]
    m = untangle.metrics(a)
    pts = m["pts"]
    flags = untangle.flags_of(pts, 0.95, 2)
    bad = [i for i, f in enumerate(flags) if f]
    segs = []
    if bad:
        s = bad[0]
        prev = bad[0]
        for i in bad[1:]:
            if i != prev + 1:
                segs.append((s, prev))
                s = i
            prev = i
        segs.append((s, prev))
    out.append("== %s ==" % name)
    out.append("  n=%d dup=%d tangle=%d cells=%d 外接=%dx%d density=%.2f%%"
               % (m["n"], m["dup"], m["tangle"], len(set((round(x, 3), round(y, 3)) for x, y in pts)),
                  round(m["w"]), round(m["h"]), m["density"]))
    out.append("  缠绕楼层数=%d 段数=%d" % (len(bad), len(segs)))
    out.append("  前 12 段: %s" % (segs[:12],))
    if segs:
        out.append("  首段起点=%d ; 末段终点=%d" % (segs[0][0], segs[-1][1]))
    out.append("  前 24 个缠绕楼层: %s" % (bad[:24],))
    out.append("")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_probe_cix.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
