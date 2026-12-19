# -*- coding: utf-8 -*-
# 逐格对照两个"同一个源谱换算出来"的产物：09-22 的 exports 版本 vs 现在 Worlds 里的版本。
# 事件（SetSpeed）已确认完全一致，所以差异只可能在 angleData（角度）上。
import json
import os

A = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_from2to3_20260922_044358_870.adofai"
B = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"
OUT = r"C:\Users\miden\AppData\Local\Temp\cix_cmp.txt"
MIDSPIN = 999.0


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def events(d):
    speeds, planets, twirls = [], [], set()
    for a in d.get("actions") or []:
        t = a.get("eventType")
        fl = int(a.get("floor", 0) or 0)
        if t == "SetSpeed":
            st = str(a.get("speedType") or "").lower()
            if "mult" in st:
                speeds.append((fl, "mul", float(a.get("bpmMultiplier", 1) or 1)))
            else:
                speeds.append((fl, "set", float(a.get("beatsPerMinute", 0) or 0)))
        elif t == "MultiPlanet":
            planets.append((fl, str(a.get("planets") or "")))
        elif t == "Twirl":
            twirls.add(fl)
    speeds.sort(key=lambda x: x[0])
    planets.sort(key=lambda x: x[0])
    return speeds, planets, twirls


def degrees(d):
    ang = d.get("angleData") or []
    _, _, twirls = events(d)
    out, prev, cw = [], None, True
    for i, v in enumerate(ang):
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
            x = ((base - cur) if cw else (cur - base)) % 360.0
            out.append(360.0 if x == 0.0 else x)
        prev = cur
    return out


def planet_at(planets, i, default=2):
    p = default
    for fl, v in planets:
        if fl > i:
            break
        if "3" in v or "Three" in v:
            p = 3
        elif "4" in v or "Four" in v:
            p = 4
    return p


def beats_total(d):
    ang = d.get("angleData") or []
    speeds, planets, _ = events(d)
    degs = degrees(d)
    base = d.get("bpm")
    if base is None:
        base = (d.get("settings") or {}).get("bpm")
    try:
        bpm = float(base)
    except Exception:
        bpm = 100.0
    si, tot, beats = 0, 0.0, 0.0
    for i in range(len(ang)):
        while si < len(speeds) and speeds[si][0] <= i:
            _, k, v = speeds[si]
            if k == "set":
                if v > 0:
                    bpm = v
            else:
                bpm *= v
            si += 1
        dg = degs[i]
        p = planet_at(planets, i)
        b = 1.0 if dg is None else (dg + 360.0 / p - 180.0) / 180.0
        beats += b
        if bpm > 0:
            tot += b * 60.0 / bpm
    return tot, beats, degs, planets


def hist(degs):
    h = {}
    for x in degs:
        if x is None:
            continue
        h[round(x)] = h.get(round(x), 0) + 1
    return sorted(h.items(), key=lambda kv: -kv[1])[:8]


def main():
    da, db = load(A), load(B)
    ta, ba, ga, pa = beats_total(da)
    tb, bb, gb, pb = beats_total(db)
    lines = []
    lines.append("A = 09-22 exports 版本")
    lines.append("    floors=%d  sec=%.3f  beats=%.1f  degree hist=%s" % (len(da["angleData"]), ta, ba, hist(ga)))
    lines.append("    planets=%s" % pa)
    lines.append("B = 现在 Worlds\\CI-X_三球")
    lines.append("    floors=%d  sec=%.3f  beats=%.1f  degree hist=%s" % (len(db["angleData"]), tb, bb, hist(gb)))
    lines.append("    planets=%s" % pb)

    n = min(len(ga), len(gb))
    diff = [i for i in range(n) if (ga[i] is None) != (gb[i] is None)
            or (ga[i] is not None and gb[i] is not None and abs(ga[i] - gb[i]) > 0.01)]
    lines.append("")
    lines.append("逐格 degree 不同的格数 = %d / %d" % (len(diff), n))
    for i in diff[:12]:
        lines.append("   floor=%-4d A=%-8s B=%-8s  (angleData A=%s B=%s)"
                     % (i, ("-" if ga[i] is None else "%.2f" % ga[i]),
                        ("-" if gb[i] is None else "%.2f" % gb[i]),
                        da["angleData"][i], db["angleData"][i]))
    # 前 3 格原始 angleData
    lines.append("")
    lines.append("angleData 前 6 个： A=%s" % da["angleData"][:6])
    lines.append("                  B=%s" % db["angleData"][:6])
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", OUT, len(lines))


if __name__ == "__main__":
    main()
