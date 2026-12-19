# -*- coding: utf-8 -*-
"""Compare the mod's product angleData against the reference converter's output, element-wise."""
import json
import sys
from collections import Counter

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260923_005933_078.adofai"
REF = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_ref_xsx.adofai"
MOD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\XS-X_三球\main.adofai"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def main():
    src = load(SRC)["angleData"]
    ref = [float(x) for x in load(REF)["angleData"]]
    mod = [float(x) for x in load(MOD)["angleData"]]
    print("len src=%d ref=%d mod=%d" % (len(src), len(ref), len(mod)))

    diffs = []
    for i in range(max(len(ref), len(mod))):
        r = ref[i] if i < len(ref) else None
        m = mod[i] if i < len(mod) else None
        if r is None or m is None or abs(r - m) > 1e-6:
            diffs.append((i, r, m, src[i] if i < len(src) else None))
    print("indices where mod != ref:", len(diffs))
    for i, r, m, s in diffs[:120]:
        print("   [%3d] ref=%s mod=%s src=%s" % (i, r, m, s))
    c = Counter(round(m - r, 3) for i, r, m, s in diffs)
    print("delta histogram (mod - ref):", c.most_common())

    # also: is mod angle a multiple of 30?  ref a multiple of 10?
    def grid(a, step):
        return [x for x in a if abs((x / step) - round(x / step)) > 1e-6]
    print("ref values off 10-grid:", len(grid(ref, 10.0)))
    print("mod values off 30-grid:", len(grid(mod, 30.0)))
    print("mod values off 15-grid:", len(grid(mod, 15.0)))
    print("src values off 15-grid:", len(grid([float(x) for x in src], 15.0)))
    print("src values off 45-grid:", len(grid([float(x) for x in src], 45.0)))


if __name__ == "__main__":
    main()
