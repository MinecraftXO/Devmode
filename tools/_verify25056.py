# -*- coding: utf-8 -*-
# v2.50.56 校验：版本号、#Strings 符号（运行时搬格表重建 + 大越界判据）、
# 源码回归断言（IsFloorBeingMoved 是 Component 版）、部署一致性、zip SHA256、
# zip 内文档版本戳、UMM 缓存残留
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.56-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.56", info.get("Version") == "2.50.56", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #Strings UTF-8 符号（新方法名）
for sym in (
    "EnsureRuntimeRelocTags",        # 运行时搬格表重建
    "IsBallOnRelocatedFloor",        # 搬格演出检查（三镜头功能统一不碰）
    "ReadTileOffsetLead",            # MoveTrack startTile 解析
    "IsFloorBeingMoved",             # 大越界判据：格心计时位移
    "ManifestIndexesByRenderer",     # v2.50.55 仍在
    "LastWorldUnitsPerTile",         # v2.50.55 仍在
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)

# 3) 源码回归断言（防 Transform/Component 签名 bug 回归）
edge_guard_src = open(os.path.join(PROJ, "src", "CameraEdgeGuard.cs"), encoding="utf-8").read()
check("IsFloorBeingMoved 是 (Component floor) 版",
      "IsFloorBeingMoved(Component floor)" in edge_guard_src)
check("IsFloorBeingMoved 不再用 Transform 签名",
      "IsFloorBeingMoved(Transform" not in edge_guard_src)
check("GetValue 传的是 floor（scrFloor 实例）",
      "startPosField.GetValue(floor)" in edge_guard_src
      and "startPosField.GetValue(anchor)" not in edge_guard_src)
check("hardExcess 判来源（IsFloorBeingMoved 门控一步推）",
      "if (hardExcess && !IsFloorBeingMoved(anchorFloor))" in edge_guard_src)
check("搬格演出检查在 Tick 里",
      "OcclusionRelocator.IsBallOnRelocatedFloor(ball)" in edge_guard_src)
reloc_src = open(os.path.join(PROJ, "src", "OcclusionRelocator.cs"), encoding="utf-8").read()
check("EnsureRuntimeRelocTags 按 tag 重建（devmode-reloc 扫描）",
      'string.Equals(Convert.ToString(tag), Tag' in reloc_src
      and 'type != "MoveTrack" && type != "PositionTrack"' in reloc_src)
for src_name in ("CameraTrackMoveFollow.cs", "CameraKeepInView.cs"):
    s = open(os.path.join(PROJ, "src", src_name), encoding="utf-8").read()
    check("%s 调 EnsureRuntimeRelocTags" % src_name, "EnsureRuntimeRelocTags" in s)
# MoveFollow 的排除是**逐格**的（v2.50.30：搬格位移不算进平移），不走「整段不动作」；
# 「球在搬格上整段不碰」只属于对准球的贴边缓和 / 拉回兜底。
mf_src = open(os.path.join(PROJ, "src", "CameraTrackMoveFollow.cs"), encoding="utf-8").read()
check("CameraTrackMoveFollow.cs 逐格排除搬格位移（RelocatedFloors.Contains）",
      "OcclusionRelocator.RelocatedFloors.Contains(idx)" in mf_src)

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

# 6) 部署目录 UMM 缓存残留（游戏在跑时出现新缓存 = 本次会话加载新 dll 的正常产物）
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")
import ctypes
game_running = False
try:
    # 快速探测：枚举进程名（中文系统 tasklist 输出是 GBK，按 bytes 收再解码）
    import subprocess
    tl = subprocess.run(["tasklist", "/FI", "IMAGENAME eq A Dance of Fire and Ice.exe"],
                        capture_output=True).stdout or b""
    game_running = b"A Dance of Fire and Ice" in tl
except Exception:
    pass
if caches and game_running:
    print("游戏正在运行 ⇒ 缓存是本次会话加载 dll 的正常产物（退出时自清），不算残留。")
elif caches:
    check("无残留 UMM 缓存", False, "游戏未运行仍有缓存，可手清")
else:
    check("无残留 UMM 缓存", True)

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
    check("zip 内更新说明含 v2.50.56", body is not None and "v2.50.56" in body)
    check("zip 内更新说明含 视角飞", body is not None and "视角飞" in body)
    check("zip 内更新说明含 搬格表", body is not None and "搬格表" in body)
    check("zip 内更新说明含 213.52", body is not None and "213.52" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 8) 部署目录 Info.json 也应是 2.50.56（build 部署复制）
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.56", deployed_info.get("Version") == "2.50.56", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
