# -*- coding: utf-8 -*-
"""① 量化 CI-X 的 MoveTrack（作者用于「搬走方块 + 隐藏」）时刻漂移；
② 普查用户创意工坊谱面，给出「方向规整度」基线（连续同向段长度）。
只读。"""
import json, os, sys, glob, collections, statistics

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
ROOT_CIX = os.path.join(GAME, "CI-X")
EXP_ORIG = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"

def load(p):
    try:
        with open(p, "r", encoding="utf-8-sig", errors="replace") as f:
            d = json.loads(f.read(), strict=False)
        return d[0] if isinstance(d, list) else d
    except Exception as e:
        return None

def bpm_timeline(lv):
    """返回每格的起始时间（秒）。粗糙但一致：按 SetSpeed 的 bpmMultiplier 连乘。
    这里只用于「源谱 vs 成品」的相对比较，两边算法相同。"""
    tiles = lv.get("angleData") or []
    n = len(tiles)
    bpm = float(lv.get("settings", {}).get("bpm", 120) or 120)
    times = [0.0] * (n + 2)
    # 事件按 floor 分组
    ev = collections.defaultdict(list)
    for a in lv.get("actions", []):
        try:
            ev[int(a.get("floor", 0))].append(a)
        except Exception:
            pass
    cur_bpm = bpm
    t = 0.0
    times[0] = 0.0
    for i in range(1, n + 2):
        # 该格耗时 = 1 拍（简化：换算前后每格都固定 1 拍量纲不同，仅用于相对比较）
        times[i] = t
        t += 60.0 / max(1e-6, cur_bpm)
        for a in ev.get(i, []):
            if a.get("eventType") == "SetSpeed":
                if "bpmMultiplier" in a and a.get("bpmMultiplier"):
                    cur_bpm *= float(a["bpmMultiplier"])
                elif a.get("beatsPerMinute"):
                    cur_bpm = float(a["beatsPerMinute"])
    return times, cur_bpm

def analyze_movetrack(lv, label):
    times, _ = bpm_timeline(lv)
    bpm = float(lv.get("settings", {}).get("bpm", 120) or 120)
    spb = 60.0 / bpm
    rows = []
    for a in lv.get("actions", []):
        if a.get("eventType") != "MoveTrack":
            continue
        ao = a.get("angleOffset")
        if ao is None:
            continue
        f = int(a.get("floor", 0))
        t = times[f] if f < len(times) else 0.0
        rows.append((f, float(ao), float(ao) / 180.0 * spb, a.get("opacity")))
    print("[%s] MoveTrack 总数=%d（带 angleOffset 的 %d）" % (
        label, sum(1 for a in lv.get("actions", []) if a.get("eventType") == "MoveTrack"), len(rows)))
    nz = [r for r in rows if abs(r[1]) > 1e-9]
    print("  其中 angleOffset 非零 %d 个；按标签 BPM=%.0f 折算的「格内秒数」绝对值前 8：" % (len(nz), bpm))
    for r in sorted(nz, key=lambda x: -abs(x[2]))[:8]:
        print("    floor=%-5d angleOffset=%-8.0f 格内位移=%.3f s  opacity=%s" % (r[0], r[1], r[2], r[3]))
    if nz:
        ds = [abs(r[2]) for r in nz]
        print("  格内秒数：均值 %.3f s、最大 %.3f s、合计 %.1f s" % (statistics.mean(ds), max(ds), sum(ds)))
    hide = [r for r in nz if r[3] == 0]
    print("  ← 其中「opacity 目标 = 0（把方块隐掉）」且 angleOffset 非零的：%d 个" % len(hide))
    print()

print("=" * 72)
d3 = load(ROOT_CIX)
d2 = load(EXP_ORIG)
if d3:
    analyze_movetrack(d3, "根目录 CI-X（三球，未修 angleOffset）")
if d2:
    analyze_movetrack(d2, "原谱留档（两球，基准）")

print("=" * 72)
print("创意工坊谱面「方向规整度」基线（Worlds\\*\\main.adofai）")
print()
rows = []
if os.path.isdir(WORLDS):
    for p in sorted(glob.glob(os.path.join(WORLDS, "*", "main.adofai"))):
        lv = load(p)
        if not lv:
            continue
        tiles = lv.get("angleData") or []
        if len(tiles) < 30:
            continue
        # 每格旋转量 = mod(prev - cur - 180, 360) 的符号（同项目口径）
        turns = []
        for i in range(1, len(tiles)):
            import math
            d = (tiles[i - 1] - tiles[i] - 180.0) % 360.0
            s = math.sin(math.radians(d))
            turns.append(0 if abs(s) < 1e-6 else (1 if s > 0 else -1))
        # 连续同向段长度
        runs = []
        cur = 0
        last = 0
        for s in turns:
            if s == 0:
                continue
            if s == last:
                cur += 1
            else:
                if cur:
                    runs.append(cur)
                last = s
                cur = 1
        if cur:
            runs.append(cur)
        pc = lv.get("settings", {}).get("planetCount") or 1
        rows.append((os.path.basename(os.path.dirname(p)), len(tiles), pc,
                     len(runs), round(statistics.mean(runs), 2) if runs else 0,
                     round(statistics.median(runs), 1) if runs else 0, max(runs) if runs else 0))
    rows.sort(key=lambda r: -r[3])
    print("  %-34s %6s %4s %6s %8s %8s %6s" % ("关卡", "格数", "球", "段数", "均长", "中位", "最长"))
    for r in rows[:22]:
        print("  %-34s %6d %4s %6d %8.2f %8.1f %6d" % r)
    if rows:
        print()
        print("  合计 %d 张；「连续同向段」均长 %.2f、中位 %.1f（越大 = 越像「一路朝一个方向走」）"
              % (len(rows), statistics.mean([r[4] for r in rows]), statistics.median([r[5] for r in rows])))
else:
    print("  Worlds 目录不存在：", WORLDS)
