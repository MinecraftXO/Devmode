# -*- coding: utf-8 -*-
# v2.50.60 校验：版本号、源码回归断言（视差位置补偿）、v2.50.59 断言仍在、部署一致性、zip、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.60-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.60", info.get("Version") == "2.50.60", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #Strings UTF-8 符号
for sym in (
    "TryGetCameraPosition",
    "DecoSnapshot",                # v2.50.59 仍在
    "ReadDecoSnapshot",
    "CameraMotionGuard",           # v2.50.58 仍在
    "EnsureRuntimeRelocTags",      # v2.50.56 仍在
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)
check("#Strings 已删 ReadParallaxMultiplier", b"ReadParallaxMultiplier" not in proj_dll)

# 3) 源码回归断言 —— v2.50.60 视差补偿
se_src = open(os.path.join(PROJ, "src", "SceneResourceExporter.cs"), encoding="utf-8").read()
check("视差补偿公式（渲染位 − (相机−参考位)×倍率）",
      "(cameraPos.x - deco.CamRefPos.x) * (deco.Parallax.x / 100f)" in se_src
      and "(cameraPos.y - deco.CamRefPos.y) * (deco.Parallax.y / 100f)" in se_src)
check("补偿后的 center 用于定位与归一化",
      "FindNearestFloor(center, floorAnchors)" in se_src
      and "Quaternion.Inverse(anchor.Rotation) * (center - anchor.Position)" in se_src)
check("旧 renderer.bounds.center 直接定位已替换",
      "FindNearestFloor(renderer.bounds.center, floorAnchors)" not in se_src
      and "renderer.bounds.center - anchor.Position" not in se_src)
check("posCamAtStart 反射读取", '"posCamAtStart"' in se_src)
check("相机读取（controller.camy）", '"camy"' in se_src)
check("multiplier 组件读取仍在", '"multiplier_x"' in se_src and '"multiplier_y"' in se_src)

# 4) v2.50.59 断言仍在
check("BuildDepthMap = -sortingOrder 仍在",
      "depths[renderer.GetInstanceID()] = -renderer.sortingOrder;" in se_src)
check("pivotOffset 反除 tileSize 仍在",
      'ReadVector2Field(decorationType, deco, "pivotOffsetVec") / tileUnits' in se_src)
check("manifest color 列仍在", "ColorHex(deco.Color)" in se_src)
ed_src = open(os.path.join(PROJ, "src", "EditorDecorationWriter.cs"), encoding="utf-8").read()
check("CreateDecoration 无 pivotOffset 硬编码", '"pivotOffset":[0,0]' not in ed_src)
check("CreateDecoration 用真实 color", '"color\\":\\"" + placement.Color' in ed_src)
fe_src = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("trackStyle 枚举兜底仍在", 'AccessTools.TypeByName("TrackStyle")' in fe_src)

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

# 7) UMM 缓存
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

# 8) 更新说明已进 zip 且带新版本内容
import zipfile
try:
    zf = zipfile.ZipFile(ZIP)
    names = zf.namelist()
    check("zip 含 更新说明.md", any(n.endswith("更新说明.md") for n in names))
    body = None
    for n in names:
        if n.endswith("更新说明.md"):
            body = zf.read(n).decode("utf-8")
    check("zip 内更新说明含 v2.50.60", body is not None and "v2.50.60" in body)
    check("zip 内更新说明含 视差补偿", body is not None and "视差" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 9) 部署目录 Info.json
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.60", deployed_info.get("Version") == "2.50.60", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
