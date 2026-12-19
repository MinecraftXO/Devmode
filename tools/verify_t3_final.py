# -*- coding: utf-8 -*-
"""独立复核：拿 tools/untangle.py 的另一套实现，对拍 C# 整理器跑出来的 5 张三球成品。

对每一关比 输入（Worlds/<关>/main.adofai） 与 输出（.workbuddy/_t3out/<关>.adofai）：
  n        格数（必须相等 —— 整理只改方向，不增删格子）
  dup      完全重合的格数
  tangle   近距缠绕数（间距 < 0.95 且索引差 > 2）
  minGap   非相邻格的最小间距（越小越贴，0 = 完全压在一起）
  dens     占位密度 %
  midspin  999 的个数（必须相等）
  turnChg  转角幅度发生变化的格数；turnChgBig 其中变化 > 1° 的
指标定义全部复用 tools/untangle.py，不另起一套。
"""
import io
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import untangle  # noqa: E402

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUTDIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, ".workbuddy", "_t3_full")
LABEL = sys.argv[2] if len(sys.argv) > 2 else ""

NAMES = [
    "CI-X_三球",
    "CETX-X_三球",
    "CE-X_三球",
    "XS-X_三球",
    "CE-TX Dramatic Entrance!_三球",
]


def load(path):
    with io.open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def angles_of(path):
    return [float(v) for v in load(path)["angleData"]]


def turns(angles):
    """有符号转角（-180, 180]，999 记 None（沿用前格方向）。"""
    out = []
    prev = None
    for i, a in enumerate(angles):
        if a == 999:
            out.append(None)
            continue
        if prev is None:
            out.append(None)
        else:
            t = (a - prev) % 360
            if t > 180:
                t -= 360
            out.append(t)
        prev = a
    return out


def min_gap(pts, skip=2):
    """非相邻格（索引差 > skip）的最小间距。"""
    best = float("inf")
    n = len(pts)
    for i in range(n):
        xi, yi = pts[i]
        for j in range(i - skip - 1, -1, -1):
            xj, yj = pts[j]
            # 一旦 x 方向已经拉开超过 best 就能剪枝（坐标单调性不可靠，故只做粗剪）
            dx = xi - xj
            dy = yi - yj
            d2 = dx * dx + dy * dy
            if d2 < best:
                best = d2
    return math.sqrt(best) if best != float("inf") else float("inf")


def summarize(angles):
    m = untangle.metrics(angles)
    return {
        "n": m["n"],
        "dup": m["dup"],
        "tangle": m["tangle"],
        "w": m["w"],
        "h": m["h"],
        "dens": m["density"],
        "minGap": min_gap(m["pts"], 2),
        "midspin": sum(1 for v in angles if v == 999),
    }


def turn_delta(before, after):
    tb, ta = turns(before), turns(after)
    changed = 0
    big = 0
    total = 0.0
    for i in range(len(tb)):
        x, y = tb[i], ta[i]
        if x is None or y is None:
            continue
        d = abs(abs(x) - abs(y))
        if d > 1e-6:
            changed += 1
            total += d
        if d > 1.0:
            big += 1
    return changed, big, total


lines = []
lines.append("== 5 张三球成品：C# 整理器 前/后 独立复核（untangle.py 另一套实现）==" + ("  模式=" + LABEL if LABEL else ""))
lines.append("输出目录：" + OUTDIR)
lines.append("")
ok_all = True
for name in NAMES:
    src = os.path.join(WORLDS, name, "main.adofai")
    dst = os.path.join(OUTDIR, name + ".adofai")
    if not os.path.isfile(src):
        lines.append("%-30s 缺源谱 %s" % (name, src))
        ok_all = False
        continue
    if not os.path.isfile(dst):
        # 整理器「没改善就不落盘」是约定行为：此时源谱本身必须已经是干净的。
        s0 = summarize(angles_of(src))
        clean = s0["dup"] == 0 and s0["tangle"] == 0
        lines.append("-" * 78)
        lines.append(name + "   未产出（整理器判定无需改动）")
        lines.append("  源谱 格数 %d  重合格 %d  近距缠绕 %d  最小间距 %.4f  -> %s"
                     % (s0["n"], s0["dup"], s0["tangle"], s0["minGap"],
                        "本来就干净，符合约定" if clean else "!! 源谱并不干净，却没产出"))
        if not clean:
            ok_all = False
        continue
    a0 = angles_of(src)
    a1 = angles_of(dst)
    s0 = summarize(a0)
    s1 = summarize(a1)
    chg, big, tot = turn_delta(a0, a1)

    lines.append("-" * 78)
    lines.append(name)
    lines.append("  格数      %5d -> %5d  %s" % (s0["n"], s1["n"], "OK" if s0["n"] == s1["n"] else "!! 变了"))
    lines.append("  中旋999   %5d -> %5d  %s" % (s0["midspin"], s1["midspin"],
                 "OK" if s0["midspin"] == s1["midspin"] else "!! 变了"))
    lines.append("  重合格    %5d -> %5d" % (s0["dup"], s1["dup"]))
    lines.append("  近距缠绕  %5d -> %5d" % (s0["tangle"], s1["tangle"]))
    lines.append("  最小间距  %7.4f -> %7.4f" % (s0["minGap"], s1["minGap"]))
    lines.append("  外接      %dx%d -> %dx%d   密度 %.2f%% -> %.2f%%"
                 % (round(s0["w"]), round(s0["h"]), round(s1["w"]), round(s1["h"]),
                    s0["dens"], s1["dens"]))
    lines.append("  转角幅度变化  %d 格（其中 >1° 的 %d 格，累计 %.1f°）／ 总 %d 格 = %.2f%%"
                 % (chg, big, tot, s0["n"], 100.0 * chg / max(1, s0["n"])))

    if s0["n"] != s1["n"] or s0["midspin"] != s1["midspin"]:
        ok_all = False
    if s1["dup"] != 0 or s1["tangle"] != 0:
        ok_all = False

lines.append("")
lines.append("总体：%s" % ("全部 5 关 格数/中旋不变 且 重合=0、缠绕=0 —— 通过" if ok_all else "有项目未达标 —— 见上"))

text = "\n".join(lines)
tag = LABEL.replace(" ", "") or "default"
io.open(os.path.join(ROOT, "tools", "_verify_t3_" + tag + ".txt"), "w", encoding="utf-8").write(text)
print("written")
