# -*- coding: utf-8 -*-
"""Deep diff of two ADOFAI levels: settings, top-level keys, and the full action multiset.

Usage:
  python tools/diff_levels.py <a.adofai> <b.adofai>
"""
import json
import sys
import collections


def load(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def key(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def dump(label, data):
    print("=" * 72)
    print(label)
    print("-" * 72)
    print("top-level keys:", sorted(data.keys()))
    settings = data.get("settings", {})
    print("-- settings (%d keys) --" % len(settings))
    for k in sorted(settings.keys()):
        print("   %-28s %r" % (k, settings[k]))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    a = load(sys.argv[1])
    b = load(sys.argv[2])
    dump("A = SOURCE", a)
    dump("B = PRODUCT", b)

    print("=" * 72)
    print("SETTINGS DIFF (A -> B)")
    sa, sb = a.get("settings", {}), b.get("settings", {})
    for k in sorted(set(sa) | set(sb)):
        if sa.get(k) != sb.get(k):
            print("   %-28s %r  ->  %r" % (k, sa.get(k), sb.get(k)))

    print("=" * 72)
    print("ACTION MULTISET DIFF")
    ca = collections.Counter(key(x) for x in a.get("actions", []))
    cb = collections.Counter(key(x) for x in b.get("actions", []))
    removed = ca - cb
    added = cb - ca
    print("removed (in A, not B):", sum(removed.values()))
    for item, n in removed.items():
        print("   x%-3d %s" % (n, item))
    print("added (in B, not A):", sum(added.values()))
    for item, n in added.items():
        print("   x%-3d %s" % (n, item))

    print("=" * 72)
    print("ANGLE DATA DIFF")
    aa = a.get("angleData", [])
    ab = b.get("angleData", [])
    print("len A=%d B=%d" % (len(aa), len(ab)))
    diffs = [(i, aa[i] if i < len(aa) else None, ab[i] if i < len(ab) else None)
             for i in range(max(len(aa), len(ab))) if (aa[i] if i < len(aa) else None) != (ab[i] if i < len(ab) else None)]
    print("changed indices:", len(diffs))
    for i, x, y in diffs[:200]:
        print("   [%4d] %-8s -> %-8s" % (i, x, y))
    return 0


if __name__ == "__main__":
    sys.exit(main())
