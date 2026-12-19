# -*- coding: utf-8 -*-
"""v2.50.45 校验：Twirl（isCCW 方向翻转）还原 + 部署一致性。"""
import hashlib, os, glob

BUILT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\bin\Release\devmode.dll"
DEP = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
INFO = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\Info.json"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"

def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest().upper()

fails = []

def check(name, ok):
    print(("PASS " if ok else "FAIL "), name)
    if not ok:
        fails.append(name)

check("built==deployed SHA256", sha(BUILT) == sha(DEP))
check("Info.json 2.50.45", '"Version": "2.50.45"' in open(INFO, encoding='utf-8').read())

data = open(DEP, 'rb').read()
# 反射字段名/日志字面量在 #US 堆（UTF-16LE）
for n in ["isCCW", "midSpin", "turnaround", "Twirl（方向翻转）", "SetPlanetRotation", "Twirl"]:
    check("#US 字面量 " + n, n.encode('utf-16-le') in data)
# 类型/方法名在 #Strings 堆（UTF-8）
for n in ["AppendPlanetRotationEvents", "FloorSample"]:
    check("#Strings " + n, n.encode('utf-8') in data)

res = glob.glob(os.path.join(GAME, "Mods", "devmode", "*.cache"))
check("无 UMM 缓存残留", not res)

print("\n%d FAIL" % len(fails) if fails else "\nALL PASS")
raise SystemExit(1 if fails else 0)
