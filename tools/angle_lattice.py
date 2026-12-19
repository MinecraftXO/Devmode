# -*- coding: utf-8 -*-
"""Report the angle lattice of a level's angleData and the set of turns between tiles.

Usage:
  python tools/angle_lattice.py <a.adofai> [b.adofai]
"""
import json
import sys
import collections


def load(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def norm(v):
    r = v % 360.0
    return r


def report(path):
    data = load(path)
    angles = data.get("angleData", [])
    print("=" * 72)
    print("FILE:", path)
    print("len:", len(angles), "midspin(999) count:", sum(1 for a in angles if a == 999))

    vals = sorted({round(norm(a), 3) for a in angles if a != 999})
    print("distinct angleData values (mod 360): %d" % len(vals))
    print("  ", vals)

    # gcd-ish: find the smallest positive step that all values are multiples of
    import math
    g = 0
    for v in vals:
        g = math.gcd(int(round(v * 1000)), g)
    print("  gcd of values (x1000):", g, "-> step ~= %.4f deg" % (g / 1000.0))

    turns = []
    prev = None
    for a in angles:
        if a == 999:
            # midspin: reuse previous direction => no turn
            continue
        if prev is not None:
            turns.append(round(norm(a - prev), 3))
        prev = a
    tc = collections.Counter(turns)
    print("distinct turns (mod 360): %d" % len(tc))
    for v, n in sorted(tc.items()):
        print("   %8.2f  x%d" % (v, n))
    gt = 0
    for v in sorted(tc):
        gt = math.gcd(int(round(v * 1000)), gt)
    print("  gcd of turns (x1000):", gt, "-> turn step ~= %.4f deg" % (gt / 1000.0))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    for p in sys.argv[1:]:
        report(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
