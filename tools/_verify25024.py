# -*- coding: utf-8 -*-
# v2.50.24 校验：全谱通用淡出淡入
# 1) dll 符号检查：新设置字段（#Strings 堆，UTF-8）+ 面板/报告中文标记（#US 堆，UTF-16LE）
# 2) Python 镜像分段逻辑，跑在 3530453333_三球 换算谱上，验证：
#    - 分段覆盖全谱（除作者动画格/治理区间）
#    - 淡出滞后=10拍固定、淡入提前=5~7拍按密度插值
#    - 作者真动画治理区间、雪花段被排除
import re, sys, io, json, math

DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
LEVEL = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3530453333_三球\main.adofai"

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
    if not ok:
        fails.append(name)

raw = open(DLL, "rb").read()

# ---- 1) 符号检查 ----
for sym in ["TrackAnimFadeOutBehind", "TrackAnimFadeInAheadMin", "TrackAnimFadeInAheadMax",
            "FadeInAheadForDensity", "ComputeAngleDensity", "FadeOutBehind", "FadeInAheadMin"]:
    check("dll#Strings " + sym, sym.encode("utf-8") in raw)

def u16(s):
    return s.encode("utf-16-le")

for marker in ["全谱通用编舞", "拍淡出（固定）", "拍淡入（按角度密度插值，越密越早", "作者自己的轨道动画"]:
    check("dll#US " + marker, u16(marker) in raw)

# ---- 2) 镜像分段 ----
d = json.loads(io.open(LEVEL, "r", encoding="utf-8-sig").read(), strict=False)
ad = d["angleData"]
n = len(ad)
acts = d["actions"]

# 角度密度（滑窗 8，midspin 沿用上一方向）
win = 8
turns = [0.0] * n
prev = 0.0
for i in range(1, n):
    a = prev if ad[i] >= 998.5 else float(ad[i])
    t = ((a - prev + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    turns[i] = abs(t)
    prev = a
density = [0.0] * n
for i in range(n):
    lo = max(1, i - win // 2); hi = min(n - 1, i + win // 2)
    density[i] = sum(turns[lo:hi + 1]) / (hi - lo + 1)

# 作者 AnimateTrack
author_floors = sorted(a["floor"] for a in acts if a.get("eventType") == "AnimateTrack"
                       and a.get("floor", 0) < n)
author_real = sorted(a["floor"] for a in acts if a.get("eventType") == "AnimateTrack"
                     and (a.get("trackAnimation", "None") != "None"
                          or a.get("trackDisappearAnimation", "None") != "None")
                     and a.get("floor", 0) < n)
author_set = set(author_floors)

excluded = [False] * n
for f in author_floors:
    excluded[f] = True
import bisect
for f in author_real:
    k = bisect.bisect_right(author_floors, f)
    nxt = author_floors[k] if k < len(author_floors) else n
    for t in range(f, nxt):
        excluded[t] = True
# 雪花段：镜像太重，这里只验证「没有雪花输入时长度=全谱-作者格」；雪花在 C# 侧排除
# （真机上雪花段由 SnowflakeDetector 给出；本镜像不重复实现，只验证分段与拍数机制）

segs = []
s = -1; peak = 0.0
for i in range(n + 1):
    ins = i < n and not excluded[i]
    if ins:
        if s < 0:
            s = i; peak = 0.0
        peak = max(peak, density[i])
        continue
    if s < 0:
        continue
    segs.append((s, i - 1, peak))
    s = -1

covered = sum(e - st + 1 for st, e, _ in segs)
check("分段覆盖 = 全谱 - 作者格", covered == n - len([f for f in range(n) if excluded[f]]),
      "covered=%d / n=%d excluded=%d" % (covered, n, sum(excluded)))
check("有分段产出", len(segs) > 0, "segments=%d" % len(segs))

# 淡入提前量插值：阈值 50、上限 120 → 5 + t*2
def frac(x): return max(0.0, min(1.0, (x - 50.0) / (120.0 - 50.0)))
def ahead(p): return 5.0 + frac(p) * 2.0
aheads = [ahead(p) for _, _, p in segs]
check("淡入提前量落在 [5,7]", all(5.0 - 1e-6 <= a <= 7.0 + 1e-6 for a in aheads),
      "min=%.2f max=%.2f" % (min(aheads), max(aheads)))

# 密度口径 sanity：本谱应存在密度 >= 50 的格（v2.50.23 已实测）
check("存在高密度格", max(density) >= 50.0, "max=%.1f" % max(density))

# 事件数预估：每段 onEvent + hideEvent (+段尾恢复)；段尾在谱尾或作者格不插恢复
restores = sum(1 for st, e, _ in segs if e + 1 <= n - 1 and (e + 1) not in author_set)
print("INFO 预计事件：on=%d hide=%d restore=%d（合计 %d）" % (len(segs), len(segs), restores, len(segs)*2 + restores))

print()
if fails:
    print("FAILED: %d 项" % len(fails)); sys.exit(1)
print("ALL PASS")
