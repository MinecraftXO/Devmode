# -*- coding: utf-8 -*-
"""v2.50.50 校验：轨道颜色（ColorTrack）还原。"""
import hashlib, os, glob

def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest().upper()[:16]

root = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
dep = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
built = os.path.join(root, "bin", "Release", "devmode.dll")

fails = []

def check(name, ok):
    print(("PASS " if ok else "FAIL "), name)
    if not ok:
        fails.append(name)

def warn(name, ok):
    print(("PASS " if ok else "WARN "), name)

check("built==deployed SHA256", sha(dep) == sha(built))
warn("无 UMM 缓存残留", not glob.glob(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\*.cache"))

for p in (os.path.join(os.path.dirname(dep), "Info.json"), os.path.join(root, "Info.json")):
    info = open(p, encoding="utf-8").read()
    check("Info.json=2.50.50 (" + ("部署" if "steam" in p else "本地") + ")", '"Version": "2.50.50"' in info)

data = open(dep, 'rb').read()
for n in ["trackColorType", "secondaryTrackColor", "startOfColorChange", "trackColorPulse",
          "trackStyle", "trackPulseLength", "trackColorAnimDuration", "轨道颜色", "ColorTrack"]:
    check("#US " + n, n.encode('utf-16-le') in data)
for n in ["AppendTrackColorEvents", "ColorSample", "ColorDiffers"]:
    check("#Strings " + n, n.encode('utf-8') in data)

src = open(os.path.join(root, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("源码含锚点语义注释", "tempStartOfColorChange = floor4.seqID" in src)
check("源码 trackColorType 搭配 startOfColorChange:true", '",\\"startOfColorChange\\":true"' in src.replace('\\"', '"') or ',\\"startOfColorChange\\":true' in src)

zips = [p for p in os.listdir(os.path.join(root, "dist")) if p.startswith("devmode-2.50.50-")]
check("发布包存在: " + (zips[0] if zips else "无"), bool(zips))

print("\nFAIL: %s" % fails if fails else "\n全部 PASS")
raise SystemExit(1 if fails else 0)
