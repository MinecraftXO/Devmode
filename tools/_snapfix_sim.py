# -*- coding: utf-8 -*-
"""Replay the OLD vs NEW snapToLattice rule on the real CE-TX pair.

NEW rule (what I just wrote into src/PlanetConverter.cs):
  snapped = Round(degree/lattice, AwayFromZero) * lattice      (was: Math.Round -> ToEven)
  if Mod(snapped - invAngle, 360) == 0:                        (degenerate = game forces 2-beat turnaround)
      pick the neighbour (up/down) whose swept is circularly closer to the un-snapped swept
"""
import os, sys, math, json, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _conv_clock as cc

MID = 999.0
EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\AppData\Local\Temp\snapfix.txt"


def mod(a, b):
    r = a % b
    return r + b if r < 0 else r


def cs_round_toeven(x):
    f = math.floor(x)
    d = x - f
    if abs(d - 0.5) < 1e-12:
        return f if f % 2 == 0 else f + 1
    return math.floor(x + 0.5)


def cs_round_away(x):
    return math.floor(x + 0.5) if x >= 0 else math.ceil(x - 0.5)


def swept(degree, planets):
    inv = 180.0 * (planets - 2) / planets
    r = mod(degree - inv, 360.0)
    if r <= 1e-6:
        r = 360.0
    return r / 180.0


def snap(degree, to, new_rule):
    lattice = 90.0 / to
    inv = (to - 2) * 180.0 / to
    snapped = (cs_round_away if new_rule else cs_round_toeven)(degree / lattice) * lattice
    avoided = 0
    if new_rule:
        s = mod(snapped - inv, 360.0)
        if s <= 1e-6 or s >= 360.0 - 1e-6:
            up = mod(snapped + lattice, 360.0)
            down = mod(snapped - lattice, 360.0)
            target = mod(degree - inv, 360.0)
            ug = mod(mod(up - inv, 360.0) - target, 360.0)
            dg = mod(mod(down - inv, 360.0) - target, 360.0)
            ug = min(ug, 360.0 - ug)
            dg = min(dg, 360.0 - dg)
            snapped = up if ug <= dg else down
            avoided = 1
    return snapped, avoided


def run(src_path, prod_path, label, L):
    S = json.load(open(src_path, encoding="utf-8-sig"))
    ds = cc.degrees(S.get("angleData") or [], cc.events_of(S)[4])
    n = max(i for i in range(len(ds)) if ds[i] is not None) + 1

    L.append("=" * 74)
    L.append("[%s]" % label)
    L.append("  src floors=%d" % len(S.get("angleData") or []))

    stats = {}
    for name, new_rule in (("OLD (ToEven, 无退化角守卫)", False), ("NEW (AwayFromZero + 避开退化角)", True)):
        total = 0.0
        turns = 0
        avoided = 0
        snapped_cnt = 0
        hist = collections.Counter()
        for i in range(n):
            d = ds[i]
            if d is None:
                total += 1.0
                continue
            dmap = mod(d * (2.0 / 3.0) + 60.0, 360.0)
            sn, av = snap(dmap, 3, new_rule)
            avoided += av
            if abs(sn - dmap) > 1e-6:
                snapped_cnt += 1
            b = swept(sn, 3)
            if abs(b - 2.0) < 1e-9:
                turns += 1
            total += b
            hist[round(sn, 2)] += 1
        stats[name] = (total, turns, avoided, snapped_cnt)
        L.append("  %-34s 总拍数=%9.3f  2拍掉头格=%4d  吸附=%d  避开退化角=%d"
                 % (name, total, turns, snapped_cnt, avoided))
        if new_rule:
            L.append("        产物角度直方图 top8: "
                     + ", ".join("%g x%d" % kv for kv in hist.most_common(8)))

    old = stats["OLD (ToEven, 无退化角守卫)"][0]
    new = stats["NEW (AwayFromZero + 避开退化角)"][0]
    src_beats = sum(swept(d, 2) if d is not None else 1.0 for d in ds[:n])
    L.append("  期望（源谱 %0.3f 拍 × 2/3）= %.3f" % (src_beats, src_beats * 2 / 3))
    L.append("  >>> 总拍数 OLD %.3f → NEW %.3f（少 %0.3f 拍）；离期望的偏差 %.3f → %.3f"
             % (old, new, old - new, old - src_beats * 2 / 3, new - src_beats * 2 / 3))


def synthetic(L):
    """Prove the degenerate-angle guard actually fires (CE-TX has no such case after AwayFromZero,
    because 75 -> 90; the guard is for raw values that still round onto 60, e.g. 58)."""
    L.append("")
    L.append("=== 合成用例：落在退化角上的吸附（守卫路径）===")
    for raw in (58.0, 60.0, 62.0):
        old, _ = snap(raw, 3, False)
        new, av = snap(raw, 3, True)
        L.append("  raw %-5g -> OLD %-6g (swept %.3f 拍, 掉头=%s)  NEW %-6g (swept %.3f 拍, 守卫触发=%d)"
                 % (raw, old, swept(old, 3), abs(swept(old, 3) - 2.0) < 1e-9,
                    new, swept(new, 3), av))


def main():
    pairs = [
        ("CE-TX 源谱 → 3 球（吸附新规则预演）",
         os.path.join(EXPORTS, "planets_original_20260924_195128_003.adofai"),
         os.path.join(WORLDS, "CETX-X_三球", "main.adofai")),
        ("CI-X 源谱（对照，本就不需要吸附）",
         os.path.join(EXPORTS, "planets_original_20260924_191614_055.adofai"),
         os.path.join(WORLDS, "CI-X_三球", "main.adofai")),
    ]
    L = []
    for label, s, p in pairs:
        if os.path.exists(s):
            run(s, p, label, L)
    synthetic(L)
    open(OUT, "w", encoding="utf-8").write("\n".join(L))
    print("ok")


if __name__ == "__main__":
    main()
