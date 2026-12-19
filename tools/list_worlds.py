# -*- coding: utf-8 -*-
"""List all .adofai snapshots (main/backup/backup2...) of the converted worlds and count repeat/twirl."""
import os
import json
import time

ROOT = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def summarize(p):
    try:
        with open(p, encoding="utf-8-sig") as f:
            d = json.load(f)
    except Exception as e:
        return "  !! %s" % e
    acts = d.get("actions") or []
    tw = len([a for a in acts if a.get("eventType") == "Twirl"])
    rep = [a for a in acts if a.get("eventType") == "RepeatEvents"]
    reps = sorted({a.get("repetitions") for a in rep if isinstance(a.get("repetitions"), float)
                   and abs(a.get("repetitions") - round(a.get("repetitions"))) > 1e-9})
    types = {}
    for a in rep:
        types[a.get("repeatType")] = types.get(a.get("repeatType"), 0) + 1
    return "actions=%d twirl=%d repeat=%d repeatTypes=%s fractionalReps=%s angleData=%d" % (
        len(acts), tw, len(rep), types, reps[:4], len(d.get("angleData") or []))


for dirname in sorted(os.listdir(ROOT)):
    d = os.path.join(ROOT, dirname)
    if not os.path.isdir(d):
        continue
    files = [f for f in os.listdir(d) if f.lower().endswith(".adofai")]
    if not files:
        continue
    print("=" * 74)
    print("DIR", dirname)
    for f in sorted(files):
        p = os.path.join(d, f)
        print("  %-18s %9d B  %s" % (f, os.path.getsize(p), time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))))
        print("     ", summarize(p))
