# -*- coding: utf-8 -*-
"""忠实复刻：找出 Matches 命中 0 次的精确原因。
用真实 XT-X：每格 entry 拍（由 pathData+bpm+SetSpeed 递推），MoveTrack 波，理论 walk。
"""
import json, math, bisect
W = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(W,'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
st = d['settings']; bpm = st['bpm']; tile = 1.5
acts = d['actions']

TBL = {'R':0,'E':45,'U':90,'Q':135,'L':180,'Z':225,'D':270,'C':315,'B':300,'T':60,'G':120,
       'F':240,'J':30,'H':150,'N':210,'M':330,'p':15,'o':75,'q':105,'W':165,'x':195,'V':255,'Y':285,'A':345,'!':999}
REL = {'5':72,'6':-72,'7':52,'8':-52,'9':-30,'h':120,'j':-120,'t':60,'y':300}
prev=0.0; ang=[]
for ch in d['pathData']:
    if ch in TBL:
        v=TBL[ch]
        if v==999: ang.append(prev); continue
        ang.append(float(v)); prev=float(v)
    elif ch in REL:
        prev=(prev+REL[ch])%360; ang.append(prev)
    else: ang.append(prev)
N=len(ang)

# SetSpeed 倍率（floor -> multiplier）
mult={}
for a in acts:
    if a['eventType']=='SetSpeed' and a.get('speedType')=='Multiplier':
        mult[a['floor']] = a.get('bpmMultiplier',1.0)

# entry 拍：每格消耗 1/mult 拍（mult 生效后）；floor0 entry=0
entry=[0.0]*N
cur_mult=1.0
for i in range(1,N):
    if (i-1) in mult: cur_mult = mult[i-1]
    entry[i]=entry[i-1] + 1.0/ (cur_mult if cur_mult else 1.0)

# MoveTrack 波
waves=[]
for m in acts:
    if m['eventType']=='MoveTrack':
        off=m.get('positionOffset',[0,0])
        dur=m.get('duration',0.0)  # 秒
        durBeats = dur*(bpm/60.0)   # 秒->拍（近似：bpm 恒定）
        waves.append(dict(trig=m['floor'], off=(off[0],off[1]), dur=durBeats, eb=entry[m['floor']] if m['floor']<N else 0))

covered=set()
for m in acts:
    if m['eventType']=='MoveTrack':
        st_=m['startTile'][0] if m.get('startTile') else m['floor']
        en_=m['endTile'][0] if m.get('endTile') else m['floor']
        covered.update(range(st_,en_+1))

# 理论 walk（模组用的）
def step(i):
    a=math.radians(ang[i])
    return (-math.sin(a)*tile, -math.cos(a)*tile)

# 真实 transform 近似：理论 walk + 之前所有 MoveTrack 位移（累积，因为 transform 被移）
# 更忠实的近似：transform(i) = walk(i) + sum(off of waves with trig<=i-ish)。
# 但游戏里 MoveTrack 是「该格自身位移」，实际 transform(i) = walk(i) +（该格被搬的量，若被搬）。
# 用「被搬格 = walk(trig) + off」，后续格仍是 walk。
walk=[0.0]*N; walk[0]=(0.0,0.0)
for i in range(1,N):
    walk[i]=(walk[i-1][0]+step(i)[0], walk[i-1][1]+step(i)[1])

# pos 写出的目标
pos=[]
for a in acts:
    if a['eventType']=='PositionTrack':
        pos.append((a['floor'], a['positionOffset']))
posf=set(f for f,_ in pos)

# === 复刻主循环 ===
acc_sum=(0.0,0.0); acc_ws=1e9; acc_we=-1e9; acc_any=False
posState=(0.0,0.0)
write_log=[]
widx=0
def add_wave(w):
    global acc_sum,acc_ws,acc_we,acc_any
    if abs(w['off'][0])<1e-4 and abs(w['off'][1])<1e-4: return
    acc_sum=(acc_sum[0]+w['off'][0], acc_sum[1]+w['off'][1])
    s=w['eb']-2.0; e=w['eb']+w['dur']+2.0
    acc_ws=min(acc_ws,s); acc_we=max(acc_we,e); acc_any=True
def matches(inc, eb):
    if not acc_any: return False
    if abs(acc_sum[0]-inc[0])>1e-2 or abs(acc_sum[1]-inc[1])>1e-2: return False
    return acc_ws<=eb<=acc_we

prevSeq=None; walkPrev=(0.0,0.0)
for i in range(N):
    here=walk[i]  # 近似 transform（此格未被搬时）
    # 若本格被 MoveTrack 搬：transform = walk[i] + off（近似只在此格生效）
    for w in waves:
        if w['trig']==i:
            here=(walk[i][0]+w['off'][0], walk[i][1]+w['off'][1])
    if prevSeq is None: walkHere=(0.0,0.0)
    elif i==prevSeq+1: walkHere=(walkPrev[0]+step(i)[0], walkPrev[1]+step(i)[1])
    else: walkHere=here
    delta=(here[0]-walkHere[0], here[1]-walkHere[1])
    walkPrev=walkHere; prevSeq=i
    # 并入波
    for w in waves:
        if w['trig']<=i and w['trig'] not in getattr(add_wave,'done',set()):
            pass
    # 简化：按模组逻辑并入 trig<=i
    while widx < len(waves) and waves[widx]['trig']<=i:
        add_wave(waves[widx]); widx+=1
    diff=( (delta[0]-posState[0])/tile, (delta[1]-posState[1])/tile )
    if diff[0]**2+diff[1]**2 > 1e-12:
        if i in covered:
            write_log.append((i,'SKIP_covered',diff,acc_sum[1],entry[i]))
        else:
            qx=diff[0]*4; qy=diff[1]*4
            tidy=abs(qx-round(qx))<=0.02 and abs(qy-round(qy))<=0.02
            if not tidy:
                write_log.append((i,'SKIP_untidy',diff,acc_sum[1],entry[i]))
            else:
                if i in covered or matches(diff, entry[i]):
                    write_log.append((i,'SKIP_match',diff,acc_sum[1],entry[i]))
                    acc_sum=(0.0,0.0); acc_ws=1e9; acc_we=-1e9; acc_any=False
                else:
                    write_log.append((i,'WRITE',diff,acc_sum[1],entry[i]))
                    posState=delta
                    acc_sum=(0.0,0.0); acc_ws=1e9; acc_we=-1e9; acc_any=False

print("=== 复刻主循环（floor 125..245）===")
for f,kind,diff,ssum,eb in write_log:
    if 125<=f<=245:
        print("  %-4d %-14s diff=(%7.3f,%7.3f) Sum_y=%7.3f entry=%7.2f" % (f,kind,diff[0],diff[1],ssum,eb))
writes=[f for f,k,_,_,_ in write_log if k=='WRITE']
print("\n复刻 WRITE 数:", len(writes))
print("真实 PositionTrack 数:", len(pos))
print("真实 POS floors:", [f for f,_ in pos])
print("复刻 WRITE floors:", writes[:40])
