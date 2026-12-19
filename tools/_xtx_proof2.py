# -*- coding: utf-8 -*-
"""决定性验证：XT-X 里的 MoveTrack 与 16 条 PositionTrack 是同一套网格动画。
关键观察：MoveTrack 的 positionOffset 全是 [0,+n]（纯 Y，向下）。
PositionTrack 的 positionOffset 也全是 [0,+n]（纯 Y）。
⇒ 若 16 条就是 30 个 MoveTrack 位移的**累计残留**，则：
   每条 PositionTrack 的值 应 = 它之前(含)被搬格位移之和 − 上次 write 时已计入的和。
   用「MoveTrack 位移前缀和」在关键格上取快照，看能否逐条对上。
"""
import json
from collections import defaultdict
WORLD = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(WORLD,'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
acts = d['actions']

mov = sorted([a for a in acts if a['eventType']=='MoveTrack'], key=lambda a:a['floor'])
pos = sorted([a for a in acts if a['eventType']=='PositionTrack'], key=lambda a:a['floor'])

# MoveTrack 位移（纯Y，取 y）
mv = [(m['floor'], m.get('positionOffset',[0,0])[1]) for m in mov]
print("MoveTrack 数:", len(mv), " PositionTrack 数:", len(pos))

# cum[f] = 到 floor f（含）为止所有 MoveTrack 的 y 位移累计
cum = {}
run = 0.0
mf = {f:v for f,v in mv}
for f in range(0, max(mf)+1):
    if f in mf:
        run += mf[f]
    cum[f] = run

print("\n%-6s %-10s %-14s %-14s %s" % ("POS@","值Y","前置累计Y","差(累计-上次)","命中?"))
last_write_cum = 0.0   # 上次写 PositionTrack 时的累计
ok = 0
for a in pos:
    f = a['floor']
    v = a['positionOffset'][1]
    c = cum[f]
    diff = c - last_write_cum
    hit = abs(diff - v) < 0.05
    if hit: ok += 1
    print("%-6d %-10.3f %-14.3f %-14.3f %s" % (f, v, c, diff, "✅" if hit else "❌"))
    last_write_cum = c
print("\n逐条对上: %d / %d" % (ok, len(pos)))
