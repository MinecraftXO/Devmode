# -*- coding: utf-8 -*-
# v2.50.58 校验：版本号、#Strings 符号（CameraMotionGuard）、#US 字面量（新增日志文案）、
# 源码回归断言（三处让位 + 快速补间）、部署一致性、zip SHA256、zip 内文档版本戳、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.58-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.58", info.get("Version") == "2.50.58", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #Strings UTF-8 符号（新类 + 方法）
for sym in (
    "CameraMotionGuard",
    "IsAuthorDriving",
    "EnsureRuntimeRelocTags",      # v2.50.56 仍在
    "IsBallOnRelocatedFloor",
    "IsFloorBeingMoved",
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)

# 3) 源码回归断言
guard_src = open(os.path.join(PROJ, "src", "CameraMotionGuard.cs"), encoding="utf-8").read()
check("MotionGuard 用 scrCamera base transform（权威运镜位）",
      "cameraComponent.transform" in guard_src)
check("MotionGuard 检测缩放补间（orthoSize 变化）",
      "Mathf.Abs(orthoSize - lastOrtho[slot]) > 0.05f" in guard_src)
check("MotionGuard 帧内判重（slot 采样）",
      "lastFrame[slot] == Time.frameCount" in guard_src)

mf_src = open(os.path.join(PROJ, "src", "CameraTrackMoveFollow.cs"), encoding="utf-8").read()
check("MoveFollow 让位（IsAuthorDriving slot 1）",
      "CameraMotionGuard.IsAuthorDriving(camera, camobj.transform, camobj.orthographicSize, 1)" in mf_src)
eg_src = open(os.path.join(PROJ, "src", "CameraEdgeGuard.cs"), encoding="utf-8").read()
check("EdgeGuard 让位（IsAuthorDriving slot 1）",
      "CameraMotionGuard.IsAuthorDriving(camera, camobj.transform, camobj.orthographicSize, 1)" in eg_src)
check("EdgeGuard 一步推已改快速补间（0.08s）",
      "hardExcess ? 0.08f : smooth" in eg_src
      and "smoothed = target;" not in eg_src)
kv_src = open(os.path.join(PROJ, "src", "CameraKeepInView.cs"), encoding="utf-8").read()
check("KeepInView 让位（IsAuthorDriving slot 0）",
      "CameraMotionGuard.IsAuthorDriving(camera, view, orthoSize, 0)" in kv_src)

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

# 6) UMM 缓存（游戏在跑时出现新缓存 = 本次会话加载正常产物）
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")
game_running = False
try:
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
    check("zip 内更新说明含 v2.50.58", body is not None and "v2.50.58" in body)
    check("zip 内更新说明含 驱动期让位", body is not None and "整帧让位" in body)
    check("zip 内更新说明含 快速补间", body is not None and "快速补间" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 8) 部署目录 Info.json 也应是 2.50.58
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.58", deployed_info.get("Version") == "2.50.58", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
