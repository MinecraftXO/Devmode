# -*- coding: utf-8 -*-
"""把整理器的实际动作摊开：对每个被接受的接缝，算「接缝那一格的转角」在整理前/后是多少度，
并换算成「拍」（180° = 1 拍）。用来判断「1 拍及以上的旋转」在物理上对应什么。

用法：python tools/seam_turn_probe.py <写回前备份.adofai> <写回后.adofai>
"""
import glob
import io
import json
import os
import sys

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return [float(v) for v in json.load(f)["angleData"]]


def turn(a, j):
    if j <= 0 or j >= len(a):
        return None
    if a[j] == 999.0 or a[j - 1] == 999.0:
        return None
    d = (a[j] - a[j - 1]) % 360
    return d


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "CE-X_三球"
    d = os.path.join(WORLDS, name)
    baks = sorted(glob.glob(os.path.join(d, "main.adofai.bak_*")))
    before = load(baks[-1])
    after = load(os.path.join(d, "main.adofai"))
    diff = [i for i in range(len(before)) if abs(before[i] - after[i]) > 1e-6]
    lines = ["== %s：整理前后角度不同的格 %d / %d" % (name, len(diff), len(before))]
    # 变更区间起点 = 接缝（第一格变化的索引）
    seams = []
    for i in diff:
        if not seams or i > seams[-1][1] + 1:
            seams.append([i, i])
        else:
            seams[-1][1] = i
    lines.append("   推断出的接缝区间数：%d" % len(seams))
    lines.append("   接缝| 转角(前)  转角(后)  拍(前)  拍(后)")
    hot = 0
    for a, b in seams:
        tb, ta = turn(before, a), turn(after, a)
        fb = None if tb is None else tb / 180.0
        fa = None if ta is None else ta / 180.0
        flag = ""
        if fa is not None and fa >= 1.0 - 1e-9:
            flag = "  <== 1 拍及以上"
            hot += 1
        lines.append("   %5d| %8s %9s %7s %7s%s"
                     % (a, tb, ta,
                        "n/a" if fb is None else "%.3f" % fb,
                        "n/a" if fa is None else "%.3f" % fa, flag))
    lines.append("   整理后接缝转角达到 1 拍(180°) 及以上的接缝数：%d / %d" % (hot, len(seams)))
    io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_seam_turn.txt", "w", encoding="utf-8").write("\n".join(lines))
    print("done")


if __name__ == "__main__":
    main()
