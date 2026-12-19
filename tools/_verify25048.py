# -*- coding: utf-8 -*-
# v2.50.48 校验：轨道动画（AnimateTrack）还原
import hashlib, os, glob, sys

def sha16(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest().upper()[:16]

dep = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
built = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\bin\Release\devmode.dll"
fails = []

if sha16(dep) != sha16(built):
    fails.append("built/deployed SHA256 不一致: %s vs %s" % (sha16(dep), sha16(built)))

data = open(dep, 'rb').read()

US_NEEDLES = [
    "AnimateTrack", "trackAnimation", "trackDisappearAnimation", "beatsAhead", "beatsBehind",
    "ffxFloorAppearPlus", "ffxFloorDisappearPlus", "animType", "tilesAhead", "tilesBehind",
    "轨道动画", "出现组件", "消失组件", "初值 出现=",
]
for n in US_NEEDLES:
    if n.encode('utf-16-le') not in data:
        fails.append("#US MISS: " + n)

STR_NEEDLES = ["AppendAnimateTrackEvents", "CollectAnimComponents"]
for n in STR_NEEDLES:
    if n.encode('utf-8') not in data:
        fails.append("#Strings MISS: " + n)

info = open(os.path.join(os.path.dirname(dep), "Info.json"), encoding='utf-8').read()
if '"Version": "2.50.48"' not in info:
    fails.append("部署 Info.json 不是 2.50.48")

caches = glob.glob(os.path.join(os.path.dirname(dep), "*.cache"))
if caches:
    fails.append("UMM 缓存残留: " + ", ".join(caches))

if fails:
    print("FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("ALL PASS: deployed==built SHA256", sha16(dep), "| #US", len(US_NEEDLES), "条 + #Strings", len(STR_NEEDLES), "条全命中 | Info.json=2.50.48 | 无缓存残留")
