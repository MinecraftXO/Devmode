# -*- coding: utf-8 -*-
"""验证修复方案 A：把 walk 基准重锚到「被搬动格之后」。
方案：每格先算出理论 walkHere（角度递推）；再拿**上一格的实际 transform**当基准修正：
  实际基准 baseHere(i-1) = transform(i-1)（真实位置）
  walkHere(i) = baseHere(i-1) + step(i)
这样被搬格的位移只影响它自己，不会传给后一格。

对拍目标：WRITE 集合应为空（16 条全部不再产生）。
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

# ===== 修复方案 A：walk 基准 = 上一格**实际** transform（而非理论 walkPrev）=====
acc_sum=(0.,0.); acc_ws=1e9; acc_we=-1e9; acc_any=False
posState=(0.,0.); widx=0; log=[]
def add_wave(w):
    global acc_sum,acc_ws,acc_we,acc_any
    if abs(w['off'][0])<1e-4 and abs(w['off'][1])<1e-4: return
    acc_sum=(acc_sum[0]+w['off'][0],acc_sum[1]+w['off'][1])
    acc_ws=min(acc_ws,w['eb']-2.0); acc_we=max(acc_we,w['eb']+w['dur']+2.0); acc_any=True
def matches(inc,eb):
    if not acc_any: return False
    if abs(acc_sum[0]-inc[0])>1e-2 or abs(acc_sum[1]-inc[1])>1e-2: return False
    return acc_ws<=eb<=acc_we
prevSeq=None; realPrev=(0.,0.)   # ← 上一格的实际 transform
for i in range(N):
    here=transform[i]
    if prevSeq is None: walkHere=(0.,0.)
    elif i==prevSeq+1:
        walkHere=(realPrev[0]+step(i)[0], realPrev[1]+step(i)[1])   # ← 修复：用真实基准
    else: walkHere=here
    delta=(here[0]-walkHere[0],here[1]-walkHere[1])
    realPrev=here; prevSeq=i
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
wa=[(f,dd) for f,k,dd in log if k=='WRITE']
print("方案A 复刻 WRITE:",[(f,round(dd[1],3)) for f,dd in wa][:30])
print("方案A WRITE 数:",len(wa),"（目标：0）")
