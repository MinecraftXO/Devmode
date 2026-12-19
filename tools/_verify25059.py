# -*- coding: utf-8 -*-
# v2.50.59 校验：版本号、#Strings 符号（DecoSnapshot 等）、#US 字面量（真实 depth 注释不入 dll，改验源码）、
# 源码回归断言（depth=-sortingOrder / 装饰字段读端写端 / trackStyle 枚举兜底）、部署一致性、zip、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.59-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.59", info.get("Version") == "2.50.59", info.get("Version"))
check("Info.json 无误加小写键", "version" not in info)

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #Strings UTF-8 符号
for sym in (
    "DecoSnapshot",
    "ReadDecoSnapshot",
    "ReadParallaxMultiplier",
    "TryGetTileSize",
    "CameraMotionGuard",           # v2.50.58 仍在
    "EnsureRuntimeRelocTags",      # v2.50.56 仍在
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)

# 3) 源码回归断言 —— 写端
se_src = open(os.path.join(PROJ, "src", "SceneResourceExporter.cs"), encoding="utf-8").read()
check("BuildDepthMap = -sortingOrder（SetDepth 逆运算）",
      "depths[renderer.GetInstanceID()] = -renderer.sortingOrder;" in se_src)
check("旧合成 -index 已删", "depths[ordered[index].GetInstanceID()] = -index;" not in se_src)
check("pivotOffset 反除 tileSize", 'ReadVector2Field(decorationType, deco, "pivotOffsetVec") / tileUnits' in se_src)
check("parallax 反乘 100", "ReadParallaxMultiplier(decorationType, deco) * 100f" in se_src)
check("parallax 组件读 multiplier_x/y",
      '"multiplier_x"' in se_src and '"multiplier_y"' in se_src)
check("stickToFloor/syncFloorDepth 直读",
      '"stickToFloor"' in se_src and '"syncFloorDepth"' in se_src)
check("manifest 追加 color 列（ColorHex）", "ColorHex(deco.Color)" in se_src)
check("manifest 追加 pivot 列", "Format(deco.PivotOffset.x)" in se_src and "Format(deco.PivotOffset.y)" in se_src)
check("manifest 追加 parallax 列", "Format(deco.Parallax.x)" in se_src)
check("manifest 追加 parallaxOffset 列", "Format(deco.ParallaxOffset.x)" in se_src)
check("manifest 追加 bool 列", 'deco.StickToFloor ? "true" : "false"' in se_src
      and 'deco.SyncFloorDepth ? "true" : "false"' in se_src)
check("tileSize 兜底（ADOBase.controller.tileSize）", '"tileSize"' in se_src)

# 4) 源码回归断言 —— 读端
ed_src = open(os.path.join(PROJ, "src", "EditorDecorationWriter.cs"), encoding="utf-8").read()
check("读端解析第 16-24 列",
      'ReadText(fields, 16, "ffffffff")' in ed_src
      and "ReadNumber(fields, 22, 0f)" in ed_src
      and "ReadBoolean(fields, 23, false)" in ed_src
      and "ReadBoolean(fields, 24, false)" in ed_src)
check("CreateDecoration 硬编码已替换（pivotOffset）", '"pivotOffset":[0,0]' not in ed_src)
check("CreateDecoration 硬编码已替换（parallax）", '"parallax":[0,0]' not in ed_src)
check("CreateDecoration 硬编码已替换（parallaxOffset）", '"parallaxOffset":[0,0]' not in ed_src)
check("CreateDecoration 硬编码已替换（color）", '"color":"ffffffff"' not in ed_src)
check("CreateDecoration 用真实 stickToFloor", '"stickToFloor\\":" + (placement.StickToFloor' in ed_src)
check("CreateDecoration 用真实 color", '"color\\":\\"" + placement.Color' in ed_src)
check("CreateDecoration 用真实 syncFloorDepth", '"syncFloorDepth\\":" + (placement.SyncFloorDepth' in ed_src)
check("旧 devmode-auto tag 逻辑仍在", 'devmode-auto-' in ed_src)

# 5) 源码回归断言 —— trackStyle 枚举兜底
fe_src = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("trackStyle 枚举兜底（TypeByName TrackStyle）",
      'AccessTools.TypeByName("TrackStyle")' in fe_src)

# 6) 部署一致性
check("游戏目录 dll 与 dist 一致",
      hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest(),
      "sha256=" + hashlib.sha256(game_dll).hexdigest()[:16].upper() + "...")

# 7) zip 存在 + sha256
if os.path.exists(ZIP):
    h = hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper()
    print("zip:", ZIP)
    print("zip SHA256:", h, "size:", os.path.getsize(ZIP))
else:
    check("zip 存在", False, ZIP)

# 8) UMM 缓存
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

# 9) 更新说明已进 zip 且带新版本内容
import zipfile
try:
    zf = zipfile.ZipFile(ZIP)
    names = zf.namelist()
    check("zip 含 更新说明.md", any(n.endswith("更新说明.md") for n in names))
    body = None
    for n in names:
        if n.endswith("更新说明.md"):
            body = zf.read(n).decode("utf-8")
    check("zip 内更新说明含 v2.50.59", body is not None and "v2.50.59" in body)
    check("zip 内更新说明含 装饰层级", body is not None and ("层级" in body))
    check("zip 内更新说明含 pivotOffset", body is not None and "pivotOffset" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 10) 部署目录 Info.json 也应是 2.50.59
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.59", deployed_info.get("Version") == "2.50.59", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
