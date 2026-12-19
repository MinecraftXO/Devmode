# -*- coding: utf-8 -*-
"""对拍：发货源码 src/TrackDensityAnimator.cs 的 FindDenseRuns  vs  Python 独立实现。

做法（沿用项目里 v2.49.8 的套路）：把真源码链接进 tools/_denscmp 的控制台工程编成独立程序，
对每个真实关卡的 angleData 跑一遍，逐张比「密区起止」。
"""
import io
import json
import math
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARNESS = os.path.join(ROOT, "tools", "_denscmp")
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"

RADIUS = 1.25
SKIP = 2
MIN_CROWD = 3
MIN_RUN = 24


def load(path):
    text = io.open(path, "rb").read().decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text), strict=False)


def walk(angles):
    n = len(angles)
    xs = [0.0] * n
    ys = [0.0] * n
    x = y = 0.0
    prev = 0.0
    for i in range(1, n):
        a = prev if angles[i] == 999 else angles[i]
        r = a * math.pi / 180.0
        x += math.sin(r)
        y += math.cos(r)
        xs[i] = x
        ys[i] = y
        prev = a
    return xs, ys


def find_runs(angles):
    """C# FindDenseRuns 的逐行镜像（网格单元 = 半径，扫 3×3）。"""
    n = len(angles)
    if n < 8:
        return []
    xs, ys = walk(angles)
    cell = float(RADIUS)

    grid = {}
    for i in range(n):
        key = (int(math.floor(xs[i] / cell)), int(math.floor(ys[i] / cell)))
        grid.setdefault(key, []).append(i)

    r2 = float(RADIUS) * RADIUS
    dense = [False] * n
    for i in range(n):
        cx = int(math.floor(xs[i] / cell))
        cy = int(math.floor(ys[i] / cell))
        cnt = 0
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= SKIP:
                        continue
                    dx = xs[i] - xs[j]
                    dy = ys[i] - ys[j]
                    if dx * dx + dy * dy < r2:
                        cnt += 1
        dense[i] = cnt >= MIN_CROWD

    runs = []
    start = -1
    for i in range(n + 1):
        d = i < n and dense[i]
        if d:
            if start < 0:
                start = i
            continue
        if start >= 0:
            if i - start >= MIN_RUN:
                runs.append((start, i - 1))
            start = -1
    return runs


def collect():
    out = []
    for p in sorted(os.listdir(WORLDS)):
        main_path = os.path.join(WORLDS, p, "main.adofai")
        if not os.path.exists(main_path):
            continue
        try:
            d = load(main_path)
        except Exception:
            continue
        ang = d.get("angleData") or []
        if len(ang) < 8:
            continue
        out.append((p, [float(a) for a in ang]))
    return out


def main():
    cases = collect()
    print("真实关卡（含量角且 >= 8 格）：%d" % len(cases))

    in_path = os.path.join(HARNESS, "in.txt")
    out_path = os.path.join(HARNESS, "out.txt")
    with io.open(in_path, "w", encoding="utf-8", newline="\n") as f:
        for _, ang in cases:
            f.write(" ".join(repr(a) for a in ang) + "\n")

    build = subprocess.run(["dotnet", "build", "-c", "Release", "-v", "q"],
                           cwd=HARNESS, capture_output=True, text=True)
    if build.returncode != 0:
        print("构建宿主失败：")
        print(build.stdout[-3000:])
        print(build.stderr[-2000:])
        return 1

    dll = os.path.join(HARNESS, "bin", "Release", "net8.0", "denscmp.dll")
    run = subprocess.run(["dotnet", dll, in_path, out_path], capture_output=True, text=True)
    if run.returncode != 0:
        print("运行宿主失败：", run.stdout[-2000:], run.stderr[-2000:])
        return 1

    lines = io.open(out_path, encoding="utf-8").read().replace("\r", "").split("\n")
    ok = 0
    bad = []
    for idx, (name, ang) in enumerate(cases):
        want = find_runs(ang)
        want_text = "-" if not want else ";".join("%d-%d" % r for r in want)
        got_text = (lines[idx] if idx < len(lines) else "").strip() or "-"
        if want_text == got_text:
            ok += 1
        else:
            bad.append((name, want_text, got_text, ang))

    print("对拍一致：%d/%d" % (ok, len(cases)))
    if bad:
        print("")
        print("=== 不一致 ===")
        for name, want, got, ang in bad[:10]:
            print("  %-28s 格数 %-5d" % (name, len(ang)))
            print("     python : %s" % want[:200])
            print("     csharp : %s" % got[:200])
            xs, ys = walk(ang)
            print("     前 6 格坐标：%s" % [(round(xs[i], 4), round(ys[i], 4)) for i in range(min(6, len(ang)))])
    else:
        print("")
        print("逐张一致：密区起止完全对上。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
