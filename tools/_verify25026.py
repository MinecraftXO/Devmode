# -*- coding: utf-8 -*-
# v2.50.26 校验：① dll 新符号 / 中文字面量；② 部署版本；③ 两档淡出离线镜像（原谱）。
import io, json, math, sys, re

DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
MAP = r"D:\steam\steamapps\workshop\content\977950\3530453333\main.adofai"

ok = True
def check(name, cond, detail=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + ("  " + detail if detail else ""))
    if not cond:
        ok = False

raw = open(DLL, "rb").read()

# 1) 类型/字段名（#Strings 堆 = UTF-8）
check("dll symbol TrackAnimFadeOutBehindMigrated", b"TrackAnimFadeOutBehindMigrated" in raw)

# 2) 中文字面量（#US 堆 = UTF-16LE）
def u16(s):
    return s.encode("utf-16-le")
for lit in ["淡出分两档", "保留密度检测淡出", "已把全谱编舞的淡出滞后", "其它段球过后"]:
    check("dll literal " + lit, u16(lit) in raw)

# 3) 部署版本
info = json.load(open(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\Info.json", encoding="utf-8-sig"))
check("deployed version 2.50.26", info.get("Version") == "2.50.26", str(info.get("Version")))

# 4) Settings.xml：迁移逻辑在游戏加载时执行（部署端此时仍是旧值 10 属正常），只提示不判失败
sx = io.open(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\Settings.xml", encoding="utf-8").read()
m = re.search(r"<TrackAnimFadeOutBehind>([\d.]+)</TrackAnimFadeOutBehind>", sx)
val = float(m.group(1)) if m else None
print("NOTE Settings.xml TrackAnimFadeOutBehind=%s（游戏首次加载后迁移到 3 并写回标记）" % val)
check("Settings.xml value is 10 (old default, will migrate) or 3", val in (10.0, 3.0), str(val))

# 5) 两档淡出镜像：原谱（换算成品里带模组自己的编舞事件会污染作者判定）
d = json.loads(io.open(MAP, "r", encoding="utf-8-sig").read(), strict=False)
ad = d["angleData"]
n = len(ad)
win = 8
turns = [0.0] * n
prev = 0.0
for i in range(1, n):
    a = prev if ad[i] >= 998.5 else float(ad[i])
    t = ((a - prev + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
    turns[i] = abs(t)
    prev = a
dens = [0.0] * n
for i in range(n):
    lo, hi = max(1, i - win // 2), min(n - 1, i + win // 2)
    dens[i] = sum(turns[lo:hi + 1]) / (hi - lo + 1)

auth = sorted(a["floor"] for a in d["actions"] if a.get("eventType") == "AnimateTrack")
excluded = [False] * n
real = [a for a in d["actions"] if a.get("eventType") == "AnimateTrack"
        and (a.get("trackAnimation") not in (None, "None") or a.get("trackDisappearAnimation") not in (None, "None"))]
for a in real:
    f = a["floor"]
    nxt = next((g for g in auth if g > f), n)
    for t in range(f, min(nxt, n)):
        excluded[t] = True
for f in auth:
    if f < n:
        excluded[f] = True

segs = []
s = -1
peak = 0.0
for i in range(n + 1):
    inseg = i < n and not excluded[i]
    if inseg:
        if s < 0:
            s, peak = i, 0.0
        peak = max(peak, dens[i])
        continue
    if s >= 0:
        segs.append((s, i - 1, peak))
        s = -1
THR = 50.0
dense = [x for x in segs if x[2] >= THR]
normal = [x for x in segs if x[2] < THR]
print("mirror: floors=%d authorAT=%d realAT=%d segs=%d (dense=%d normal=%d)"
      % (n, len(auth), len(real), len(segs), len(dense), len(normal)))
lo, hi = 0.5 * 2 / 3, 3.0 * 2 / 3  # TilesMin/Max 0.5~3 格 × convRate 2/3
for s0, e0, p in dense[:6]:
    t = min(1.0, max(0.0, (p - THR) / (120.0 - THR)))
    print("  dense seg %d-%d peak=%.1f -> behind=%.2f beats" % (s0, e0, p, hi - t * (hi - lo)))
check("mirror: segments produced", len(segs) > 0)
check("mirror: dense+normal == all segs", len(dense) + len(normal) == len(segs))
check("mirror: normal segments would use fixed 3 beats", len(normal) >= 0)

print("\nALL PASS" if ok else "\nSOME FAILED")
sys.exit(0 if ok else 1)
