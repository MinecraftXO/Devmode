# -*- coding: utf-8 -*-
"""验证修复方案 B（推荐）：只在「MoveTrack 覆盖格」把 walk 基准重锚到 transform。
其余格保持理论 walk（这样作者真写的静态 PositionTrack 仍能被检出）。

模型里「该格被 MoveTrack 覆盖」= i in covered。
"""
import json, math
W=r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d=json.loads(open(W,'rb').read().decode('utf-8-sig',errors='replace'),strict=False)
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
mult={a['floor']:a.get('bpmMultiplier',1.0) for a in acts if a['eventType']=='SetSpeed' and a.get('speedType')=='Multiplier'}
entry=[0.0]*N; cm=1.0
for i in range(1,N):
    if (i-1) in mult: cm=mult[i-1]
    entry[i]=entry[i-1]+1.0/(cm or 1.0)
waves=[]
for m in acts:
    if m['eventType']=='MoveTrack':
        off=m.get('positionOffset',[0,0]); dur=m.get('duration',0.0)*(bpm/60.0)
        waves.append(dict(trig=m['floor'],off=(off[0],off[1]),dur=dur,eb=entry[m['floor']]))
waves.sort(key=lambda w:w['trig'])
covered=set()
for m in acts:
    if m['eventType']=='MoveTrack':
        s_=m['startTile'][0] if m.get('startTile') else m['floor']
        e_=m['endTile'][0] if m.get('endTile') else m['floor']
        covered.update(range(s_,e_+1))
def step(i):
    a=math.radians(ang[i]); return (-math.sin(a)*tile,-math.cos(a)*tile)
walk=[(0.0,0.0)]*N
for i in range(1,N): walk[i]=(walk[i-1][0]+step(i)[0],walk[i-1][1]+step(i)[1])
cumYt=[0.0]*N; run=0.0; wf={w['trig']:w['off'] for w in waves}
for i in range(N):
    if i in wf: run+=wf[i][1]
    cumYt[i]=run
transform=[(walk[i][0], walk[i][1]+cumYt[i]*tile) for i in range(N)]

def run(reanchor_mode):
    acc_sum=(0.,0.); acc_ws=1e9; acc_we=-1e9; acc_any=False
    posState=(0.,0.); widx=0; log=[]
    def add_wave(w):
        nonlocal acc_sum,acc_ws,acc_we,acc_any
        if abs(w['off'][0])<1e-4 and abs(w['off'][1])<1e-4: return
        acc_sum=(acc_sum[0]+w['off'][0],acc_sum[1]+w['off'][1])
        acc_ws=min(acc_ws,w['eb']-2.0); acc_we=max(acc_we,w['eb']+w['dur']+2.0); acc_any=True
    def matches(inc,eb):
        if not acc_any: return False
        if abs(acc_sum[0]-inc[0])>1e-2 or abs(acc_sum[1]-inc[1])>1e-2: return False
        return acc_ws<=eb<=acc_we
    prevSeq=None; walkPrev=(0.,0.)
    for i in range(N):
        here=transform[i]
        if prevSeq is None: walkHere=(0.,0.)
        elif i==prevSeq+1: walkHere=(walkPrev[0]+step(i)[0],walkPrev[1]+step(i)[1])
        else: walkHere=here
        delta=(here[0]-walkHere[0],here[1]-walkHere[1])
        # 方案B：只有被 MoveTrack 覆盖的格，才把下一格的基准重锚到真实 transform
        if reanchor_mode=='B':
            walkPrev = here if i in covered else walkHere
        elif reanchor_mode=='A':
            walkPrev = here
        else:
            walkPrev = walkHere
        prevSeq=i
        while widx<len(waves) and waves[widx]['trig']<=i: add_wave(waves[widx]); widx+=1
        diff=((delta[0]-posState[0])/tile,(delta[1]-posState[1])/tile)
        if diff[0]**2+diff[1]**2>1e-12:
            if i in covered: log.append((i,'SKIP_cov',diff))
            else:
                qx,qy=diff[0]*4,diff[1]*4
                tidy=abs(qx-round(qx))<=0.02 and abs(qy-round(qy))<=0.02
                if not tidy: log.append((i,'SKIP_unt',diff))
                elif i in covered or matches(diff,entry[i]):
                    log.append((i,'SKIP_match',diff)); acc_sum=(0.,0.); acc_ws=1e9; acc_we=-1e9; acc_any=False
                else:
                    log.append((i,'WRITE',diff)); posState=delta
                    acc_sum=(0.,0.); acc_ws=1e9; acc_we=-1e9; acc_any=False
    return [(f,dd) for f,k,dd in log if k=='WRITE']

print("原版（不重锚）:", [f for f,_ in run('none')])
print("方案B（仅覆盖格重锚）:", [f for f,_ in run('B')], "  ← 目标 []")
print("方案A（全部重锚）:", [f for f,_ in run('A')])
