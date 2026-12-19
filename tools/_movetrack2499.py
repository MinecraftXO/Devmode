import json, os, collections, math

GAME = r"D:/steam/steamapps/common/A Dance of Fire and Ice"
p = os.path.join(GAME, "CI-X")
raw = open(p, encoding="utf-8-sig").read()
lv = json.loads(raw)
acts = lv.get("actions") or []
n = len(lv.get("angleData") or [])
print("tiles:", n, " actions:", len(acts))
cnt = collections.Counter(a.get("eventType") for a in acts)
print("event types:", dict(cnt))

mt = [a for a in acts if a.get("eventType") == "MoveTrack"]
print("\nMoveTrack:", len(mt))
floors = sorted(set(int(a.get("floor") or 0) for a in mt))
print("floors with MoveTrack:", len(floors), "range", floors[0], "..", floors[-1])
# spans
spans = collections.Counter()
offsets = collections.Counter()
for a in mt:
    st = a.get("startTile"); en = a.get("endTile")
    spans[(str(st), str(en))] += 1
    po = a.get("positionOffset")
    offsets[str(po)] += 1
print("\ntop startTile/endTile:", spans.most_common(8))
print("\noffset histogram (top 12):")
for k, v in offsets.most_common(12):
    print("   ", k, "x", v)

# how much do tiles move (max |offset| in tiles) ignoring NaN
mx = 0.0
nz = 0
for a in mt:
    po = a.get("positionOffset")
    if not isinstance(po, list): continue
    xs = [v for v in po if isinstance(v, (int, float))]
    if not xs: continue
    m = max(abs(float(v)) for v in xs)
    mx = max(mx, m)
    if m > 0.001: nz += 1
print("\nmax |positionOffset| (tiles):", round(mx, 3), " nonzero-offset events:", nz)

# rough coverage: which floors are inside a moved range
moved = set()
for a in mt:
    f = int(a.get("floor") or 0)
    st = a.get("startTile"); en = a.get("endTile")
    if not (isinstance(st, list) and isinstance(en, list)): continue
    s, e = int(st[0]), int(en[0])
    if e < s: s, e = e, s
    for i in range(f + s, f + e + 1):
        moved.add(i)
print("floors ever inside a MoveTrack range:", len(moved), "=", round(100.0*len(moved)/max(1,n),1), "% of tiles")
