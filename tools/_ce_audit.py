# -*- coding: utf-8 -*-
"""Audit a 2-ball source vs its 3-ball product using the GAME's own timing model.

Game model (decompiled Assembly-CSharp):
  scrMisc.GetTimeBetweenAngles(entry, exit, speed, bpm, isCW)
      = mod((exit-entry)*sign, 2pi)/pi * crotchet/speed      -> radians/pi == beats
  CalculateSingleFloorAngleLength:
      rot = mod(entryangle + invAngle(p)*sign  ->  exitangle, 2pi)
      invAngle(p) = pi*(p-2)/p        (p=2 -> 0, p=3 -> pi/3 = 60deg)
      if |rot| <= 1e-6 :  midSpin ? 0 : rot = 2pi  (turnaround!)
      if |rot| >= 2pi-eps : rot = 2pi  (turnaround)
  beats per floor = rot/pi ; plus holdLength*2 ; plus extraBeats (Pause/MoveTrack...)

So in "degree" space (180 = going straight, rotated by 180deg):
  p=2: beats = degree/180
  p=3: beats = (degree-60)/180   and degree==60 -> rot 0 -> game forces 2 beats.
"""
import json, os, sys, collections

MID = 999.0

def load(path):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8-sig")
    lines = [ln for ln in text.splitlines() if not ln.strip().startswith("//")]
    return json.loads("\n".join(lines))

def twirl_floors(data):
    s = set()
    for a in (data.get("actions") or []):
        if isinstance(a, dict) and a.get("eventType") == "Twirl" and a.get("floor") is not None:
            s.add(int(a["floor"]))
    return s

def degrees(data):
    """[(floor, turn_deg or None)] using the mod's own recurrence (cw from Twirls)."""
    ang = data.get("angleData") or []
    tw = twirl_floors(data)
    out = []
    cw = True
    last = None          # last NON-midspin angle value
    for i, a in enumerate(ang):
        if i in tw:
            cw = not cw
        if a == MID:
            out.append((i, None))
            continue
        if i == 0 or last is None:
            out.append((i, None))
            last = a
            continue
        mid_prev = (ang[i - 1] == MID)
        base = last if mid_prev else last + 180.0
        d = (base - a) % 360.0
        if abs(d) < 1e-9:
            d = 360.0
        out.append((i, d))
        last = a
    return out

def extra_beats(data):
    """Pause.duration -> extraBeats (beats)."""
    ex = collections.Counter()
    for a in (data.get("actions") or []):
        if isinstance(a, dict) and a.get("eventType") == "Pause" and a.get("floor") is not None:
            try:
                ex[int(a["floor"])] += float(a.get("duration") or 0.0)
            except (TypeError, ValueError):
                pass
    return ex

def analyse(path, planets, label):
    data = load(path)
    degs = degrees(data)
    ex = extra_beats(data)
    inv = 180.0 * (planets - 2) / planets
    total = 0.0
    turned = 0
    wrapped = []         # rot<=0 -> the game spins the long way / turnaround
    exact0 = []
    hist = collections.Counter()
    for fl, d in degs:
        if d is None:
            hist["midspin/none"] += 1
        else:
            rot = (d - inv) % 360.0
            hist[round(d, 2)] += 1
            if rot >= 360.0 - 1e-9:
                rot = 360.0
            if abs(rot) <= 1e-6:
                turned += 1
                exact0.append(fl)
                rot = 360.0
            elif rot > 180.0 + 60.0:      # suspiciously long way round
                wrapped.append((fl, round(d, 2)))
            total += rot / 180.0
        total += ex.get(fl, 0.0)
    print("=" * 72)
    print("[%s] %s" % (label, os.path.basename(path)))
    print("  floors=%d  bpm=%s  total_beats=%.3f  (= %.2f s at that bpm)"
          % (len(data.get("angleData") or []), (data.get("settings") or {}).get("bpm"),
             total, total * 60.0 / float((data.get("settings") or {}).get("bpm") or 120)))
    print("  rot==0 (game forces 2-beat turnaround): %d  floors=%s"
          % (turned, exact0[:20]))
    print("  rot>240deg (spins the long way): %d  %s" % (len(wrapped), wrapped[:10]))
    top = sorted([kv for kv in hist.items() if isinstance(kv[0], float)], key=lambda kv: -kv[1])[:12]
    print("  degree hist: " + ", ".join("%g x%d" % kv for kv in top))
    return total, data

if __name__ == "__main__":
    src = sys.argv[1]
    prod = sys.argv[2]
    ts, ds = analyse(src, 2, "SOURCE 2-ball")
    tp, dp = analyse(prod, 3, "PRODUCT 3-ball")
    print("=" * 72)
    print("source beats=%.3f  product beats=%.3f  product/(source*2/3)=%.4f"
          % (ts, tp, tp / (ts * 2.0 / 3.0) if ts else 0))
