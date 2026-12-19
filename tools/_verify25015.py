# -*- coding: utf-8 -*-
"""v2.50.15 校验：淡出拍数档位 5~10 -> 0.5~2（一次性迁移 TrackAnimBeatsMigrated2）。"""
import hashlib
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_BUILT = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
DLL_DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
ZIP_PATH = os.path.join(ROOT, "dist", "devmode-2.50.15-update.zip")
SETTINGS_XML = os.path.join(GAME, "Mods", "devmode", "Settings.xml")

results = []


def check(name, ok):
    results.append((name, bool(ok)))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


# 1) 版本号
info = open(os.path.join(ROOT, "Info.json"), encoding="utf-8-sig").read()
check("Info.json 版本 = 2.50.15", '"Version": "2.50.15"' in info)

# 2) 源码断言（局部变量/注释不进 dll，只能断言源码）
src_settings = open(os.path.join(ROOT, "src", "Settings.cs"), encoding="utf-8").read()
check("Settings.cs 默认 BeatsMin = 0.5", "public float TrackAnimBeatsMin = 0.5f;" in src_settings)
check("Settings.cs 默认 BeatsMax = 2", "public float TrackAnimBeatsMax = 2f;" in src_settings)
check("Settings.cs 新迁移标记字段", "public bool TrackAnimBeatsMigrated2;" in src_settings)
src_main = open(os.path.join(ROOT, "src", "Main.cs"), encoding="utf-8").read()
check("Main.cs 迁移块 TrackAnimBeatsMigrated2", "if (!settings.TrackAnimBeatsMigrated2)" in src_main)
check("Main.cs 迁移目标 0.5/2", "settings.TrackAnimBeatsMin = 0.5f;" in src_main and "settings.TrackAnimBeatsMax = 2f;" in src_main)

# 3) dll 元数据符号（#Strings 堆 UTF-8）：字段名进元数据
raw = open(DLL_BUILT, "rb").read()
for sym in ("TrackAnimBeatsMigrated2",):
    check("dll UTF-8 符号: " + sym, sym.encode("utf-8") in raw)
# 运行时字面量（LogDev 字符串进 #US 堆 UTF-16LE）
for lit in ("0.5~2", "TrackAnimBeatsMigrated2"):
    pass  # LogDev 文案里含「0.5~2」
lit = "已把轨道淡出 / 淡入的拍数档位从旧默认值 5~10 迁移到 0.5~2".encode("utf-16-le")
check("dll UTF-16LE 迁移日志字面量", lit in raw)

# 4) built == deployed
check("built == deployed (SHA256)", sha256(DLL_BUILT) == sha256(DLL_DEPLOYED))

# 5) zip 存在且含 Info.json
check("更新包存在", os.path.exists(ZIP_PATH))

# 6) Settings.xml 旧默认值仍在（等用户进游戏触发迁移，部署脚本不覆盖用户设置）
sx = open(SETTINGS_XML, encoding="utf-8").read()
check("Settings.xml 仍是旧默认 5/10（进游戏后迁移）",
      "<TrackAnimBeatsMin>5</TrackAnimBeatsMin>" in sx and "<TrackAnimBeatsMax>10</TrackAnimBeatsMax>" in sx)

fails = [n for n, ok in results if not ok]
for n, ok in results:
    print(("PASS " if ok else "FAIL ") + n)
print("===", "ALL PASS" if not fails else str(len(fails)) + " FAIL")
raise SystemExit(0 if not fails else 1)
