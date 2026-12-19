# -*- coding: utf-8 -*-
"""按游戏真实规则逐格重放，算总拍数 / 总时长。
规则来源（.decompile_all\\Assembly-CSharp.decompiled.cs）：
  loader 31061-31105 : exitangle = 90 - a ; entry[i+1] = exit[i] + 180 ; midspin 时 exit = entry
  CalculateSingleFloorAngleLength 31116-31152 :
      num = invAngle * (!isCCW ? +1 : -1)   (midspin -> 0)
      swept = GetAngleMoved(entry + num, exit + (mid ? num : 0), !isCCW)
      |swept| <= 1e-6 或 >= 2pi-eps -> (midspin ? 0 : 2pi + 由 turnaround 标记)
      hold: swept += holdLength * 2 * 2pi
  GetAngleMoved 59408 : mod((exit-entry) * (isCW?+1:-1), 2pi)
  GetInverseAnglePerBeatMultiplanet 59376 : pi*(p-2)/p
  AngleToTime 59420 : mod(angle,2pi)/pi * (60/bpm)   -> 即 180 度 = 1 拍
Twirl 事件翻转 isCCW（30905/30957 附近 case '/'）。
"""
import json, os, math, sys
from collections import Counter

TAU = 2.0 * math.pi

def getmod(x, m):
    return (x % m + m) % m

def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)

def build(level, planets, snap=None):
    """返回 (角列表', 每格 info) ; snap: None=不吸附, 'even'=C# 默认, 'away'=AwayFromZero, 'guard'=even+避退化角"""
    raw = [float(v) for v in level["angleData"]]
    n = len(raw)
    inv = 180.0 * (planets - 2.0) / planets
    lattice = 90.0 / planets
    snapped_cnt = 0
    guard_cnt = 0
    angles = []
    for a in raw:
        if a == 999.0:
            angles.append(999.0)
            continue
        deg = a
        if snap is not None:
            r = deg / lattice
            if snap == 'away':
                k = math.floor(r + 0.5) if r >= 0 else math.ceil(r - 0.5)
            else:  # even / guard 都用 C# Math.Round 默认 ToEven
                k = round(r)  # python round 也是 banker's rounding
            s = k * lattice
            if snap == 'guard':
                swept_s = getmod(s - inv, 360.0)
                if swept_s <= 1e-6 or swept_s >= 360.0 - 1e-6:
                    up = getmod(s + lattice, 360.0)
                    down = getmod(s - lattice, 360.0)
                    tgt = getmod(deg - inv, 360.0)
                    def gap(c):
                        g = abs(getmod(getmod(c - inv, 360.0) - tgt, 360.0))
                        return min(g, 360.0 - g)
                    s = up if gap(up) <= gap(down) else down
                    guard_cnt += 1
            if abs(s - deg) > 1e-6:
                snapped_cnt += 1
            deg = getmod(s, 360.0)
        angles.append(deg)
    return angles, inv, snapped_cnt, guard_cnt

def simulate(level, planets, snap=None):
    angles, inv, snapped_cnt, guard_cnt = build(level, planets, snap)
    n = len(angles)
    # ---- isCCW 翻转（Twirl） ----
    flip_at = []
    holds = {}
    bpm_events = []
    for ev in level.get("actions", []) or []:
        t = ev.get("eventType")
        fl = int(ev.get("floor", 0))
        if t == "Twirl":
            flip_at.append(fl)
        elif t == "Hold":
            holds[fl] = float(ev.get("duration", 0)) * 2.0   # holdLength 单位=拍?（游戏里 holdLength*2*pi 直接加）
        elif t == "SetSpeed":
            st = ev.get("speedType", "Multiplier")
            if st == "Multiplier":
                bpm_events.append((fl, float(ev.get("bpmMultiplier", 1)), False))
            else:
                bpm_events.append((fl, float(ev.get("beatsPerMinute", level["settings"]["bpm"])), True))
    flip_at.sort()
    bpm_events.sort()

    # ---- entry / exit ----
    entry = [0.0] * n
    exit_ = [0.0] * n
    mid = [False] * n
    entry[0] = 270.0
    for j in range(n):
        a = angles[j]
        mid[j] = (a == 999.0)
        exit_[j] = entry[j] if a == 999.0 else getmod(90.0 - a, 360.0)
        if j + 1 < n:
            entry[j + 1] = getmod(exit_[j] + 180.0, 360.0)
    exit_[n - 1] = getmod(entry[n - 1] + 180.0, 360.0)

    # ---- 每格 ----
    base_bpm = float(level["settings"]["bpm"])
    bpm = base_bpm
    ei = 0
    flip = False
    fi = 0
    total_beats = 0.0
    total_time = 0.0
    turnarounds = 0
    beat_list = []
    swept_hist = Counter()
    for i in range(n):
        while fi < len(flip_at) and flip_at[fi] <= i:
            flip = not flip
            fi += 1
        while ei < len(bpm_events):
            fl, v, is_abs = bpm_events[ei]
            if fl > i:
                break
            bpm = v if is_abs else bpm * v
            ei += 1
        isccw = flip
        sgn = -1.0 if isccw else 1.0
        num = inv * sgn
        if mid[i]:
            num = 0.0
        if i > 0 and mid[i - 1] and planets > 2:
            num -= (360.0 + inv) * sgn
        a1 = entry[i] + num
        a2 = exit_[i] + (num if mid[i] else 0.0)
        swept = getmod((a2 - a1) * (1.0 if not isccw else -1.0), 360.0)
        if swept <= 1e-6 or swept >= 360.0 - 1e-6:
            if mid[i]:
                swept = 0.0
            else:
                swept = 360.0
                turnarounds += 1
        if i in holds:
            swept += holds[i] * 360.0
        beats = swept / 180.0
        total_beats += beats
        total_time += beats * 60.0 / bpm
        beat_list.append(beats)
        swept_hist[round(swept, 3)] += 1
    return dict(n=n, beats=total_beats, time=total_time, turnarounds=turnarounds,
                snapped=snapped_cnt, guard=guard_cnt, hist=swept_hist)

if __name__ == "__main__":
    out = []
    ex = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
    src = os.path.join(ex, "planets_original_20260924_220155_179.adofai")
    prod = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球\main.adofai"
    prev = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球\main.adofai.bak_20260923_024108"

    L = load(src)
    out.append("### 源谱（2 球）%s" % os.path.basename(src))
    r = simulate(L, 2, None)
    out.append("  格=%d  拍=%.3f  时长=%.3f s  turnaround=%d" % (r["n"], r["beats"], r["time"], r["turnarounds"]))

    out.append("")
    out.append("### 成品（3 球）v2.49.5  main.adofai  —— 已吸附 AwayFromZero")
    if os.path.exists(prod):
        p = load(prod)
        r = simulate(p, 3, None)
        out.append("  实测文件: 格=%d 拍=%.3f 时长=%.3f s turnaround=%d" % (r["n"], r["beats"], r["time"], r["turnarounds"]))

    out.append("")
    out.append("### 源谱 -> 3 球 三种吸附规则（从源谱现算，同一输入）")
    for tag, s in (("不吸附", None), ("v2.49.4 旧规则 even", 'even'), ("v2.49.5 新规则 away", 'away'), ("even + 避退化角(guard)", 'guard')):
        r = simulate(L, 3, s)
        out.append("  %-24s 拍=%9.3f  时长=%8.3f s  turnaround=%4d  吸附=%4d  避退化角=%4d" %
                   (tag, r["beats"], r["time"], r["turnarounds"], r["snapped"], r["guard"]))

    out.append("")
    out.append("### 参考：WAV 时长 = 24721244/176400 = %.2f s ; 源谱 settings.bpm=%s offset=%s" %
               (24721244 / 176400.0, L["settings"].get("bpm"), L["settings"].get("offset")))

    with open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_clock.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("ok")
