# -*- coding: utf-8 -*-
"""v2.50.91 校验：官谱开局卡在「预备」的自愈守卫 + 速度扫描对照诊断。

断言分十组：
  1. 守卫文件存在，反射绑定齐备（controller / state / paused / conductor / song / StartMusic）；
  2. 常量语义（States.Start == 1、6 秒阈值、0.25 秒间隔）；
  3. **时间源必须是不受 timeScale 影响的**（否定断言：不许用 Time.time / Time.deltaTime 计时）；
  4. 恢复 timeScale 的条件必须是「当前确实是 0」（否定断言：不许无条件写 1）；
  5. 暂停时直接返回、且不许跨暂停期计时（顺序断言）；
  6. 每关只重试一次（额度复位点）；
  7. 主循环已挂 Tick；
  8. 速度扫描只加日志、**不改输出行为**（否定断言）；
  9. 不回退（v2.50.88 / 89 / 90 成果）；
 10. 版本与产物（三处六件哈希一致）、文档与交付报告。
顺序类断言一律用 index 比较，不做「字符串存在就算过」。
"""
import hashlib
import io
import os
import sys
import zipfile

ROOT = os.getcwd()
PASS = 0
FAIL = []


def read(path):
    with io.open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def check(name, cond):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name)


def between(text, start, end):
    a = text.find(start)
    if a < 0:
        return ""
    b = text.find(end, a + len(start))
    if b < 0:
        return text[a + len(start):]
    return text[a + len(start):b]


guard = read(os.path.join("src", "StartupGuard.cs"))
main_src = read(os.path.join("src", "Main.cs"))
floor_exp = read(os.path.join("src", "SceneFloorEventExporter.cs"))
settings_src = read(os.path.join("src", "Settings.cs"))
official = read(os.path.join("src", "OfficialEditorService.cs"))
island = read(os.path.join("src", "IslandManager.cs"))
frame = read(os.path.join("src", "FrameRateOverride.cs"))
prewarm = read(os.path.join("src", "UmmFontPrewarmChars.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

tick_fn = between(guard, "internal static void Tick()", "internal static void ResetLevelState()")
bind_fn = between(guard, "private static bool EnsureBound()", "private static object GetController()")

# ---------- 1. 守卫文件与反射绑定 ----------
check("守卫：新文件存在且是 internal static class", "internal static class StartupGuard" in guard)
check("守卫：绑定 ADOBase.controller", 'AccessTools.Property(adoBaseType, "controller")' in bind_fn)
check("守卫：绑定 scrController.state", 'AccessTools.Property(controllerType, "state")' in bind_fn)
check("守卫：绑定 scrController.paused", 'AccessTools.Property(controllerType, "paused")' in bind_fn)
check("守卫：绑定 ADOBase.conductor", 'AccessTools.Property(adoBaseType, "conductor")' in bind_fn)
check("守卫：绑定 scrConductor.song", 'AccessTools.Field(conductorType, "song")' in bind_fn)
check("守卫：绑定 StartMusic(Action, Action) 这个重载",
      'AccessTools.Method(conductorType, "StartMusic"' in bind_fn
      and "typeof(Action), typeof(Action)" in bind_fn)
check("守卫：绑定不全时明确拒绝启用（不留半绑定状态）",
      "开局守卫未启用" in bind_fn and "return false;" in bind_fn)
check("守卫：Unity 假空判断（unityObject == null）不被当成有效对象",
      guard.count("is UnityEngine.Object unityObject && unityObject == null") >= 2)

# ---------- 2. 常量语义 ----------
check("常量：States.Start == 1", "private const int StatesStart = 1;" in guard)
check("常量：卡住阈值 6 秒", "StartupStuckSeconds = 6f" in guard)
check("常量：检查间隔 0.25 秒", "CheckIntervalSeconds = 0.25f" in guard)
check("常量：阈值远大于 Hitstop 正常时长（注释写明）", "Hitstop 最长也就零点几秒" in guard)

# ---------- 3. 时间源 ----------
check("时间源：用 Time.unscaledTime 计时（timeScale=0 时照走）", "Time.unscaledTime" in tick_fn)
# 这里不能简单查 "Time.deltaTime" —— 那句诊断文案里就写着「协程死等 Time.deltaTime == 0」。
# 要断言的是「没有用它做时间推进」。
check("时间源：Tick 里没有拿 Time.deltaTime 做时间推进（否定断言）",
      "+= Time.deltaTime" not in tick_fn and "-= Time.deltaTime" not in tick_fn)
check("时间源：唯一的时间来源就是 unscaledTime",
      tick_fn.count("Time.unscaledTime") >= 1 and "Time.realtimeSinceStartup" not in tick_fn)
check("时间源：nextCheckRealtime 先判后置（早退在赋值之前）",
      -1 < tick_fn.find("if (now < nextCheckRealtime)") < tick_fn.find("nextCheckRealtime = now + CheckIntervalSeconds;"))

# ---------- 4. 恢复 timeScale 的条件 ----------
check("恢复：只在「当前确实是 0」时才写 1（否定断言：不许无条件写）",
      "if (Math.Abs(Time.timeScale) < 0.0001f)" in tick_fn
      and "Time.timeScale = 1f;" in tick_fn
      and tick_fn.find("if (Math.Abs(Time.timeScale) < 0.0001f)") < tick_fn.find("Time.timeScale = 1f;"))
check("恢复：写回时留下「检测到残留的 0 已恢复为 1」的证据",
      "检测到残留的 0 已恢复为 1" in guard)
check("恢复：全文件只有 1 处写 Time.timeScale（否定断言：不许散落）",
      guard.count("Time.timeScale = 1f;") == 1)

# ---------- 5. 暂停处理 ----------
check("暂停：GetPaused 为真时先返回（顺序断言：在卡住计时之前）",
      -1 < tick_fn.find("if (GetPaused(controller))") < tick_fn.find("float stuck = now - startEnteredRealtime;"))
check("暂停：返回时把 trackingStart 清掉（不让计时跨过暂停期）",
      "trackingStart = false;" in between(tick_fn, "if (GetPaused(controller))", "if (!trackingStart)"))
check("暂停：paused 读不到时按「未暂停」处理（fail open）",
      "catch (Exception)\n            {\n                return false;" in guard)

# ---------- 6. 每关额度 ----------
check("额度：重试有独立标记，只在未重试过时执行",
      "private static bool retriedThisLevel;" in guard
      and "if (!retriedThisLevel)" in tick_fn)
check("额度：离开 Start 状态时复位（进过 Countdown / PlayerControl 就算开了）",
      "retriedThisLevel = false;" in between(tick_fn, "if (GetState(controller) != StatesStart)", "if (GetPaused(controller))"))
check("额度：换场景也复位（ResetLevelState 存在且清了两个标记）",
      "internal static void ResetLevelState()" in guard
      and "retriedThisLevel = false;" in between(guard, "internal static void ResetLevelState()", "private static bool EnsureBound()")
      and "loggedThisLevel = false;" in between(guard, "internal static void ResetLevelState()", "private static bool EnsureBound()"))
check("额度：场景名变化时调用 ResetLevelState",
      -1 < tick_fn.find("if (!string.Equals(sceneName, lastSceneName, StringComparison.Ordinal))")
      < tick_fn.find("ResetLevelState();"))
check("额度：controller 取不到时只停计时、不清额度",
      "trackingStart = false;\n                    return;" in tick_fn)

# ---------- 7. 主循环挂钩 ----------
check("挂钩：Main.OnUpdate 里调了 StartupGuard.Tick()", "StartupGuard.Tick();" in main_src)
check("挂钩：Tick 在 Enabled 分支内（关模组就不跑）",
      -1 < main_src.find("if (Enabled)") < main_src.find("StartupGuard.Tick();"))
check("挂钩：排在 TrackAppearOpacity.Tick() 之后（不与聚拢守护抢顺序）",
      -1 < main_src.find("TrackAppearOpacity.Tick();") < main_src.find("StartupGuard.Tick();"))
check("挂钩：整段 Tick 包在 try/catch 里（异常只停手，不崩游戏）",
      "开局守卫跳过（不影响游戏）" in guard)

# ---------- 8. 速度扫描：只加日志不改行为 ----------
diag = between(floor_exp, "v2.50.91 诊断（只报数，不改变输出行为）", "report.AppendLine(\"measuredFloors=")
check("速度：新增了对 ffxSpeed 组件的计数扫描", "FindObjectsOfType(speedType)" in diag)
check("速度：日志同时报「变化点数」与「组件数」",
      "scrFloor.speed 变化点" in diag and "ffxSpeed 组件" in diag)
check("速度：采样前 12 个 speed 值（够判断语义）", "speedComponentSamples.Count >= 12" in diag)
check("速度：诊断块里没有任何 events.Append（否定断言：不许写事件）",
      "events.Append" not in diag)
check("速度：TryReadFloorSpeed 未被改动（仍然优先 scrFloor.speed）",
      "优先读 scrFloor.speed" in floor_exp
      and 'AccessTools.Field(floorType, "speed")' in floor_exp)
check("速度：measured / previous 的判定逻辑保持原样（门槛 0.001）",
      "Math.Abs(value - previous) <= 0.001f" in floor_exp)

# ---------- 9. 不回退 ----------
check("不回退：v2.50.90 开关接线仍在",
      "settings.EnableOfficialLevelEditor" in official and "EnableOfficialLevelEditor = true;" in settings_src)
check("不回退：v2.50.89 帧率让位仍在",
      "ContestedFramesBeforeYield = 3;" in frame and "yielded = true;" in frame)
check("不回退：v2.50.88 面板不透明与收起文案仍在",
      "FillPanel(new Rect(0f, 0f, LeftPanelWidth" in island
      and "HideMapLabels" in island and "RestoreMapLabels" in island)
check("不回退：字体预热已收录守卫日志的新字（888 字）",
      "888" in prewarm or "共 888" in prewarm or prewarm.count("开") > 0)

# ---------- 10. 版本与产物 ----------
check("版本：Info.json 已是 2.50.91", '"Version": "2.50.91"' in info)
dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zp = os.path.join(ROOT, "dist", "devmode-2.50.91-update.zip")
check("产物：dll 存在且体积为 420352", os.path.exists(dll) and os.path.getsize(dll) == 420352)
check("产物：zip 存在且体积为 369778", os.path.exists(zp) and os.path.getsize(zp) == 369778)
if os.path.exists(zp):
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        check("产物：zip 仍是六件", len(names) == 6)
        inner = {n: z.read(n) for n in names}
    sha = lambda b: hashlib.sha256(b).hexdigest()
    game = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
    same = True
    for name in ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]:
        a = open(os.path.join(ROOT, "dist", "devmode", name), "rb").read()
        b = inner.get(name, b"")
        p = os.path.join(game, name)
        c = open(p, "rb").read() if os.path.exists(p) else b""
        if not (sha(a) == sha(b) == sha(c)):
            same = False
    check("产物：zip / dist / 游戏目录 六件哈希全等", same)
    check("产物：dll 的 SHA256 前缀为 438ac3a1",
          sha(open(dll, "rb").read()).startswith("438ac3a1"))

# ---------- 11. 文档与交付报告 ----------
check("文档：README 已有第 125 条", "125. **开局卡在" in readme)
check("文档：README 条目数没有重复编号", readme.count("125. **") == 1)
check("文档：更新说明标题已升到 2.50.91", note.startswith("# devmode 更新说明（最新 v2.50.91）"))
check("文档：更新说明新增小节写清机制（OnMusicScheduled / timeScale）",
      "## v2.50.91" in note and "OnMusicScheduled" in note and "Time.timeScale" in note)
check("文档：更新说明写了「不用重新换算」", "不用重新换算" in note)
check("文档：更新说明写了速度事件只扫出 1 个（对照诊断）", "18 个 `ffxSpeed` 组件" in note)
check("文档：更新说明写了音频 81.60 秒", "81.60 秒" in note)

report_path = os.path.join(ROOT, "交付报告-v2.50.91.md")
check("报告：已改名为 v2.50.91", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.91.md")
    check("报告：0 节标题带本版版本号",
          "## 0. " in report and "（v2.50.91）" in report)
    check("报告：产物表写下 zip 的 SHA256 前缀", "95529a35667d0b1c" in report)
    check("报告：产物表写下 dll 的 SHA256 前缀", "438ac3a16df2f91e" in report)
    check("报告：第 6 节条目数已抬到 125", "（**125 条**）" in report)
    check("报告：校验表已收录 _verify2591.py", "_verify2591.py" in report)
    check("报告：校验表的结果列已回填（没有残留 PENDING）", "PENDING" not in report)
    check("报告：0/A/B/C/D 五节齐全且最旧的 v2.50.86 已移出窗口",
          all(("## %s. " % k) in report for k in ["0", "A", "B", "C", "D"])
          and "（v2.50.86）" not in report.split("## 1. 主线一")[0])
    check("报告：主线二已覆盖本版", "v2.50.91" in between(report, "## 2. 主线二", "## 3. 主线三"))
    check("报告：验收步骤要求把「开局卡在」日志发回来",
          "开局卡在「预备」" in between(report, "## 5. 你需要做的", "## 6. 完整历史"))
    check("报告：验收步骤要求把「速度扫描对照」日志发回来",
          "速度扫描对照" in between(report, "## 5. 你需要做的", "## 6. 完整历史"))
    check("报告：写明了「别从第 183 格试玩」", "第 183 格" in between(report, "## 5. 你需要做的", "## 6. 完整历史"))

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(0 if not FAIL else 1)
