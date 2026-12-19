# -*- coding: utf-8 -*-
"""v2.50.71 决定性验证：
官谱 XT-X 没有任何 PositionTrack/MoveTrack。
把官谱 pathData 迁出 angleData，按游戏 walk 递推算每格「无静态偏移」理论位置，
再与模组提取的 PositionTrack 对照 —— 判定它们是真信号还是伪影。
"""
import json, math

BASE = r"C:/Users/miden/AppData/LocalLow/7th Beat Games/A Dance of Fire and Ice/devmode/OfficialEditorCopies"
M = {'R':0,'E':45,'U':90,'Q':135,'L':180,'Z':225,'D':270,'C':315,'B':300,'T':60,'G':120,
     'F':240,'J':30,'H':150,'N':210,'M':330,'p':15,'o':75,'q':105,'W':165,'x':195,'V':255,
     'Y':285,'A':345}

def migrate(pd):
    out=[]; prev=0.0
    for c in pd:
        if c in M:
            a=float(M[c])
        else:
            rel={'5':72,'6':-72,'7':52,'8':-52,'9':-30,'h':120,'j':-120,'t':60,'y':300}.get(c,0)
            a=prev+rel
        out.append(a); prev=a
    return out

off = json.loads(open(BASE+"/XT-X_20260927_011550.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
ad = migrate(off['pathData'])
print("官谱迁出 angleData: len=%d" % len(ad))

# 对照旧提取（已迁移好）的 angleData
old = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
ado = old.get('angleData') or []
print("旧提取 angleData: len=%d" % len(ado))
n = min(len(ad), len(ado))
same = sum(1 for i in range(n) if abs(ad[i]-ado[i])<1e-3)
print("前 %d 个逐项一致 = %d  ⇒ 迁移正确率 %.2f%%" % (n, same, 100.0*same/n))
print()
print("官谱前 20:", [round(x) for x in ad[:20]])
print("旧提前 20:", [round(x) for x in ado[:20]])
