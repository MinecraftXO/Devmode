# -*- coding: utf-8 -*-
"""
_ahead_probe.py —— 复现 ApplyEventsToFloors 的「动画状态机」，算出换算件里
每一格最终拿到的 TrackAnimationType；判定「远处的格为什么还看得见」。

依据（反编译 Assembly-CSharp.decompiled.cs）：
  22346  TrackAnimationType animationType = levelData.trackAnimation;   ← 循环外初值
  22641  animationType = (TrackAnimationType)item5["trackAnimation"];   ← 逐格被 AnimateTrack 覆盖
  22680  ffxChangeTrack orAddComponent = floor4.GetOrAddComponent<ffxChangeTrack>();  ← 每格都有
  22691  orAddComponent.animationType = animationType;                  ← 取「处理完本格事件后」的状态
  67366  if (animationType != TrackAnimationType.None) AddComponent<ffxFloorAppearPlus>()
  69539  Fade  -> FloorSetup 里 floor.TweenOpacity(0f, 0f)   ⇒ 立刻隐藏 ✅
  69519  Assemble -> FloorSetup 里只有位移/旋转，不改 opacity ⇒ 仍然可见 ❌（散乱方块）
"""
import json, sys, collections, io

PATH = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3656028222_三球\main.adofai"

with io.open(PATH, encoding="utf-8") as f:
    lv = json.load(f)

angle = lv.get("angleData") or []
nfloors = len(angle)
events = lv.get("actions") or []
print("格数 angleData =", nfloors, " 事件数 actions =", len(events))

# 关卡默认
def lv_field(k, default=None):
    s = lv.get("settings") or {}
    return s.get(k, default)

print("settings.trackAnimation       =", lv_field("trackAnimation"))
print("settings.trackDisappearAnimation =", lv_field("trackDisappearAnimation"))
print("settings.trackBeatsAhead      =", lv_field("trackBeatsAhead"))

# --- 复现状态机 -----------------------------------------------------------
# 事件按 floor 分组，组内保持原顺序（游戏里 array[floor] 是按 events 顺序 push）
by_floor = collections.defaultdict(list)
for i, e in enumerate(events):
    fl = e.get("floor")
    if isinstance(fl, int):
        by_floor[fl].append((i, e))

state = lv_field("trackAnimation") or "None"   # 循环外初值
beats_ahead = lv_field("trackBeatsAhead")

eff = [None] * (nfloors + 1)     # 每格生效的 animationType（floor 索引 0..nfloors）
ahead_eff = [None] * (nfloors + 1)
at_event = {}                    # floor -> (state, beatsAhead) 该格被 AnimateTrack 覆盖后的状态
last_at_floor = None

for fl in range(0, nfloors + 1):
    for (idx, e) in by_floor.get(fl, []):
        if e.get("eventType") == "AnimateTrack":
            state = e.get("trackAnimation", "None")
            beats_ahead = e.get("beatsAhead")
            last_at_floor = fl
            at_event[fl] = (state, beats_ahead)
    eff[fl] = state
    ahead_eff[fl] = beats_ahead

# --- 统计 -----------------------------------------------------------------
cnt = collections.Counter(eff[:nfloors])
print("\n=== 每格最终动画类型（前 %d 格） ===" % nfloors)
for k, v in cnt.most_common():
    print("  %-14s %5d 格 (%.1f%%)" % (k, v, 100.0 * v / nfloors))

# AnimateTrack 事件分布
at = [(i, e) for i, e in enumerate(events) if e.get("eventType") == "AnimateTrack"]
print("\nAnimateTrack 事件 %d 条，落点前 20 个 floor：" % len(at))
print("  ", [e["floor"] for _, e in at[:20]])
print("  最后 10 个 floor：", [e["floor"] for _, e in at[-10:]])
gaps = []
prev = None
for _, e in at:
    f = e["floor"]
    if prev is not None:
        gaps.append(f - prev)
    prev = f
if gaps:
    gaps_s = sorted(gaps)
    print("  相邻 AnimateTrack 间距：min %d / 中位 %d / max %d" % (gaps_s[0], gaps_s[len(gaps_s)//2], gaps_s[-1]))

# None 段（完全没有任何 appear 效果的格）
none_runs = []
cur = None
for fl in range(0, nfloors + 1):
    if eff[fl] in (None, "None"):
        if cur is None:
            cur = [fl, fl]
        else:
            cur[1] = fl
    else:
        if cur is not None:
            none_runs.append(tuple(cur)); cur = None
if cur is not None:
    none_runs.append(tuple(cur))
print("\n=== 「无出现动画」连续段（这些格一定可见） ===")
print("  共 %d 段，合计 %d 格" % (len(none_runs), sum(b - a + 1 for a, b in none_runs)))
for a, b in none_runs[:40]:
    print("    floor %4d .. %4d  (%d 格)" % (a, b, b - a + 1))

# --- 开局几何：球在 0 格时，前 300 格哪些可见 --------------------------------
import math
def step(x, y, deg, seq):
    # seq 奇偶决定是直线还是斜线（ADOFAI 规则）；这里只做近似——用相邻格差值算距离
    pass

# 用「格心距离」近似：ADOFAI 中每格中心距相邻格 1 格（直线）或 sqrt(0.5^2+0.5^2)≈0.707（斜线）
# 更直接：按角度累加理论坐标
pos = [(0.0, 0.0)]
x, y = 0.0, 0.0
prev_ang = float(angle[0]) if angle else 0.0
# angleData[i] = 从第 i 格到第 i+1 格的绝对方向角
for i in range(min(nfloors - 1, 400)):
    a = float(angle[i])
    rad = math.radians(-a + 90.0)
    # ADOFAI: 角度 0 = 向上；实际换算用 cos/sin，正负不影响距离
    x += math.cos(math.radians(a))
    y += math.sin(math.radians(a))
    pos.append((x, y))

# 统计「离球（格0）距离 > 12 格」的可见格
VIS = lambda fl: eff[fl] in (None, "None", "Assemble", "Assemble_Far", "Grow", "Grow_Spin", "Extend", "Drop", "Rise")
for lim in (8, 10, 12, 15, 20):
    far = [fl for fl in range(1, min(nfloors, 600))
           if math.hypot(pos[fl][0]-pos[0][0], pos[fl][1]-pos[0][1]) > lim and eff[fl] not in ("Fade",)]
    print("离格0直线距离 > %2d 格、且**不是 Fade**（⇒ 可见）的格：%d 个，最靠前：%s"
          % (lim, len(far), far[:12]))
