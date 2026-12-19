# -*- coding: utf-8 -*-
"""量化 angleOffset 未缩放造成的时间漂移；并检查装饰是否也带该字段。只读。"""
import json, os, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
SRC2 = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"

def load(p): return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))
s = load(SRC2); p = load(PROD)

print("=== 1) 装饰里是否带时间量字段 ===")
keys = collections.Counter()
for d in s["decorations"]: keys.update(d.keys())
for k in sorted(keys):
    if any(x in k.lower() for x in ("angleoffset", "duration", "beats", "delay", "interval")):
        print(f"  装饰字段 {k} 出现 {keys[k]} 次")
print("  装饰键总数:", len(keys))
print("  含 angleOffset 的装饰:", sum(1 for d in s['decorations'] if 'angleOffset' in d))

print("\n=== 2) 事件里 angleOffset 的分布 ===")
ao = [a.get("angleOffset") for a in s["actions"] if a.get("angleOffset") is not None]
print("  带 angleOffset 的事件:", len(ao), "/", len(s["actions"]))
nz = [x for x in ao if abs(float(x)) > 1e-6]
print("  非零:", len(nz))
c = collections.Counter(float(x) for x in nz)
print("  取值 top12:", c.most_common(12))
print("  |angleOffset| 最大值:", max(abs(float(x)) for x in nz))

print("\n=== 3) 按游戏口径算「真实秒数偏移」：delta_t = angleOffset/180 * (60/BPM) ===")
# 用源谱 floor1 的 SetSpeed(Multiplier 0.6667) 之外的局部 BPM 粗略化：直接比较两种情况的秒数
# 源谱: 秒/拍 = 60/BPM_src ; 成品: BPM = BPM_src * 2/3 -> 秒/拍 = 60/(BPM_src*2/3) = 1.5 * 60/BPM_src
BPM_SRC = 90.0
spb_src = 60.0 / BPM_SRC
spb_prod = 60.0 / (BPM_SRC * 2.0 / 3.0)
worst = []
for i, a in enumerate(s["actions"]):
    v = a.get("angleOffset")
    if v is None or abs(float(v)) < 1e-6: continue
    t_src = abs(float(v)) / 180.0 * spb_src
    t_prod_now = abs(float(v)) / 180.0 * spb_prod          # 现状：不缩放
    t_prod_fix = abs(float(v)) * (2.0 / 3.0) / 180.0 * spb_prod  # 修后
    worst.append((abs(t_prod_now - t_src), t_src, t_prod_now, t_prod_fix, a.get("eventType"), a.get("floor"), float(v)))
worst.sort(reverse=True)
print(f"  BPM_src={BPM_SRC}  秒/拍 src={spb_src:.4f} prod={spb_prod:.4f}")
print(f"  受影响事件 {len(worst)} 个；漂移最大 5 例（漂移s, 应有s, 现状s, 修后s, 类型, floor, angleOffset）：")
for w in worst[:5]:
    print(f"    {w[0]:6.3f}  {w[1]:7.3f}  {w[2]:7.3f}  {w[3]:7.3f}  {w[4]:18} {w[5]:5} {w[6]}")
tot = sum(w[0] for w in worst)
print(f"  漂移总量 {tot:.1f} 秒，平均 {tot/len(worst):.3f} 秒")
big = [w for w in worst if w[0] > 0.3]
print(f"  漂移 > 0.3 秒的事件: {len(big)} 个")

print("\n=== 4) 换算后 angleOffset 是否越过该格的旋转量（游戏会判「不可编辑」→ 定时错乱）===")
def swept_deg(angles, pcount):
    inv = 180.0 * (pcount - 2) / pcount
    out = []
    for i in range(1, len(angles)):
        d = (float(angles[i-1]) - float(angles[i])) % 360.0
        out.append((d - 180.0 - inv) % 360.0)
    return out
sw2 = swept_deg(s["angleData"], 2); sw3 = swept_deg(p["angleData"], 3)
lim3 = {i+1: (360.0 if x <= 1e-6 else x) for i, x in enumerate(sw3)}
over = 0; over_ex = []
for a in p["actions"]:
    v = a.get("angleOffset")
    if v is None or abs(float(v)) < 1e-6: continue
    f = a.get("floor")
    lim = lim3.get(f, 360.0)
    if float(v) > lim + 1e-6:
        over += 1
        if len(over_ex) < 6: over_ex.append((f, float(v), round(lim, 2), a.get("eventType")))
print(f"  成品里 angleOffset > 该格旋转量 的事件: {over} 个 / 共 {len(nz)} 个非零")
print("  例（floor, angleOffset, 该格旋转量, 类型）:", over_ex)
# 修后
over_fix = 0
for a in p["actions"]:
    v = a.get("angleOffset")
    if v is None or abs(float(v)) < 1e-6: continue
    f = a.get("floor"); lim = lim3.get(f, 360.0)
    if abs(float(v)) * 2.0 / 3.0 > lim + 1e-6: over_fix += 1
print(f"  若乘 2/3 后越界的：{over_fix} 个")
