# -*- coding: utf-8 -*-
"""v2.50.65 速度/旋转分格 —— 离线对拍（tools/_split25065.py）

在真实成品谱上复现 SpeedRotationSplit 的时间轴与拆分布局，逐条校验：
  1) 拆分后事件的**绝对时刻**不变（|T_new − T_old| < 1e-9 s）；
  2) 补偿后的 |angleOffset| ≤ 360（事件指示器不能被甩出圆盘）；
  3) 目标格 = 相邻（±1/±2）里当前事件数最少的，并列按 +1 → −1 → +2 → −2；
  4) 相对本格（ThisTile）写法的 startTile/endTile 一律跳过（挪格会改轨道作用目标）；
  5) 有「格内分段变速」（0 < ao ≤ 该格跨度）的格跳过。
并打印 C# 侧应当写进日志的那句话，便于和游戏里的实际输出对照。

用法： python tools/_split25065.py
"""
import json
import os
import sys

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EPS = 1e-9


def mod360(v):
    return (v % 360.0 + 360.0) % 360.0


def compute_beats(angles, twirls, planets_at):
    """与 BeatLockRetile.ComputeBeats 同一份公式（700-710 行）。"""
    n = len(angles)
    entry = [0.0] * n
    exit_ = [0.0] * n
    entry[0] = 270.0
    exit_[0] = entry[0] if angles[0] >= 998.5 else mod360(90.0 - angles[0])
    for i in range(1, n):
        entry[i] = mod360(exit_[i - 1] + 180.0)
        exit_[i] = entry[i] if angles[i] >= 998.5 else mod360(90.0 - angles[i])

    beats = [0.0] * n
    ccw = False
    for i in range(n):
        if i in twirls:
            ccw = not ccw
        if angles[i] >= 998.5:
            beats[i] = 0.0
            continue
        if i == 0:
            swept_raw = (entry[0] - exit_[0]) if ccw else (exit_[0] - entry[0])
        else:
            prev_mid = angles[i - 1] >= 998.5
            num3 = 0.0 if prev_mid else 180.0 * (planets_at[i] - 2) / planets_at[i] * (-1.0 if ccw else 1.0)
            swept_raw = (entry[i] + num3 - exit_[i]) if ccw else (exit_[i] - entry[i] - num3)
        swept = mod360(swept_raw)
        beats[i] = 2.0 if (swept < EPS or swept > 360.0 - EPS) else swept / 180.0
    return beats


ABS_ANGLE = {
    "R": 0.0, "E": 45.0, "U": 90.0, "Q": 135.0, "L": 180.0, "Z": 225.0, "D": 270.0,
    "C": 315.0, "B": 300.0, "T": 60.0, "G": 120.0, "F": 240.0, "J": 30.0, "H": 150.0,
    "N": 210.0, "M": 330.0, "p": 15.0, "o": 75.0, "q": 105.0, "W": 165.0, "x": 195.0,
    "V": 255.0, "Y": 285.0, "A": 345.0, "!": 999.0,
}
REL_ANGLE = {"5": 72.0, "6": -72.0, "7": 52.0, "8": -52.0, "9": -30.0,
             "h": 120.0, "j": -120.0, "t": 60.0, "y": 300.0}
PLANET_NAMES = {"TwoPlanets": 2, "ThreePlanets": 3, "FourPlanets": 4, "FivePlanets": 5,
                "SixPlanets": 6, "SevenPlanets": 7, "EightPlanets": 8}


def migrate_path_data(path_data):
    """与 PathDataMigrator.Migrate 同一份映射（旧格式谱面磁盘上只有 pathData）。"""
    out = []
    last = 0.0
    for ch in path_data:
        if ch in ABS_ANGLE:
            angle = ABS_ANGLE[ch]
        else:
            angle = last + REL_ANGLE.get(ch, 0.0)
        out.append(angle)
        last = angle
    return out


def parse_planets(raw):
    if raw is None:
        return 2
    if isinstance(raw, (int, float)):
        return int(raw)
    text = str(raw)
    if text in PLANET_NAMES:
        return PLANET_NAMES[text]
    try:
        return int(float(text))
    except ValueError:
        return 2


def tile_is_absolute(action, key):
    raw = action.get(key)
    if not isinstance(raw, list) or len(raw) < 2:
        return False          # 缺省 ≡ [0, "ThisTile"] = 相对本格
    return str(raw[1]) == "Start"


def analyse(path, search_range=2, max_angle=360.0):
    raw = open(path, encoding="utf-8", errors="replace").read()
    data = json.loads(raw, strict=False)
    angles = [float(a) for a in data.get("angleData", [])]
    if len(angles) < 2 and data.get("pathData"):
        angles = migrate_path_data(data["pathData"])
    actions = data.get("actions", [])
    n = len(angles)
    if n < 2:
        return None

    twirls = set()
    planet_at = {}
    speeds = {}
    pauses = {}
    by_floor = {}
    for a in actions:
        f = int(a.get("floor", -1))
        t = a.get("eventType")
        if t == "Twirl":
            twirls.add(f)
        elif t == "MultiPlanet":
            planet_at[f] = parse_planets(a.get("planets"))
        elif t == "SetSpeed" and 0 <= f < n:
            st = str(a.get("speedType", ""))
            is_mult = "multiplier" in st.lower()
            val = float(a.get("bpmMultiplier", 1.0) if is_mult else a.get("beatsPerMinute", 120.0))
            speeds.setdefault(f, []).append(
                {"ao": float(a.get("angleOffset", 0.0) or 0.0), "mult": is_mult, "val": val})
        elif t == "Pause" and 0 <= f < n:
            pauses.setdefault(f, []).append(float(a.get("duration", 0.0) or 0.0))
        if 0 <= f < n:
            by_floor.setdefault(f, []).append(a)

    planets_at = [2] * n
    cur = 2
    for f in range(n):
        if f in planet_at:
            cur = planet_at[f]
        planets_at[f] = cur

    beats = compute_beats(angles, twirls, planets_at)

    base_bpm = float(data.get("bpm", 120.0) or 120.0)
    if base_bpm <= 0:
        base_bpm = 120.0
    entry = [0.0] * (n + 1)
    cur_bpm = [0.0] * n
    segmented = [False] * n
    cur = base_bpm
    t = 0.0
    for f in range(n):
        items = sorted(speeds.get(f, []), key=lambda x: x["ao"])   # Python sort 稳定
        for si in items:
            cur = cur * si["val"] if si["mult"] else si["val"]
        extra = sum(pauses.get(f, []))
        span = 360.0 if angles[f] >= 998.5 else beats[f] * 180.0
        for si in items:
            if EPS < si["ao"] <= span:
                segmented[f] = True
                break
        cur_bpm[f] = cur
        t += (beats[f] + extra) * 60.0 / cur
        entry[f + 1] = t

    def beat_sec(f):
        return 60.0 / cur_bpm[f]

    order = []
    for k in range(1, search_range + 1):
        order.append(k)
        order.append(-k)

    stats = {"candidates": 0, "split": 0, "rel": 0, "seg": 0, "noslot": 0, "conv": 0}
    max_drift = 0.0
    samples = []

    for f in sorted(by_floor.keys()):
        evs = by_floor[f]
        has_speed = any(e.get("eventType") == "SetSpeed" for e in evs)
        move = None
        move_rel = False
        for e in evs:
            if move is not None or e.get("eventType") != "MoveTrack" or "rotationOffset" not in e:
                continue
            tag = str(e.get("eventTag") or "")
            if tag.lower().startswith("devmode"):
                continue          # 模组自己插入的（搬格 devmode-reloc 等）
            move = e
            move_rel = not tile_is_absolute(e, "startTile") or not tile_is_absolute(e, "endTile")
        if not has_speed or move is None:
            continue
        stats["candidates"] += 1
        if segmented[f]:
            stats["seg"] += 1
            continue

        ao_old = float(move.get("angleOffset", 0.0) or 0.0)
        t_old = entry[f] + ao_old / 180.0 * beat_sec(f)

        best = (-1, None)
        best_count = 1 << 30
        for d in order:
            m = f + d
            if m < 0 or m >= n or segmented[m]:
                continue
            ao_new = (t_old - entry[m]) / beat_sec(m) * 180.0
            if abs(ao_new) > max_angle:
                continue
            c = len(by_floor.get(m, []))
            if c >= best_count:
                continue
            best_count = c
            best = (m, ao_new)
        if best[0] < 0:
            stats["noslot"] += 1
            continue

        m, ao_new = best
        stats["split"] += 1
        if move_rel:
            stats["conv"] += 1
        t_new = entry[m] + ao_new / 180.0 * beat_sec(m)
        max_drift = max(max_drift, abs(t_new - t_old))
        if len(samples) < 4:
            tag = "（相对本格→固化绝对）" if move_rel else ""
            samples.append("    floor %d(ao=%.1f) → floor %d(ao=%.1f) %s 该格事件数 %d→%d  时刻 %.4fs"
                           % (f, ao_old, m, ao_new, tag, len(evs), best_count, t_old))

    msg = ("速度/旋转拆格：同格 %d 处 → 拆开 %d 处（相对本格轨道已固化绝对格号 %d；跳过 转换失败 %d / "
           "格内分段变速 %d / 无合适邻格 %d），时刻偏差 ≤ %.2e s。"
           % (stats["candidates"], stats["split"], stats["conv"], stats["rel"], stats["seg"],
              stats["noslot"], max_drift))
    return {"msg": msg, "samples": samples, "stats": stats, "max_drift": max_drift, "n": n}


def main():
    targets = ["XC-X", "2128998212_三球", "3656028222_三球", "3651169643_三球", "CETX-X_三球_三球", "XN-X"]
    ok = True
    for name in targets:
        path = os.path.join(WORLDS, name, "main.adofai")
        if not os.path.exists(path):
            print("[跳过] %s（没有 main.adofai）" % name)
            continue
        r = analyse(path)
        if r is None:
            print("[跳过] %s（angleData 太短）" % name)
            continue
        print("=" * 72)
        print("%s（%d 格）" % (name, r["n"]))
        print("  " + r["msg"])
        for s in r["samples"]:
            print(s)
        if r["max_drift"] > 1e-9:
            print("  !! 时刻偏差过大：%.3e s" % r["max_drift"])
            ok = False
    print()
    print("时刻不变校验：", "PASS（全部 ≤ 1e-9 s）" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
