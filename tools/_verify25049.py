# -*- coding: utf-8 -*-
"""v2.50.49 校验：位置轨道增量修复。"""
import hashlib, os, glob, json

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

check("built==deployed SHA256", sha(dep) == sha(built))
check("无 UMM 缓存残留", not glob.glob(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\*.cache"))

info = open(os.path.join(os.path.dirname(dep), "Info.json"), encoding="utf-8").read()
check("部署 Info.json=2.50.49", '"Version": "2.50.49"' in info)
local_info = open(os.path.join(root, "Info.json"), encoding="utf-8").read()
check("本地 Info.json=2.50.49", '"Version": "2.50.49"' in local_info)

data = open(dep, 'rb').read()
for n in ["positionOffset", "stickToFloors", "位置轨道无法还原", "relativeTo"]:
    check("#US " + n, n.encode('utf-16-le') in data)

# 源码确认增量语义（不是绝对值）
src = open(os.path.join(root, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("源码含增量注释", "vector2 += positionOffset" in src)
check("源码写 delta", "Vector2 delta = posWorld - posState;" in src)

zips = [p for p in os.listdir(os.path.join(root, "dist")) if p.startswith("devmode-2.50.49-")]
check("发布包存在: " + (zips[0] if zips else "无"), bool(zips))

print("\n%d 项全 PASS" % (11 - len(fails)) if not fails else "\nFAIL: %s" % fails)
raise SystemExit(1 if fails else 0)
