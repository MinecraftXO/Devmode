# -*- coding: utf-8 -*-
"""当前 v2.50.71 成品里的 14 条 PositionTrack，是否仍是 MoveTrack 前缀和残留？
若是 ⇒ 说明重锚没生效（或只部分生效）。"""
import json
d = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
acts=d['actions']
mov=sorted([a for a in acts if a['eventType']=='MoveTrack'], key=lambda a:a['floor'])
pos=sorted([a for a in acts if a['eventType']=='PositionTrack'], key=lambda a:a['floor'])
mf={m['floor']:m.get('positionOffset',[0,0])[1] for m in mov}
maxf=max(list(mf)+[0])
cum={}; run=0.0
for f in range(0,maxf+1):
    if f in mf: run+=mf[f]
    cum[f]=run
print("%-6s %-10s %-12s %-12s %s" % ("POS@","值Y","前缀和Y","差","命中?"))
lw=0.0; ok=0
for a in pos:
    f=a['floor']; v=a['positionOffset'][1]; c=cum.get(f,run); diff=c-lw
    hit=abs(diff-v)<0.05
    ok+=hit
    print("%-6d %-10.3f %-12.3f %-12.3f %s" % (f,v,c,diff,"✅残留" if hit else "❌不是残留"))
    lw=c
print("\n命中(仍是残留): %d / %d" % (ok,len(pos)))
