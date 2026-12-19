# -*- coding: utf-8 -*-
"""把 PlanetConverter.ComputeAngle / ConvertAngles 逐行移植，用真实产物验证。"""
import os, sys, json, codecs, math
from decimal import Decimal, ROUND_HALF_EVEN
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _clock import simulate, getmod

OUT = []
def add(s=""): OUT.append(str(s))

def cround(x, nd=2):
    q = Decimal(1).scaleb(-nd)
    return float(Decimal(repr(float(x))).quantize(q, rounding=ROUND_HALF_EVEN))

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"

def L(p):
    with codecs.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)

def port(level, fromP, toP, snap=None):
    A = [float(v) for v in level["angleData"]]
    n = len(A)
    twirls = set()
    for ev in level.get("actions", []) or []:
        if ev.get("eventType") == "Twirl":
            twirls.add(int(ev.get("floor", 0)))
    pf = [fromP] * n
    pt = [toP] * n
    if toP != fromP:
        pt[0] = fromP          # 整谱换算刻意从第 1 格起才换，第 0 格保持原样
    clockwise = True
    oldAngle = 999.0
    oldPlanets = fromP
    snapped = 0
    guard = 0
    for i in range(n):
        if i in twirls:
            clockwise = not clockwise
        angle = A[i]
        if angle != 999.0:
            if i > 0:
                midspin = (A[i - 1] == 999.0)
                baseAngle = oldAngle if midspin else oldAngle + 180.0
                degree = getmod(cround(baseAngle - angle if clockwise else angle - baseAngle, 2), 360.0)
                if degree == 0.0:
                    degree = 360.0
                if pf[i] != pt[i]:
                    fd = (pf[i] - 2) * 180.0 / pf[i]
                    td = (pt[i] - 2) * 180.0 / pt[i]
                    rate = float(pf[i]) / pt[i]
                    degree = degree * rate if midspin else (degree - fd) * rate + td
                    if snap is not None and pt[i] > 0:
                        lat = 90.0 / pt[i]
                        inv = (pt[i] - 2) * 180.0 / pt[i]
                        if snap == 'away':
                            r0 = degree / lat
                            k = math.floor(r0 + 0.5)
                        else:
                            k = round(degree / lat)
                        s = k * lat
                        if snap == 'guard':
                            ss = getmod(s - inv, 360.0)
                            if ss <= 1e-6 or ss >= 360.0 - 1e-6:
                                up = getmod(s + lat, 360.0)
                                dn = getmod(s - lat, 360.0)
                                tgt = getmod(degree - inv, 360.0)
                                def gap(c):
                                    g = abs(getmod(getmod(c - inv, 360.0) - tgt, 360.0))
                                    return min(g, 360.0 - g)
                                s = up if gap(up) <= gap(dn) else dn
                                guard += 1
                        if abs(s - degree) > 1e-6:
                            degree = getmod(s, 360.0)
                            snapped += 1
                lastAngle = A[i - 2] if (midspin and i >= 2) else A[i - 1] + 180.0
                newAngle = getmod(cround(lastAngle - degree if clockwise else degree + lastAngle, 2), 360.0)
                A[i] = cround(newAngle, 2)
            oldAngle = angle
            oldPlanets = pt[i]
    return A, snapped, guard

src = L(os.path.join(EX, "planets_original_20260924_220155_179.adofai"))
good = L(os.path.join(W, "main.adofai.bak_20260923_014447"))
new = L(os.path.join(W, "main.adofai"))
ga = [float(v) for v in good["angleData"]]
na = [float(v) for v in new["angleData"]]

add("=== 移植算法 vs 真实产物 ===")
for tag, snap in (("不吸附", None), ("even(2.49.4 旧)", 'even'), ("away(2.49.5 新)", 'away'), ("guard", 'guard')):
    A, sc, gc = port(src, 2, 3, snap)
    m_new = sum(1 for i in range(len(A)) if abs(A[i] - na[i]) > 1e-6)
    m_good = sum(1 for i in range(len(A)) if abs(A[i] - ga[i]) > 1e-6)
    add("  %-16s 与 2.49.5 成品差 %4d 格 ; 与 09-23 好成品差 %4d 格 ; 吸附 %d ; guard %d"
        % (tag, m_new, m_good, sc, gc))

# 用成品的事件表计时
def timewith(A, evsrc, planets=3):
    lv = dict(evsrc)
    lv["angleData"] = [round(v, 2) for v in A]
    r = simulate(lv, planets, None)
    return r

add("")
add("=== 移植结果的总时长（用成品的 bpm/事件表）===")
add("  参考: 源谱 132.375 s ; 09-23 好成品 132.250 s ; 2.49.5 成品 143.500 s")
for tag, snap in (("不吸附", None), ("even(旧)", 'even'), ("away(新)", 'away'), ("guard", 'guard')):
    A, sc, gc = port(src, 2, 3, snap)
    r = timewith(A, new)
    add("  %-12s 拍=%9.3f 时长=%8.3f s ta=%4d (网格格数=%d, 吸附=%d)"
        % (tag, r["beats"], r["time"], r["turnarounds"],
           sum(1 for v in A if v != 999.0 and abs((v / 30.0) - round(v / 30.0)) > 1e-6), sc))

add("")
add("=== 产物逐格等价性检查（不吸附 vs 好成品）===")
A, _, _ = port(src, 2, 3, None)
d = [(i, A[i] - ga[i]) for i in range(len(A)) if abs(A[i] - ga[i]) > 1e-6]
c = Counter(round(v, 2) for _, v in d)
add("  差格数 = %d ; 差值分布(模360最近) = %s" % (len(d), dict(list(c.items())[:10])))
if d[:6]:
    for i, v in d[:6]:
        add("    floor %4d  port=%.2f  good=%.2f  diff=%.2f  src=%.2f" % (i, A[i], ga[i], v, float(src["angleData"][i])))

with open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_port.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("ok")
