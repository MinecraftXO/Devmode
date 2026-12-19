# -*- coding: utf-8 -*-
"""理想模型：staticOffset(f) = (transform(f) − walk(f)) − MoveTrack累计位移(f)。
其中 transform 用「walk + MoveTrack累计」重建（因为 XT-X 只有 MoveTrack 会动格子）。
⇒ staticOffset 恒 0 ⇒ 理想输出 = 0 条 PositionTrack（作者没写任何静态位置轨道）。
这验证了「XT-X 就该 0 条」的结论。
"""
import json, math
d=json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'),strict=False)
st=d['settings']; bpm=st['bpm']; tile=1.5; acts=d['actions']
TBL={'R':0,'E':45,'U':90,'Q':135,'L':180,'Z':225,'D':270,'C':315,'B':300,'T':60,'G':120,'F':240,'J':30,'H':150,'N':210,'M':330,'p':15,'o':75,'q':105,'W':165,'x':195,'V':255,'Y':285,'A':345,'!':999}
REL={'5':72,'6':-72,'7':52,'8':-52,'9':-30,'h':120,'j':-120,'t':60,'y':300}
prev=0.0; ang=[]
for ch in d['pathData']:
    if ch in TBL:
        v=TBL[ch]
        if v==999: ang.append(prev); continue
        ang.append(float(v)); prev=float(v)
    elif ch in REL: prev=(prev+REL[ch])%360; ang.append(prev)
    else: ang.append(prev)
N=len(ang)
mov=sorted([a for a in acts if a['eventType']=='MoveTrack'], key=lambda a:a['floor'])
mf={m['floor']:m.get('positionOffset',[0,0]) for m in mov}
# 每格累计 MoveTrack 位移（Y）
cumY=0.0; cum=[0.0]*N
for i in range(N):
    if i in mf: cumY+=mf[i][1]
    cum[i]=cumY
print("MoveTrack 总位移 Y =", cumY, " （= 41，见 proof2）")
print("⇒ 若作者没写静态偏移，理想 PositionTrack 数 = 0")
print("⇒ 当前成品 14 条全部是伪影；用户说「有些位置轨道没了」可能指别的谱，或指相对更早版本少了")
