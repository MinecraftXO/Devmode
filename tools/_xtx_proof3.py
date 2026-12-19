# -*- coding: utf-8 -*-
"""为什么 v2.50.69 的「累计链判据」在 XT-X 命中 0 次？

复刻：要写 floor 131 时，累计器里应只有 wave@129（Sum=1），diffSteps=1 ⇒ 应命中。
除非：131 格的 diffSteps 与 Sum 不等，或时间窗不满足，或**posState 的推进时机**让
131 格拿到的 diffSteps 不是 1。

关键：模组在**每次写出后 Reset()**，但如果 130 格先「非整齐」被 skip（未 Reset），
131 格 diffSteps 仍是 1 ⇒ 应命中。除非 130 格其实是「被写出的」那一格。

⇒ 用「MoveTrack 前缀和的阶梯差分」还原每格 diffSteps，并检查 129..132 的时间窗。
需要 EntryBeats。用 angleData 推不太行 ⇒ 直接从新提取谱面读「每格拍数」？
新提取谱面 actions 里没有每格 entryBeats。
⇒ 换个角度：只看**数值**是否可能命中：Sum 与 diffSteps 都是 1，数值必然相等。
   那唯一能挡住的就是时间窗 sampleEntryBeats ∉ [EntryBeats−2, EntryBeats+duration+2]。
"""
import json
WORLD = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(WORLD,'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
acts = d['actions']
mov = sorted([a for a in acts if a['eventType']=='MoveTrack'], key=lambda a:a['floor'])
pos = sorted([a for a in acts if a['eventType']=='PositionTrack'], key=lambda a:a['floor'])
print("bpm:", d.get('bpm'), " offset:", d.get('offset'))
print("SetSpeed:", [ (a['floor'], a.get('speedType'), a.get('beatsPerMinute')) for a in acts if a['eventType']=='SetSpeed'][:6])
print("MoveTrack@129 duration:", [m for m in mov if m['floor']==129][0].get('duration'))
print("数一下 PositionTrack 里 floor<129 的:", [a['floor'] for a in pos if a['floor']<129])
