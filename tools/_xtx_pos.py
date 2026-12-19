# -*- coding: utf-8 -*-
import json, re, sys, io

def load(p):
    raw = open(p, 'rb').read().decode('utf-8-sig', errors='replace')
    try:
        return json.loads(raw, strict=False)
    except Exception as e:
        print("strict parse fail", e)
        return None

def collect(d, tag):
    acts = d.get('actions', [])
    pos = []
    mov = []
    for a in acts:
        if a.get('eventType') == 'PositionTrack':
            pos.append((a.get('floor'), [round(x,4) for x in a.get('positionOffset', [])], round(a.get('duration',0),3), round(a.get('angleOffset',0),2), a.get('ease','')))
        elif a.get('eventType') == 'MoveTrack':
            mov.append((a.get('floor'), [round(x,4) for x in a.get('positionOffset', [])], round(a.get('duration',0),3), round(a.get('angleOffset',0),2), a.get('ease','')))
    print("[%s] POS=%d MOV=%d  total actions=%d" % (tag, len(pos), len(mov), len(acts)))
    return pos, mov

base = "C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/"
old = load(base + "XT-X_三球/main.adofai")
new = load(base + "XT-X/main.adofai")
if old is None or new is None:
    sys.exit(1)
po, mo = collect(old, "OLD(XT-X_三球 9/29)")
pn, mn = collect(new, "NEW(XT-X 10/5)")
print()
print("=== 交错序列 OLD (floor 120~250) ===")
for f in sorted(set([x[0] for x in po] + [x[0] for x in mo])):
    if 120 <= f <= 250:
        for x in mo:
            if x[0] == f: print("  %4d MOV %s dur=%s aoff=%s %s" % (f, x[1], x[2], x[3], x[4]))
        for x in po:
            if x[0] == f: print("  %4d POS %s dur=%s aoff=%s %s" % (f, x[1], x[2], x[3], x[4]))
print()
print("=== 交错序列 NEW (floor 120~250) ===")
for f in sorted(set([x[0] for x in pn] + [x[0] for x in mn])):
    if 120 <= f <= 250:
        for x in mn:
            if x[0] == f: print("  %4d MOV %s dur=%s aoff=%s %s" % (f, x[1], x[2], x[3], x[4]))
        for x in pn:
            if x[0] == f: print("  %4d POS %s dur=%s aoff=%s %s" % (f, x[1], x[2], x[3], x[4]))
