# -*- coding: utf-8 -*-
"""v2.50.71 决定性对拍：游戏真语义重放，判定新提取 PositionTrack 序列是否正确。

游戏（ApplyEventsToFloors）逐格：
    vector2 = vector                      # 每格起手
    for ev in 本格事件:
        if PositionTrack: vector2 += off*tile ; if !justThisTile: vector = vector2
    offsetPos(本格) = vector2

MoveTrack（ffxMoveFloorPlus, 70612）：
    tweenTo = target.startPos + tileSize*positionOffset
    **不动 startPos / offsetPos** —— 纯运行时动画。

所以：**作者手写谱的 offsetPos 静态布局，只由 PositionTrack 决定**。
MoveTrack 只是并行动画。二者在谱面里**是两套独立的东西**。

⇒ 因此「MoveTrack 与 PositionTrack 同格重复」这件事本身**逻辑上就不该成立**：
  作者写 MoveTrack（动画）+ PositionTrack（静态阶梯）本来就不冲突。
  真正的问题是**模组把 MoveTrack 的位移也算进 offsetPos 复原**（因为模组读的是
  场景 transform.position，而 MoveTrack 已经把格子搬走了 ⇒ transform ≠ startPos+静态）。

关键验证：把新提取的 PositionTrack 序列在**游戏语义**下重放，
看复原的 offsetPos 阶梯是否 = 场景真值阶梯？
"""
import json

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(P, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
acts = sorted(d.get('actions', []), key=lambda a: (a['floor'], 0 if a['eventType'] == 'PositionTrack' else 1))

by_floor = {}
for a in acts:
    by_floor.setdefault(a['floor'], []).append(a)

# 游戏语义重放：vector 持久基准，vector2 每格临时
vec = [0.0, 0.0]   # 持久
last_off = [0.0, 0.0]
maxf = max(by_floor)
print("floor  PositionTrack(本格)        重放offsetPos(格)       相对上格增量")
rows = []
for f in range(0, maxf + 1):
    v2 = list(vec)
    fired = []
    for a in by_floor.get(f, []):
        if a['eventType'] == 'PositionTrack':
            off = a.get('positionOffset') or [0.0, 0.0]
            v2[0] += off[0]; v2[1] += off[1]
            fired.append((round(off[0], 4), round(off[1], 4)))
            vec = list(v2)
    if fired:
        inc = (round(v2[0] - last_off[0], 4), round(v2[1] - last_off[1], 4))
        rows.append((f, fired, (round(v2[0], 4), round(v2[1], 4)), inc))
    last_off = list(v2)

for f, fired, opos, inc in rows:
    print("  %4d  %-26s  %-22s  %s" % (f, fired, opos, inc))
print()
print("总 PositionTrack =", sum(len(x[1]) for x in rows))
