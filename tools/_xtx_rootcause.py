# -*- coding: utf-8 -*-
"""v2.50.71 根因确认：`Reset-on-match` + MoveTrack 把**连续多格**一起搬走 ⇒ 后续格漏出。

场景（XT-X floor 129~134，全是 angle=0 的「瞬时格」，entry 拍都 = 103.33）：
  MoveTrack@129 off=[0,1] dur=1.5 拍 ⇒ 把 129~134 这一串都搬 +1 格。
  采样时 tween 已完成 ⇒ 129~134 每格 delta 都 = [0,1]。
  moveTrackCovered = {129}（只有触发格 129 在 start..end 内，start=end=129）。

主循环：
  f=129: covered → skip（不动累计器）
  f=130: diffSteps=[0,1] tidy → Matches([0,1]) 波@129 Sum=[0,1] 窗内 ⇒ **命中跳过 + Reset**
  f=131: diffSteps=[0,1] tidy → 累计器已 Reset，Sum=[0,0] ≠ [0,1] ⇒ **未命中 ⇒ 写出 PositionTrack [0,1]**  ← 伪影！
  f=132: 同上 ⇒ 又写一条（若没被别的排除）
  ...
⇒ 一个 MoveTrack 搬了 N 格，模组最多跳过 1 格，剩下 N−1 格全写成静态偏移。
  这正是用户看到的：「位置轨道就一个不变（第一条命中了），后面变了（后面全漏出来）」。
"""
import json
po = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
ad = po.get('angleData') or []
b=0.0; beats=[]
for i in range(len(ad)):
    beats.append(b); b += abs(ad[i])/180.0

pn = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
covered = set()
waves = []
for a in pn['actions']:
    if a['eventType'] == 'MoveTrack':
        st = a['startTile'][0] if a.get('startTile') else a['floor']
        en = a['endTile'][0] if a.get('endTile') else a['floor']
        covered.update(range(st, en+1))
        waves.append({'trig': st, 'off': tuple(a.get('positionOffset') or (0,0)), 'dur': float(a.get('duration') or 0)})
waves.sort(key=lambda w: w['trig'])

# 从提取文件反推「模组读到的 delta 序列」：
# 没法直接得到，但 PositionTrack 写出值 = diffSteps = delta − posState。
# 用「MoveTrack 覆盖格及同串瞬时格」重建 delta：一个 MoveTrack off=[0,n] 会把 [trig, 下一非零角格) 全部搬 n
print("复刻主循环（含 Reset-on-match），floor 125~145：")
Sum=[0.0,0.0]; wstart=wend=None; has=False; consumed=set(); posState=[0.0,0.0]
# 重建 delta：每格 = 所有「已触发且 tween 已完成」波之和
delta = {}
active = []
for f in range(125, 146):
    for i,w in enumerate(waves):
        if i not in consumed and w['trig'] == f:
            consumed.add(i); active.append(w)
    d=[0.0,0.0]
    for w in active:
        d[0]+=w['off'][0]; d[1]+=w['off'][1]
    delta[f]=d
for f in range(125, 146):
    for i,w in enumerate(waves):
        pass
    # 并入波（TriggerSeq <= f）—— 但这里 active 已含
    for i,w in enumerate(waves):
        if w['trig'] <= f and ('merged' not in w):
            w['merged']=True
            Sum[0]+=w['off'][0]; Sum[1]+=w['off'][1]
            s=beats[w['trig']]-2.0; e=beats[w['trig']]+w['dur']+2.0
            wstart = s if wstart is None else min(wstart,s)
            wend = e if wend is None else max(wend,e)
            has=True
    inc=[delta[f][0]-posState[0], delta[f][1]-posState[1]]
    if abs(inc[0])<0.05 and abs(inc[1])<0.05:
        continue
    if f in covered:
        print("  f=%d covered → skip（不写）" % f); continue
    m = has and abs(Sum[0]-inc[0])<=1e-2 and abs(Sum[1]-inc[1])<=1e-2 and wstart<=beats[f]<=wend
    if m:
        print("  f=%d inc=%s Sum=%s ⇒ 命中跳过 + Reset" % (f, inc, Sum))
        Sum=[0.0,0.0]; wstart=wend=None; has=False
    else:
        print("  f=%d inc=%s Sum=%s ⇒ **未命中 → 写 PositionTrack %s**" % (f, inc, Sum, inc))
        posState=list(delta[f]); Sum=[0.0,0.0]; wstart=wend=None; has=False
