# -*- coding: utf-8 -*-
"""复现「时间轴自检」的旧公式与修后公式，验证：

  1) 旧公式确实会报出日志里的 465.333 拍（证明我找对了量）；
  2) 修后公式给出 265.333 拍 = 源谱 398.000 × 2/3，偏差 0.00%。

逐行照抄 src/PlanetConverter.cs 的 ComputeAngle（degree 那一段），不含吸附（默认 false）。
"""
import json, os

SNAP = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260924_224106_753.adofai"
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"

L = []
def add(s=""):
    L.append(str(s))

def cmod(v, m):
    r = v % m
    return r + m if r < 0 else r

def cround2(v):
    # C# Math.Round(value, 2) 默认 MidpointRounding.ToEven；Python 的 round 同为银行家舍入。
    return round(v, 2)

def actual_swept(s, inv_angle, midspin):
    """与修后的 ActualSwept 一字对应。"""
    swept = cmod(s - (0.0 if midspin else inv_angle), 360.0)
    if swept <= 1e-6 or swept >= 360.0 - 1e-6:
        return 0.0 if midspin else 360.0
    return swept

def run(path, label, from_p, to_p):
    j = json.load(open(path, encoding="utf-8-sig"))
    ad = j["angleData"]
    acts = j.get("actions", [])
    twirls = {a.get("floor") for a in acts if a.get("eventType") == "Twirl"}
    holds = [a for a in acts if a.get("eventType") == "Hold"]
    add("=== %s ===" % label)
    add("  格数=%d  Twirl=%d  Hold=%d" % (len(ad), len(twirls), len(holds)))

    from_deg = (from_p - 2) * 180.0 / from_p
    to_deg = (to_p - 2) * 180.0 / to_p
    rate = float(from_p) / to_p

    clockwise = True
    old_angle = 999.0
    old_planets = from_p
    src_beats = 0.0
    tgt_old = 0.0        # v2.49.6：targetBeats += degree/180
    tgt_new = 0.0        # v2.49.7：targetBeats += ActualSwept(degree, toDegree, midspin)/180
    src_new = 0.0
    n_conv = 0
    skipped = 0

    for i in range(len(ad)):
        if i in twirls:
            clockwise = not clockwise
        angle = float(ad[i])
        if angle != 999.0:
            if i > 0:
                midspin = float(ad[i - 1]) == 999.0
                base = old_angle if midspin else old_angle + 180.0
                degree = cmod(cround2(base - angle if clockwise else angle - base), 360.0)
                if degree == 0.0:
                    degree = 360.0
                # 源谱球数（planetFrom）恒为 from_p；目标球数（planetTo）i>=1 时为目标，i==0 保持原样
                frm, to = from_p, (from_p if i == 0 else to_p)
                if frm != to:
                    n_conv += 1
                    source_swept = degree
                    degree = degree * rate if midspin else (degree - from_deg) * rate + to_deg
                    src_beats += source_swept / 180.0
                    tgt_old += degree / 180.0
                    tgt_new += actual_swept(degree, to_deg, midspin) / 180.0
                    src_new += actual_swept(source_swept, from_deg, midspin) / 180.0
                else:
                    skipped += 1
            old_angle = angle
            old_planets = to_p

    add("  参与换算的格数=%d（跳过 %d：首格 + 中旋格）" % (n_conv, skipped))
    add("  源谱旋转量        = %.3f 拍" % src_beats)
    add("  ── v2.49.6 旧公式（degree/180，漏减 invAngle）──")
    add("     换算后 = %.3f 拍   应为 %.3f 拍   偏差 %+.2f%%"
        % (tgt_old, src_beats * rate, (tgt_old - src_beats * rate) / (src_beats * rate) * 100.0))
    add("  ── v2.49.7 修后公式（ActualSwept(degree, invAngle)）──")
    add("     换算后 = %.3f 拍   应为 %.3f 拍   偏差 %+.2f%%"
        % (tgt_new, src_new * rate, (tgt_new - src_new * rate) / (src_new * rate) * 100.0))
    add("     源谱实际旋转量（同口径）= %.3f 拍" % src_new)
    add("")

for p, lb in ((SNAP, "CI-X 源快照（22:41，2 球）"), (PROD, "CI-X 成品（3 球）")):
    if os.path.exists(p):
        run(p, lb, 2, 3)
    else:
        add("!! 不存在 %s" % p)

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_selfcheck_fix.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
