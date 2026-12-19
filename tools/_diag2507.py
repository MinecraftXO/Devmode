# -*- coding: utf-8 -*-
# v2.50.5 成品诊断：为什么「球出画面 10 秒」和「密集无淡出」都漏了。
# 核心怀疑：换算期所有判定（运镜屏幕判定 / 密度重合）都用**静态布局**，
# 完全没算 MoveTrack 的运行时位移（CI-X 101 个事件、位移最大 20 格）。
import json, math, collections

DST = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai'

def load(p):
    lv = json.load(open(p, encoding='utf-8-sig'), strict=False)
    if isinstance(lv, list):
        lv = lv[0]
    return lv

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

lv = load(DST)
angles = [float(a) for a in lv.get('angleData', [])]
n = len(angles)
pos = positions(angles)
acts = lv.get('actions', [])
print('成品格数 %d  事件 %d' % (n, len(acts)))

# ---- MoveTrack 位移图（搬完驻留：floor+startTile..floor+endTile 全加 positionOffset） ----
move = collections.defaultdict(lambda: [0.0, 0.0])
mt_cnt = 0
for a in acts:
    if a.get('eventType') != 'MoveTrack':
        continue
    po = a.get('positionOffset')
    if not isinstance(po, list) or len(po) < 2:
        continue
    # 轴可以是 None（= 该轴不动）
    try:
        ox = float(po[0]) if po[0] is not None else 0.0
        oy = float(po[1]) if po[1] is not None else 0.0
    except Exception:
        continue
    if ox == 0.0 and oy == 0.0:
        continue
    f = int(a.get('floor') or 0)
    st, en = a.get('startTile'), a.get('endTile')
    # [相对格数, 'ThisTile']：负数 = 事件格之前
    s = int(st[0]) if isinstance(st, list) and st and isinstance(st[0], (int, float)) else 0
    e = int(en[0]) if isinstance(en, list) and en and isinstance(en[0], (int, float)) else 0
    if e < s:
        s, e = e, s
    for i in range(max(0, f + s), min(n - 1, f + e) + 1):
        move[i][0] += ox
        move[i][1] += oy
    mt_cnt += 1
print('MoveTrack %d 个，覆盖 %d 格，最大累计位移 %.2f 格' % (
    mt_cnt, len(move), max((math.hypot(*v) for v in move.values()), default=0.0)))

dyn = [(pos[f][0] + move[f][0], pos[f][1] + move[f][1]) if f in move else pos[f] for f in range(n)]

# ---- zoom 时间线 + 运镜事件 ----
cams = []
for a in acts:
    if a.get('eventType') != 'MoveCamera':
        continue
    cams.append(a)
cams.sort(key=lambda a: int(a.get('floor') or 0))

zoom_at = {}
zf = 1.0
for a in cams:
    z = a.get('zoom')
    if z is not None:
        try:
            zf = max(0.2, float(z) / 100.0)
        except Exception:
            pass
    zoom_at[int(a.get('floor') or 0)] = zf

def zoom_for(f):
    best = 1.0
    for fl, z in zoom_at.items():
        if fl <= f:
            best = z
    return best

# 相机时间线：逐事件给出 [floorF, floorT] 内每格的相机位置
# Tile: cam = 静态pos[事件floor] + position（事件期间从上一位置补间过来，近似线性）
# Global: cam = position；Player: cam = dynPos[f] + position（跟球）
# 空档：沿用上一事件的终点位置
cam_of_floor = [None] * n
last_cam = None
prev_cam = None
for a in cams:
    f = min(int(a.get('floor') or 0), n - 1)
    dur = float(a.get('duration', 0) or 0)
    span = max(1, int(round(dur)))
    rt = a.get('relativeTo')
    p = a.get('position')
    pv = None
    if isinstance(p, list) and len(p) >= 2:
        try:
            x = float(p[0]) if p[0] is not None else 0.0
            y = float(p[1]) if p[1] is not None else 0.0
            pv = (x, y)
        except Exception:
            pv = None
    z = zoom_for(f)
    if pv is None or any(x != x for x in pv):
        continue
    if rt == 'Player':
        end_cam = lambda fl, pv=pv: dyn[fl]
    elif rt == 'Tile':
        base = pos[f]
        end_cam = lambda fl, pv=pv, base=base: (base[0] + pv[0], base[1] + pv[1])
    elif rt == 'Global':
        end_cam = lambda fl, pv=pv: pv
    else:
        continue
    start = last_cam if last_cam is not None else end_cam(f)
    t = min(f + span, n - 1)
    for i in range(f, t + 1):
        tprog = (i - f) / float(span)
        c = (start[0] + (end_cam(i)[0] - start[0]) * tprog,
             start[1] + (end_cam(i)[1] - start[1]) * tprog)
        cam_of_floor[i] = (c, z)
    last_cam = end_cam(t)
    prev_cam = start
# 空档沿用
lastc = None
for f in range(n):
    if cam_of_floor[f] is None:
        cam_of_floor[f] = lastc
    else:
        lastc = cam_of_floor[f]

def excess(cam, ball, z):
    if cam is None:
        return None
    hh = 5.0 * z
    hw = hh * 16.0 / 9.0
    ex = abs(ball[0] - cam[0]) / (hw * 0.9)
    ey = abs(ball[1] - cam[1]) / (hh * 0.9)
    return max(ex, ey)

# ---- 静态 vs 动态：球出画面的格 ----
def worst_runs(use_dyn):
    src = dyn if use_dyn else pos
    bad = []
    for f in range(n):
        c = cam_of_floor[f]
        if c is None:
            continue
        e = excess(c[0], src[f], c[1])
        if e is not None and e > 1.0:
            bad.append((f, e))
    return bad

for tag, dyn_flag in (('静态布局(=v2.50.5 判据)', False), ('含MoveTrack动态布局', True)):
    bad = worst_runs(dyn_flag)
    # 合并连续段
    runs = []
    for f, e in bad:
        if runs and f - runs[-1][1] <= 2:
            runs[-1][1] = f
            runs[-1][2] = max(runs[-1][2], e)
        else:
            runs.append([f, f, e])
    runs.sort(key=lambda r: r[1] - r[0], reverse=True)
    total = sum(r[1] - r[0] + 1 for r in runs)
    print('\n[%s] 出画面格 %d / %d，连续段 %d 个，最长 5 段：' % (tag, total, n, len(runs)))
    for r in runs[:5]:
        print('   格 %d~%d（%d 格）最大超出 %.2f 倍余量' % (r[0], r[1], r[1] - r[0] + 1, r[2]))

# ---- 密度：静态 vs 动态（复刻 FindDenseRuns 判据） ----
RADIUS, SKIP, MIN_CROWD, OVERLAP = 1.25, 2, 3, 0.9

def crowd_at(src, f):
    c = 0
    overlap = False
    for g in range(n):
        if abs(f - g) <= SKIP:
            continue
        d = math.hypot(src[f][0] - src[g][0], src[f][1] - src[g][1])
        if d < RADIUS:
            c += 1
            if d < OVERLAP:
                overlap = True
    return c, overlap

for tag, dyn_flag in (('静态', False), ('动态(含MoveTrack)', True)):
    src = dyn if dyn_flag else pos
    dense = []
    for f in range(n):
        c, ov = crowd_at(src, f)
        if c >= MIN_CROWD or ov:
            dense.append(f)
    # 连续段
    runs = []
    for f in dense:
        if runs and f - runs[-1][1] <= 3:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    long_runs = [r for r in runs if r[1] - r[0] + 1 >= 24]
    short_ov = [r for r in runs if r[1] - r[0] + 1 < 24]
    print('\n[%s] 密格 %d / %d，连续段 %d 个（≥24 格的 %d 段）' % (
        tag, len(dense), n, len(runs), len(long_runs)))
    for r in long_runs[:8]:
        print('   密段 格 %d~%d（%d 格）' % (r[0], r[1], r[1] - r[0] + 1))
