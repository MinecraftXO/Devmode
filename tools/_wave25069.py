# -*- coding: utf-8 -*-
"""v2.50.69 离线对拍（忠实复刻 C# 的 MoveTrackAccumulator 判据）。

复刻要点（与 SceneFloorEventExporter.MoveTrackAccumulator 一致）：
  · 主循环按 seq 升序推进；每格先把「触发格 ≤ 本格」的 MoveTrack 波并入累计器；
  · 判据：本格相对上个 PositionTrack 的**增量**（格）== 累计 MoveTrack 位移之和（格），
    且本格 entry 拍落在累计器的合并时间窗 [min(触发−2), max(触发+时长+2)] 内；
  · 命中 → 跳过（不写 PositionTrack），累计器清零（该段运动已由 MoveTrack 表达）；
  · 写出合法 PositionTrack → posState 更新，累计器清零（新基准）。

对拍目标：17/17 全部命中（XT-X 现场 MoveTrack 与 PositionTrack 一一/链式配对）。
"""
import json, sys

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(P, 'rb').read().decode('utf-8'), strict=False)
acts = d.get('actions', [])

mov = sorted([a for a in acts if a.get('eventType') == 'MoveTrack'], key=lambda a: a['floor'])
pos = [a for a in acts if a.get('eventType') == 'PositionTrack']

def tile_first(v):
    return v[0] if isinstance(v, list) and v else None

# --- 模拟「每格增量」：真游戏里 delta(本格) − posState，离线用 PositionTrack 的 positionOffset 直接当增量。
pos_inc = {a['floor']: (a.get('positionOffset') or [0.0, 0.0]) for a in pos}

# --- MoveTrack 波（触发格、位移格、时长拍）。
waves = []
for a in mov:
    off = a.get('positionOffset')
    if not off:
        continue
    trig = tile_first(a.get('startTile'))
    if trig is None:
        trig = a['floor']
    waves.append({'trigger': trig, 'off': (float(off[0]), float(off[1])),
                  'dur': float(a.get('duration', 0) or 0)})
waves.sort(key=lambda w: w['trigger'])

EPS = 1e-2
print(f"MoveTrack={len(mov)}  PositionTrack={len(pos)}  波={len(waves)}")
print()

# --- 主循环：按 floor 升序（合并 mov/pos 的所有 floor），模拟累计器。
all_floors = sorted(set([a['floor'] for a in pos] + [w['trigger'] for w in waves]))
acc = [0.0, 0.0]
wstart, wend = None, None
has_any = False
consumed_upto = 0   # waves[:consumed_upto] 已并入

hits, missed, emitted = [], [], []
for f in all_floors:
    # 并入触发格 ≤ f 的波
    while consumed_upto < len(waves) and waves[consumed_upto]['trigger'] <= f:
        w = waves[consumed_upto]
        acc[0] += w['off'][0]; acc[1] += w['off'][1]
        s = w['trigger'] - 2.0
        e = w['trigger'] + w['dur'] + 2.0
        wstart = s if wstart is None else min(wstart, s)
        wend = e if wend is None else max(wend, e)
        has_any = True
        consumed_upto += 1

    if f not in pos_inc:
        continue
    inc = pos_inc[f]
    # 判据
    match = (has_any
             and abs(acc[0] - inc[0]) <= EPS and abs(acc[1] - inc[1]) <= EPS
             and wstart is not None and wstart <= f <= wend)
    if match:
        hits.append((f, tuple(round(x, 6) for x in inc), tuple(round(x, 6) for x in acc)))
        acc = [0.0, 0.0]; wstart = wend = None; has_any = False
    else:
        missed.append((f, tuple(round(x, 6) for x in inc), tuple(round(x, 6) for x in acc)))
        # 写出合法 PositionTrack ⇒ 清零累计器
        acc = [0.0, 0.0]; wstart = wend = None; has_any = False

print(f"[新判据] 命中 {len(hits)}/{len(pos)}")
for f, inc, acc in hits:
    print(f"    PositionTrack@{f:>4} inc={inc}  ⇔ 累计MOV={acc}")
print()
if missed:
    print("未命中:")
    for f, inc, acc in missed:
        print(f"    PositionTrack@{f:>4} inc={inc}  累计MOV={acc} (差 {tuple(round(a-b,6) for a,b in zip(acc,inc))})")
    print()
ok = len(hits) == len(pos)
print("对拍结论:", "PASS" if ok else "FAIL", f"（命中 {len(hits)} == {len(pos)}）")
sys.exit(0 if ok else 1)
