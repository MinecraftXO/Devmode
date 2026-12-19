# -*- coding: utf-8 -*-
"""v2.50.71：逐步复刻 C# 主循环（含 Consumed 语义），找 16 条为什么漏出。

C# 主循环关键点（605-615）：
    for w in moveTrackWaves:
        if !wave.Consumed && wave.TriggerSeq <= s.SeqID:
            wave.Consumed = true
            accum.Add(wave)

⇒ 一个波在它**触发格那一格**就被并入（TriggerSeq ≤ 当前格），
   但 PositionTrack 落在触发格**之后** —— 那时波已 Consumed=true 且已并入 Sum。
   Sum 直到「写出一条 PositionTrack 或命中跳过」才会 Reset。
   ⇒ 理论上 PositionTrack 格上 Sum = 之前所有波的累计 ✅

问题可能在：MoveTrack 触发格与 PositionTrack 格**之间还有别的格**，
那些格若也触发了「增量 != 0 ⇒ 走 else 写 PositionTrack」的分支，就会 Reset 累计器。
"""
print(__doc__)
import json
pn = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
by = {}
for a in pn['actions']:
    by.setdefault(a['floor'], []).append(a)
for f in range(128, 146):
    for a in by.get(f, []):
        print("  %4d %-16s %s" % (f, a['eventType'], a.get('positionOffset') or ''))
