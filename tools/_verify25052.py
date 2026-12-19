# -*- coding: utf-8 -*-
# v2.50.52 校验：版本号、#US UTF-16LE 关键字面量、#Strings 方法/字段名、zip SHA256、部署一致性
import hashlib, os, struct, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.52-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
import json
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.52", info.get("Version") == "2.50.52", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll_path = os.path.join(GAME, DLL_REL)
game_dll = read_dll(game_dll_path)

# 2) #US 堆 UTF-16LE 字面量（偏移日志）
def has_utf16(blob, s):
    return s.encode("utf-16-le") in blob

for lit in ("lm.addoffset=", "s → settings.offset=", " ms"):
    check("#US 含 %r" % lit, has_utf16(proj_dll, lit))

# 3) #Strings UTF-8 字段名
check("#Strings 含 levelMakerAddOffset", b"levelMakerAddOffset" in proj_dll)

# 4) 旧方法已删（不应再出现 TryReadSongOffsetBeats）
check("TryReadSongOffsetBeats 已删除", b"TryReadSongOffsetBeats" not in proj_dll)

# 5) 部署一致性
check("游戏目录 dll 与 dist 一致",
      hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest(),
      "sha256=" + hashlib.sha256(game_dll).hexdigest()[:16].upper() + "...")

# 6) zip 存在 + sha256
if os.path.exists(ZIP):
    h = hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper()
    print("zip:", ZIP)
    print("zip SHA256:", h, "size:", os.path.getsize(ZIP))
else:
    check("zip 存在", False, ZIP)

# 7) 部署目录 zip/缓存残留
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")
check("无残留 UMM 缓存", not caches, "游戏运行中会锁缓存，关闭游戏后可清")

# 8) 更新说明已进 zip（读 zip 中央目录粗验）
import zipfile
try:
    zf = zipfile.ZipFile(ZIP)
    names = zf.namelist()
    check("zip 含 更新说明.md", any(n.endswith("更新说明.md") for n in names))
    body = None
    for n in names:
        if n.endswith("更新说明.md"):
            body = zf.read(n).decode("utf-8")
    check("zip 内更新说明含 v2.50.52", body is not None and "v2.50.52" in body)
    check("zip 内更新说明含 lm.addoffset", body is not None and "lm.addoffset" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
