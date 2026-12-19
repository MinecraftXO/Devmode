# -*- coding: utf-8 -*-
# v2.50.54 校验：版本号、#US UTF-16LE 日志字面量（conductor 偏移日志 + 场景管理器开关日志）、
# #Strings 符号（conductorAddOffsetField）、部署一致性、zip SHA256、zip 内文档版本戳、UMM 缓存残留
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.54-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.54", info.get("Version") == "2.50.54", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #US 堆 UTF-16LE 日志字面量（偏移日志带来源 + 场景管理器开关日志）
def has_utf16(blob, s):
    return s.encode("utf-16-le") in blob

for lit in (
    "官谱提取：歌曲偏移 ",                       # 前缀（来源 conductor/lm 动态拼接）
    ".addoffset=",                              # 中段
    "s → settings.offset=",                     # 后段
    "[场景管理器] ",                             # 开关日志前缀
    "启用对象 ",                                 # 开关日志开
    "禁用对象 ",                                 # 开关日志关
):
    check("#US 含 %r" % lit, has_utf16(proj_dll, lit))

# 3) #Strings UTF-8 符号（新绑定字段名）
for sym in ("conductorAddOffsetField",):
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
    check("zip 内更新说明含 v2.50.54", body is not None and "v2.50.54" in body)
    check("zip 内更新说明含 conductor.addoffset", body is not None and "conductor.addoffset" in body)
    check("zip 内更新说明含 场景管理器 NRE 修复", body is not None and "场景管理器" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 8) 部署目录 Info.json 也应是 2.50.54（build 部署复制）
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.54", deployed_info.get("Version") == "2.50.54", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
