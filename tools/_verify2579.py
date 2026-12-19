# -*- coding: utf-8 -*-
"""v2.50.79 校验：聚拢（Assemble）档「未到出现时刻一律不可见」。

用户诉求（本段）：
  ① 「这些轨道太提前显示了」（Nightingale 工坊 3656028222 三球换算件实拍截图）；
  ② 追问距离 → 「离球很远，十几格外」。

放大截图确认：远处是一条**连续、完全不透明**的轨道（格子原位），球旁另有几个被甩开的旋转方块
⇒ 不是「朝前几格」调得不够小，是「该隐藏的格子压根没进入未出现态」。

根因（反编译 .decompile_all/Assembly-CSharp.decompiled.cs，行号为该文件）：
  ① Assemble / Assemble_Far 的未出现态只由 ffxFloorAppearPlus.FloorSetup()（69502-69551）写进
     transform，且**只改位置 / 旋转、不碰透明度**（只有 Fade 分支才 TweenOpacity(0,0)，69539-69541）；
  ② 而 FloorSetup 只被 ffxFloorAppearPlus.ScrubToTime()（69496-69500）调用，ScrubToTime 又只被
     scrVfxPlus.ScrubToTime（63170-63190）调用，PrepVfx 里那次全局刮擦**只在 seqID == 0 时发生**
     （23840-23843）；
  ③ 编辑器里 seqID 很可能不是 0：scnEditor.Play()（44785-44833）把 `num = 选中格的 seqID`
     传给 `customLevel.Play(num)`；ResetCustomLevel(bool remakeFloors = false)（28198）默认 false。
  ⇒ 断一环，全谱 FloorSetup 一次都不跑 ⇒ 聚拢格原位 + 不透明 ⇒ 远处轨道全部可见。
  ④ 事件侧也指望不上：TrackDensityAnimator.cs 只在 `segAppear == "Fade"` 时才插 MoveTrack 预隐藏
     （assemble 段故意不插），所以聚拢档的可见性 100% 押在运行时补丁上，而 v2.50.77 的补丁
     恰好挂在 FloorSetup 上 —— 没有挂载点就救不了。

v2.50.79 修法（三条互补链路，见 src/TrackAppearOpacity.cs）：
  A. scnGame.PrepVfx(List<scrFloor>, int, …) 的 Postfix → 把「起点之后、startTime 还没到」的
     聚拢格当场压成透明并记进守护表（判据 startTime > floors[seqID].entryTime）；
  B. 每帧守护 TrackAppearOpacity.Tick()（Main.OnUpdate 调用）→ 守护表里还没 triggered 的格子，
     只要 opacity > 0 就压回 0（谁点亮都不好使）；
  C. FloorSetup 的 Postfix（v2.50.77 原有）→ 覆盖拖时间轴 / seqID == 0 的刮擦路径。

断言：
  ① 源码链路 —— 三条链路 / 关键字段 / 过滤判据 / 失败兜底 / 面板与报告文案；
  ② 一致性 —— 聚拢档「事件侧仍不预隐藏」的前提未被误改；Ahead/Behind 口径未回退；契约已扩；
  ③ 字体预热字符集 —— 覆盖 src/*.cs 全部字面量字符；
  ④ 部署产物 —— 版本号、dll 新文案（UTF-16LE）、zip 四件。

用法： python tools/_verify2579.py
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
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.79-update.zip")
INFO = os.path.join(ROOT, "Info.json")
CONTRACT = os.path.join(ROOT, "tests", "verify-game-contract.ps1")

WHITESPACE = set(" \t\r\n\u3000")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))


def read(path):
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


# ---------------------------------------------------------------- ① 源码链路
appear = read(os.path.join(SRC, "TrackAppearOpacity.cs"))
settings = read(os.path.join(SRC, "Settings.cs"))
density = read(os.path.join(SRC, "TrackDensityAnimator.cs"))
main_cs = read(os.path.join(SRC, "Main.cs"))
contract = read(CONTRACT)

check("TrackAppearOpacity 仍在（v2.50.77 模块未被删）", "internal static class TrackAppearOpacity" in appear)

# —— 链路 A：PrepVfx 收集 ——
check("链路 A：CollectAndHide(floorsObj, seqID) 存在",
      "internal static void CollectAndHide(object floorsObj, int seqID)" in appear)
check("链路 A：挂的是 PrepVfx 静态方法",
      "internal static MethodBase PrepVfxTarget()" in appear)
check("链路 A：PrepVfx 目标按候选类名找（scnGame / scrCustomLevel）",
      'string[] candidates = { "scnGame", "scrCustomLevel" };' in appear)
check("链路 A：按参数个数 4 区分同名重载",
      'm.Name == "PrepVfx" && m.GetParameters().Length == 4' in appear)
check("链路 A：Postfix 取到 floors( __0 ) 与 seqID( __1 )",
      "Postfix(object __0, int __1)" in appear)
check("链路 A：准备时就把未到时刻的格压成透明",
      "TweenOpacity(floor, 0f, 0f);\n                    _guarded.Add(eff);" in appear)
check("链路 A：起点之后才守护（st <= t0 跳过）", "if (st <= t0)" in appear)
check("链路 A：起点用 floors[seqID].entryTime", "double t0 = AsDouble(_entryTimeField, floors[startIdx], 0.0);" in appear)
check("链路 A：已 triggered 的格不动（skippedTriggered 统计）", "skippedTriggered++;" in appear)

# —— 链路 B：每帧守护 ——
check("链路 B：Tick() 存在", "internal static void Tick()" in appear)
check("链路 B：守护表 _guarded", "private static readonly List<object> _guarded = new List<object>();" in appear)
check("链路 B：已 triggered ⇒ 移出守护表", "if (AsBool(_triggeredField, eff, true))" in appear)
check("链路 B：到点 ⇒ 移出守护表（交给游戏 reveal）",
      "if (now >= AsDouble(_startTimeField, eff, 0.0))" in appear)
check("链路 B：被重新点亮就压回 0", "if (AsFloat(_opacityField, floor, 0f) > 0.001f)" in appear)
check("链路 B：拿当前曲目位置（songposition_minusi）",
      '_posGetter = AccessTools.PropertyGetter(condType, "songposition_minusi");' in appear)
check("链路 B：取不到时间就放弃守护（fail open，绝不卡住关卡）",
      "return double.PositiveInfinity;" in appear)

# —— 链路 C：FloorSetup 兜底（v2.50.77 原有）——
check("链路 C：FloorSetup 的 Postfix 仍在", "internal static void HideIfAssemble(object instance)" in appear)
check("链路 C：StartEffect 的 Postfix 仍在（聚拢 + 淡入）",
      "internal static void RevealIfAssemble(object instance)" in appear)
check("三条链路的目标方法都从 Probe 里取（不再依赖 scrPlanet 类型查找）",
      "List<MethodInfo> all = AccessTools.GetDeclaredMethods(_appearType);" in appear)

# —— 关键判据 & 反射面 ——
check("只看 Assemble / Assemble_Far（其它位移动画本来就 scale=0 不可见）",
      'return name == "Assemble" || name == "Assemble_Far";' in appear)
for field in ["_startTimeField", "_triggeredField", "_condField", "_plusEffectsField",
              "_entryTimeField", "_opacityField"]:
    check("新反射字段已缓存 %s" % field, field + " = AccessTools.Field(" in appear)
check("反射 startTime / triggered / cond 来自 ffxPlusBase（基类 public 实例字段）",
      '_startTimeField = AccessTools.Field(_appearType, "startTime");' in appear
      and '_triggeredField = AccessTools.Field(_appearType, "triggered");' in appear
      and '_condField = AccessTools.Field(_appearType, "cond");' in appear)
check("GetDeclaredMethods 返回 List<MethodInfo>（Harmony 2.x 签名）",
      "List<MethodInfo> all = AccessTools.GetDeclaredMethods(" in appear
      and "MethodInfo[] all = AccessTools.GetDeclaredMethods(" not in appear)

# —— Main 接入 ——
check("Main.OnUpdate 里每帧调用守护", "TrackAppearOpacity.Tick();" in main_cs)
_onupdate_lo = main_cs.index("private static void OnUpdate(ModEntry modEntry, float deltaTime)")
_onupdate_hi = main_cs.index("private static bool OnToggle(ModEntry modEntry, bool value)")
_tick_at = main_cs.index("TrackAppearOpacity.Tick();")
check("守护调用落在 OnUpdate 里（Enabled 分支内、OnToggle 之前）",
      _onupdate_lo < _tick_at < _onupdate_hi)
check("面板文案改为「未到出现时刻的格子（含聚拢档）全谱不可见」",
      "未到出现时刻的格子（含聚拢档）全谱不可见" in main_cs)
check("旧面板文案已替换", "散开的格子开局不可见，球到前才聚回来并淡入；关掉则散开即可见（满屏乱方块）" not in main_cs)

check("Settings 开关未改名（默认开）", "public bool TrackAppearHideAhead = true;" in settings)
check("Settings 注释已更新到 v2.50.79", "v2.50.79 改成三条互补链路" in settings)

check("换算报告文案改为「运行时守护压成透明」",
      "v2.50.79：未到时刻由运行时守护压成透明" in density)
check("旧报告文案「球到前 4 格出现，不预隐藏」已不存在",
      "球到前 4 格出现，不预隐藏" not in density)

# ---------------------------------------------------------------- ② 一致性
check("聚拢档事件侧仍「不预隐藏」的前提未被误改（预隐藏只给 Fade）",
      density.count('if (segAppear == "Fade")') == 1)
check("AheadBeats 口径未回退（2.667 拍）", "internal float AheadBeats = 2.667f;" in density)
check("BehindBeats 口径未回退（1.333 拍）", "internal float BehindBeats = 1.333f;" in density)

check("契约：ffxPlusBase 已含 startTime / startEffectOffset / triggered / cond",
      "'startTime', 'startEffectOffset', 'triggered', 'cond'" in contract)
check("契约：scnGame 已含 PrepVfx",
      "scnGame = @('instance', 'LoadAndPlayLevel', 'PrepVfx')" in contract)
check("契约：scrVfxPlus 已含 effects / ScrubToTime",
      "scrVfxPlus = @('get_instance', 'effects', 'Reset', 'ScrubToTime', 'Update')" in contract)
check("契约：.ps1 保持纯 ASCII（PS 5.1 按 ANSI 解码，汉字次字节可能撞上引号 ⇒ 语法解析失败）",
      all(ord(c) < 0x7f for c in contract))
check("契约：scrFloor 已含 plusEffects / entryTime / opacity / startPos / startRot",
      "'plusEffects', 'entryTime', 'opacity', 'opacityVal', 'startPos', 'startRot', 'tweenRot'" in contract)
check("契约：scrConductor 已含 songposition_minusi 取器",
      "'get_songposition_minusi'" in contract)
check("契约：语义断言 —— PrepVfx 仍调用 scrVfxPlus.ScrubToTime（根因钉住）",
      "scrVfxPlus::ScrubToTime" in contract and "scnGame.PrepVfx no longer calls" in contract)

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
    check("Info.json 版本 = 2.50.79", info.get("Version") == "2.50.79", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if not os.path.exists(DLL):
    check("部署 dll 存在", False, DLL)
else:
    with open(DLL, "rb") as handle:
        blob = handle.read()
    check("部署 dll 体积合理（%d B）" % len(blob), len(blob) > 300000)
    for text in ["聚拢守护（准备）", "聚拢守护（运行）",
                 "未到出现时刻的格子（含聚拢档）全谱不可见"]:
        check("dll 含新文案「%s」" % text[:12], blob.find(text.encode("utf-16-le")) >= 0)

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
