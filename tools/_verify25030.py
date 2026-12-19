# -*- coding: utf-8 -*-
"""v2.50.30 校验：搬格偏移修复 + 镜头排除 + Assemble 回退 Fade"""
import io, os, sys, json

OK, BAD = [], []
def check(name, cond, detail=""):
    (OK if cond else BAD).append(name + (" " + detail if detail and not cond else ""))

GAME = r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode"
PROJ = r"C:/Users/miden/Documents/ChatGPT/冰与火devmod"

# 1) 部署版本
info = io.open(os.path.join(GAME, "Info.json"), "r", encoding="utf-8-sig").read()
check("deployed version 2.50.30", '"2.50.30"' in info)

raw = open(os.path.join(GAME, "devmode.dll"), "rb").read()
def u16(s): return s.encode("utf-16-le")
def u8(s): return s.encode("utf-8")

# 2) dll 符号（#Strings 堆 = UTF-8）：修复相关的新符号
for sym in [b"RelocatedFloors", b"floorIndexField", b"TrackAnimOthersAppearMigrated"]:
    check("dll symbol " + sym.decode(), sym in raw)

# 3) dll 中文字面量（#US 堆 = UTF-16LE；注释不进 dll，只查运行时字符串）
for lit in ["搬回原位落球", "改回淡入", "找不到空地没搬"]:
    check("dll literal " + lit, u16(lit) in raw)

# 4) 历史搬格 bug 证据（旧成品里的巨偏移，修复后重换算应消失）
old = json.loads(io.open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/3530453333_三球/main.adofai", "r", encoding="utf-8-sig").read(), strict=False)
bad_pt = [a for a in old["actions"] if a["eventType"] == "PositionTrack" and a.get("positionOffset")
          and (abs(a["positionOffset"][0]) > 10 or abs(a["positionOffset"][1]) > 10)]
check("old artifact still has buggy offsets (expected, will fix on reconvert)", len(bad_pt) > 0)

# 5) 源码静态断言：BuildPositionTrack 的调用参数是相对偏移（dx,dy 而非 px,py 世界坐标）
src = io.open(os.path.join(PROJ, "src/OcclusionRelocator.cs"), "r", encoding="utf-8").read()
check("relocator: delta computed", "double dx = px - xs[j];" in src and "double dy = py - ys[j];" in src)
check("relocator: PT uses delta", "BuildPositionTrack(j, dx, dy)" in src)
check("relocator: MT uses delta", "BuildMoveBack(j - lead, j, lead, dx, dy)" in src)
check("relocator: floors registered", "RelocatedFloors.Add(j)" in src)
check("relocator: reset on run", "RelocatedFloors.Clear()" in src)

mfs = io.open(os.path.join(PROJ, "src/CameraTrackMoveFollow.cs"), "r", encoding="utf-8").read()
check("camera follow: excludes reloc floors", "OcclusionRelocator.RelocatedFloors.Contains" in mfs)
check("camera follow: flatten hierarchy index", "FlattenHierarchy" in mfs)

st = io.open(os.path.join(PROJ, "src/Settings.cs"), "r", encoding="utf-8").read()
check("settings: others appear default Fade", 'public string TrackAnimOthersAppear = "Fade";' in st)
check("settings: migration flag present", "TrackAnimOthersAppearMigrated;" in st)

mn = io.open(os.path.join(PROJ, "src/Main.cs"), "r", encoding="utf-8").read()
check("main: migration block present", "TrackAnimOthersAppear == \"Assemble\"" in mn)

# 6) 产物
z = os.path.join(PROJ, "dist", "devmode-2.50.30-reloc-fix.zip")
check("artifact zip exists", os.path.exists(z))
if os.path.exists(z):
    check("artifact size sane", os.path.getsize(z) > 150000, str(os.path.getsize(z)) + " B")

print("PASS %d / FAIL %d" % (len(OK), len(BAD)))
for b in BAD:
    print("FAIL:", b)
sys.exit(1 if BAD else 0)
