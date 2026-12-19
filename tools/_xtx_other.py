# -*- coding: utf-8 -*-
import json

def load(p):
    raw = open(p, 'rb').read().decode('utf-8-sig', errors='replace')
    return json.loads(raw, strict=False)

base = "C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/"
old = load(base + "XT-X_三球/main.adofai")
new = load(base + "XT-X/main.adofai")

def sig(d):
    m = {}
    for a in d.get('actions', []):
        t = a.get('eventType')
        if t in ('MoveCamera', 'SetSpeed', 'ColorTrack', 'AnimateTrack', 'MultiPlanet', 'Flash', 'SetHitsound', 'Twirl', 'Checkpoint', 'SetFilter', 'ShakeScreen', 'MoveDecorations'):
            m.setdefault(t, []).append(a.get('floor'))
    return m

so, sn = sig(old), sig(new)
allt = sorted(set(list(so.keys()) + list(sn.keys())))
for t in allt:
    a = so.get(t, []); b = sn.get(t, [])
    # 对齐：old floor - 1 应 = new floor
    a_shift = [x - 1 for x in a]
    flag = "OK" if a_shift == b or a == b else "DIFF"
    print("[%s] %-16s old=%d new=%d  %s" % (flag, t, len(a), len(b), "" if flag=="OK" else ""))
    if flag == "DIFF":
        print("    old(shift-1):", a_shift[:40])
        print("    new         :", b[:40])
