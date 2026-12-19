# -*- coding: utf-8 -*-
# 密区重铺合成器 v2：三段圆弧，末方向约束消元后做 2D 阻尼牛顿，
# 多起点 + 绕数（额外整圈）搜索；模板拆分若干种。
import json, math, sys
sys.path.insert(0, r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools")
from _weave_sim import load, track

def forward(splits, t, start, d_in):
    x, y = start; d = d_in
    for seg in range(3):
        for _ in range(splits[seg]):
            d += t[seg]
            x += math.cos(d); y += math.sin(d)
    return x, y, d

def solve_split(splits, start, d_in, target_pos, ddir_target, iters=80):
    """ddir_target: 末方向 - 初方向（已含绕数）。解 (t1,t2)，t3 由方向约束给出。"""
    m1, m2, m3 = splits
    def resid(t1, t2):
        t3 = (ddir_target - t1 * m1 - t2 * m2) / m3
        x, y, d = forward(splits, (t1, t2, t3), start, d_in)
        return (x - target_pos[0], y - target_pos[1]), t3
    best = None
    for t1_0 in (-0.5, 0.5, 0.25, -0.25, 0.05, -0.05):
        for t2_0 in (0.5, -0.5, 0.25, -0.25):
            t1, t2 = t1_0, t2_0
            lam = 1.0
            for _ in range(iters):
                (rx, ry), t3 = resid(t1, t2)
                r2 = rx * rx + ry * ry
                if best is None or r2 < best[0]:
                    best = (r2, t1, t2, t3)
                if r2 < 1e-12:
                    return best
                # 数值雅可比
                eps = 1e-6
                (rx1, ry1), _ = resid(t1 + eps, t2)
                (rx2, ry2), _ = resid(t1, t2 + eps)
                j11, j21 = (rx1 - rx) / eps, (ry1 - ry) / eps
                j12, j22 = (rx2 - rx) / eps, (ry2 - ry) / eps
                det = j11 * j22 - j12 * j21
                if abs(det) < 1e-14:
                    t1 += 0.1; t2 -= 0.1; continue
                dx = (-rx * j22 + ry * j12) / det
                dy = (-ry * j11 + rx * j21) / det
                # 阻尼：残差变大就减步
                ok = False
                for _s in range(8):
                    n1, n2 = t1 + lam * dx, t2 + lam * dy
                    (nx, ny), _ = resid(n1, n2)
                    if nx * nx + ny * ny < r2:
                        t1, t2 = n1, n2; ok = True; break
                    lam *= 0.5
                if not ok:
                    t1 += 0.07; t2 -= 0.07
            return best
    return best

def regularize_chunk(ang, xs, ys, lo, hi, max_theta=math.radians(70)):
    K = hi - lo + 1
    if K < 8:
        return False, None, "too short"
    start = (xs[lo - 1], ys[lo - 1])
    d_in = math.radians(ang[lo])
    target_pos = (xs[hi], ys[hi])
    d_out = math.radians(ang[hi])
    base_ddir = math.atan2(math.sin(d_out - d_in), math.cos(d_out - d_in))
    # 拆分模板
    tmpl = []
    a = K // 3
    tmpl += [(a, a, K - 2*a), (K//2, K//4, K - K//2 - K//4), (K//4, K//2, K - K//4 - K//2),
             (K//4, K//4, K - K//2), (2, K-4, 2), (K-4, 2, 2), (2, 2, K-4),
             (K//3, 2*K//3 - K//6, K//6)]
    tmpl = [s for s in tmpl if all(v >= 2 for v in s) and sum(s) == K]
    best = None
    for w in (0, 1, -1, 2, -2):
        ddir = base_ddir + w * 2 * math.pi
        if abs(ddir) > K * max_theta:
            continue
        for splits in tmpl:
            r = solve_split(splits, start, d_in, target_pos, ddir)
            if r is None: continue
            r2, t1, t2, t3 = r
            if r2 > 1e-10: continue
            th = max(abs(t1) * 1, abs(t2), abs(t3))  # 每格转角即 t 值
            if th > max_theta: continue
            if best is None or th < best[0]:
                best = (th, (t1, t2, t3), splits)
    if best is None:
        return False, None, "no fit"
    th, t, splits = best
    angles = []
    d = d_in
    for seg in range(3):
        for _ in range(splits[seg]):
            d += t[seg]
            angles.append(d)
    return True, angles, (splits, [round(math.degrees(x), 1) for x in t])

if __name__ == "__main__":
    fid = sys.argv[1] if len(sys.argv) > 1 else "3701857619"
    d = load(fr"D:\steam\steamapps\workshop\content\977950\{fid}\main.adofai")
    ang, xs, ys = track(d)
    n = len(ang)
    R_, OR_, SKIP, MINC = 1.25, 0.9, 2, 3
    cell = R_; grid = {}
    for i in range(n):
        grid.setdefault((math.floor(xs[i] / cell), math.floor(ys[i] / cell)), []).append(i)
    crowd = [0]*n; ovl=[False]*n
    for i in range(n):
        cx, cy = math.floor(xs[i]/cell), math.floor(ys[i]/cell); c=0; ov=0
        for ax in (-1,0,1):
            for ay in (-1,0,1):
                for j in grid.get((cx+ax,cy+ay),()):
                    if abs(i-j)<=SKIP: continue
                    d2=(xs[i]-xs[j])**2+(ys[i]-ys[j])**2
                    if d2<OR_*OR_: ov+=1;c+=2
                    elif d2<R_*R_: c+=1
        crowd[i]=min(c,16); ovl[i]=ov>0
    runs=[]; s_=-1
    for i in range(n+1):
        dn=i<n and (crowd[i]>=MINC or ovl[i])
        if dn:
            if s_<0: s_=i
            continue
        if s_>=0: runs.append([s_,i-1]); s_=-1
    runs=[r for r in runs if r[1]-r[0]+1>=6]
    chunks=[runs[0][:]]
    for r in runs[1:]:
        if r[0]-chunks[-1][1]-1<=6: chunks[-1][1]=r[1]
        else: chunks.append(r[:])
    chunks=[c for c in chunks if c[1]-c[0]+1>=15]
    new_ang = ang[:]
    ok_n=0; fail=[]
    import time
    t0=time.time()
    for lo,hi in chunks:
        if any(ang[j]==999.0 for j in range(lo,hi+1)):
            fail.append((lo,hi,"midspin")); continue
        ok, na, info = regularize_chunk(ang, xs, ys, lo, hi)
        if ok:
            for j in range(lo, hi+1):
                new_ang[j] = math.degrees(na[j-lo]) % 360
            ok_n+=1
            print(f"重铺 {lo}-{hi} ({hi-lo+1}格): 拆分{info[0]} 每格转角{info[1]}")
        else:
            fail.append((lo,hi,info))
    print("成功:",ok_n,"/",len(chunks)," 失败:",fail," 耗时",round(time.time()-t0,1),"s")
    # 衔接校验 + 渲染
    xs2, ys2 = [0.0],[0.0]
    dx,dy=1.0,0.0
    for i in range(1,n):
        a=new_ang[i]
        if a!=999.0:
            r=math.radians(a); dx,dy=math.cos(r),math.sin(r)
        xs2.append(xs2[-1]+dx); ys2.append(ys2[-1]+dy)
    rewritten=[c for c in chunks if not any(ang[j]==999.0 for j in range(c[0],c[1]+1)) and c[1]-c[0]+1>=8]
    if rewritten:
        lo,hi=max(rewritten,key=lambda c:c[1]-c[0])
        err_out = max(math.hypot(xs2[i]-xs[i], ys2[i]-ys[i]) for i in range(hi+1,n)) if hi+1<n else 0
        err_in = max(math.hypot(xs2[i]-xs[i], ys2[i]-ys[i]) for i in range(0,lo))
        print("重铺区外漂移: 前",round(err_in,9)," 后",round(err_out,9))
    import zlib, struct
    def draw_track(angl, xs_, ys_, path, mark=None, W_=900, H_=700):
        mnx,mxx=min(xs_),max(xs_); mny,mxy=min(ys_),max(ys_)
        sc=min((W_-60)/max(mxx-mnx,1e-6),(H_-60)/max(mxy-mny,1e-6))
        def px(x,y): return int((x-mnx)*sc)+30, H_-(int((y-mny)*sc)+30)
        buf=bytearray(W_*H_*3)
        for j in range(W_*H_): buf[j*3:j*3+3]=bytes((24,24,28))
        def put(x,y,c):
            if 0<=x<W_ and 0<=y<H_:
                o=(y*W_+x)*3; buf[o:o+3]=bytes(c)
        def line(p,q,c):
            (x0,y0),(x1,y1)=px(*p),px(*q)
            steps=max(abs(x1-x0),abs(y1-y0),1)
            for s_ in range(steps+1):
                tt=s_/steps
                put(int(x0+(x1-x0)*tt),int(y0+(y1-y0)*tt),c)
        pts=list(zip(xs_,ys_))
        for i in range(1,len(pts)):
            if mark and mark[0]<=i<=mark[1]:
                line(pts[i-1],pts[i],(80,220,220))
            else:
                line(pts[i-1],pts[i],(120,120,128))
        stride=W_*3
        raw=b"".join(b"\x00"+bytes(buf[y*stride:(y+1)*stride]) for y in range(H_))
        def ch(t_,d_): return struct.pack(">I",len(d_))+t_+d_+struct.pack(">I",zlib.crc32(t_+d_)&0xffffffff)
        open(path,"wb").write(b"\x89PNG\r\n\x1a\n"+ch(b"IHDR",struct.pack(">IIBBBBB",W_,H_,8,2,0,0,0))+ch(b"IDAT",zlib.compress(raw,6))+ch(b"IEND",b""))
    lo,hi=max(chunks,key=lambda c:c[1]-c[0])
    draw_track(ang,xs,ys,rf"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_retrack_before_{fid}.png",mark=(lo,hi))
    draw_track(new_ang,xs2,ys2,rf"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_retrack_after_{fid}.png",mark=(lo,hi))
    print("renders done")
