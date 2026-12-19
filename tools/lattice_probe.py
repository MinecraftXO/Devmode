# -*- coding: utf-8 -*-
"""疑点核查：CETX-X_三球 写回前后 / 源谱副本 的「绝对方向网格」与「转角分布」对比。
合法步长：2 球 = 90/2 = 45°，3 球 = 90/3 = 30°。绝对方向必须落在网格上（999 = midspin 除外）。
"""
import glob, io, json, math, os, collections

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260922_235026_444.adofai"


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def report(tag, path):
    a = [float(v) for v in load(path)["angleData"]]
    lines = ["-- %s  (%d 格)  %s" % (tag, len(a), os.path.basename(path))]
    for step in (45.0, 30.0, 15.0):
        bad = [v for v in a if v != 999.0 and abs(v / step - round(v / step)) > 1e-6]
        lines.append("   步长 %4.0f°：网格外绝对方向 %4d 格" % (step, len(bad)))
    turns = collections.Counter()
    for i in range(2, len(a)):
        if a[i] == 999.0 or a[i - 1] == 999.0:
            continue
        turns[round((a[i] - a[i - 1]) % 360, 3)] += 1
    lines.append("   转角分布（度:出现次数）= " + str(dict(sorted(turns.items())))[:400])
    return lines


out = []
out += report("源谱副本(2球)", SRC)
baks = sorted(glob.glob(os.path.join(W, "main.adofai.bak_*")))
out += report("写回前(备份)", baks[-1])
out += report("写回后(现行)", os.path.join(W, "main.adofai"))
io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_lattice_probe.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
