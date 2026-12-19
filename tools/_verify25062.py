# -*- coding: utf-8 -*-
# v2.50.62 校验：版本号、源码回归断言（PositionTrack 三重排除：MoveTrack 覆盖格 / 非整齐偏移 /
# 伴随字段不触发）、v2.50.61/60/59 断言仍在、部署一致性、zip、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.62-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.62", info.get("Version") == "2.50.62", info.get("Version"))
check("Info.json 无误加小写 version 键", "version" not in info)

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #Strings UTF-8 符号
for sym in (
    "TryResolveTargetTagsDetailed",   # v2.50.61 仍在
    "SkipReasonSummary",
    "TryReadBackgroundCameraColor",
    "DecoSnapshot",                   # v2.50.59/60 仍在
    "EnsureRuntimeRelocTags",         # v2.50.56 仍在
    "CameraMotionGuard",              # v2.50.58 仍在
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)

# 3) 源码回归断言 —— v2.50.62 PositionTrack 三重排除
fe_src = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("MoveTrack 覆盖扫描（ffxMoveFloorPlus start..end 步进）",
      'AccessTools.TypeByName("ffxMoveFloorPlus")' in fe_src
      and "moveTrackCovered.Add(i);" in fe_src)
check("覆盖格跳过写入", "positionTrackSkippedByMoveTrack++" in fe_src)
check("非整齐偏移丢弃（1/4 格精度）",
      "positionTrackSkippedUntidy++" in fe_src
      and "float qx = diffSteps.x * 4f;" in fe_src
      and "float qy = diffSteps.y * 4f;" in fe_src)
check("伴随字段不再触发（posScaleState 等已删）",
      "posScaleState" not in fe_src and "posStickState" not in fe_src
      and "posOpacityState" not in fe_src and "posRotationState" not in fe_src)
check("汇总日志带排除明细", "位置轨道排除 MoveTrack 覆盖格" in fe_src)
check("positionOffset 仍写增量", 'Num(diffSteps.x)' in fe_src)
check("offsetPos 检出仍删（v2.50.61）", 'F("offsetPos")' not in fe_src and "offsetPosF" not in fe_src)
check("walk 步进公式仍在（v2.50.61）",
      "new Vector2(-Mathf.Sin(s.EntryAngle), -Mathf.Cos(s.EntryAngle)) * tileSize" in fe_src)

# 4) v2.50.61 断言仍在
ff_src = open(os.path.join(PROJ, "src", "SceneFfxEventExporter.cs"), encoding="utf-8").read()
check("移动装饰 skip 细分仍在", "TryResolveTargetTagsDetailed" in ff_src
      and ff_src.count("SkipSpriteDecor(component,") == 3)
gb_src = open(os.path.join(PROJ, "src", "GameBindings.cs"), encoding="utf-8").read()
check("背景色反读仍在", 'AccessTools.Field(cameraType, "Bgcamstatic")' in gb_src
      and 'SetLevelEventValue(levelDataBackgroundSettings.GetValue(levelData), "backgroundColor", backgroundColor)' in gb_src)

# 5) v2.50.60/59 断言仍在
se_src = open(os.path.join(PROJ, "src", "SceneResourceExporter.cs"), encoding="utf-8").read()
check("视差补偿公式仍在",
      "(cameraPos.x - deco.CamRefPos.x) * (deco.Parallax.x / 100f)" in se_src)
check("BuildDepthMap = -sortingOrder 仍在",
      "depths[renderer.GetInstanceID()] = -renderer.sortingOrder;" in se_src)

# 6) 部署一致性
check("游戏目录 dll 与 dist 一致",
      hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest(),
      "sha256=" + hashlib.sha256(game_dll).hexdigest()[:16].upper() + "...")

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
            check("zip 内更新说明含 v2.50.62", "2.50.62" in text)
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
