# -*- coding: utf-8 -*-
"""改后核对：把「我动手前的原始备份」与「现在磁盘上的关卡」比，量出
  - 格数 / 中旋 999 个数是否不变
  - dup（完全重合）/ tangle（近距缠绕）是否清零
  - 转角幅度变化格数（= 每格时长变了的格数，0 = 节奏严格未变）
用法：python tools/verify_t3_applied.py
"""
import glob
import io
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import untangle  # noqa: E402

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_applied_final.txt"

# 每张关卡「我动手前的原始备份」的时间戳（0241xx 是本次动手时创建的）
ORIG = {
    "CI-X_三球": "main.adofai.bak_20260923_024108",
    "CETX-X_三球": "main.adofai.bak_20260923_024108",
    "CE-X_三球": "main.adofai.bak_20260923_024109",
    "CE-TX Dramatic Entrance!_三球": "main.adofai.bak_20260923_024111",
}
NAMES = list(ORIG.keys()) + ["XS-X_三球"]


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def turns(a):
    out = []
    prev = None
    for i, v in enumerate(a):
        if v == 999 or prev is None:
            out.append(None)
        else:
            t = (v - prev) % 360.0
            if t > 180.0:
                t -= 360.0
            out.append(t)
        if v != 999:
            prev = v
    return out


rows = []
for n in NAMES:
    d = os.path.join(WORLDS, n)
    cur = [float(v) for v in load(os.path.join(d, "main.adofai"))["angleData"]]
    mc = untangle.metrics(cur)
    bak = ORIG.get(n)
    bp = os.path.join(d, bak) if bak else None
    if not bp or not os.path.isfile(bp):
        rows.append("%s\n  当前 格数=%d dup=%d tangle=%d 外接=%dx%d density=%.2f%%\n  （本次未改动 / 无原始备份可比）"
                    % (n, mc["n"], mc["dup"], mc["tangle"], round(mc["w"]), round(mc["h"]), mc["density"]))
        continue
    old = [float(v) for v in load(bp)["angleData"]]
    mo = untangle.metrics(old)
    to, tc = turns(old), turns(cur)
    chg = big = 0
    for x, y in zip(to, tc):
        if x is None or y is None:
            continue
        dd = abs(abs(x) - abs(y))
        if dd > 1e-6:
            chg += 1
        if dd > 1.0:
            big += 1
    mid_o = sum(1 for v in old if v == 999)
    mid_c = sum(1 for v in cur if v == 999)
    rows.append(
        "%s\n"
        "  格数 %d -> %d  %s ｜ 中旋999 %d -> %d  %s\n"
        "  dup %d -> %d ｜ tangle %d -> %d ｜ 外接 %dx%d -> %dx%d ｜ density %.2f%% -> %.2f%%\n"
        "  转角幅度变化 %d 格（>1° 的 %d 格）＝ 全谱 %.2f%%  -> %s"
        % (n,
           len(old), len(cur), "OK" if len(old) == len(cur) else "!!变了",
           mid_o, mid_c, "OK" if mid_o == mid_c else "!!变了",
           mo["dup"], mc["dup"], mo["tangle"], mc["tangle"],
           round(mo["w"]), round(mo["h"]), round(mc["w"]), round(mc["h"]),
           mo["density"], mc["density"],
           chg, big, 100.0 * chg / max(1, len(old)),
           "节奏严格未变" if chg == 0 else "接缝处时长有改动"))

io.open(OUT, "w", encoding="utf-8").write("\n\n".join(rows) + "\n")
print("done")
