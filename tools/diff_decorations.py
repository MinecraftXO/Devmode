"""Diff decorations between two .adofai files and explain the visible flag.

Usage:
  python tools/diff_decorations.py <old.adofai> <new.adofai>

Reports:
  - key-set signature counts for decorations with visible=true / false / missing
  - which decorations differ (added / removed / changed visible)
  - how many hidden decorations are later turned on by MoveDecorations events
Read-only.
"""

import json
import sys
from collections import Counter


def load(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def sig(deco):
    return tuple(sorted(deco.keys()))


def ident(deco):
    return (
        deco.get("tag"),
        deco.get("decorationImage"),
        deco.get("floor"),
        tuple(deco.get("position") or ()),
    )


def vis(deco):
    return "missing" if "visible" not in deco else str(deco["visible"]).lower()


def main():
    old_path, new_path = sys.argv[1], sys.argv[2]
    old, new = load(old_path), load(new_path)
    od, nd = old.get("decorations") or [], new.get("decorations") or []

    print("OLD %s decorations=%d" % (old_path, len(od)))
    print("NEW %s decorations=%d" % (new_path, len(nd)))

    for label, decos in (("OLD", od), ("NEW", nd)):
        by_state = Counter((vis(d), sig(d)) for d in decos)
        print("\n%s key-signature groups:" % label)
        for (state, keys), count in sorted(by_state.items(), key=lambda kv: -kv[1])[:6]:
            print("  visible=%-7s x%-4d keys=%s" % (state, count, ",".join(keys)))
        print("  state totals: " + ", ".join("%s=%d" % kv for kv in Counter(vis(d) for d in decos).items()))

    # compare decorations by tag+image (tags are the stable identity in practice)
    def index(decos):
        table = {}
        for deco in decos:
            table.setdefault((deco.get("tag"), deco.get("decorationImage")), []).append(deco)
        return table

    oi, ni = index(od), index(nd)
    only_old = [k for k in oi if k not in ni]
    only_new = [k for k in ni if k not in oi]
    changed = []
    for key in oi:
        if key not in ni:
            continue
        a, b = oi[key][0], ni[key][0]
        if vis(a) != vis(b):
            changed.append((key, vis(a), vis(b)))
    print("\nidentity=(tag,image)")
    print("  only in OLD: %d %s" % (len(only_old), only_old[:6]))
    print("  only in NEW: %d %s" % (len(only_new), only_new[:6]))
    print("  visible changed: %d %s" % (len(changed), changed[:8]))

    for key in only_new[:3]:
        print("\n  sample NEW-only decoration:")
        print("   ", json.dumps(ni[key][0], ensure_ascii=False))
    for key in only_old[:3]:
        print("\n  sample OLD-only decoration:")
        print("   ", json.dumps(oi[key][0], ensure_ascii=False))

    # Do MoveDecorations events ever reveal the hidden ones?
    for label, data, decos in (("OLD", old, od), ("NEW", new, nd)):
        on = off = 0
        for action in data.get("actions") or []:
            if not isinstance(action, dict):
                continue
            if str(action.get("eventType")) not in ("MoveDecorations", "MoveDecoration"):
                continue
            raw = json.dumps(action, ensure_ascii=False)
            if '"visible":true' in raw or '"visible": true' in raw:
                on += 1
            if '"visible":false' in raw or '"visible": false' in raw:
                off += 1
        hidden = sum(1 for d in decos if vis(d) == "false")
        print(
            "\n%s: hidden-at-start=%d  MoveDecorations visible=true events=%d  visible=false events=%d"
            % (label, hidden, on, off)
        )


if __name__ == "__main__":
    main()
