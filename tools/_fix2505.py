# -*- coding: utf-8 -*-
# v2.50.5 对拍：① 运镜「只修球出屏」的命中量；② 密度淡出保护带事件格子后的段/覆盖变化。
# 源谱 = exports 两球留档；成品角度 = 磁盘 CI-X_三球 的 angleData（换算输出，事件不改变角度）。
import json, math, collections

SRC = r'D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260925_011202_499.adofai'
DST = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai'
RATE = 2.0 / 3.0

def load(p):
    lv = json.load(open(p, encoding='utf-8-sig'))
    return lv[0] if isinstance(lv, list) else lv

def positions(angles):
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
    if d[0] ** 2 + d[1] ** 2 > 1e-9:
        return d
    p = max(f - 1, 0)
    d = (pos[f][0] - pos[p][0], pos[f][1] - pos[p][1])
    return d if d[0] ** 2 + d[1] ** 2 > 1e-9 else None

def in_rect(cam, ball, lw, lh):
    return abs(ball[0] - cam[0]) <= lw and abs(ball[1] - cam[1]) <= lh

src, dst = load(SRC), load(DST)
srcA = [float(a) for a in src.get('angleData', [])]
dstA = [float(a) for a in dst.get('angleData', [])]
srcP, dstP = positions(srcA), positions(dstA)
n = len(srcA)

srcMC = [a for a in src.get('actions', []) if a.get('eventType') == 'MoveCamera']

# zoom 时间线（floor 升序，zoom/100）
zt = sorted((int(a['floor']), float(a['zoom']) / 100.0) for a in srcMC if a.get('zoom') is not None)

def zoom_at(f, own):
    if own is not None:
        return max(own / 100.0, 0.2)
    z = 1.0
    for fl, v in zt:
        if fl <= f:
            z = v
        else:
            break
    return z

def vec(v):
    try:
        return (float(v[0]), float(v[1]))
    except Exception:
        return None

cat = collections.Counter()
fixed = []
for a in srcMC:
    rt = a.get('relativeTo')
    if rt not in ('Tile', 'Global'):
        cat['跳过(Player/LastPosition/缺省)'] += 1
        continue
    p = vec(a.get('position'))
    if p is None or any(x != x for x in p):
        cat['跳过(无position/NaN)'] += 1
        continue
    f = min(int(a.get('floor', 0)), n - 1)
    dur = float(a.get('duration', 0) or 0)
    conv_span = max(1, int(round(dur * RATE)))
    src_span = max(1, int(round(dur)))
    zf = zoom_at(f, a.get('zoom'))
    hh = 5.0 * zf
    hw = hh * 16.0 / 9.0
    lw, lh = hw * 0.9, hh * 0.9
    cw, ch = hw * 0.5, hh * 0.5
    sm = srcP[min(f + src_span // 2, n - 1)]
    sf = srcP[min(f + src_span, n - 1)]
    sc = (srcP[f][0] + p[0], srcP[f][1] + p[1]) if rt == 'Tile' else p
    if not in_rect(sc, sm, lw, lh) or not in_rect(sc, sf, lw, lh):
        cat['保留(源谱就没框住球=作者意图)'] += 1
        continue
    cm = dstP[min(f + conv_span // 2, n - 1)]
    cf = dstP[min(f + conv_span, n - 1)]
    cc0 = (dstP[f][0] + p[0], dstP[f][1] + p[1]) if rt == 'Tile' else p
    if in_rect(cc0, cm, lw, lh) and in_rect(cc0, cf, lw, lh):
        cat['保留(换算后球仍在画面内)'] += 1
        continue
    sd = direction(srcP, f, src_span)
    dd = direction(dstP, f, conv_span)
    delta = 0.0
    if sd and dd:
        delta = math.degrees(math.atan2(dd[1], dd[0]) - math.atan2(sd[1], sd[0]))
        while delta > 180: delta -= 360
        while delta <= -180: delta += 360
    # 旋转（Global 重锚定）
    if abs(delta) >= 0.5:
        r = math.radians(delta)
        rot = (p[0] * math.cos(r) - p[1] * math.sin(r), p[0] * math.sin(r) + p[1] * math.cos(r))
        p1 = rot if rt == 'Tile' else (dstP[f][0] + (p[0] - srcP[f][0]) * math.cos(r) - (p[1] - srcP[f][1]) * math.sin(r),
                                       dstP[f][1] + (p[0] - srcP[f][0]) * math.sin(r) + (p[1] - srcP[f][1]) * math.cos(r))
    else:
        p1 = p
    cc1 = (dstP[f][0] + p1[0], dstP[f][1] + p1[1]) if rt == 'Tile' else p1
    # 最坏球点
    def ex(cam, b):
        return max(abs(b[0] - cam[0]) / lw, abs(b[1] - cam[1]) / lh)
    worst = cm if ex(cc1, cm) >= ex(cc1, cf) else cf
    clamped = False
    if not in_rect(cc1, worst, lw, lh):
        rx, ry = cc1[0] - worst[0], cc1[1] - worst[1]
        s = 1.0
        if abs(rx) > cw: s = min(s, cw / abs(rx))
        if abs(ry) > ch: s = min(s, ch / abs(ry))
        cc2 = (worst[0] + rx * s, worst[1] + ry * s)
        p2 = (cc2[0] - dstP[f][0], cc2[1] - dstP[f][1]) if rt == 'Tile' else cc2
        clamped = True
    else:
        p2 = p1
    cat['修正(球会出屏)'] += 1
    fixed.append((f, rt, round(dur, 1), '旋转+收紧' if clamped else '仅旋转', round(delta, 1)))

print('=== 运镜 v2.50.5 口径（CI-X，源谱 MoveCamera %d 条）===' % len(srcMC))
for k, v in cat.most_common():
    print('  %-32s %4d' % (k, v))
print('\n修正明细 (floor, relativeTo, dur, 手段, Δ°):')
for e in fixed[:20]:
    print('  ', e)

# ② 密度淡出：带事件格子保护（用源谱事件集合 + 成品角度）
src_floors = set(int(a['floor']) for a in src.get('actions', []) if 0 <= int(a.get('floor', -1)) < n)
print('\n=== 密度保护（源谱带事件格子 %d / %d）===' % (len(src_floors), n))

def runs_of(protect):
    # 复制 _dens2503.py 的段逻辑 + 保护切开
    xs = [p[0] for p in dstP]
    ys = [p[1] for p in dstP]
    cell = 1.25
    grid = {}
    for i, (x, y) in enumerate(zip(xs, ys)):
        grid.setdefault((math.floor(x / cell), math.floor(y / cell)), []).append(i)
    r2, or2 = 1.25 ** 2, 0.9 ** 2
    crowd, ovl = [0] * n, [False] * n
    for i in range(n):
        cx, cy = math.floor(xs[i] / cell), math.floor(ys[i] / cell)
        c = 0
        t = False
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= 2:
                        continue
                    d2 = (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2
                    if d2 < or2:
                        t = True
                        c += 2
                    elif d2 < r2:
                        c += 1
        crowd[i] = min(c, 16)
        ovl[i] = t
    runs = []
    def emit(s, e, pk, ov):
        req = max(4, 24 // 4) if ov else 24
        if e - s + 1 >= req:
            runs.append((s, e, pk, ov))
    start = seg = -1
    pk = spk = 0
    rov = sov = False
    for i in range(n + 1):
        dense = i < n and (crowd[i] >= 3 or ovl[i])
        if dense:
            if start < 0:
                start, pk, rov = i, 0, False
            if ovl[i]:
                rov = True
            pk = max(pk, crowd[i])
            if protect and i in protect:
                emit(seg, i, spk, sov) if seg >= 0 else None
                seg = -1
                continue
            if seg < 0:
                seg, spk, sov = i, 0, False
            spk = max(spk, crowd[i])
            if ovl[i]:
                sov = True
            continue
        if start >= 0:
            if seg >= 0:
                emit(seg, i, spk, sov)
            start = -1
            seg = -1
    return runs

r_no = runs_of(None)
r_pro = runs_of(src_floors)
cov_no = sum(e - s + 1 for s, e, _, _ in r_no)
cov_pro = sum(e - s + 1 for s, e, _, _ in r_pro)
print('无保护: %d 段 覆盖 %d 格' % (len(r_no), cov_no))
print('有保护: %d 段 覆盖 %d 格（- %.1f%%）' % (len(r_pro), cov_pro, 100 * (1 - cov_pro / max(cov_no, 1))))
