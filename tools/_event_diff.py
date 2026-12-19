# -*- coding: utf-8 -*-
"""Full event-level diff: source (2-ball) vs product (3-ball).

Pairs events by (floor, eventType) as multisets, then reports every field that differs.
"""
import json, sys, os, collections

KEYS = ("duration", "bpmMultiplier", "beatsPerMinute", "speedType", "interval", "repeatType",
        "repetitions", "floorCount", "angleOffset", "rotationOffset", "positionOffset",
        "tag", "eventTag", "visible", "opacity", "scale", "ease", "color", "planets",
        "beatsAhead", "beatsBehind", "easing", "zoom", "position", "relativeTo")

def load(path):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig")
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return json.loads("\n".join(lines))

def index(data):
    m = collections.defaultdict(list)
    for a in (data.get("actions") or []):
        if not isinstance(a, dict):
            continue
        m[(a.get("floor"), a.get("eventType"))].append(a)
    return m

def sig(a):
    return tuple((k, json.dumps(a.get(k), sort_keys=True)) for k in KEYS if k in a)

def main(src, prod):
    A, B = load(src), load(prod)
    ia, ib = index(A), index(B)
    only_a = collections.Counter()
    only_b = collections.Counter()
    changed = collections.Counter()
    examples = collections.defaultdict(list)
    for k, lst in ia.items():
        other = list(ib.get(k, []))
        for a in lst:
            sa = sig(a)
            if sa in [sig(x) for x in other]:
                other.remove(next(x for x in other if sig(x) == sa))
                continue
            if not other:
                only_a[k[1]] += 1
                if len(examples[("ONLY-SRC", k[1])]) < 3:
                    examples[("ONLY-SRC", k[1])].append(json.dumps(a, ensure_ascii=False)[:220])
                continue
            b = other.pop(0)
            diffs = []
            for key in sorted(set(list(a.keys()) + list(b.keys()))):
                if key in ("floor", "eventType"):
                    continue
                if json.dumps(a.get(key), sort_keys=True) != json.dumps(b.get(key), sort_keys=True):
                    diffs.append("%s: %s -> %s" % (key, json.dumps(a.get(key), ensure_ascii=False),
                                                   json.dumps(b.get(key), ensure_ascii=False)))
            if diffs:
                changed[k[1]] += 1
                if len(examples[("CHANGED", k[1])]) < 6:
                    examples[("CHANGED", k[1])].append("floor %s :: %s" % (k[0], " | ".join(diffs)[:260]))
            else:
                only_a[k[1]] += 1
    for k, lst in ib.items():
        if k not in ia:
            only_b[k[1]] += len(lst)
            if len(examples[("ONLY-PROD", k[1])]) < 3:
                examples[("ONLY-PROD", k[1])].append(json.dumps(lst[0], ensure_ascii=False)[:220])
    print("=== ONLY IN SOURCE (dropped/renamed) ===")
    for t, n in only_a.most_common():
        print("  %-22s %d" % (t, n))
        for e in examples.get(("ONLY-SRC", t), []):
            print("       " + e)
    print("=== ONLY IN PRODUCT (added) ===")
    for t, n in only_b.most_common():
        print("  %-22s %d" % (t, n))
        for e in examples.get(("ONLY-PROD", t), []):
            print("       " + e)
    print("=== MATCHED PAIRS WITH FIELD DIFFS ===")
    for t, n in changed.most_common():
        print("  %-22s %d" % (t, n))
        for e in examples.get(("CHANGED", t), []):
            print("       " + e)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
