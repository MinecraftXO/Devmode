# -*- coding: utf-8 -*-
# v2.50.32 诊断：方块平移目标的「逐格翻向」分析
# 机制假设：CameraTrackMoveFollow 的平移目标 = 球当前所在格的计时位移。
# 球(前沿行星)逐拍前进一格，若相邻格位移不同，目标就每拍变一次 → 平滑收敛追赶 → 左右乱动。
# 本脚本从成品 JSON 还原每格「驻留位移」图，统计相邻格位移差，并定位集中段。
import json, re, math, sys

def load(p):
    raw = open(p, encoding="utf-8-sig", errors="replace").read()
    txt = raw[raw.index("{"):]
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    return json.loads(txt, strict=False)

def analyze(path, name):
    d = load(path)
    N = len(d.get("angleData", []))
    acts = d.get("actions", [])
    # 位移图（驻留值）：MoveTrack 计时到位后驻留 positionOffset（格）。
    # 模组自插的搬格事件（eventTag 带 devmode）不算作者位移，且搬格格净位移=0。
    reloc = set()
    disp = {}  # floor -> (x, y, src)
    for e in acts:
        t = e.get("eventType")
        if t not in ("MoveTrack", "PositionTrack"):
            continue
        tag = str(e.get("eventTag", ""))
        f0 = e.get("floor", 0)
        rng = e.get("floorCount", e.get("range", 1)) or 1
        off = e.get("positionOffset") or [0, 0]
        try:
            off = (float(off[0]), float(off[1]))
        except Exception:
            continue
        if "devmode" in tag.lower():
            if t == "MoveTrack":
                for f in range(f0, min(N, f0 + rng)):
                    reloc.add(f)
            continue  # 模组事件：搬格（净=0）/ 其他自插事件不参与作者位移图
        for f in range(f0, min(N, f0 + rng)):
            disp[f] = (off[0], off[1], t)

    # 相邻格位移差（前沿行星逐拍从格 i-1 到 i，镜头目标跟着变）
    diffs = []
    for i in range(1, N):
        a = disp.get(i - 1, (0.0, 0.0))
        b = disp.get(i, (0.0, 0.0))
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        if abs(dx) > 1e-6 or abs(dy) > 1e-6:
            diffs.append((i, dx, dy, math.hypot(dx, dy)))
    big = [x for x in diffs if x[3] > 0.5]  # 超过半格的目标跳变（肉眼可感）
    print("=" * 76)
    print(name, "格子:", N, " 有作者位移的格:", len(disp), " 搬格格:", len(reloc))
    print("相邻格位移跳变(>0.1格):", len(diffs), "  显著跳变(>0.5格):", len(big))
    # 聚类成段（间隔 <8 格算同段），列前 12 段
    segs = []
    for x in big:
        if segs and x[0] - segs[-1][1] < 8:
            segs[-1][1] = x[0]
            segs[-1][2] = max(segs[-1][2], x[3])
        else:
            segs.append([x[0], x[0], x[3]])
    segs.sort(key=lambda s: -s[2])
    for s in segs[:12]:
        print("  段 格 %5d ~ %5d  最大跳变 %.2f 格" % (s[0], s[1], s[2]))
    # 跳变方向：x 分量的符号翻转 = 左右乱动
    flips = [x for x in diffs if x[3] > 0.5 and disp.get(x[0], (0,0))[0] * disp.get(x[0]-1, (0,0))[0] < 0]
    print("  其中 x 分量左右翻向:", len(flips), "处", ["格%d" % f[0] for f in flips[:8]])

for p, n in [
    (r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai", "CI-X_三球"),
    (r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CE-X_三球\main.adofai", "CE-X_三球"),
    (r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球\main.adofai", "CETX-X_三球"),
]:
    try:
        analyze(p, n)
    except Exception as ex:
        print(n, "FAIL", ex)
