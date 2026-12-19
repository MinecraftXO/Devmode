# -*- coding: utf-8 -*-
"""v2.50.28 校验：面板瘦身 + Worlds 扫描后台化。"""
import io, sys

OK = []
def check(name, cond):
    OK.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)

raw = io.open(r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode/devmode.dll", "rb").read()

# 1) 新符号（#Strings 堆 = UTF-8）
for sym in [b"loadFolderScanning"]:
    check("dll symbol " + sym.decode(), sym in raw)

# 2) 新字面量（#US 堆 = UTF-16LE）
def u16(s):
    return s.encode("utf-16-le")
for lit in ["正在后台扫描 Worlds", "模组总开关", "　↳ ", "遮 挡 搬 格".replace(" ", "")]:
    check("dll literal " + lit, u16(lit) in raw)

# 3) 旧的长介绍应已删除
for gone in ["愚人节：方块", "v2.50.26/27 用户口径", "参照 planetamountconvert 算法",
             "运镜体检（固定随", "旧版自动播放使用游戏原生", "对拍偏离音乐（v2.50.19 实测"]:
    check("removed literal " + gone, u16(gone) not in raw)

# 4) 部署版本
info = io.open(r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode/Info.json", "r", encoding="utf-8-sig").read()
check("deployed version 2.50.28", '"2.50.28"' in info)

fails = [k for k, v in OK if not v]
print("=" * 40)
print("TOTAL %d, FAIL %d" % (len(OK), len(fails)))
sys.exit(1 if fails else 0)
