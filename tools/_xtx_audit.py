# -*- coding: utf-8 -*-
"""v2.50.71 排查：把 XT-X 新提取的 PositionTrack 与场景真值（MoveTrack 触发格 + 静态阶梯）对账。

核心算术：
  · 场景里 floor f 的**静态**位移 offsetPos(f) = 累加在该格上所有 PositionTrack 的 positionOffset 之和（格）
  · MoveTrack 是**计时**位移（不写 offsetPos，只在运行时把 transform 搬走），
    严格说它**不参与** offsetPos 的累计。
  · 但作者写谱时的思路是「用 PositionTrack 记下静态布局」，
    ⇒ 对拍的关键是：**新提取写的 PositionTrack 序列 → 复原出的 offsetPos 是否等于原始场景布局**。
"""
import json

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(P, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
acts = d.get('actions', [])

# 按 floor 分组列出（XT-X 全谱）
by_floor = {}
for a in acts:
    by_floor.setdefault(a['floor'], []).append(a)

print("=== XT-X 新提取：floor 120~250 的全事件 ===")
for f in sorted(by_floor):
    if 120 <= f <= 250:
        for a in by_floor[f]:
            t = a['eventType']
            extra = ''
            if t in ('PositionTrack', 'MoveTrack'):
                extra = ' off=%s' % (a.get('positionOffset'),)
                if a.get('startTile'): extra += ' start=%s' % a['startTile']
                if a.get('endTile'): extra += ' end=%s' % a['endTile']
                if a.get('duration') is not None: extra += ' dur=%s' % a['duration']
                if a.get('angleOffset'): extra += ' ao=%s' % a['angleOffset']
                if a.get('opacity') is not None: extra += ' opacity=%s' % a['opacity']
            print("  %4d %-16s%s" % (f, t, extra))
