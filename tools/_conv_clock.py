# -*- coding: utf-8 -*-
# 判定：换算成 3 球后，谱面的**实时总时长**是否与源谱一致（= 节奏有没有被改坏）。
#
# 每格拍数公式（取自游戏本体 scrMisc，权威）：
#     GetTimeBetweenAngles(e,x,speed,bpm,isCW) = mod((x-e)*±1, 2PI)/PI * (60/bpm/speed)
#     GetAnglePerBeatMultiplanet(p) = 2*PI/p        -> 1 拍扫过 2*PI/p 弧度
#     GetInverseAnglePerBeatMultiplanet(p) = PI*(p-2)/p
#   => 每格扫角 sweep = degree + 360/p - 180（度），拍数 = sweep/180
#      其中 degree = 该格角度（180 = 直行），由 angleData 的相邻朝向差反解：
#          degree_i = (heading_{i-1} + 180 - heading_i) mod 360   (0 -> 360)
#
# 只用文件公开数据：settings.bpm、angleData、actions(SetSpeed/MultiPlanet/Pause)。

import json
import os

EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\AppData\Local\Temp\conv_clock.txt"
MIDSPIN = 999.0


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return None


def events_of(data):
    base = data.get("bpm")
    if base is None:
        base = (data.get("settings") or {}).get("bpm")
    try:
        base = float(base)
    except Exception:
        base = 100.0

    speeds, planets, pauses, twirls = [], [], [], set()
    for a in data.get("actions") or []:
        if not isinstance(a, dict):
            continue
        t = a.get("eventType")
        try:
            fl = int(a.get("floor", 0))
        except Exception:
            fl = 0
        if t == "Twirl":
            twirls.add(fl)
            continue
        if t == "SetSpeed":
            st = str(a.get("speedType") or "").lower()
            if "mult" in st:
                try:
                    v = float(a.get("bpmMultiplier", 1) or 1)
                except Exception:
                    v = 1.0
                speeds.append((fl, "mul", v))
            else:
                try:
                    v = float(a.get("beatsPerMinute", 0) or 0)
                except Exception:
                    v = 0.0
                speeds.append((fl, "set", v))
        elif t == "MultiPlanet":
            planets.append((fl, str(a.get("planets") or "")))
        elif t == "Pause":
            try:
                pauses.append((fl, float(a.get("duration", 0) or 0)))
            except Exception:
                pauses.append((fl, 0.0))
    speeds.sort(key=lambda x: x[0])
    planets.sort(key=lambda x: x[0])
    return base, speeds, planets, pauses, twirls


def planet_at(planets, floor, default=2):
    p = default
    for fl, v in planets:
        if fl > floor:
            break
        if "3" in v or "Three" in v:
            p = 3
        elif "4" in v or "Four" in v:
            p = 4
        elif "2" in v or "Two" in v:
            p = 2
    return p


def degrees(angle_data, twirls):
    """angleData -> 每格 degree（180 = 直行）；midspin 记 None。Twirl 反转顺/逆时针。"""
    out = []
    prev = None
    cw = True
    for i, v in enumerate(angle_data):
        if i in twirls:
            cw = not cw
        if not isinstance(v, (int, float)) or float(v) == MIDSPIN:
            out.append(None)
            continue
        cur = float(v)
        if prev is None:
            out.append(None)
        else:
            base = prev + 180.0
            d = ((base - cur) if cw else (cur - base)) % 360.0
            if d == 0.0:
                d = 360.0
            out.append(d)
        prev = cur
    return out


def total(data):
    ang = data.get("angleData") or []
    if not ang:
        return None
    base, speeds, planets, pauses, twirls = events_of(data)
    degs = degrees(ang, twirls)

    bpm = base
    si = 0
    total_s = 0.0
    beats_sum = 0.0
    for i in range(len(ang)):
        while si < len(speeds) and speeds[si][0] <= i:
            _, kind, v = speeds[si]
            if kind == "set":
                if v > 0:
                    bpm = v
            else:
                bpm *= v
            si += 1
        d = degs[i]
        p = planet_at(planets, i)
        if d is None:
            beats = 1.0  # 首格 / midspin：按 1 拍（微不足道的一格）
        else:
            beats = (d + 360.0 / p - 180.0) / 180.0
        beats_sum += beats
        if bpm > 0:
            total_s += beats * 60.0 / bpm

    for fl, dur in pauses:
        bpm = base
        for f, kind, v in speeds:
            if f > fl:
                break
            if kind == "set":
                if v > 0:
                    bpm = v
            else:
                bpm *= v
        if bpm > 0:
            total_s += dur * 60.0 / bpm

    return {"sec": total_s, "floors": len(ang), "beats": beats_sum,
            "bpm0": base, "end_bpm": bpm, "speeds": speeds, "planets": planets}


def main():
    lines = []
    names = [n for n in os.listdir(EXPORTS) if n.endswith(".adofai")]
    orig = sorted(n for n in names if n.startswith("planets_original_"))
    conv = sorted(n for n in names if n.startswith("planets_from2to3_"))
    conv_by_key = {}
    for c in conv:
        conv_by_key.setdefault(c[len("planets_from2to3_"):-len(".adofai")][:15], []).append(c)

    lines.append("=== exports 成对：源谱 vs 换算产物（同一次换算，时间戳同秒）===")
    shown = 0
    for o in orig:
        key = o[len("planets_original_"):-len(".adofai")][:15]
        cs = conv_by_key.get(key)
        if not cs:
            continue
        do = load(os.path.join(EXPORTS, o))
        dc = load(os.path.join(EXPORTS, cs[0]))
        if do is None or dc is None:
            continue
        a, b = total(do), total(dc)
        if not a or not b:
            continue
        shown += 1
        lines.append("")
        lines.append("-- %s" % key)
        lines.append("   orig floors=%-5d bpm0=%-8g end_bpm=%-9.3f  sec=%.3f" %
                     (a["floors"], a["bpm0"], a["end_bpm"], a["sec"]))
        lines.append("   conv floors=%-5d bpm0=%-8g end_bpm=%-9.3f  sec=%.3f" %
                     (b["floors"], b["bpm0"], b["end_bpm"], b["sec"]))
        lines.append("   >>> conv/orig = %.4f   %s" %
                     ((b["sec"] / a["sec"]) if a["sec"] else 0,
                      "保持" if a["sec"] and abs(b["sec"] / a["sec"] - 1) < 0.02 else "**不一致**"))
    lines.append("")
    lines.append("成对可比 %d 组" % shown)

    lines.append("")
    lines.append("=== Worlds\\*_三球 现状（换算产物的实际秒数）===")
    for d in sorted(os.listdir(WORLDS)):
        if not d.endswith("_三球"):
            continue
        p = os.path.join(WORLDS, d, "main.adofai")
        if not os.path.exists(p):
            continue
        data = load(p)
        if data is None:
            continue
        t = total(data)
        if not t:
            continue
        muls = [(f, v) for f, k, v in t["speeds"] if k == "mul"]
        odd = [x for x in muls if abs(x[1] - 2.0 / 3.0) > 1e-6]
        lines.append("   %-44s floors=%-5d bpm0=%-7g end=%-9.3f sec=%.3f  mul=%d 非2/3的=%s"
                     % (d, t["floors"], t["bpm0"], t["end_bpm"], t["sec"], len(muls),
                        odd[:6] if odd else "无"))

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", OUT, len(lines))


if __name__ == "__main__":
    main()
