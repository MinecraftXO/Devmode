# -*- coding: utf-8 -*-
# v2.49.1 验证：Pause（暂停 N 拍）在「换算成 3 球」前后的**实时秒数**是否一致。
#
# 结论要证明的两件事：
#   1) 换算是怎么改变「每拍秒数」的 —— 在球数变化那一格插入 SetSpeed(bpmMultiplier = rate)，
#      于是换算后 1 拍 = 60/(base_bpm*rate) 秒，是原谱每拍秒数的 1/rate 倍（2→3, rate=2/3 → 1.5 倍）。
#   2) duration 乘 rate 正好抵消 → 暂停秒数不变（原速）；
#      不乘 rate（v2.49.0 的写法）→ 暂停秒数变成 1.5 倍（用户实测「停太久」）。
#
# 脚本只做「读盘 + 算术」，不猜游戏内部：bpm 时间轴的算法与 mod 自己的
# CameraFollowGenerator.ApplySpeed 一致（Bpm 型 SetSpeed = 覆盖，Multiplier 型 = 连乘）。

import json
import os

ROOTS = [
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds",
    r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports",
]

OUT = r"C:\Users\miden\AppData\Local\Temp\v2491clock.txt"

RATE = 2.0 / 3.0  # 2 球 → 3 球


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return None


def inspect(path):
    data = load(path)
    if data is None:
        return None
    acts = data.get("actions")
    if not isinstance(acts, list):
        return None

    settings = data.get("settings") or {}
    base = data.get("bpm") or settings.get("bpm") or 0.0
    try:
        base = float(base)
    except Exception:
        base = 0.0

    speeds = []     # (floor, kind, value)  kind: 'bpm' | 'mul'
    pauses = []     # (floor, duration_raw)
    multiplanets = []

    for a in acts:
        if not isinstance(a, dict):
            continue
        t = a.get("eventType")
        floor = a.get("floor", 0)
        try:
            floor = int(floor)
        except Exception:
            floor = 0
        if t == "SetSpeed":
            st = str(a.get("speedType", ""))
            if "bpm" in st.lower():
                try:
                    v = float(a.get("beatsPerMinute", 0) or 0)
                except Exception:
                    v = 0.0
                speeds.append((floor, "bpm", v))
            else:
                try:
                    v = float(a.get("bpmMultiplier", 1) or 1)
                except Exception:
                    v = 1.0
                speeds.append((floor, "mul", v))
        elif t == "Pause":
            try:
                d = float(a.get("duration", 0) or 0)
            except Exception:
                d = 0.0
            pauses.append((floor, d))
        elif t == "MultiPlanet":
            multiplanets.append((floor, a.get("planets")))

    speeds.sort(key=lambda x: x[0])
    return {"base": base, "speeds": speeds, "pauses": pauses, "multiplanets": multiplanets}


def eff_bpm(info, floor):
    bpm = info["base"]
    for f, kind, v in info["speeds"]:
        if f > floor:
            break
        if kind == "bpm":
            if v > 0:
                bpm = v
        else:
            bpm *= v
    return bpm


def main():
    lines = []
    files = []
    for root in ROOTS:
        for dirpath, _, names in os.walk(root):
            for n in names:
                if n.endswith(".adofai"):
                    files.append(os.path.join(dirpath, n))
    files.sort()

    for p in files:
        info = inspect(p)
        if info is None:
            continue
        if not info["pauses"]:
            continue

        rel = p.replace(r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds" + os.sep, "")
        rel = rel.replace(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports" + os.sep, "exports/")
        muls = [v for _, k, v in info["speeds"] if k == "mul"]
        is3 = any(v and abs(v - RATE) < 1e-6 for v in muls) or any(
            str(pl) in ("3", "ThreePlanets") for _, pl in info["multiplanets"])
        lines.append("=== %s" % rel)
        lines.append("    base_bpm=%g  SetSpeed=%d  Multiplanet=%d  looks_3planet=%s"
                     % (info["base"], len(info["speeds"]), len(info["multiplanets"]), is3))
        for floor, d in info["pauses"]:
            bpm = eff_bpm(info, floor)
            sec = (d * 60.0 / bpm) if bpm > 0 else float("nan")
            lines.append("    Pause floor=%-5d duration=%-10s bpm@floor=%-9.4f seconds=%.4f"
                         % (floor, ("%g" % d), bpm, sec))

    # 「按倍率缩放」与「保持原值」两种写法下，换算后这一处暂停的秒数分别是多少。
    # 换算后该格的有效 bpm = 原有效 bpm × rate（换算在同一格插入了 Multiplier=rate 的 SetSpeed）。
    lines.append("")
    lines.append("=== 换算到 3 球之后：两种 duration 写法的实时秒数 ===")
    lines.append("    (换算后 effective bpm = 原 bpm x %.4f，因为插入的 SetSpeed(bpmMultiplier=%.4f))" % (RATE, RATE))
    for p in files:
        info = inspect(p)
        if info is None or not info["pauses"]:
            continue
        muls = [v for _, k, v in info["speeds"] if k == "mul"]
        if any(v and abs(v - RATE) < 1e-6 for v in muls):
            continue  # 只看原谱
        rel = p.replace(r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds" + os.sep, "")
        for floor, d in sorted(info["pauses"]):
            bpm = eff_bpm(info, floor)
            if bpm <= 0:
                continue
            sec0 = d * 60.0 / bpm                      # 原谱
            bpm1 = bpm * RATE
            sec_scaled = (d * RATE) * 60.0 / bpm1      # v2.49.1：duration 乘 rate
            sec_keep = d * 60.0 / bpm1                 # v2.49.0：duration 保持原值
            lines.append("    %-46s floor=%-5d orig=%.4fs | scaled=%.4fs (x%.3f) | keep=%.4fs (x%.3f)"
                         % (rel, floor, sec0, sec_scaled, sec_scaled / sec0 if sec0 else 0,
                            sec_keep, sec_keep / sec0 if sec0 else 0))

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", OUT, "lines", len(lines))


if __name__ == "__main__":
    main()
