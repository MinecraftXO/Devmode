# -*- coding: utf-8 -*-
# v2.50.63 校验：镜头位移基线修复（transform − startPos，去掉 offsetPos 双重相减）、
# v2.50.62/61/60/59 断言回归、部署一致性、zip、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.63-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.63", info.get("Version") == "2.50.63", info.get("Version"))
check("Info.json 无误加小写 version 键", "version" not in info)

# 2) 源码断言 —— v2.50.63 镜头基线修复
fmf_src = open(os.path.join(PROJ, "src", "CameraTrackMoveFollow.cs"), encoding="utf-8").read()
eg_src = open(os.path.join(PROJ, "src", "CameraEdgeGuard.cs"), encoding="utf-8").read()
check("跟镜头基线 = transform − start（新公式）",
      "offset = new Vector2(current.x - start.x, current.y - start.y);" in fmf_src)
check("跟镜头 offsetPosField 已删（不再双重相减）", "offsetPosField" not in fmf_src)
check("跟镜头注释锚点 PrepVfx 23882", "PrepVfx" in fmf_src and "23882" in fmf_src)
check("贴边缓和 IsFloorBeingMoved 同步新公式",
      "Vector3 start = startPosField.GetValue(floor) is Vector3 v ? v : Vector3.zero;" in eg_src
      and "offset = new Vector2(current.x - start.x, current.y - start.y);" in eg_src)
check("贴边缓和 offsetPosField 已删", "offsetPosField" not in eg_src)
check("贴边缓和注释锚点 PrepVfx", "PrepVfx" in eg_src)
# 防呆：确认旧公式代码模式（baked 中转变量）已删干净
check("旧公式代码模式已删（- baked / += rawOffset）",
      "- baked.x" not in fmf_src and "- baked.x" not in eg_src
      and "baked += (Vector3)rawOffset" not in fmf_src)

# 3) v2.50.62 断言回归（PositionTrack 三重排除）
fe_src = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("MoveTrack 覆盖扫描仍在",
      'AccessTools.TypeByName("ffxMoveFloorPlus")' in fe_src and "moveTrackCovered.Add(i);" in fe_src)
check("覆盖格跳过 / 非整齐丢弃仍在",
      "positionTrackSkippedByMoveTrack++" in fe_src and "positionTrackSkippedUntidy++" in fe_src)
check("伴随字段仍不触发（posScaleState 等已删）",
      "posScaleState" not in fe_src and "posStickState" not in fe_src
      and "posOpacityState" not in fe_src and "posRotationState" not in fe_src)
check("walk 步进公式仍在（v2.50.61）",
      "new Vector2(-Mathf.Sin(s.EntryAngle), -Mathf.Cos(s.EntryAngle)) * tileSize" in fe_src)

# 4) v2.50.61 断言仍在
ff_src = open(os.path.join(PROJ, "src", "SceneFfxEventExporter.cs"), encoding="utf-8").read()
check("移动装饰 skip 细分仍在", "TryResolveTargetTagsDetailed" in ff_src
      and ff_src.count("SkipSpriteDecor(component,") == 3)
gb_src = open(os.path.join(PROJ, "src", "GameBindings.cs"), encoding="utf-8").read()
check("背景色反读仍在", 'AccessTools.Field(cameraType, "Bgcamstatic")' in gb_src)

# 5) v2.50.60/59 断言仍在
se_src = open(os.path.join(PROJ, "src", "SceneResourceExporter.cs"), encoding="utf-8").read()
check("视差补偿公式仍在",
      "(cameraPos.x - deco.CamRefPos.x) * (deco.Parallax.x / 100f)" in se_src)
check("BuildDepthMap = -sortingOrder 仍在",
      "depths[renderer.GetInstanceID()] = -renderer.sortingOrder;" in se_src)

# 6) 部署一致性
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()
proj_dll = os.path.join(PROJ, "dist", "devmode", "devmode.dll")
game_dll = os.path.join(GAME, DLL_REL)
check("游戏目录 dll 与 dist 一致", sha(proj_dll) == sha(game_dll),
      "sha256=" + sha(game_dll)[:16].upper() + "...")

# 7) zip 存在 + 内含更新说明的版本条目
if os.path.exists(ZIP):
    import zipfile
    h = hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper()
    print("zip:", ZIP)
    print("zip SHA256:", h, "size:", os.path.getsize(ZIP))
    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        notes = [n for n in names if n.endswith("更新说明.md")]
        if notes:
            text = z.read(notes[0]).decode("utf-8", "replace")
            check("zip 内更新说明含 v2.50.63", "2.50.63" in text)
        else:
            check("zip 含更新说明.md", False, str(names))
else:
    check("zip 存在", False, ZIP)

# 8) UMM 缓存
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")

print()
if fails:
    print("FAIL 项：", fails)
    sys.exit(1)
print("ALL PASS")
