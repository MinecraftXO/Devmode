# -*- coding: utf-8 -*-
# v2.50.4 方案对拍：MoveCamera 的 position 偏移按「事件期间轨道走向」的源/成品角度差旋转。
# 游戏证据（ffxCameraPlus.StartEffect）：Tile/Global/Player 的 position 都在世界轴上直接相加，
# 不随轨道朝向旋转 → 作者按旧布局取的景在换算后方向全错。
import json, math, collections

WS = r'D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260925_011202_499.adofai'
DST = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai'
RATE = 2.0 / 3.0  # 2→3 球

def load(p):
    lv = json.load(open(p, encoding='utf-8-sig'))
    if isinstance(lv, list):
        lv = lv[0]
    return lv

def positions(angles):
    # 游戏口径：pos[k+1]-pos[k] = (cos a, sin a)，a = angleData[k]（度）；999 中旋不前进。
    pos = [(0.0, 0.0)]
    for k in range(len(angles) - 1):
        a = angles[k]
        if a == 999:
            pos.append(pos[-1])
        else:
            r = math.radians(a)
            pos.append((pos[-1][0] + math.cos(r), pos[-1][1] + math.sin(r)))
    return pos

def direction(pos, f, span):
    n = len(pos)
    t = min(f + span, n - 1)
    d = (pos[t][0] - pos[f][0], pos[t][1] - pos[f][1])
    if d[0] * d[0] + d[1] * d[1] > 1e-9:
        return d
    p = max(f - 1, 0)
    d = (pos[f][0] - pos[p][0], pos[f][1] - pos[p][1])
    return d if d[0] * d[0] + d[1] * d[1] > 1e-9 else None

src = load(WS)
dst = load(DST)
srcA = [float(a) for a in src.get('angleData', [])]
dstA = [float(a) for a in dst.get('angleData', [])]
print('源格数 %d  成品格数 %d' % (len(srcA), len(dstA)))
srcP, dstP = positions(srcA), positions(dstA)

def vec_of(v):
    if v is None:
        return None
    try:
        return (float(v[0]), float(v[1]))
    except Exception:
        return None

stats = collections.Counter()
deltas = []
examples = []
for a in dst.get('actions', []):
    if a.get('eventType') != 'MoveCamera':
        continue
    rt = a.get('relativeTo')
    if rt is None or rt in ('LastPosition', 'LastPositionNoRotation'):
        stats['跳过(无relativeTo/LastPosition)'] += 1
        continue
    pos = vec_of(a.get('position'))
    if pos is None or any(x != x for x in pos):  # None/NaN 轴
        stats['跳过(无position或NaN轴)'] += 1
        continue
    f = int(a.get('floor', 0))
    f = min(f, len(srcP) - 1)
    dur = float(a.get('duration', 0) or 0)
    conv_span = max(1, int(round(dur)))
    src_span = max(1, int(round(dur / RATE)))
    sd = direction(srcP, f, src_span)
    dd = direction(dstP, f, conv_span)
    if sd is None or dd is None:
        stats['跳过(方向退化)'] += 1
        continue
    delta = math.degrees(math.atan2(dd[1], dd[0]) - math.atan2(sd[1], sd[0]))
    while delta > 180: delta -= 360
    while delta <= -180: delta += 360
    mag = math.hypot(*pos)
    if mag < 1e-6:
        stats['偏移为零(无需旋)'] += 1
        continue
    if abs(delta) < 0.5:
        stats['方向差<0.5°'] += 1
        continue
    stats['旋转'] += 1
    deltas.append((abs(delta), f, rt, dur, pos, delta))
    if len(examples) < 12:
        examples.append((f, rt, dur, pos, round(delta, 1)))

print()
for k, v in stats.most_common():
    print('  %-28s %5d' % (k, v))
if deltas:
    mags = sorted(d[0] for d in deltas)
    print('\n旋转量分布: 最小 %.1f°  中位 %.1f°  最大 %.1f°' % (mags[0], mags[len(mags)//2], mags[-1]))
    print('\n样例 (floor, relativeTo, dur, position, Δ°):')
    for e in examples:
        print('  ', e)
