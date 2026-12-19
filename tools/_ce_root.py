# -*- coding: utf-8 -*-
"""Pin down WHY the 2->3 conversion of CE-TX blows up the timing.

Replays PlanetConverter.ComputeAngle's arithmetic exactly (including C# Math.Round
= banker's rounding / MidpointRounding.ToEven) and compares:
  source beats  (p=2, rot = degree)
  mapped beats  (linear map, NO snapping)
  snapped beats (with snapToLattice, + the game's rot==0 -> 2-beat turnaround rule)
"""
import json, os, sys, collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _conv_clock as cc          # validated timeline model

MID = 999.0
EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\AppData\Local\Temp\ce_root.txt"


def cs_round(x):
    """C# Math.Round(double) default = MidpointRounding.ToEven."""
    import math
    f = math.floor(x)
    diff = x - f
    if abs(diff - 0.5) < 1e-12:
        return f if f % 2 == 0 else f + 1
    return math.floor(x + 0.5)


def mod(a, b):
    r = a % b
    return r


def load(path):
    with open(path, encoding="utf-8-sig") as fh:
        return json.load(fh)


def degrees(data):
    """Replay _conv_clock.degrees (validated model)."""
    return cc.degrees(data.get("angleData") or [], cc.events_of(data)[4])


def beats_game(degree, planets):
    """The GAME's own rule: rot = (degree - 180*(p-2)/p) mod 360, rot==0 -> forced 2 beats."""
    if degree is None:
        return 1.0
    inv = 180.0 * (planets - 2) / planets
    rot = mod(degree - inv, 360.0)
    if rot <= 1e-6:
        rot = 360.0
    return rot / 180.0


def analyse(src_path, prod_path, label):
    S = load(src_path)
    P = load(prod_path)
    ds = degrees(S)
    dp = degrees(P)
    L = []
    L.append("=" * 78)
    L.append("[%s]" % label)
    L.append("  src  = %s" % os.path.basename(src_path))
    L.append("  prod = %s" % os.path.basename(prod_path))

    # ---- timeline seconds (the model that handles the BPM axis) ----
    ts = cc.total(S)
    tp = cc.total(P)
    L.append("  src  timeline: floors=%d bpm0=%g end=%g  sec=%.3f  beats=%.3f"
             % (ts["floors"], ts["bpm0"], ts["end_bpm"], ts["sec"], ts["beats"]))
    L.append("  prod timeline: floors=%d bpm0=%g end=%g  sec=%.3f  beats=%.3f"
             % (tp["floors"], tp["bpm0"], tp["end_bpm"], tp["sec"], tp["beats"]))
    if ts["sec"]:
        L.append("  >>> prod/src sec = %.4f   %s"
                 % (tp["sec"] / ts["sec"],
                    "OK" if abs(tp["sec"] / ts["sec"] - 1) < 0.02 else "**MISMATCH**"))

    # ---- replicate the angle math floor by floor ----
    b_src = b_map = b_snap = 0.0
    turn_src = turn_snap = 0
    pair = collections.Counter()     # (src_degree, snapped_degree) -> count
    n = min(len(ds), len(dp))
    for i in range(n):
        d = ds[i]
        if d is None:
            b_src += 1.0
            continue
        b_src += beats_game(d, 2)
        if beats_game(d, 2) >= 2.0 - 1e-9:
            turn_src += 1
        dmap = (d - 0.0) * (2.0 / 3.0) + 60.0
        dmap = mod(dmap, 360.0)
        b_map += beats_game(dmap, 3)
        snap = cs_round(dmap / 30.0) * 30.0
        snap = mod(snap, 360.0)
        b_snap += beats_game(snap, 3)
        if abs(beats_game(snap, 3) - 2.0) < 1e-9:
            turn_snap += 1
        pair[(round(d, 2), round(snap, 2))] += 1

    L.append("  --- beams (fixed-bpm reference, no timeline) ---")
    L.append("  sum beats  source p=2            = %.3f   (turnarounds=%d)" % (b_src, turn_src))
    L.append("  sum beats  linear-map, no snap   = %.3f   (should be source*2/3 = %.3f)"
             % (b_map, b_src * 2.0 / 3.0))
    L.append("  sum beats  after snapToLattice   = %.3f   (turnarounds=%d)" % (b_snap, turn_snap))
    L.append("  >>> snap adds %.3f beats vs the un-snapped map" % (b_snap - b_map))
    L.append("  --- where the snap creates a rot==0 (forced 2-beat) floor ---")
    bad = [(k, v) for k, v in pair.items() if abs(beats_game(k[1], 3) - 2.0) < 1e-9]
    bad.sort(key=lambda kv: -kv[1])
    tot = sum(v for _, v in bad)
    L.append("  %d source degrees become a 60deg step (= rot 0 = 2 beats):" % tot)
    for (dsrc, dsnap), v in bad[:12]:
        L.append("      src %-7g -> prod %-6g  x%d" % (dsrc, dsnap, v))
    L.append("  --- (src_degree -> prod_degree) table, top 16 ---")
    for (dsrc, dsnap), v in pair.most_common(16):
        note = ""
        if abs(beats_game(dsrc, 2) - beats_game(dsnap, 3)) > 0.05:
            note = "   <== timing change %.3f -> %.3f beats" % (
                beats_game(dsrc, 2), beats_game(dsnap, 3))
        L.append("      %-7g -> %-6g  x%-5d%s" % (dsrc, dsnap, v, note))
    return L


def main():
    pairs = [
        ("CE-TX  ->  CETX-X_三球",
         os.path.join(EXPORTS, "planets_original_20260924_195128_003.adofai"),
         os.path.join(WORLDS, "CETX-X_三球", "main.adofai")),
        ("CE-TX  ->  CE-TX Dramatic Entrance!_三球",
         os.path.join(EXPORTS, "planets_original_20260924_195128_003.adofai"),
         os.path.join(WORLDS, "CE-TX Dramatic Entrance!_三球", "main.adofai")),
        ("CE-X   ->  CE-X_三球 (control)",
         os.path.join(WORLDS, "CE", "main.adofai"),
         os.path.join(WORLDS, "CE-X_三球", "main.adofai")),
        ("CI-X   ->  CI-X_三球 (control)",
         os.path.join(EXPORTS, "planets_original_20260924_191614_055.adofai"),
         os.path.join(WORLDS, "CI-X_三球", "main.adofai")),
        ("Nightingale -> 3656028222_三球 (control)",
         os.path.join(EXPORTS, "planets_original_20260924_195422_141.adofai"),
         os.path.join(WORLDS, "3656028222_三球", "main.adofai")),
    ]
    L = []
    for label, s, p in pairs:
        if not (os.path.exists(s) and os.path.exists(p)):
            L.append("SKIP %s (missing file)" % label)
            continue
        L += analyse(s, p, label)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("wrote", OUT, len(L))


if __name__ == "__main__":
    main()
