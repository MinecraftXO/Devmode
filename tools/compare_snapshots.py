"""Compare decoration `visible` flags across multiple snapshots of one level.

If the flags change between snapshots of the SAME level (same decorations, different
save moments), then `visible` is a runtime-ish state that gets persisted on save,
rather than a fixed authoring choice.

Usage:
  python tools/compare_snapshots.py <groupName> <file1> <file2> [file3 ...]
  (repeat groups as needed; each group is separated by --)
"""

import json
import os
import sys


def load(path):
    with open(path, encoding="utf-8-sig") as handle:
        return json.load(handle)


def flagmap(data):
    """id -> visible state, using tag+image+floor+position as identity."""
    out = {}
    for deco in data.get("decorations") or []:
        key = (
            str(deco.get("tag")),
            str(deco.get("decorationImage")),
            str(deco.get("floor")),
            tuple(deco.get("position") or ()),
        )
        out[key] = "missing" if "visible" not in deco else str(deco["visible"]).lower()
    return out


groups, current = [], None
for arg in sys.argv[1:]:
    if arg == "--":
        current = None
        continue
    if current is None:
        current = (arg, [])
        groups.append(current)
    else:
        current[1].append(arg)

for name, files in groups:
    print("=" * 72)
    print("GROUP", name)
    maps = []
    for path in files:
        try:
            data = load(path)
        except Exception as exc:  # noqa: BLE001
            print("  ! %s: %s" % (os.path.basename(path), exc))
            maps.append(None)
            continue
        fm = flagmap(data)
        maps.append(fm)
        hidden = sum(1 for v in fm.values() if v == "false")
        print("  %-46s decos=%-4d hidden=%-4d missing=%-4d"
              % (os.path.basename(path)[:46], len(fm), hidden, sum(1 for v in fm.values() if v == "missing")))

    valid = [(os.path.basename(p), fm) for p, fm in zip(files, maps) if fm]
    for i in range(len(valid)):
        for j in range(i + 1, len(valid)):
            (na, fa), (nb, fb) = valid[i], valid[j]
            common = set(fa) & set(fb)
            if not common:
                print("  %s vs %s: no common decorations (identity sets disjoint)" % (na, nb))
                continue
            diff = [k for k in common if fa[k] != fb[k]]
            print("  %s vs %s: common=%d  differing-visible=%d  (onlyA=%d onlyB=%d)"
                  % (na, nb, len(common), len(diff), len(set(fa) - set(fb)), len(set(fb) - set(fa))))
            for k in diff[:4]:
                print("      %s : %s -> %s" % (k, fa[k], fb[k]))
