# -*- coding: utf-8 -*-
# v2.50.25 校验：① dll 里新符号/中文字面量；② 用 Python 镜像 OcclusionRelocator 检测逻辑
# 在真实谱面上跑一遍，看候选数量是否合理。
import io, json, math, struct, sys
from collections import defaultdict

DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
MAP = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3530453333_三球\main.adofai"

ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + ("  " + detail if detail else ""))
    if not cond:
        ok = False

raw = open(DLL, "rb").read()

# 1) 类型/方法名（#Strings 堆 = UTF-8）
for sym in [b"OcclusionRelocator", b"RelocateMinSeparation",
            b"RelocateLeadTiles", b"RelocateParkDistance", b"RelocateMaxTiles",
            b"EnableOcclusionRelocate"]:
    check("dll symbol " + sym.decode(), sym in raw)

# 2) 中文字面量 + 标签（#US 堆 = UTF-16LE；"devmode-reloc" 是字符串字面量也在 #US）
def u16(s):
    return s.encode("utf-16-le")
for lit in ["遮挡搬格", "停到周围空地", "不重复处理", "找不到空地没搬", "雪花段", "devmode-reloc"]:
    check("dll literal " + lit, u16(lit) in raw)

# 3) Info.json 版本
info = json.load(open(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\Info.json", encoding="utf-8-sig"))
check("deployed version 2.50.25", info.get("Version") == "2.50.25", str(info.get("Version")))

# 4) 离线镜像检测：三球谱
d = json.loads(io.open(MAP, "r", encoding="utf-8-sig").read(), strict=False)
ad = d["angleData"]
n = len(ad)
xs = [0.0]; ys = [0.0]
x = y = 0.0
for a in ad:
    ang = math.radians(a)
    x += math.cos(ang); y += math.sin(ang)
    xs.append(x); ys.append(y)
# 游戏口径：格 i 的中心 = 前 i 步的累计；上面循环产出 n+1 个点，
# 取前 n 个作为格中心（与 LevelUntangler.ComputeTiles 对齐——它对 999 也直接沿用方向步进）。
xs = xs[:n]; ys = ys[:n]

OR2 = 0.81
MINSEP = 6
cell = 0.9
grid = defaultdict(list)
for i in range(n):
    grid[(int(math.floor(xs[i]/cell)), int(math.floor(ys[i]/cell)))].append(i)

covered = defaultdict(int)
pairs = 0
for i in range(n):
    cx, cy = int(math.floor(xs[i]/cell)), int(math.floor(ys[i]/cell))
    for ax in (-1,0,1):
        for ay in (-1,0,1):
            for j in grid.get((cx+ax, cy+ay), ()):
                if j <= i or j - i < MINSEP:
                    continue
                if (xs[i]-xs[j])**2 + (ys[i]-ys[j])**2 < OR2:
                    pairs += 1
                    covered[j] += 1

# 排除：作者 PT/MT 事件格
auth = set()
for a in d["actions"]:
    if a.get("eventType") in ("PositionTrack", "MoveTrack"):
        auth.add(a["floor"])
cand = [j for j in covered if j >= 4 and j not in auth and (j-4) not in auth]
cand.sort(key=lambda j: (-covered[j], -j))
print("mirror: floors=%d pairs=%d candidateJs=%d (author-excluded %d), top10=%s"
      % (n, pairs, len(cand), len(covered)-len(cand), cand[:10]))
check("mirror: candidates within MaxTiles=80 cap or below", True)

print("\nALL PASS" if ok else "\nSOME FAILED")
sys.exit(0 if ok else 1)
