# -*- coding: utf-8 -*-
# v2.50.55 校验：版本号、#US UTF-16LE 日志字面量（移动装饰识别日志）、#Strings 符号
#（TryResolveTargetTags 等）、部署一致性、zip SHA256、zip 内文档版本戳、UMM 缓存残留
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.55-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.55", info.get("Version") == "2.50.55", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #US 堆 UTF-16LE 日志字面量（移动装饰识别日志）
def has_utf16(blob, s):
    return s.encode("utf-16-le") in blob

for lit in (
    "移动装饰识别：",                                   # 三处日志前缀
    "共还原为 MoveDecorations ",                        # 命中日志中段
    "（目标装饰按 manifest 行号/作者标签定位）",          # 命中日志尾注
    "个 Sprite 系演出组件的目标不是可导出装饰",           # 跳过日志
    "映射 24 类",                                        # 空映射文案更新
):
    check("#US 含 %r" % lit, has_utf16(proj_dll, lit))

# 3) #Strings UTF-8 符号（新 helper 方法名 + 导出快照字段）
for sym in (
    "TryResolveTargetTags",
    "WriteTagList",
    "BeatsFromSeconds",
    "AppendEase",
    "ReadGameObject",
    "ReadVector3",
    "ManifestIndexesByRenderer",
    "LastWorldUnitsPerTile",
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)

# 4) 部署一致性
check("游戏目录 dll 与 dist 一致",
      hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest(),
      "sha256=" + hashlib.sha256(game_dll).hexdigest()[:16].upper() + "...")

# 5) zip 存在 + sha256
if os.path.exists(ZIP):
    h = hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper()
    print("zip:", ZIP)
    print("zip SHA256:", h, "size:", os.path.getsize(ZIP))
else:
    check("zip 存在", False, ZIP)

# 6) 部署目录 UMM 缓存残留
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")
check("无残留 UMM 缓存", not caches, "游戏运行中会锁缓存，关闭游戏后可清")

# 7) 更新说明已进 zip 且带新版本内容
import zipfile
try:
    zf = zipfile.ZipFile(ZIP)
    names = zf.namelist()
    check("zip 含 更新说明.md", any(n.endswith("更新说明.md") for n in names))
    body = None
    for n in names:
        if n.endswith("更新说明.md"):
            body = zf.read(n).decode("utf-8")
    check("zip 内更新说明含 v2.50.55", body is not None and "v2.50.55" in body)
    check("zip 内更新说明含 移动装饰", body is not None and "移动装饰" in body)
    check("zip 内更新说明含 ffxSpriteMove", body is not None and "ffxSpriteMove" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 8) 部署目录 Info.json 也应是 2.50.55（build 部署复制）
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.55", deployed_info.get("Version") == "2.50.55", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
