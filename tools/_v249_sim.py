# v2.49.0 CameraAudit "LeadBeats" simulation.
#
# Replays the audit's gap-insertion arithmetic (CameraAudit.PlanFollowEvents) over the
# MoveCamera layout of the already-converted *_ThreeBall levels, for lead = 0 (old v2.48.x
# behaviour) and lead = 3 (v2.49.0).  Shows how far the inserted "follow player" events move
# earlier and confirms the invariants (strictly increasing, inside (fromFloor, toFloor),
# last duration still reaching the author's next anchor).
#
# ASCII only on purpose.

import json
import glob
import math
import os
import sys

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
BASE_ORTHO = 5.0
MARGIN = 0.8


def threshold(zoom):
    z = zoom if zoom and zoom > 0 else 100.0
    half = BASE_ORTHO * z / 100.0
    m = min(max(MARGIN, 0.2), 1.0)
    return half * m


def collect(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        data = json.load(f)
    if "angleData" in data:
        length = len(data["angleData"]) + 1
    else:
        length = int(data.get("numFloors") or 0)
    cams = []
    for ev in data.get("actions", []):
        if ev.get("eventType") != "MoveCamera":
            continue
        fl = ev.get("floor")
        if fl is None or fl < 0:
            continue
        cams.append((fl, ev.get("zoom")))
    cams = sorted(cams, key=lambda t: t[0])  # stable: json order kept for equal floors
    return length, cams


def plan(frm, to, limit, lead):
    span = to - frm
    if span <= 0 or limit <= 0:
        return []
    segments = int(math.ceil(span / limit))
    if segments <= 1:
        return []
    pts = []
    prev = frm
    for j in range(1, segments):
        p = frm + int(round(span * j / segments)) - lead
        if p <= prev:
            p = prev + 1
        if p >= to:
            break
        pts.append(p)
        prev = p
    out = []
    for i, p in enumerate(pts):
        nxt = pts[i + 1] if i + 1 < len(pts) else to
        out.append((p, max(1, nxt - p)))
    return out


def main():
    lines = []
    files = []
    for d in os.listdir(WORLDS):
        full = os.path.join(WORLDS, d)
        if not os.path.isdir(full):
            continue
        if not d.endswith("\u4e09\u7403"):  # "三球"
            continue
        cands = glob.glob(os.path.join(full, "*.adofai"))
        if cands:
            cands.sort(key=lambda p: (0 if os.path.basename(p) == "main.adofai" else 1, p))
            files.append((d, cands[0]))

    for name, path in files:
        try:
            length, cams = collect(path)
        except Exception as ex:
            lines.append("%s | PARSE FAIL %s" % (name, ex))
            continue
        if len(cams) < 2:
            lines.append("%s | cameras=%d (too few)" % (name, len(cams)))
            continue

        lines.append("=== %s | floors=%d cameras=%d" % (name, length, len(cams)))

        anchor = cams[0][0]
        zoom = cams[0][1] if cams[0][1] and cams[0][1] > 0 else 100.0
        spans = []
        for k in range(1, len(cams)):
            fl = cams[k][0]
            gap = fl - anchor
            limit = threshold(zoom)
            if limit > 0 and gap > limit:
                spans.append((anchor, fl, limit))
            anchor = fl
            z = cams[k][1]
            if z and z > 0:
                zoom = z
        tail_gap = (length - 1) - anchor
        limit = threshold(zoom)
        if limit > 0 and tail_gap > limit:
            spans.append((anchor, length - 1, limit))

        if not spans:
            lines.append("    no gaps over threshold -> nothing to insert")
            continue

        total_old = 0
        total_new = 0
        shifts = []
        mismatched = 0
        for frm, to, limit in spans:
            old = plan(frm, to, limit, 0)
            new = plan(frm, to, limit, 3)
            total_old += len(old)
            total_new += len(new)
            if len(old) != len(new):
                mismatched += 1
                continue
            for (po, _), (pn, _) in zip(old, new):
                shifts.append(po - pn)

        lines.append("    spans=%d  inserted old=%d new=%d  (counts differing on %d spans)"
                     % (len(spans), total_old, total_new, mismatched))
        if shifts:
            lines.append("    per-event earlier-by: min=%d max=%d avg=%.2f  (n=%d)"
                         % (min(shifts), max(shifts), sum(shifts) / float(len(shifts)), len(shifts)))
        # show the 3 widest spans in detail
        widest = sorted(spans, key=lambda t: (t[1] - t[0]), reverse=True)[:3]
        for frm, to, limit in widest:
            old = plan(frm, to, limit, 0)
            new = plan(frm, to, limit, 3)
            lines.append("    span %d..%d (len %d, limit %.2f)" % (frm, to, to - frm, limit))
            lines.append("      old floors: %s" % [p for p, _ in old])
            lines.append("      new floors: %s" % [p for p, _ in new])
            lines.append("      new durs:   %s" % [d for _, d in new])

        # invariants on the new plan
        bad = 0
        for frm, to, limit in spans:
            pts = [p for p, _ in plan(frm, to, limit, 3)]
            for i, p in enumerate(pts):
                if p <= frm or p >= to:
                    bad += 1
                if i and p <= pts[i - 1]:
                    bad += 1
        lines.append("    invariant violations (new plan): %d" % bad)

    dest = r"C:\Users\miden\AppData\Local\Temp\v249sim.txt"
    with open(dest, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
