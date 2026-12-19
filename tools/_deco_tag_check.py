# -*- coding: utf-8 -*-
"""Check MoveDecorations <-> decorations tag coverage, and duration scaling."""
import json, sys, os, collections

def load(path):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig")
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return json.loads("\n".join(lines))

def check(path, label):
    if not os.path.exists(path):
        print("MISSING " + path); return
    d = load(path)
    acts = d.get("actions") or []
    decos = d.get("decorations") or []
    tags = collections.Counter()
    for dec in decos:
        for t in str(dec.get("tag") or "").split():
            tags[t] += 1
    md = [a for a in acts if isinstance(a, dict) and a.get("eventType") == "MoveDecorations"]
    unmatched = collections.Counter()
    kinds = collections.Counter()
    for a in md:
        t = a.get("tag")
        if t not in tags:
            unmatched[t] += 1
        for k in ("positionOffset", "rotationOffset", "angleOffset", "scale", "opacity", "visible", "color", "parallaxOffset"):
            v = a.get(k)
            touched = False
            if isinstance(v, list):
                touched = any(x is not None for x in v)
            else:
                touched = v is not None
            if touched:
                kinds[k] += 1
    print("=" * 72)
    print("[%s] %s" % (label, os.path.basename(path)))
    print("  decorations=%d  distinct_tags=%d  MoveDecorations=%d"
          % (len(decos), len(tags), len(md)))
    print("  MoveDecorations whose tag matches NO decoration: %d  %s"
          % (sum(unmatched.values()), list(unmatched.items())[:8]))
    print("  fields actually set by MoveDecorations: %s" % dict(kinds))
    print("  decorations tagged devmode-auto-*: %d" % sum(1 for dec in decos
          if str(dec.get("tag") or "").startswith("devmode-auto")))

if __name__ == "__main__":
    for i in range(1, len(sys.argv), 2):
        check(sys.argv[i], sys.argv[i + 1])
