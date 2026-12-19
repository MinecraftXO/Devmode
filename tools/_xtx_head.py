# -*- coding: utf-8 -*-
import json

def load(p):
    raw = open(p, 'rb').read().decode('utf-8-sig', errors='replace')
    return json.loads(raw, strict=False)

base = "C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/"
old = load(base + "XT-X_三球/main.adofai")
new = load(base + "XT-X/main.adofai")

def dump(d, tag):
    print("==== %s ====" % tag)
    print("bpm=%s offset=%s pitch=%s" % (d.get('settings',{}).get('bpm'), d.get('settings',{}).get('offset'), d.get('settings',{}).get('pitch')))
    print("angleData len=%d pathData=%s" % (len(d.get('angleData') or []), 'YES' if d.get('pathData') else 'no'))
    print("decorations=%d" % len(d.get('decorations') or []))
    acts = d.get('actions', [])
    from collections import Counter
    c = Counter(a.get('eventType') for a in acts)
    print("actions=%d  %s" % (len(acts), dict(c)))
    print()

dump(old, "OLD XT-X_三球")
dump(new, "NEW XT-X")
