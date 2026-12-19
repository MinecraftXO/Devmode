# -*- coding: utf-8 -*-
# v2.50.20 部署校验：新逻辑进 dll、旧文案清除、zip/部署一致
import hashlib, struct, zipfile, glob, os, re

root = r"C:/Users/miden/Documents/ChatGPT/冰与火devmod"
zip_path = os.path.join(root, "dist", "devmode-2.50.20-beatlock.zip")
deployed_dir = r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode"

fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)

# 1) dll 符号
zf = zipfile.ZipFile(zip_path)
dll = None
for nm in zf.namelist():
    if nm.endswith("devmode.dll"):
        dll = zf.read(nm)
check("zip 里有 devmode.dll", dll is not None)

def has_utf8(s):
    return s.encode("utf-8") in dll
def has_utf16(s):
    return s.encode("utf-16-le") in dll

# 新符号（#Strings 堆 UTF-8）
for sym in ["BeatLockRetile", "ComputeBeats", "ComputeEntryTimes", "TilesGame",
            "TransformWorldAnchors", "NearestFloor", "ApplyRigid", "IsScreenLocked"]:
    check("dll 含符号 " + sym, has_utf8(sym))
# 运行时字面量（#US 堆 UTF-16LE）
for lit in ["倍频规整", "点击时刻与音乐逐格一致", "自检偏差", "装饰/镜头随动", "小段跳过"]:
    check("dll 含字面量 " + lit, has_utf16(lit))
# 旧文案必须清除（v2.50.19 的「偏离音乐」面板警告）
for gone in ["快速走出", "会偏离音乐节拍", "整段统一变速"]:
    check("dll 已清除旧文案: " + gone, not has_utf16(gone))

# 2) zip 与部署目录 SHA 一致
def sha(b):
    return hashlib.sha256(b).hexdigest()
deployed_dll = open(os.path.join(deployed_dir, "devmode.dll"), "rb").read()
check("deployed dll == zip dll", sha(deployed_dll) == sha(dll))

# 3) Info.json 版本
info = None
for nm in zf.namelist():
    if nm.endswith("Info.json"):
        info = zf.read(nm).decode("utf-8")
check("Info.json 版本 2.50.20", info and "2.50.20" in info)

# 4) 源码里不再有「倍频快速通过」面板文案残留
src_main = open(os.path.join(root, "src", "Main.cs"), encoding="utf-8").read()
check("Main.cs 已换新文案", "密区倍频规整·保拍" in src_main and "快速走出" not in src_main)
src_bl = open(os.path.join(root, "src", "BeatLockRetile.cs"), encoding="utf-8").read()
check("BeatLockRetile.cs 存在且含核心公式", "180.0 - inv - 180.0 * b" in src_bl and "180.0 * b - 180.0 + inv" in src_bl)

print()
print("FAILED:", fails if fails else "无 —— 全部通过")
