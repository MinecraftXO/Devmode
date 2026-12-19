# -*- coding: utf-8 -*-
# v2.50.47 校验：DLC 事件全集（逐格序列化事件 + ffx 第四批 12 映射）
import hashlib, os, glob, sys

def sha16(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest().upper()[:16]

dep = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
built = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\bin\Release\devmode.dll"
fails = []

if sha16(dep) != sha16(built):
    fails.append("built/deployed SHA256 不一致")

data = open(dep, 'rb').read()

US_NEEDLES = [
    "Pause", "FreeRoam", "Multitap", "MultiPlanet", "Hold", "ScaleMargin", "ScaleRadius",
    "TileDimensions", "PositionTrack", "CustomBackground", "ScreenTile", "ScreenScroll",
    "KillPlayer", "ScalePlanets", "PlaySound", "SetHoldSound", "SetText", "SetDefaultText",
    "CallMethod", "AddComponent", "SetObject",
    "extraBeats", "freeroamSoundOnBeat", "freeroamSoundOffBeat", "tapsNeeded", "numPlanets",
    "holdLength", "holdDistance", "showHoldTiming", "marginScale", "radiusScale", "hideJudgment",
    "hideTileIcon", "lengthMult", "widthMult", "offsetPos", "startScale", "opacityVal",
    "rotationOffset", "stickToFloor", "angleCorrectionDir", "countdownTicks", "landingAnimation",
    "distanceMultiplier", "stickToFloors", "playAnimation", "failMessage", "targetPlanet",
    "holdMidSoundTimingRelativeTo", "holdSoundVolume", "decText", "levelTitleText", "congratsText",
    "perfectText", "defaultTextColor", "trackOpacity", "trackIconOutlines", "trackGlowColor",
    "*external",
]
for n in US_NEEDLES:
    if n.encode('utf-16-le') not in data:
        fails.append("#US MISS: " + n)

STR_NEEDLES = ["AppendPerFloorEvents", "FloorPerSample", "ReadTileSizeSafe", "EscapeJson", "JoinTags"]
for n in STR_NEEDLES:
    if n.encode('utf-8') not in data:
        fails.append("#Strings MISS: " + n)

info = open(os.path.join(os.path.dirname(dep), "Info.json"), encoding='utf-8').read()
if '"Version": "2.50.47"' not in info:
    fails.append("部署 Info.json 不是 2.50.47")

caches = glob.glob(os.path.join(os.path.dirname(dep), "*.cache"))
if caches:
    fails.append("UMM 缓存残留: " + ", ".join(caches))

if fails:
    print("FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("ALL PASS: deployed==built SHA256", sha16(dep), "| #US", len(US_NEEDLES), "条 + #Strings", len(STR_NEEDLES), "条全命中 | Info.json=2.50.47 | 无缓存残留")
