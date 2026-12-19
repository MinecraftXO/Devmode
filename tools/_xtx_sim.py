# -*- coding: utf-8 -*-
"""v2.50.71 决定性复刻：用真实 entry 拍 + 真实 MoveTrack 波，跑 C# 累计器逻辑，
逐格打印状态，看 PositionTrack@131 为什么没被跳过。"""
import json

po = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
ad = po.get('angleData') or []
# entry 拍（floor → beats）
beats = []
b = 0.0
for i in range(len(ad)):
    beats.append(b)
    b += abs(ad[i]) / 180.0

# MoveTrack 波：来自新提取（floor + 位移格）
pn = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
waves = []
for a in pn['actions']:
    if a['eventType'] == 'MoveTrack':
        trig = a['startTile'][0] if a.get('startTile') else a['floor']
        off = a.get('positionOffset') or [0, 0]
        waves.append({'trig': trig, 'off': (off[0], off[1]), 'dur': float(a.get('duration') or 0)})
waves.sort(key=lambda w: w['trig'])

# PositionTrack 的 floor 与值（新提取）
posmap = {a['floor']: a['positionOffset'] for a in pn['actions'] if a['eventType'] == 'PositionTrack'}
poslist = sorted(posmap)

print("模拟主循环（floor 125~145）")
Sum = [0.0, 0.0]; wstart = wend = None; has = False
consumed = set()
for f in range(125, 146):
    # 并入波
    for i, w in enumerate(waves):
        if i not in consumed and w['trig'] <= f:
            consumed.add(i)
            Sum[0] += w['off'][0]; Sum[1] += w['off'][1]
            s = beats[w['trig']] - 2.0
            e = beats[w['trig']] + w['dur'] + 2.0
            wstart = s if wstart is None else min(wstart, s)
            wend = e if wend is None else max(wend, e)
            has = True
            print("   [f=%d] 并入波 trig=%d off=%s dur=%s  ⇒ Sum=(%.3f,%.3f) 窗=[%.2f,%.2f]" % (
                f, w['trig'], w['off'], w['dur'], Sum[0], Sum[1], wstart, wend))
    if f in posmap:
        inc = posmap[f]
        match = has and abs(Sum[0]-inc[0]) <= 1e-2 and abs(Sum[1]-inc[1]) <= 1e-2 \
                and wstart <= beats[f] <= wend
        print("   >>> PositionTrack@%d inc=%s  Sum=(%.3f,%.3f)  entry拍=%.3f 窗=[%.2f,%.2f] ⇒ %s" % (
            f, inc, Sum[0], Sum[1], beats[f], wstart, wend, "命中跳过" if match else "**漏出（写静态）**"))
        Sum = [0.0, 0.0]; wstart = wend = None; has = False
