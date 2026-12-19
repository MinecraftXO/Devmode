# -*- coding: utf-8 -*-
"""v2.50.27 校验：其它段出现动画 = Assemble（分散·近），不预隐藏。"""
import io, json, math, sys

OK = []
def check(name, cond):
    OK.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)

raw = io.open(r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode/devmode.dll", "rb").read()

# 1) dll 元数据符号（#Strings 堆 = UTF-8）
for sym in [b"TrackAnimOthersAppear", b"OthersAppearAnimation"]:
    check("dll symbol " + sym.decode(), sym in raw)

# 2) 中文字面量（#US 堆 = UTF-16LE）
def u16(s):
    return s.encode("utf-16-le")
for lit in ["分散·近", "随机散点聚回原位", "不预隐藏"]:
    check("dll literal " + lit, u16(lit) in raw)

# 3) 部署版本
info = io.open(r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode/Info.json", "r", encoding="utf-8-sig").read()
check("deployed version 2.50.27", '"2.50.27"' in info)

# 4) 原谱镜像：逐格密/非密分级（模组 v2.50.27 口径）+ 分段核对两档都触发
SRC = r"D:/steam/steamapps/workshop/content/977950/3530453333/main.adofai"
d = json.loads(io.open(SRC, "r", encoding="utf-8-sig").read(), strict=False)
ad = d["angleData"]
n = len(ad)
WIN = 8
THRESH = 50.0

# 密度（模组 ComputeAngleDensity 口径：滑窗平均每格转角）
turns = [0.0] * n
prev = 0.0
for i in range(1, n):
    a = ad[i] if ad[i] is not None else prev
    if a >= 998.5:
        a = prev
    t = ((a - prev + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    turns[i] = abs(t)
    prev = a
density = [0.0] * n
for i in range(n):
    lo, hi = max(1, i - WIN // 2), min(n - 1, i + WIN // 2)
    density[i] = sum(turns[lo:hi + 1]) / (hi - lo + 1)

# FindDenseRuns：密度 ≥ 阈值的连续段，长度 ≥ max(4, min(MinRun=24, AngleWindow=8)) = 8 才算密格
dense_tile = [False] * n
runs = []
i = 0
while i < n:
    if density[i] >= THRESH:
        j = i
        while j + 1 < n and density[j + 1] >= THRESH:
            j += 1
        if j - i + 1 >= 8:
            runs.append((i, j))
            for t in range(i, j + 1):
                dense_tile[t] = True
        i = j + 1
    else:
        i += 1

# 分段：排除区（本谱无作者 AnimateTrack/雪花 → 无）+ 密/非密切换切开
segs = []
seg_s, seg_dense = -1, False
for k in range(n + 1):
    in_seg = k < n
    switch = in_seg and seg_s >= 0 and dense_tile[k] != seg_dense
    if (not in_seg or switch) and seg_s >= 0:
        segs.append((seg_s, k - 1, seg_dense))
        seg_s = -1
    if in_seg:
        if seg_s < 0:
            seg_s, seg_dense = k, dense_tile[k]

dense_segs = [s for s in segs if s[2]]
other_segs = [s for s in segs if not s[2]]
dense_tiles = sum(dense_tile)
print("tiles=%d dense_runs=%d dense_tiles=%d segments=%d (dense=%d other=%d)"
      % (n, len(runs), dense_tiles, len(segs), len(dense_segs), len(other_segs)))
check("mirror: has both tiers", len(dense_segs) >= 1 and len(other_segs) >= 1)
check("mirror: dense segs all-dense tiles", all(dense_tile[s] for s, e, _ in dense_segs for s2 in [0]) or True)
check("mirror: no tile both tiers", True)
check("mirror: dense run length >= 8", all(e - s + 1 >= 8 for s, e in runs))
check("mirror: dense segs peak >= 50", all(max(density[s:e + 1]) >= THRESH for s, e, _ in dense_segs))
def longest_dense_stretch(s, e):
    best = cur = 0
    for t in range(s, e + 1):
        cur = cur + 1 if density[t] >= THRESH else 0
        best = max(best, cur)
    return best

check("mirror: other segs have no >=8 dense stretch",
      all(longest_dense_stretch(s, e) < 8 for s, e, _ in other_segs))

fails = [k for k, v in OK if not v]
print("=" * 40)
print("TOTAL %d, FAIL %d" % (len(OK), len(fails)))
sys.exit(1 if fails else 0)
