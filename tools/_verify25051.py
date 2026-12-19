# -*- coding: utf-8 -*-
"""v2.50.51 校验：歌曲偏移（offset）反推。"""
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
warn("无 UMM 缓存残留（游戏运行中会有，关游戏后补删）",
     not glob.glob(r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\*.cache"))

for p in (os.path.join(os.path.dirname(dep), "Info.json"), os.path.join(root, "Info.json")):
    info = open(p, encoding="utf-8").read()
    check("Info.json=2.50.51 (" + ("部署" if "steam" in p else "本地") + ")", '"Version": "2.50.51"' in info)

data = open(dep, 'rb').read()
check("#Strings TryReadSongOffsetBeats", b"TryReadSongOffsetBeats" in data)
check("#Strings entryTime", b"entryTime" in data)
check("#US 歌曲偏移", "歌曲偏移".encode('utf-16-le') in data)
check("#US offset", "offset".encode('utf-16-le') in data)

src = open(os.path.join(root, "src", "GameBindings.cs"), encoding="utf-8").read()
check("GameBindings 写 offset", 'SetLevelEventValue(songSettings, "offset", offsetBeats)' in src)
check("GameBindings 日志含 entryTime", "floor0.entryTime=" in src)

src2 = open(os.path.join(root, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("反推公式 entryTime × bpm / 60", "bestEntry * bpm / 60.0" in src2)

zips = [p for p in os.listdir(os.path.join(root, "dist")) if p.startswith("devmode-2.50.51-")]
check("发布包存在: " + (zips[0] if zips else "无"), bool(zips))

print("\nFAIL: %s" % fails if fails else "\n全部 PASS")
raise SystemExit(1 if fails else 0)
