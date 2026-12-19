# -*- coding: utf-8 -*-
"""v2.50.46 校验：装饰大补全（含 inactive / 作者标签 / MoveDecorations 映射）+ 部署一致性。"""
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
check("Info.json 2.50.46", '"Version": "2.50.46"' in open(INFO, encoding='utf-8').read())

data = open(DEP, 'rb').read()
# 反射字段名/类型名是字符串字面量 → #US 堆（UTF-16LE）
for n in ["decorationTag", "targetTags", "ffxMoveDecorationsPlus", "MoveDecorations",
          "positionUsed", "rotationUsed", "scaleUsed", "opacityUsed", "visibleUsed", "colorUsed"]:
    check("#US 字面量 " + n, n.encode('utf-16-le') in data)

res = glob.glob(os.path.join(GAME, "Mods", "devmode", "*.cache"))
check("无 UMM 缓存残留", not res)

print("\n%d FAIL" % len(fails) if fails else "\nALL PASS")
raise SystemExit(1 if fails else 0)
