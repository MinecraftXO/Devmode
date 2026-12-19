# -*- coding: utf-8 -*-
"""Dump level structure facts: keys / events / decorations / speed / angles."""
import json, sys, os, collections

def load(path):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig")
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return json.loads("\n".join(lines))

def angle_of(prev_dir, cur_dir, midspin_prev):
    """Mirror of PlanetConverter degree: 180 = straight, 0/360 = full reversal."""
    if midspin_prev:
        base = prev_dir
    else:
        base = prev_dir + 180.0
    d = (base - cur_dir) % 360.0
    return 360.0 if d == 0 else d

def summarize(path, tag):
    if not os.path.exists(path):
        print("MISSING %s" % path)
        return
    lv = load(path)
    print("=" * 78)
    print("[%s] %s" % (tag, os.path.basename(path)))
    print("  size=%d  keys=%s" % (os.path.getsize(path), sorted(lv.keys())))
    st = lv.get("settings", {})
    print("  song=%r artist=%r bpm=%s" % (st.get("song"), st.get("artist"), st.get("bpm")))
    ang = lv.get("angleData") or []
    print("  floors=%d" % len(ang))
    acts = lv.get("actions") or []
    hist = collections.Counter(a.get("eventType") for a in acts)
    print("  actions=%d  %s" % (len(acts), dict(sorted(hist.items(), key=lambda kv: -kv[1]))))
    decos = lv.get("decorations") or []
    print("  decorations(top-level)=%d" % len(decos))
    if decos:
        dh = collections.Counter(d.get("decorationImage") or d.get("objectType") or d.get("eventType") for d in decos)
        print("    images: %s" % dict(list(dh.items())[:8]))
        print("    sample: %s" % json.dumps(decos[0], ensure_ascii=False)[:300])
    # MoveDecorations
    md = [a for a in acts if a.get("eventType") == "MoveDecorations"]
    print("  MoveDecorations=%d" % len(md))
    if md:
        tags = collections.Counter(a.get("tag") for a in md)
        print("    tags: %s" % dict(list(tags.items())[:10]))
        print("    first3: %s" % json.dumps(md[:3], ensure_ascii=False))
        print("    durations: %s" % [a.get("duration") for a in md[:12]])
    # AddDecoration (legacy in actions?)
    ad = [a for a in acts if a.get("eventType") == "AddDecoration"]
    print("  AddDecoration(in actions)=%d" % len(ad))
    # SetSpeed
    ss = [a for a in acts if a.get("eventType") == "SetSpeed"]
    print("  SetSpeed=%d" % len(ss))
    for a in ss[:14]:
        print("    floor=%-6s type=%-11s mult=%-12s bpm=%s" % (a.get("floor"), a.get("speedType"), a.get("bpmMultiplier"), a.get("beatsPerMinute")))
    mp = [a for a in acts if a.get("eventType") == "MultiPlanet"]
    print("  MultiPlanet=%d %s" % (len(mp), [ (a.get("floor"), a.get("planets")) for a in mp[:8] ]))
    tw = [a for a in acts if a.get("eventType") == "Twirl"]
    print("  Twirl=%d %s" % (len(tw), [a.get("floor") for a in tw[:12]]))
    # angle degree histogram
    degs = collections.Counter()
    mid_prev = False
    for i in range(1, len(ang)):
        if ang[i] == 999:
            mid_prev = True
            continue
        d = angle_of(ang[i - 1], ang[i], mid_prev)
        degs[round(d, 2)] += 1
        mid_prev = False
    print("  degree histogram (180=straight, <90 = fast/双押向): %s" %
          dict(sorted(degs.items())[:14]))

if __name__ == "__main__":
    for i in range(1, len(sys.argv), 2):
        summarize(sys.argv[i], sys.argv[i + 1])
