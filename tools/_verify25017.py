# -*- coding: utf-8 -*-
"""v2.50.17 校验：淡出时长改按「格」配置（TrackAnimTilesMin/Max = 4~7，按倍率折算成拍）。"""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_BUILT = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
DLL_DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
ZIP_PATH = os.path.join(ROOT, "dist", "devmode-2.50.17-update.zip")

results = []


def check(name, ok):
    results.append((name, bool(ok)))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


info = open(os.path.join(ROOT, "Info.json"), encoding="utf-8-sig").read()
check("Info.json 版本 = 2.50.17", '"Version": "2.50.17"' in info)

src_settings = open(os.path.join(ROOT, "src", "Settings.cs"), encoding="utf-8").read()
check("Settings.cs TilesMin 默认 4", "public float TrackAnimTilesMin = 4f;" in src_settings)
check("Settings.cs TilesMax 默认 7", "public float TrackAnimTilesMax = 7f;" in src_settings)
check("Settings.cs 迁移标记 TrackAnimTilesMigrated", "public bool TrackAnimTilesMigrated;" in src_settings)

src_main = open(os.path.join(ROOT, "src", "Main.cs"), encoding="utf-8").read()
check("Main.cs convRate = fromPlanets/toPlanets", "(double)fromPlanets / toPlanets" in src_main)
check("Main.cs BeatsMin 按格折算", "BeatsMin = (float)(Settings.TrackAnimTilesMin * convRate)" in src_main)
check("Main.cs BeatsMax 按格折算", "BeatsMax = (float)(Settings.TrackAnimTilesMax * convRate)" in src_main)
check("Main.cs 迁移块 TrackAnimTilesMigrated", "if (!settings.TrackAnimTilesMigrated)" in src_main)
check("Main.cs 自定义拍数 ×1.5 折回格", "settings.TrackAnimBeatsMin * 1.5f" in src_main)
check("Main.cs Near 帮手", "private static bool Near(float value, float reference)" in src_main)

# dll 元数据：新字段名（#Strings 堆 UTF-8）+ 运行时字面量（#US 堆 UTF-16LE）
raw = open(DLL_BUILT, "rb").read()
for sym in ("TrackAnimTilesMin", "TrackAnimTilesMax", "TrackAnimTilesMigrated"):
    check("dll UTF-8 符号: " + sym, sym.encode("utf-8") in raw)
lit = "已把轨道淡出 / 淡入的拍数档位从旧默认值 5~10 迁移到 0.5~2".encode("utf-16-le")
check("dll 仍含 v2.50.15 迁移日志字面量", lit in raw)

check("built == deployed (SHA256)", sha256(DLL_BUILT) == sha256(DLL_DEPLOYED))
check("更新包存在", os.path.exists(ZIP_PATH))

fails = [n for n, ok in results if not ok]
for n, ok in results:
    print(("PASS " if ok else "FAIL ") + n)
print("===", "ALL PASS" if not fails else str(len(fails)) + " FAIL")
raise SystemExit(0 if not fails else 1)
