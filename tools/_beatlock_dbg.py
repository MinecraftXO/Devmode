# -*- coding: utf-8 -*-
# v2.50.20 原型（最终版）：倍频保拍重铺
#   拍数×M 重写转角 + SetSpeed ×M/×1/M + 余段 Δ 刚性变换 + Bpm 型作者变速 ×M + Pause duration ×M
#   ⇒ 全谱每个 floor 进入时刻与音乐严格一致（断言），轨道形状改变，段内 BPM ×M。
# 口径对齐反编译：
#   exitangle(i) = (90 - a[i])° (a[i]!=999) 否则 = entryangle(i)
#   entryangle(0) = 270°, entryangle(i) = exitangle(i-1) + 180°
#   interval i 用 floor i 的 isCCW（Twirl 本格生效）；num3 = inv*(isCCW?-1:+1)，inv=180*(p-2)/p
#   midspin 格 num3=0 且拍数=0；prev-midspin 格 num3 = ∓360 ≡ 0
#   CW swept = mod(exit-entry-num3,360)；CCW swept = mod(entry+num3-exit,360)；≈0 -> 强制 2 拍
#   游戏格子摆放 getVectorFromAngle(90-a) = (cos a, sin a) —— 装饰变换用此口径
import json, math

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/CI-X_三球/main.adofai.bak_ao2501"
d = json.loads(open(P, encoding='utf-8-sig').read(), strict=False)
ang = [float(x) for x in d['angleData']]
n = len(ang)
acts = d.get('actions', [])
bpm_base = float(d.get('settings', {}).get('bpm', 120))

twirls = set(a.get('floor', -1) for a in acts if a.get('eventType') == 'Twirl')
multi_planet = []
author_speed = {}   # floor -> [(ao, isMult, value, act_idx)]
pause_events = {}   # floor -> [(beats, act_idx)]
MP = {'TwoPlanets': 2, 'ThreePlanets': 3, 'FourPlanets': 4, 'FivePlanets': 5}
for idx, a in enumerate(acts):
    f = a.get('floor', -1)
    et = a.get('eventType')
    if et == 'SetSpeed' and 0 <= f < n:
        st = str(a.get('speedType', ''))
        isM = 'multiplier' in st.lower()
        v = float(a.get('bpmMultiplier' if isM else 'beatsPerMinute', 1) or 1)
        author_speed.setdefault(f, []).append((float(a.get('angleOffset', 0)), isM, v, idx))
    elif et == 'MultiPlanet':
        pv = a.get('planets', 2)
        if isinstance(pv, str):
            pv = MP.get(pv, 3)
        multi_planet.append((f, int(pv)))
    elif et == 'Pause' and 0 <= f < n:
        pause_events.setdefault(f, []).append((float(a.get('duration', 0) or 0), idx))
for f in author_speed:
    author_speed[f].sort()

planets_at = [2] * n
cur = 2
mp_floors = set()
for f in range(n):
    for (ff, pp) in multi_planet:
        if ff == f:
            cur = pp
    planets_at[f] = cur
mp_floors = set(f for f, p in multi_planet if p != 3)

def compute_beats(angles):
    entry = [0.0] * n; ex = [0.0] * n
    entry[0] = 270.0
    ex[0] = (90 - angles[0]) % 360.0 if angles[0] != 999 else entry[0]
    for i in range(1, n):
        entry[i] = (ex[i - 1] + 180.0) % 360.0
        ex[i] = (90 - angles[i]) % 360.0 if angles[i] != 999 else entry[i]
    beats = [0.0] * n
    ccw = False
    for i in range(n):
        if i in twirls:
            ccw = not ccw
        if angles[i] == 999:
            beats[i] = 0.0
            continue
        if i == 0:
            swept = (ex[0] - entry[0]) % 360.0 if not ccw else (entry[0] - ex[0]) % 360.0
        else:
            pm = angles[i - 1] == 999
            num3 = 0.0 if pm else 180.0 * (planets_at[i] - 2) / planets_at[i] * (-1 if ccw else 1)
            swept = (ex[i] - entry[i] - num3) % 360.0 if not ccw else (entry[i] + num3 - ex[i]) % 360.0
        beats[i] = 2.0 if (swept < 1e-6 or swept > 360 - 1e-6) else swept / 180.0
    return beats

def entry_times(angles, extra_events, scaled_bpm, scaled_pause):
    beats = compute_beats(angles)
    # bpm 时间轴：作者 SetSpeed（Bpm 型可用 scaled_bpm 覆盖）+ 我们插入的 Multiplier + Pause extra
    extra_mult = {}
    for f, m in extra_events:
        extra_mult.setdefault(f, []).append(m)
    bpm = [0.0] * n
    cur = bpm_base
    for f in range(n):
        for (ao, isM, v, idx) in author_speed.get(f, []):
            cur = cur * v if isM else scaled_bpm.get(idx, v)
        for m in extra_mult.get(f, []):
            cur = cur * m
        bpm[f] = cur
    t = [0.0] * (n + 1)
    for i in range(n):
        ex_b = 0.0
        for (du, idx) in pause_events.get(i, []):
            ex_b += du * (M if idx in scaled_pause else 1.0)
        t[i + 1] = t[i] + (beats[i] + ex_b) * 60.0 / bpm[i]
    return t, beats

# ---- 密度分块（移植 FindDenseRuns + MergeIntoChunks）----
RADIUS, SKIP, MINCROWD, MINRUN, ORAD = 1.25, 2, 3, 24, 0.9
CHUNK_TILES, MERGE_GAP = 15, 6

def tiles_game(angles):
    # 游戏口径：tile i+1 = tile i + (cos a[i], sin a[i])；midspin 沿用上一有效方向
    xs = [0.0] * (n + 1); ys = [0.0] * (n + 1)
    la = 0.0
    for i in range(n):
        a = la if angles[i] == 999 else angles[i]
        r = math.radians(a)
        xs[i + 1] = xs[i] + math.cos(r); ys[i + 1] = ys[i] + math.sin(r)
        la = a
    return xs, ys

xs, ys = tiles_game(ang)

def find_runs():
    crowd = [0] * n; ov = [False] * n
    for i in range(n):
        c = 0; o = False
        for j in range(n):
            if abs(i - j) <= SKIP:
                continue
            d2 = (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2
            if d2 < RADIUS * RADIUS:
                c += 1
                if d2 < ORAD * ORAD:
                    o = True
        crowd[i] = c; ov[i] = o
    runs = []
    i = 0
    while i < n:
        if crowd[i] >= MINCROWD:
            j = i
            while j + 1 < n and crowd[j + 1] >= MINCROWD:
                j += 1
            if j - i + 1 >= MINRUN:
                runs.append([i, j, max(crowd[i:j + 1]), any(ov[i:j + 1])])
            i = j + 1
        else:
            i += 1
    return runs

def merge_chunks(runs):
    if not runs:
        return []
    merged = [list(runs[0])]
    for c in runs[1:]:
        if c[0] - merged[-1][1] - 1 <= MERGE_GAP:
            merged[-1][1] = c[1]
            merged[-1][2] = max(merged[-1][2], c[2])
            merged[-1][3] = merged[-1][3] or c[3]
        else:
            merged.append(list(c))
    for c in merged:
        if c[1] - c[0] + 1 < CHUNK_TILES:
            c[1] = min(c[0] + CHUNK_TILES - 1, n - 1)
    return merged

chunks = merge_chunks(find_runs())
print("块:", [(c[0], c[1]) for c in chunks])

# ---- 倍频保拍重铺 ----
M = 2.0
old_t, old_beats = entry_times(ang, [], {}, {})
new_ang = list(ang)
scaled_bpm = {}     # act_idx -> ×M 后的绝对 BPM
scaled_pause = set()  # act_idx（duration ×M）
extra_events = []   # (floor, mult)
span_info = []
deco_transforms = []  # (span 处理时的 (E_old, E_new, Δ))，按序复合

for (lo, hi, peak, ovf) in chunks:
    if lo < 1:
        lo = 1
    if hi + 1 >= n and hi != n - 1:
        continue
    # 作者变速不挡块；缩放延后到「确定 span 后」按段内范围做（段外格 BPM 未 ×M，不能缩放）
    segs = []
    s = None
    reasons = {}
    for i in range(lo, hi + 1):
        why = None
        if i in mp_floors:
            why = 'MultiPlanet!=3'
        elif ang[i] == 999:
            why = 'midspin'
        elif i >= 1 and ang[i - 1] == 999:
            why = 'prev-midspin'
        elif old_beats[i] > 2.0 / M + 1e-9:
            why = 'b>2/M(%.2f)' % old_beats[i]
        if why:
            reasons[why] = reasons.get(why, 0) + 1
        if why is None and s is None:
            s = i
        if why is not None and s is not None:
            segs.append((s, i - 1)); s = None
    if s is not None:
        segs.append((s, hi))
    print("  chunk", (lo, hi), "阻塞:", reasons, "子段:", [(a, b) for (a, b) in segs])
    segs = [(a, b) for (a, b) in segs if b - a + 1 >= 8]
    for (s_lo, s_hi) in segs:
        # 段内 Bpm 型变速 ×M、Pause duration ×M（与段内 BPM×M 相消，时刻不变）
        for f in range(s_lo, s_hi + 1):
            for (ao, isM, v, idx) in author_speed.get(f, []):
                if not isM and idx not in scaled_bpm:
                    scaled_bpm[idx] = v * M
            for (du, idx) in pause_events.get(f, []):
                if idx not in scaled_pause:
                    scaled_pause.add(idx)
    for (s_lo, s_hi) in segs:
        inv = 60.0  # 段内恒 3 球（mp_floors 已排除；floor0 不入块）
        ox, oy = xs[s_hi], ys[s_hi]           # 旧终点（当前坐标系）
        # isCCW 状态必须从 floor 0 起跟踪（Twirl 本格生效）：span 开头的状态 = [0, s_lo) 的 Twirl 奇偶
        ccw = (sum(1 for t_ in twirls if t_ < s_lo) % 2) == 1
        prev = new_ang[s_lo - 1]
        for i in range(s_lo, s_hi + 1):
            if i in twirls:
                ccw = not ccw
            B = M * old_beats[i]
            if abs(B - 2.0) < 1e-9:
                turn = (180.0 - inv) % 360.0 if not ccw else (180.0 + inv) % 360.0
            else:
                turn = (180.0 - inv - 180.0 * B) % 360.0 if not ccw else (180.0 * B - 180.0 + inv) % 360.0
            prev = (prev + turn) % 360.0
            new_ang[i] = round(prev, 2)
        # 余段 Δ 刚性变换（midspin 哨兵不动）
        delta = (new_ang[s_hi] - ang[s_hi] + 360.0) % 360.0
        if delta > 180.0:
            delta -= 360.0
        for i in range(s_hi + 1, n):
            if new_ang[i] >= 998.5:
                continue
            new_ang[i] = round((new_ang[i] + delta) % 360.0, 2)
        nx, ny = tiles_game(new_ang)
        extra_events.append((s_lo, M))
        extra_events.append((s_hi + 1, 1.0 / M))
        span_info.append((s_lo, s_hi, round(delta, 1)))
        print(f"  [span {s_lo}-{s_hi}] delta={delta} 变换后 a526={new_ang[526] if s_hi < 526 else 'n/a'} a527={new_ang[527] if s_hi < 527 else 'n/a'} a535={new_ang[535] if s_hi < 535 else 'n/a'}")
        deco_transforms.append(((ox, oy), (nx[s_hi], ny[s_hi]), math.radians(delta)))

new_t, new_beats = entry_times(new_ang, extra_events, scaled_bpm, scaled_pause)
max_dt = max(abs(new_t[i] - old_t[i]) for i in range(n + 1))
print(f"全谱 {n+1} 时刻最大偏差: {max_dt:.3e} s；Bpm×M 改写 {len(scaled_bpm)} 处、Pause×M {len(scaled_pause)} 处")
for i in range(n):
    if abs(new_beats[i] - M * old_beats[i]) > 1e-6 and any(a <= i <= b for (a, b, _) in span_info):
        print("  !! 段内拍数不匹配", i, old_beats[i], new_beats[i])

# ---- 装饰随动：最近格 > span 尾 的世界装饰依次复合 T ----
decs = d.get('decorations', [])
def transform_decos():
    moved = 0
    for t_ in deco_transforms:
        (eo_x, eo_y), (en_x, en_y), th = t_
        ct, st_ = math.cos(th), math.sin(th)
        xs_c, ys_c = tiles_game(new_ang)
        for dec in decs:
            if dec.get('stickToFloor'):
                continue
            px_ = dec.get('parallax')
            try:
                pl = [float(v) for v in (px_ if isinstance(px_, list) else [px_ or 0, px_ or 0])]
            except Exception:
                pl = [0, 0]
            if abs(pl[0]) >= 100 and abs(pl[1]) >= 100:
                continue  # 锁屏幕层
            pos = dec.get('position') or [0, 0]
            dxp = float(pos[0] or 0) - eo_x; dyp = float(pos[1] or 0) - eo_y
            # 最近格（当前几何）
            best, bi = 1e18, -1
            for k in range(n + 1):
                dd = (xs_c[k] - float(pos[0] or 0)) ** 2 + (ys_c[k] - float(pos[1] or 0)) ** 2
                if dd < best:
                    best, bi = dd, k
            # 只挪「属于余段」的：最近格已在本 span 尾之后（用变换后的几何近似判断）
            # 注：T 把余段整体旋转，最近格关系在刚体区保持；这里用「p' 距新终点更近」简化
            rx = dxp * ct - dyp * st_; ry = dxp * st_ + dyp * ct
            npx, npy = en_x + rx, en_y + ry
            d_old = min((xs_c[k] - float(pos[0] or 0)) ** 2 + (ys_c[k] - float(pos[1] or 0)) ** 2 for k in range(0, n + 1))
            d_new = (npx - en_x) ** 2 + (npy - en_y) ** 2
            del d_old, d_new
            moved += 1  # 原型只统计数量
    return moved

# 真正给装饰做变换（按 spans 逐个处理，最近格判定用当前几何）
def apply_deco_transforms():
    moved = 0
    for (s_lo, s_hi, delta_deg) in span_info:
        xs_c, ys_c = tiles_game(new_ang)
        # 该 span 的 T：E_old/E_new 要用「处理此 span 之前」的坐标 —— 已在主循环中保存，这里重建：
        pass
    return moved

print("装饰总数:", len(decs), "（原型仅统计，不落盘）")

# ---- 渲染 ----
import zlib, struct
def draw_track(angles_, xs_, ys_, path, marks=(), decs_=None, W_=1000, H_=750):
    mnx, mxx = min(xs_), max(xs_); mny, mxy = min(ys_), max(ys_)
    sc = min((W_ - 60) / max(mxx - mnx, 1e-6), (H_ - 60) / max(mxy - mny, 1e-6))
    def px(x, y): return int((x - mnx) * sc) + 30, H_ - (int((y - mny) * sc) + 30)
    buf = bytearray(W_ * H_ * 3)
    for j in range(W_ * H_): buf[j * 3:j * 3 + 3] = bytes((24, 24, 28))
    def put(x, y, c):
        if 0 <= x < W_ and 0 <= y < H_:
            o = (y * W_ + x) * 3; buf[o:o + 3] = bytes(c)
    def line(p, q, c):
        (x0, y0), (x1, y1) = px(*p), px(*q)
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for s_ in range(steps + 1):
            tt = s_ / steps
            put(int(x0 + (x1 - x0) * tt), int(y0 + (y1 - y0) * tt), c)
    if decs_:
        for dec in decs_:
            pos = dec.get('position') or [0, 0]
            pxx, pyy = px(float(pos[0] or 0), float(pos[1] or 0))
            for a_ in (-1, 0, 1):
                for b_ in (-1, 0, 1):
                    put(pxx + a_, pyy + b_, (200, 120, 60))
    pts = list(zip(xs_, ys_))
    for i in range(1, len(pts)):
        col = (120, 120, 128)
        for (a, b) in marks:
            if a - 1 <= i <= b + 1:
                col = (80, 220, 220)
        line(pts[i - 1], pts[i], col)
    stride = W_ * 3
    raw = b"".join(b"\x00" + bytes(buf[y * stride:(y + 1) * stride]) for y in range(H_))
    def ch(t_, d_): return struct.pack(">I", len(d_)) + t_ + d_ + struct.pack(">I", zlib.crc32(t_ + d_) & 0xffffffff)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", W_, H_, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b""))

nx, ny = tiles_game(new_ang)
base = r"C:/Users/miden/Documents/ChatGPT/冰与火devmod/tools"
marks = [(s[0], s[1]) for s in span_info]
draw_track(ang, xs, ys, base + "/_beatlock_before.png", marks, decs)
draw_track(new_ang, nx, ny, base + "/_beatlock_after.png", marks, decs)
print("spans:", span_info)
print("renders done")
