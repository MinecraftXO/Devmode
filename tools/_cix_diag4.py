# -*- coding: utf-8 -*-
"""换算是否引入轨道自重叠 / 转角口径 / 时间口径。只读。"""
import json, os, math, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"
SRC2 = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
ROOT = os.path.join(GAME, "CI-X")

def load(p): return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))

def tiles(angles):
    """游戏 InstantiateFloatFloors 口径：pos += (sin(90-a), cos(90-a))"""
    x = y = 0.0; out = [(0.0, 0.0)]
    for a in angles:
        th = math.radians(90.0 - float(a)); x += math.sin(th); y += math.cos(th); out.append((x, y))
    return out

def overlaps(pts, tol=1e-3):
    seen = {}; exact = 0; near = 0
    for i, p in enumerate(pts):
        k = (round(p[0] / tol), round(p[1] / tol))
        if k in seen: exact += 1
        else:
            for q in (k[0] - 1, k[0], k[0] + 1):
                for r in (k[1] - 1, k[1], k[1] + 1):
                    if (q, r) in seen and (q, r) != k: near += 1; break
                else: continue
                break
        seen.setdefault(k, i)
    return exact, near

def swept_seq(angles, p):
    """每格实际旋转量(度)：mod(a_prev - a_cur - 180 - 180(p-2)/p, 360)"""
    inv = 180.0 * (p - 2) / p
    out = []
    for i in range(1, len(angles)):
        d = (float(angles[i - 1]) - float(angles[i])) % 360.0
        out.append((d - 180.0 - inv) % 360.0)
    return out

def turn_hist(angles):
    c = collections.Counter()
    for i in range(1, len(angles)):
        d = (float(angles[i - 1]) - float(angles[i])) % 360.0
        c[d] += 1
    return c

def head(t): print("\n" + "=" * 74); print(t); print("=" * 74)

s = load(SRC2); p = load(PROD); r = load(ROOT)

head("1) 轨道自重叠（游戏口径建格）")
for tag, d in (("两球源谱", s), ("三球成品", p), ("根目录CI-X(三球)", r)):
    pts = tiles(d["angleData"])
    ex, ne = overlaps(pts)
    xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
    print(f"  {tag:16} 完全重合格={ex:4}  近距缠绕={ne:4}  足迹={max(xs)-min(xs):7.2f} x {max(ys)-min(ys):7.2f}")

head("2) 每格旋转量：成品是否 = 源谱 × 2/3")
sw2 = swept_seq(s["angleData"], 2); sw3 = swept_seq(p["angleData"], 3)
n = min(len(sw2), len(sw3)); bad = 0; worst = 0.0
for i in range(n):
    want = sw2[i] * 2.0 / 3.0; got = sw3[i]
    dif = abs(want - got)
    dif = min(dif, 360 - dif)
    if dif > 0.01: bad += 1; worst = max(worst, dif)
print(f"  逐格比对 {n} 格：不符 {bad} 格，最大偏差 {worst:.4f}°")
print("  源谱总拍 = Σsw2/180 =", round(sum(sw2) / 180, 3))
print("  成品总拍 = Σsw3/180 =", round(sum(sw3) / 180, 3))

head("3) 转角直方图（Δ = a_prev - a_cur, mod 360）")
print("  两球源谱:", dict(sorted(turn_hist(s["angleData"]).items())))
print("  三球成品:", dict(sorted(turn_hist(p["angleData"]).items())))

head("4) 若不改 angleData、直接改成 3 球会怎样")
pts_id = tiles(s["angleData"]); ex, ne = overlaps(pts_id)
xs = [q[0] for q in pts_id]; ys = [q[1] for q in pts_id]
print(f"  保持源谱 angleData + 3 球：完全重合格={ex} 足迹={max(xs)-min(xs):.2f} x {max(ys)-min(ys):.2f}")
sw3_id = swept_seq(s["angleData"], 3)
tot2 = sum(sw2) / 180; tot3 = sum(sw3_id) / 180
print(f"  总拍：2 球 {tot2:.3f} → 同角度 3 球 {tot3:.3f}（比值 {tot3/tot2:.4f}）")
print("  逐格秒数比（BPM×2/3 时）：")
cnt = collections.Counter()
for i in range(min(len(sw2), len(sw3_id))):
    ratio = (sw3_id[i] / 180.0 * 1.5) / (sw2[i] / 180.0) if sw2[i] else 1.0
    cnt[round(ratio, 3)] += 1
print("   ", dict(sorted(cnt.items())[:12]), " ... 共", len(cnt), "种")

head("5) 关键：源谱每格旋转量的分布（是否 90° 族）")
cnt = collections.Counter(round(x, 2) for x in sw2)
print("  ", dict(sorted(cnt.items())))
