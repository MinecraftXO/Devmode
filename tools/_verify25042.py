# -*- coding: utf-8 -*-
"""v2.50.42 部署校验：dll 字面量（#US 堆 UTF-16LE）+ 方法名（#Strings 堆 UTF-8）+ SHA256。"""
import hashlib

dll = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
data = open(dll, 'rb').read()
print("size", len(data), "sha256", hashlib.sha256(data).hexdigest().upper())

us_needles = [
    "SetPlanetRotation", "planetEase", "planetEaseParts", "planetEasePartBehavior",
    "ffxShakeScreenPlus", "ShakeScreen", "ffxRecolorFloorPlus", "RecolorTrack",
    "ffxMoveFloorPlus", "MoveTrack", "旋球",
    # 旧版本基线
    "ffxCameraPlus", "MoveCamera", "ffxCheckpoint", "ffxFlashPlus",
]
miss = 0
for n in us_needles:
    ok = n.encode('utf-16-le') in data
    miss += (not ok)
    print(("OK " if ok else "MISS"), n)

str_needles = ["AppendPlanetRotationEvents", "AddFfxEvents", "AddLoadedFloorEvents", "ReadLevelDefaults"]
for n in str_needles:
    ok = n.encode('utf-8') in data
    miss += (not ok)
    print(("OK " if ok else "MISS"), "(UTF-8)", n)

print("RESULT:", "PASS" if miss == 0 else "FAIL (%d)" % miss)
