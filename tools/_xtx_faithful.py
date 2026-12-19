# -*- coding: utf-8 -*-
"""忠实复刻模组 v2.50.69/71 的 walk+delta+判据，用真实 XT-X 数据。
目的：坐实「为什么 Matches 命中 0 次」与「16 条漏出」的精确路径。
说明：无法拿到游戏里 transform/entryTime 的精确值，但：
  - transform：可用 MoveTrack 位移 + 理论 walk 叠加近似（MoveTrack 是唯一位移源）
  - entryBeats：用 pathData + settings.bpm 递推（每格 1 拍起，SetSpeed 改倍率）
近似误差不影响「为什么命中 0 次」的定性结论（下面会打印窗口值）。
"""
import json, math
W = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(W,'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
st = d['settings']
bpm = st.get('bpm', 87)
print("bpm =", bpm, " 拍/秒 =", bpm/60)

# pathData -> 每格 entry（绝对角，度）。游戏 TryGetPathInDegrees 的表：
TBL = {'R':0,'E':45,'U':90,'Q':135,'L':180,'Z':225,'D':270,'C':315,
       'B':300,'T':60,'G':120,'F':240,'J':30,'H':150,'N':210,'M':330,
       'p':15,'o':75,'q':105,'W':165,'x':195,'V':255,'Y':285,'A':345,'!':999}
REL = {'5':72,'6':-72,'7':52,'8':-52,'9':-30,'h':120,'j':-120,'t':60,'y':300}
pd = d['pathData']
absAngles = []
prev = 0.0
for ch in pd:
    if ch in TBL:
        v = TBL[ch]
        if v == 999:
            absAngles.append(999.0); continue
        absAngles.append(float(v)); prev = float(v)
    elif ch in REL:
        prev = (prev + REL[ch]) % 360
        absAngles.append(prev)
    else:
        absAngles.append(prev)
print("pathData 解析格数:", len(absAngles))

# entry 拍递推：从设置读 SetSpeed 的 floor -> bpm 倍率
acts = d['actions']
speeds = {}
for a in acts:
    if a['eventType']=='SetSpeed':
        f = a['floor']
        if a.get('speedType')=='Multiplier' and a.get('bpmMultiplier') is not None:
            speeds[f] = speeds.get(f,1.0)*a['bpmMultiplier']
samples = sorted([a for a in acts if a['floor'] is not None], key=lambda a:a['floor'])
# 简化：每格 1 拍（bpm 恒定 87，无 Multiplier 数据的话）—— 打印看真实设置
print("SetSpeed Multiplier 数:", sum(1 for a in acts if a['eventType']=='SetSpeed' and a.get('speedType')=='Multiplier'))
print("MoveTrack 数:", sum(1 for a in acts if a['eventType']=='MoveTrack'))
