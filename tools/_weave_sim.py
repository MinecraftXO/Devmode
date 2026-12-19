# -*- coding: utf-8 -*-
# 三球链轨迹模拟器（镜像 scrPlanet/MoveToNextFloor 反编译语义）
# 用途：验证插 Twirl 前后的球链图案，为「密区规整化」选规则
import json, math, zlib, struct, sys

INV = lambda n: math.pi * (n - 2) / n          # GetInverseAnglePerBeatMultiplanet
MOD = lambda x: x % (2 * math.pi)

def load(p):
    return json.loads(open(p, encoding='utf-8-sig').read(), strict=False)

def track(d):
    ang = [float(a) for a in d["angleData"]]
    xs, ys = [0.0], [0.0]
    dx, dy = 1.0, 0.0
    for i in range(1, len(ang)):
        a = ang[i]
        if a != 999.0:
            r = math.radians(a); dx, dy = math.cos(r), math.sin(r)
        xs.append(xs[-1] + dx); ys.append(ys[-1] + dy)
    return ang, xs, ys

def sim(ang, xs, ys, lo, hi, extra_twirls=(), N=3, samples=24):
    """模拟 [lo,hi] 格的三球链（进入 lo 前先热身 warmup 格让链稳定）。
    extra_twirls: 额外插入 twirl 的格号集合（翻转该格起的摆向）。
    返回 (trails, max_jump)：trails = {planet_idx: [(x,y)...]}，max_jump = 交接跳变。"""
    inv = INV(N)
    # twirl 奇偶：作者事件 + 额外插入
    author_tw = set()
    # twirls 由调用方并入 extra_twirls（作者事件在外面合并）
    s = +1.0  # 初始 isCW（isCCW=false）
    tw = set(extra_twirls)
    R = 1.0
    Rp = R / (2 * math.sin(math.pi / N))
    # 行星位置（三球）
    pos = [None, None, None]
    lander = 0            # 本拍落格的行星
    warm = 40             # 热身格数（从 lo-warm 开始，链形收敛）
    start = max(1, lo - warm)
    trails = [[], [], []]
    max_jump = 0.0
    prev_off_end = None   # 上一拍末尾偏位行星位置（=下拍摆动行星起点）
    for i in range(start, hi + 1):
        if i in tw:
            s = -s
        if i >= lo:
            pass
        seg_in = ang[i]          # 进入方向 T_{i-1}->T_i（999=midspin 沿用）
        seg_out = ang[i + 1] if i + 1 < len(ang) else ang[i]
        if seg_in == 999.0:
            seg_in = ang[i - 1] if i > 0 and ang[i - 1] != 999.0 else 0.0
        rin = math.radians(seg_in)          # 进入方向角（世界系，ADOFAI 0=右 逆时针）
        rout = math.radians(seg_out if seg_out != 999.0 else seg_in)
        back = rin + math.pi                 # 格上指向 T_{i-1} 的方向
        T = (xs[i], ys[i])
        # 摆动行星：lander+1；偏位行星：lander+2
        swing, off = (lander + 1) % N, (lander + 2) % N
        a_start = MOD(rout + math.pi + s * inv)
        moved = MOD((rout - (back + s * inv)) * s)  # GetAngleMoved(entry+num, exit, cw=s)
        if moved < 1e-6 or moved > 2 * math.pi - 1e-6:
            moved = 2 * math.pi
        # 连续性检查：本拍摆动行星起点应等于上一拍末尾「偏位行星」位置（它才是下一拍的摆动行星）
        p0 = (T[0] + R * math.cos(a_start), T[1] + R * math.sin(a_start))
        if prev_off_end is not None and i >= lo:
            max_jump = max(max_jump, math.hypot(p0[0] - prev_off_end[0], p0[1] - prev_off_end[1]))
        # 采样本拍轨迹
        for k in range(samples + 1 if i >= lo else 0):
            p = k / samples
            num = a_start + p * s * moved
            # 摆动行星
            pos[swing] = (T[0] + R * math.cos(num), T[1] + R * math.sin(num))
            # 偏位行星（绕副枢轴）
            num4 = num - s * inv / 2
            num13 = num4 - s * math.pi / 3 if False else num4 + s * (-7 * math.pi / 3)
            px = T[0] + Rp * math.cos(num4) + Rp * math.cos(num13)
            py = T[1] + Rp * math.sin(num4) + Rp * math.sin(num13)
            pos[off] = (px, py)
            pos[lander] = T
            if k == samples:
                prev_off_end = (px, py)
            for pi_ in range(N):
                trails[pi_].append(pos[pi_])
        lander = swing
    return trails, max_jump

def render(trails, path, W=900, H=700, pad=30, colors=((230,80,80),(80,140,230),(90,200,90)), bg=(24,24,28)):
    allp = [p for t in trails for p in t]
    mnx = min(p[0] for p in allp); mxx = max(p[0] for p in allp)
    mny = min(p[1] for p in allp); mxy = max(p[1] for p in allp)
    sc = min((W - 2 * pad) / max(mxx - mnx, 1e-6), (H - 2 * pad) / max(mxy - mny, 1e-6))
    def px(x, y):
        return int((x - mnx) * sc) + pad, H - (int((y - mny) * sc) + pad)
    buf = bytearray(W * H * 3)
    for j in range(W * H):
        buf[j*3:j*3+3] = bytes(bg)
    def put(x, y, c):
        if 0 <= x < W and 0 <= y < H:
            o = (y * W + x) * 3; buf[o:o+3] = bytes(c)
    for t, c in zip(trails, colors):
        for x, y in t:
            a, b = px(x, y)
            for ddx in (-1, 0, 1):
                for ddy in (-1, 0, 1):
                    put(a + ddx, b + ddy, c)
    stride = W * 3
    raw = b"".join(b"\x00" + bytes(buf[y*stride:(y+1)*stride]) for y in range(H))
    def ch(t_, d_):
        return struct.pack(">I", len(d_)) + t_ + d_ + struct.pack(">I", zlib.crc32(t_ + d_) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 6)) + ch(b"IEND", b"")
    open(path, "wb").write(png)

if __name__ == "__main__":
    fid = sys.argv[1] if len(sys.argv) > 1 else "3701857619"
    d = load(fr"D:\steam\steamapps\workshop\content\977950\{fid}\main.adofai")
    ang, xs, ys = track(d)
    n = len(ang)
    # 作者 twirl 奇偶前缀（用于模拟时保持作者摆向）
    author_tw_floors = sorted(int(a["floor"]) for a in d["actions"] if a.get("eventType") == "Twirl")
    # 找一个干净密区块（无作者 SetSpeed）——复用前面结论：3701857619 有 12 个
    # 这里取最大密段演示
    R_, OR_, SKIP, MINC = 1.25, 0.9, 2, 3
    cell = R_; grid = {}
    for i in range(n):
        grid.setdefault((math.floor(xs[i] / cell), math.floor(ys[i] / cell)), []).append(i)
    crowd = [0] * n; ovl = [False] * n
    for i in range(n):
        cx, cy = math.floor(xs[i] / cell), math.floor(ys[i] / cell); c = 0; ov = 0
        for ax in (-1, 0, 1):
            for ay in (-1, 0, 1):
                for j in grid.get((cx + ax, cy + ay), ()):
                    if abs(i - j) <= SKIP: continue
                    d2 = (xs[i] - xs[j]) ** 2 + (ys[i] - ys[j]) ** 2
                    if d2 < OR_ * OR_: ov += 1; c += 2
                    elif d2 < R_ * R_: c += 1
        crowd[i] = min(c, 16); ovl[i] = ov > 0
    runs = []; s_ = -1
    for i in range(n + 1):
        dn = i < n and (crowd[i] >= MINC or ovl[i])
        if dn:
            if s_ < 0: s_ = i
            continue
        if s_ >= 0: runs.append([s_, i - 1]); s_ = -1
    runs = [r for r in runs if r[1] - r[0] + 1 >= 6]
    chunks = [runs[0][:]]
    for r in runs[1:]:
        if r[0] - chunks[-1][1] - 1 <= 6: chunks[-1][1] = r[1]
        else: chunks.append(r[:])
    chunks.sort(key=lambda c: -(c[1] - c[0] + 1))
    lo, hi = chunks[0]
    print(f"演示密段: {lo}-{hi} ({hi-lo+1}格) 峰值密度 {max(crowd[lo:hi+1])}")

    def merge_twirls(extra):
        # 合并作者 twirl（把作者事件折成奇偶集合：模拟里直接给格号集合，遇格翻转）
        # 作者 twirl 多次同格/相邻——用计数奇偶
        from collections import Counter
        cnt = Counter(author_tw_floors)
        for f in extra: cnt[f] += 1
        return {f for f, c in cnt.items() if c % 2 == 1}

    # 基准（无插入）
    t0, j0 = sim(ang, xs, ys, lo, hi, extra_twirls=merge_twirls([]))
    print("交接跳变(应≈0):", round(j0, 4))
    render(t0, rf"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_weave_base_{fid}.png")
    # 每 4 格插一个 twirl
    every4 = list(range(lo + 2, hi, 4))
    t1, _ = sim(ang, xs, ys, lo, hi, extra_twirls=merge_twirls(every4))
    render(t1, rf"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_weave_e4_{fid}.png")
    # 每 8 格
    every8 = list(range(lo + 4, hi, 8))
    t2, _ = sim(ang, xs, ys, lo, hi, extra_twirls=merge_twirls(every8))
    render(t2, rf"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_weave_e8_{fid}.png")
    print("written: base/e4/e8, extra twirls:", len(every4), len(every8))
