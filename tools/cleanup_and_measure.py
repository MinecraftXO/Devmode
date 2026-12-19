# -*- coding: utf-8 -*-
"""清理我自己跑 harness 时误落进关卡夹的 `main.adofai.out.angles.txt`（第一次跑没带 --out），
并实测 5 张三球成品的当前指标。只删这一个文件名，绝不动别的文件。
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import untangle  # noqa: E402

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球", "CE-TX Dramatic Entrance!_三球"]
STRAY = "main.adofai.out.angles.txt"

out = []
for n in NAMES:
    p = os.path.join(W, n, STRAY)
    if os.path.isfile(p):
        os.remove(p)
        out.append("  已清理污染文件：%s\\%s（%d B）" % (n, STRAY, 0))
out.append("")
out.append("== 当前实测（untangle.py）==")
for n in NAMES:
    p = os.path.join(W, n, "main.adofai")
    try:
        a = [float(v) for v in json.load(io.open(p, encoding="utf-8-sig"))["angleData"]]
        m = untangle.metrics(a)
        out.append("%-30s n=%4d dup=%3d tangle=%3d 外接=%dx%d density=%.2f%%"
                   % (n, m["n"], m["dup"], m["tangle"], round(m["w"]), round(m["h"]), m["density"]))
    except Exception as e:
        out.append("%-30s ERR %s" % (n, e))

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_final_state2.txt", "w",
        encoding="utf-8").write("\n".join(out) + "\n")
print("done")
