# -*- coding: utf-8 -*-
# v2.50.61 校验：版本号、源码回归断言（PositionTrack transform-walk 检出、移动装饰 skip 细分、
# 背景色反读）、v2.50.60/59 断言仍在、部署一致性、zip、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.61-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.61", info.get("Version") == "2.50.61", info.get("Version"))
check("Info.json 无误加小写 version 键", "version" not in info)

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #Strings UTF-8 符号
for sym in (
    "TryResolveTargetTagsDetailed",   # v2.50.61：移动装饰 skip 细分
    "SkipReasonSummary",              # v2.50.61：原因分布日志
    "TryReadBackgroundCameraColor",   # v2.50.61：背景色反读
    "levelDataBackgroundSettings",    # v2.50.61：backgroundSettings 绑定
    "DecoSnapshot",                   # v2.50.59/60 仍在
    "TryGetCameraPosition",
    "EnsureRuntimeRelocTags",         # v2.50.56 仍在
    "CameraMotionGuard",              # v2.50.58 仍在
):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)
check("#Strings 已删 ReadParallaxMultiplier", b"ReadParallaxMultiplier" not in proj_dll)

# 3) 源码回归断言 —— v2.50.61 PositionTrack transform-walk 检出
fe_src = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("位置轨道用 transform.position（FloorPos 采样）",
      "s.FloorPos = floor.transform.position;" in fe_src)
check("walk 步进 = (−sin(entry), −cos(entry))×tile",
      "new Vector2(-Mathf.Sin(s.EntryAngle), -Mathf.Cos(s.EntryAngle)) * tileSize" in fe_src)
check("offsetPos 检出已删", 'F("offsetPos")' not in fe_src and "offsetPosF" not in fe_src)
check("positionOffset 写增量（diffSteps/tileSize）",
      'Num(diffSteps.x)' in fe_src and 'Num(diffSteps.y)' in fe_src)
check("跳号防御（walk 链断重开基准）",
      "s.SeqID == walkPrevSeq + 1" in fe_src and "walkHere = here;" in fe_src)
check("位置检测 epsilon（0.05 格）", "const float PositionEpsilon = 0.05f" in fe_src)
check("trackStyle 枚举兜底仍在（v2.50.59）", 'AccessTools.TypeByName("TrackStyle")' in fe_src)

# 4) 源码回归断言 —— v2.50.61 移动装饰 skip 细分
ff_src = open(os.path.join(PROJ, "src", "SceneFfxEventExporter.cs"), encoding="utf-8").read()
check("TryResolveTargetTagsDetailed 存在",
      "private static bool TryResolveTargetTagsDetailed(GameObject target, out List<string> tags, out string reason)" in ff_src)
check("三个 skip 回调走 SkipSpriteDecor",
      ff_src.count("SkipSpriteDecor(component,") == 3)
check("Canvas UI 判定进入细分", "renderer.GetComponentInParent<Canvas>() != null" in ff_src)
check("原因直方图计数", "spriteSkipReasons[reason] = (spriteSkipReasons.TryGetValue(reason, out int c) ? c : 0) + 1;" in ff_src)
check("日志带原因分布", "SkipReasonSummary(spriteSkipReasons)" in ff_src)

# 5) 源码回归断言 —— v2.50.61 背景色反读
gb_src = open(os.path.join(PROJ, "src", "GameBindings.cs"), encoding="utf-8").read()
check("backgroundSettings 弱绑定", 'AccessTools.Field(levelDataType, "backgroundSettings")' in gb_src)
check("反读链 scrCamera.instance → Bgcamstatic",
      'AccessTools.Property(cameraType, "instance")' in gb_src
      and 'AccessTools.Field(cameraType, "Bgcamstatic")' in gb_src)
check("写入 settings.backgroundColor",
      'SetLevelEventValue(levelDataBackgroundSettings.GetValue(levelData), "backgroundColor", backgroundColor)' in gb_src)
check("bgImage 不做自动转换（防双显）", "bgImage 不做自动转换" in gb_src)

# 6) v2.50.60/59 断言仍在
se_src = open(os.path.join(PROJ, "src", "SceneResourceExporter.cs"), encoding="utf-8").read()
check("视差补偿公式仍在",
      "(cameraPos.x - deco.CamRefPos.x) * (deco.Parallax.x / 100f)" in se_src)
check("BuildDepthMap = -sortingOrder 仍在",
      "depths[renderer.GetInstanceID()] = -renderer.sortingOrder;" in se_src)

# 7) 部署一致性
check("游戏目录 dll 与 dist 一致",
      hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest(),
      "sha256=" + hashlib.sha256(game_dll).hexdigest()[:16].upper() + "...")

# 8) zip 存在 + 内含更新说明的版本条目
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
            check("zip 内更新说明含 v2.50.61", "2.50.61" in text)
        else:
            check("zip 含更新说明.md", False, str(names))
else:
    check("zip 存在", False, ZIP)

# 9) UMM 缓存
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")

print()
if fails:
    print("FAIL 项：", fails)
    sys.exit(1)
print("ALL PASS")
