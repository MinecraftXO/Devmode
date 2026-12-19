# -*- coding: utf-8 -*-
# v2.50.65 校验：速度/轨道旋转同格拆开（换算时一起拆、时刻不变）——
#   拆格实现、SetSpeed 不可挪的判据、相对本格固化、Main/Settings 接线、
#   v2.50.64/63/62/61 断言回归、部署一致性、zip、UMM 缓存
import hashlib
import json
import os
import re
import sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.65-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

def read(*parts):
    return open(os.path.join(PROJ, *parts), encoding="utf-8").read()

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.65", info.get("Version") == "2.50.65", info.get("Version"))

# 2) 新模块存在 + 核心实现
sp_path = os.path.join(PROJ, "src", "SpeedRotationSplit.cs")
check("SpeedRotationSplit.cs 存在", os.path.exists(sp_path))
sp = read("src", "SpeedRotationSplit.cs") if os.path.exists(sp_path) else ""

check("只把 MoveTrack 挪走（SetSpeed 留在原格）",
      'if (type != "MoveTrack"' in sp and "GameBindings.SetActionFloor(moveEvent, bestFloor)" in sp)
check("没有改 SetSpeed 的 floor", not re.search(r"SetActionFloor\(\s*speed", sp))
check("同格判据 = SetSpeed + 带 rotationOffset 的 MoveTrack",
      'GameBindings.ActionHasKey(ev, "rotationOffset")' in sp and 'type == "SetSpeed"' in sp)
check("排除模组自己的事件（eventTag=devmode*）",
      'tag.StartsWith("devmode", StringComparison.OrdinalIgnoreCase)' in sp)
check("时刻公式用游戏口径（entry + ao/180 × 60/有效BPM）",
      "axis.Entry[f] + aoOld / 180.0 * beatOld" in sp
      and "return 60.0 / CurBpm[f];" in sp
      and "aoNew = (timeOld - axis.Entry[m]) / axis.BeatSec(m) * 180.0" in sp)
check("目标格优先级 +1 −1 +2 −2",
      "order.Add(k);" in sp and "order.Add(-k);" in sp)
check("最空优先（count >= bestCount 就跳过）", "if (count >= bestCount)" in sp)
check("|ao'| 上限约束", "Math.Abs(aoNew) > options.MaxAngleOffset" in sp)
check("相对本格固化：TryPinTilesAbsolute + Start 序数 1",
      "TryPinTilesAbsolute" in sp and "private const int TileRelativeToStart = 1;" in sp
      and "typeof(Tuple<,>).MakeGenericType(typeof(int), relativeToType)" in sp)
check("TileRelativeTo.Start 判定（IDFromTile 绝对格号）",
      'string.Equals(relativeTo.ToString(), "Start", StringComparison.Ordinal)' in sp)
check("格内分段变速跳过（flag14）", "axis.Segmented[f]" in sp and "axis.Segmented[m]" in sp)
check("同 ao 稳定排序（影响 BPM 连乘次序）", "SortStable" in sp)
check("复用 BeatLockRetile.ComputeBeats", "BeatLockRetile.ComputeBeats(angleList.ToArray()" in sp)
check("反编译锚点写进注释（23422 / 71141 / 23560 / 175913）",
      all(k in sp for k in ("23422", "71141", "23560", "175913", "flag14")))
check("消息里带拆开数与时刻偏差", "时刻偏差" in sp and "已固化绝对格号" in sp)

# 3) GameBindings.SetActionFloor：改类型化字段、不走 data
gb = read("src", "GameBindings.cs")
check("GameBindings.SetActionFloor 存在", "internal static bool SetActionFloor(object action, int floor)" in gb)
check("SetActionFloor 用 levelEventFloorField 改字段",
      "levelEventFloorField.SetValue(action, floor)" in gb)
check("SetActionFloor 不往 data 塞 floor 键（会撞键）",
      'SetActionValue(action, "floor"' not in gb)

# 4) BeatLockRetile.ComputeBeats 放开为 internal（公式只有一份）
bl = read("src", "BeatLockRetile.cs")
check("ComputeBeats 已是 internal", "internal static double[] ComputeBeats(" in bl)

# 5) Settings 开关
st = read("src", "Settings.cs")
check("Settings.EnableSplitSpeedRotation 默认开", "public bool EnableSplitSpeedRotation = true;" in st)
check("Settings 含搜索半径与 ao 上限",
      "public int SplitSpeedRotationRange = 2;" in st
      and "public float SplitSpeedRotationMaxAngle = 360f;" in st)

# 6) Main 接线
main_src = read("src", "Main.cs")
check("面板开关已加（5. 三球 页）",
      'GUILayout.Toggle(Settings.EnableSplitSpeedRotation, "速度/旋转分格"' in main_src)
check("换算流程里调用 SpeedRotationSplit.Run",
      "SpeedRotationSplit.Run(liveLevelData, anglesAfter, splitOptions)" in main_src)
check("调用排在 EncodeLevelData 之前",
      main_src.index("SpeedRotationSplit.Run(liveLevelData") < main_src.index("string json = GameBindings.EncodeLevelData(liveLevelData);"))
check("用换算后的角度（anglesAfter）", "anglesAfter, splitOptions" in main_src)
check("结果拼进换算回执", "flashNote + splitNote" in main_src)

# 7) 离线对拍脚本
check("对拍脚本 tools/_split25065.py 存在", os.path.exists(os.path.join(PROJ, "tools", "_split25065.py")))
check("对拍脚本校验时刻不变（≤1e-9）", "时刻不变校验" in read("tools", "_split25065.py"))

# 8) v2.50.64 回归（面板字体预热）
pw = read("src", "UmmFontPrewarmer.cs")
check("预热组件仍在", "font.RequestCharactersInTexture(chunk, 0, FontStyle.Normal);" in pw)
check("预热组件仍读全局 GUI.skin.font", "GUI.skin.font" in pw)
cf = read("src", "UmmFontPrewarmChars.cs")
chars = re.search(r'"((?:[^"\\]|\\.)*)";', cf, re.S)
char_count = len(chars.group(1).replace('\\\\', '')) if chars else 0
check("预热字符集仍非空", char_count >= 700, str(char_count))

# 9) v2.50.63/62/61 回归
fmf = read("src", "CameraTrackMoveFollow.cs")
eg = read("src", "CameraEdgeGuard.cs")
check("跟镜头/贴边缓和基线仍是 transform − startPos",
      "offset = new Vector2(current.x - start.x, current.y - start.y);" in fmf
      and "offsetPosField" not in fmf and "offsetPosField" not in eg)
fe = read("src", "SceneFloorEventExporter.cs")
check("v2.50.62 三重排除仍在",
      'AccessTools.TypeByName("ffxMoveFloorPlus")' in fe
      and "positionTrackSkippedByMoveTrack++" in fe
      and "positionTrackSkippedUntidy++" in fe)
ff = read("src", "SceneFfxEventExporter.cs")
check("v2.50.61 移动装饰 skip 细分仍在", ff.count("SkipSpriteDecor(component,") == 3)
check("v2.50.61 背景色反读仍在", 'AccessTools.Field(cameraType, "Bgcamstatic")' in read("src", "GameBindings.cs"))

# 10) 部署一致性
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()
proj_dll = os.path.join(PROJ, "dist", "devmode", "devmode.dll")
game_dll = os.path.join(GAME, DLL_REL)
check("游戏目录 dll 与 dist 一致", sha(proj_dll) == sha(game_dll),
      "sha256=" + sha(game_dll)[:16].upper() + "...")

# 11) zip
if os.path.exists(ZIP):
    import zipfile
    print("zip:", ZIP)
    print("zip SHA256:", hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper(),
          "size:", os.path.getsize(ZIP))
    with zipfile.ZipFile(ZIP) as z:
        notes = [n for n in z.namelist() if n.endswith("更新说明.md")]
        if notes:
            check("zip 内更新说明含 v2.50.65", "2.50.65" in z.read(notes[0]).decode("utf-8", "replace"))
        else:
            check("zip 含更新说明.md", False, str(z.namelist()))
else:
    check("zip 存在", False, ZIP)

# 12) UMM 缓存
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")

print()
if fails:
    print("FAIL 项：", fails)
    sys.exit(1)
print("ALL PASS")
