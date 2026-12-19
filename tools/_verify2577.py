# -*- coding: utf-8 -*-
"""v2.50.77 校验：聚拢前先藏起来（Assemble / Assemble_Far 补透明度）。

用户口径「刚开始轨道就那么多很乱」（Nightingale = 工坊 3656028222 实拍）。
根因：游戏的 Assemble 预散开由 ffxFloorAppearPlus.FloorSetup 写进 transform，开局
PrepVfx 一次遍历全谱 + ScrubToTime(0f) 把所有 Assemble 格一次性散开；而 Assemble 只补
位置 / 旋转、不碰透明度（只有 Fade 补）⇒ 散开的格子全程可见。

断言：
  ① 源码链路 —— 补丁两个 Postfix（FloorSetup / StartEffect）+ 反射成员名 + 设置项 + 面板开关；
  ② 反编译契约 —— 反射用到的类 / 成员名必须真的在游戏里（名字改了要在这里先炸，
     而不是等到运行时静默失效）；
  ③ 字体预热字符集 —— 覆盖 src/*.cs 全部字面量字符（漏字会吃掉 UMM 提速成果）；
  ④ 部署产物 —— 版本号、dll 新文案（UTF-16LE）、zip 四件。

用法： python tools/_verify2577.py
"""
import io
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
DLL = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.77-update.zip")
INFO = os.path.join(ROOT, "Info.json")
CONTRACT = os.path.join(ROOT, "tests", "verify-game-contract.ps1")
DECOMP = os.path.join(ROOT, ".decompile_all", "Assembly-CSharp.decompiled.cs")

WHITESPACE = set(" \t\r\n\u3000")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))


def read(path):
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


# ---------------------------------------------------------------- ① 源码链路
patch_path = os.path.join(SRC, "TrackAppearOpacity.cs")
check("src/TrackAppearOpacity.cs 存在", os.path.exists(patch_path))
patch = read(patch_path) if os.path.exists(patch_path) else ""
settings = read(os.path.join(SRC, "Settings.cs"))
main_cs = read(os.path.join(SRC, "Main.cs"))
contract = read(CONTRACT)

check("补丁取 ffxFloorAppearPlus 类型", 'AccessTools.TypeByName("ffxFloorAppearPlus")' in patch)
check("补丁挂 FloorSetup", 'AccessTools.Method(AccessTools.TypeByName("ffxFloorAppearPlus"), "FloorSetup")' in patch)
check("补丁挂 StartEffect(scrPlanet)",
      'AccessTools.Method(appearType, "StartEffect", new[] { planetType })' in patch)
check("两个 [HarmonyPatch] 类（藏 / 显各一个）", patch.count("[HarmonyPatch]") == 2)
check("Postfix 都进同一个帮助类",
      "TrackAppearOpacity.HideIfAssemble(__instance);" in patch
      and "TrackAppearOpacity.RevealIfAssemble(__instance);" in patch)

# 反射成员名必须与反编译一致
check("反射 animType", 'AccessTools.Field(appearType, "animType")' in patch)
check("反射 floor", 'AccessTools.Field(appearType, "floor")' in patch)
check("反射 duration", 'AccessTools.Field(appearType, "duration")' in patch)
check("反射 TweenOpacity", 'AccessTools.Method(floorType, "TweenOpacity")' in patch)
check("反射 moveTweens", 'AccessTools.Field(floorType, "moveTweens")' in patch)
check("TweenType 键取枚举名 Opacity", 'Enum.Parse(generic[0], "Opacity", true)' in patch)
check("只在 Assemble / Assemble_Far 上生效",
      'name == "Assemble" || name == "Assemble_Far"' in patch)
check("登记前先 Kill(complete: true)（与游戏 Fade 分支同口径）",
      'AccessTools.Method(old.GetType(), "Kill", new[] { typeof(bool) })' in patch
      and "kill.Invoke(old, new object[] { true });" in patch)
check("总开关 / 模组开关 / 设置项三重闸门",
      "Main.Enabled && Main.Settings != null && Main.Settings.TrackAppearHideAhead" in patch)
check("异常一律吞掉（外观补丁不影响游戏）", patch.count("catch (Exception)") >= 4)

check("Settings 新增 TrackAppearHideAhead（默认开）",
      "public bool TrackAppearHideAhead = true;" in settings)
check("面板新增「聚拢前先藏起来」开关",
      'Settings.TrackAppearHideAhead = UmmTheme.Switch(Settings.TrackAppearHideAhead, "聚拢前先藏起来",' in main_cs)
check("开关挂在「换算编舞」卡片里（紧跟密集处出现方式之后）",
      main_cs.index('"聚拢前先藏起来"') > main_cs.index('"密集处出现方式（重叠格）"'))
check("换算编舞卡片计数已同步 9 项",
      'CardGroup("tri.choreo", "换算编舞（轨道与演出）", "9 项", true)' in main_cs)

# ---------------------------------------------------------------- ② 反编译契约
decomp = read(DECOMP)
check("反编译：ffxFloorAppearPlus 类存在", "public class ffxFloorAppearPlus : ffxPlusBase" in decomp)
check("反编译：FloorSetup 存在", "public void FloorSetup()" in decomp)
check("反编译：StartEffect(scrPlanet) 存在", "public override void StartEffect(scrPlanet planet)" in decomp)
check("反编译：animType 字段存在", "public TrackAnimationType animType;" in decomp)
check("反编译：TweenOpacity 签名与反射一致",
      "public Tween TweenOpacity(float opacity, float duration, Ease ease = Ease.Linear)" in decomp)
check("反编译：scrFloor.moveTweens 存在",
      "public Dictionary<TweenType, Tween> moveTweens" in decomp)
check("反编译：TweenType 有 Opacity", "public enum TweenType" in decomp and "\n\tOpacity,\n" in decomp)
# 根因两个字据（免得上游改行为后我们还以为补丁在修旧问题）
check("反编译：Assemble 预散开只改 position（startPos + Random）",
      "floor.transform.position = floor.startPos + new Vector3(x2, y2);" in decomp)
check("反编译：Assemble 分支不碰透明度，只有 Fade 会 TweenOpacity(0f, 0f)",
      "case TrackAnimationType.Fade:\n\t\t\tfloor.TweenOpacity(0f, 0f);" in decomp)
check("反编译：开局 PrepVfx 结尾 ScrubToTime(0f)",
      "scrVfxPlus2.ScrubToTime(0f);" in decomp)
check("契约脚本锁住出现动画基线",
      "ffxFloorAppearPlus = @('animType', 'FloorSetup', 'StartEffect')" in contract
      and "ffxPlusBase = @('floor', 'duration')" in contract
      and "'TweenOpacity', 'moveTweens'" in contract)

# ---------------------------------------------------------------- ③ 字符集
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def unescape(raw):
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt in ("n", "r", "t", "0"):
                i += 2
                continue
            if nxt in ('"', "\\", "'"):
                out.append(nxt)
                i += 2
                continue
            if nxt == "u" and i + 5 < len(raw):
                try:
                    out.append(chr(int(raw[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            out.append(nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


needed = set()
for name in sorted(os.listdir(SRC)):
    if not name.endswith(".cs") or name == "UmmFontPrewarmChars.cs":
        continue
    for match in LITERAL.finditer(read(os.path.join(SRC, name))):
        for ch in unescape(match.group(1)):
            if ch in WHITESPACE or ord(ch) < 0x20:
                continue
            needed.add(ch)

chars_cs = read(os.path.join(SRC, "UmmFontPrewarmChars.cs"))
payload_match = re.search(r'Characters\s*=\s*\n\s*"((?:[^"\\]|\\.)*)";', chars_cs)
if not payload_match:
    check("UmmFontPrewarmChars.cs 可解析", False)
else:
    prewarmed = set(unescape(payload_match.group(1)))
    missing = sorted(needed - prewarmed)
    check("字体预热字符集覆盖全部面板文案（共 %d 字）" % len(needed),
          not missing,
          "缺 " + "".join(missing[:40]) if missing else "")

# ---------------------------------------------------------------- ④ 版本 / dll / zip
try:
    with io.open(INFO, encoding="utf-8") as handle:
        info = json.load(handle)
    check("Info.json 版本 = 2.50.77", info.get("Version") == "2.50.77", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if not os.path.exists(DLL):
    check("部署 dll 存在", False, DLL)
else:
    with open(DLL, "rb") as handle:
        blob = handle.read()
    check("部署 dll 体积合理（%d B）" % len(blob), len(blob) > 300000)
    for text in ["聚拢前先藏起来",
                 "散开的格子开局不可见，球到前才聚回来并淡入；关掉则散开即可见（满屏乱方块）",
                 "出现动画「先藏后聚」已启用"]:
        check("dll 含新文案「%s」" % text[:14], blob.find(text.encode("utf-16-le")) >= 0)

if not os.path.exists(ZIP):
    check("zip 存在（%s）" % os.path.basename(ZIP), False, ZIP)
else:
    with zipfile.ZipFile(ZIP) as handle:
        names = set(handle.namelist())
    for need in ["devmode.dll", "Info.json", "README.md", "更新说明.md"]:
        check("zip 含 %s" % need, need in names)

# ---------------------------------------------------------------- 汇总
passed = sum(1 for ok, _, _ in RESULTS if ok)
total = len(RESULTS)
for ok, name, detail in RESULTS:
    if not ok:
        print("FAIL  %s%s" % (name, ("  <- " + detail) if detail else ""))
print("-" * 60)
print("%d / %d PASS" % (passed, total))
sys.exit(0 if passed == total else 1)
