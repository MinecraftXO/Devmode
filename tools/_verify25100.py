# -*- coding: utf-8 -*-
"""v2.50.100 校验：帧率接管请回来 + 面板 IMGUI 结构崩溃修掉 + 诊断按场景。

断言分九组：
  1. 恢复：`FrameRateOverride.cs` 必须回来（含 Update / Restore / 冷却 / 争用诊断）；
  2. 接线：Main 里字段、构造、每帧 Update（裹 try）、两处 Restore 都在；
  3. 面板：只留一个「解除帧率限制」开关；「关闭 VSync」「目标帧率」控件不许再出现；
  4. 结构稳定器：结构快照 / 延迟生效 / try-finally 兜底 / 分组与 GUIClip 计数；
  5. UmmTheme：OpenGroupCount 三处加减；
  6. FrameBudget：SceneTableLine + NoteScene + 日志与快照都带上按场景；
  7. 配置：Settings 三字段保留、注释改为「已恢复」；
  8. 不回退：诊断两行 / 快照按钮 / 补开链路 / 旧格式迁移 / 岛屿管理器兜底都还在；
  9. 版本产物与文档三件：Info.json 2.50.100、dll / zip 体积与哈希、六件三处全等。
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


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    with open(path, "rb") as f:
        return sha_bytes(f.read())


maincs = read(os.path.join("src", "Main.cs"))
settings = read(os.path.join("src", "Settings.cs"))
theme = read(os.path.join("src", "UmmTheme.cs"))
budget = read(os.path.join("src", "FrameBudget.cs"))
fro = read(os.path.join("src", "FrameRateOverride.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))
report = read("交付报告-v2.50.100.md")

# ---------- 1. 恢复 ----------
check("恢复：src/FrameRateOverride.cs 存在", os.path.exists(os.path.join(ROOT, "src", "FrameRateOverride.cs")))
check("恢复：含 internal void Update(Settings", "internal void Update(Settings settings)" in fro)
check("恢复：含 internal void Restore()", "internal void Restore()" in fro)
check("恢复：含 VSync 写冷却常量", "VsyncWriteCooldownSeconds" in fro)
check("恢复：含争用诊断（Contested）", "internal bool Contested" in fro)
check("恢复：头注写明 v2.50.100 请回来的理由", "v2.50.100：删了一版又请回来" in fro)
check("恢复：头注引用日志原文「接管前 10000 / 1」", "接管前 10000 / 1" in fro)
check("恢复：命名空间仍是 ADOFAIMemorySwitches", "namespace ADOFAIMemorySwitches" in fro)

# ---------- 2. 接线 ----------
check("接线：Main 有 frameRateOverride 字段", "private static FrameRateOverride frameRateOverride;" in maincs)
check("接线：Main 构造了实例", "frameRateOverride = new FrameRateOverride();" in maincs)
check("接线：每帧 Update 在 try 里", "frameRateOverride?.Update(Settings);" in maincs
      and "catch (Exception frameRateException)" in maincs)
check("接线：两处 Restore 都在", maincs.count("frameRateOverride?.Restore();") == 2)
check("接线：Restore 紧跟 gameTitleOverride?.Restore()",
      maincs.count("gameTitleOverride?.Restore();\n\t\t\tframeRateOverride?.Restore();") >= 1)

# ---------- 3. 面板 ----------
check("面板：卡片改名「帧率（解锁上限 / 诊断）」", 'CardGroup("basic.framerate", "帧率（解锁上限 / 诊断）"' in maincs)
check("面板：只有一个「解除帧率限制」开关", maincs.count('"解除帧率限制"') == 1)
check("面板：不再有「关闭 VSync」控件", '"关闭 VSync"' not in maincs)
check("面板：不再有 UmmTheme.Slider 目标帧率控件", "UmmTheme.Slider(Settings.TargetFrameRate" not in maincs)
check("面板：有一行实时只读值（读 targetFrameRate / vSyncCount）",
      'GUILayout.Label("现在：targetFrameRate=" + Application.targetFrameRate' in maincs)
check("面板：说明两个值在 Settings.xml 里改", "两个值在 Settings.xml 里改" in maincs)

# ---------- 4. 结构稳定器 ----------
check("稳定器：RefreshStructSnapshot 存在且被 Layout 趟调用",
      "private static void RefreshStructSnapshot()" in maincs
      and "guiEvent.type == EventType.Layout" in maincs)
check("稳定器：ApplyPendingUiState 存在", "private static void ApplyPendingUiState()" in maincs)
check("稳定器：页签改为 pendingPanelTab", "pendingPanelTab = captured;" in maincs and "panelTab = captured;" not in maincs)
check("稳定器：折叠改为 pendingCardExpanded",
      "pendingCardExpanded[key] = wanted;" in maincs and "return expanded;" in maincs)
check("稳定器：标题输入框不再用 if (Settings.EnableGameTitle) 包着（否定）",
      "if (Settings.EnableGameTitle)\n\t\t\t{\n\t\t\t\tSettings.GameTitleText" not in maincs)
check("稳定器：标题输入框改为永远画 + GUI.enabled", "GUI.enabled = structShowTitleField;" in maincs)
check("稳定器：Worlds 列表读快照（structFolders）",
      "foreach (LevelAssets.FolderScan folder in structFolders)" in maincs
      and "structFolders.Length > structFolderShown" in maincs)
check("稳定器：状态行读快照", "structLoadStatus.Length > 0" in maincs and "structExportStatus.Length > 0" in maincs)
check("稳定器：面板体有 try", "\t\tbool panelBodyDone = false;\n\t\ttry\n" in maincs)
check("稳定器：面板体有 catch + LogPatchFailure", 'LogPatchFailure("UMM 面板 OnGUI", panelException);' in maincs)
check("稳定器：finally 里收分组与 GUIClip",
      "CloseOrphanGroups();" in maincs and "while (openScrolls > 0)" in maincs)
check("稳定器：EndScrollTracked / CloseOrphanGroups 定义", "private static void EndScrollTracked()" in maincs
      and "private static void CloseOrphanGroups()" in maincs)
check("稳定器：主滚动区与嵌套滚动区都计数", maincs.count("openScrolls++;") == 2)
check("稳定器：水平分组统一走 Begin/EndHorizontalGroup",
      "private static void BeginHorizontalGroup()" in maincs
      and "private static void EndHorizontalGroup()" in maincs
      and maincs.count("BeginHorizontalGroup();") >= 10
      # 裸调用只剩两个助手自己的实现体（Begin/End 各一处），其余全走助手
      and maincs.count("GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());") == 1
      and maincs.count("GUILayout.EndHorizontal();") == 1)
check("稳定器：CloseOrphanGroups 用 UmmTheme.OpenGroupCount", "UmmTheme.OpenGroupCount" in maincs)

# ---------- 5. UmmTheme ----------
check("主题：OpenGroupCount 字段", "internal static int OpenGroupCount;" in theme)
check("主题：BeginCard / BeginBody 各 +1", theme.count("OpenGroupCount++;") == 2)
check("主题：EndCard / EndBody 各 -1", theme.count("OpenGroupCount--;") == 2)

# ---------- 6. FrameBudget 按场景 ----------
check("诊断：SceneTableLine 存在", "internal static string SceneTableLine" in budget)
check("诊断：NoteScene 记账", "private static void NoteScene(string scene, float fps)" in budget)
check("诊断：聚合时按场景记一次", "NoteScene(CurrentSceneName(), Fps);" in budget)
check("诊断：低帧日志带按场景", '"｜" + (sceneTable ?? "")' in budget)
check("诊断：快照带按场景", 'sb.Append("｜").Append(sceneTable);' in budget)
check("诊断：面板显示「按场景」那一行", "structSceneTable.Length > 0" in maincs)
check("诊断：场景表文案以「按场景（本会话）：」开头", 'builder.Append("按场景（本会话）：");' in budget)

# ---------- 7. 配置 ----------
check("配置：EnableFrameRateOverride 字段仍在", "public bool EnableFrameRateOverride;" in settings)
check("配置：DisableVSync 字段仍在", "public bool DisableVSync = true;" in settings)
check("配置：TargetFrameRate 字段仍在", "public int TargetFrameRate = 1000;" in settings)
check("配置：注释改为「接管回来了」", "v2.50.100：接管回来了" in settings)
check("配置：注释写明本体默认 VSync=1", "游戏本体默认 VSync=1" in settings)

# ---------- 8. 不回退 ----------
check("不回退：诊断两行 + 快照按钮仍在",
      "FrameBudget.CaptureSnapshot();" in maincs and "抓一份性能快照（写进日志）" in maincs)
check("不回退：编辑器补开仍在", os.path.exists(os.path.join(ROOT, "src", "EditorReopenAfterExtract.cs")))
check("不回退：旧格式迁移仍在", os.path.exists(os.path.join(ROOT, "src", "PathDataMigrator.cs")))
check("不回退：岛屿管理器 Update 仍有兜底", "catch (Exception islandException)" in maincs)
check("不回退：补丁失败限流仍在", "internal static void LogPatchFailure(string patch, Exception exception)" in maincs)
check("不回退：帧率接管不再是无条件每帧写（含 EnableFrameRateOverride 早退）",
      "!settings.EnableFrameRateOverride" in fro)

# ---------- 9. 版本与产物 ----------
check("版本：Info.json 是 2.50.100", '"Version": "2.50.100"' in info)
check("版本：Info.json 保持 CRLF 9 处", io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.100-update.zip"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

check("产物：dll 存在", os.path.exists(os.path.join(ROOT, dll_rel)))
check("产物：zip 存在", os.path.exists(os.path.join(ROOT, zip_rel)))

dll_bytes = open(os.path.join(ROOT, dll_rel), "rb").read()
dll_sha = sha_bytes(dll_bytes)
zip_bytes = open(os.path.join(ROOT, zip_rel), "rb").read()
zip_sha = sha_bytes(zip_bytes)
dll_size = len(dll_bytes)
zip_size = len(zip_bytes)

check("产物：dll 体积 449,024", dll_size == 449024)
check("产物：zip 体积 397,673", zip_size == 397673)
check("产物：dll 里重新出现 FrameRateOverride 类名（UTF-8 #Strings）",
      b"FrameRateOverride" in dll_bytes)

six = ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]
with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
    names = sorted(n.replace("\\", "/") for n in zf.namelist() if not n.endswith("/"))
    check("产物：zip 恰好六件", names == sorted(six))
    check("产物：zip 内 Info.json 是 2.50.100", b'"Version": "2.50.100"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 132", "132. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.100 小节",
          "## v2.50.100" in zf.read("更新说明.md").decode("utf-8"))
    check("zip：六件与 dist 逐字节相同",
          all(sha_bytes(zf.read(n)) == sha_file(os.path.join(ROOT, "dist", "devmode", n)) for n in six))

if os.path.isdir(GAME):
    check("部署：六件与 dist 逐字节相同",
          all(os.path.exists(os.path.join(GAME, n))
              and sha_file(os.path.join(GAME, n)) == sha_file(os.path.join(ROOT, "dist", "devmode", n))
              for n in six))

# ---------- 文档三件 ----------
check("文档：更新说明置顶 v2.50.100 小节", note.lstrip().startswith("# devmode 更新说明（最新 v2.50.100）"))
check("文档：更新说明把 v2.50.99 那节标成「判断是错的」", "本节的判断是错的，已被 v2.50.100 推翻" in note)
check("文档：更新说明写明本体默认 VSync=1", "括号里才是本体默认" in note)
check("文档：README 有 132 条", "132. **诊断行里的数字" in readme)
check("文档：README 132 提到 GUIPlip 错误框", "You are pushing more GUIClips than you are popping" in readme)
check("文档：README 132 含三处触发", "8→9" in readme)
check("文档：README 132 提到按场景分开看", "必须按场景分开看" in readme)
check("文档：报告标题是 v2.50.100", report.startswith("# devmode v2.50.100 交付报告"))
check("文档：报告 0/A/B/C/D 五节齐",
      "## 0. 本版在做什么" in report and "## A. 回顾（v2.50.99）" in report
      and "## B. 回顾（v2.50.96）" in report and "## C. 回顾（v2.50.95）" in report
      and "## D. 回顾（v2.50.94）" in report)
check("文档：报告里 v2.50.93 已移出窗口", "## D. 回顾（v2.50.93）" not in report)
check("文档：报告写明上一版删错", "这一版删错了" in report)
check("文档：报告写明「自己刚写的值」这个坑", "本模组自己前几帧刚写进去的" in report)
check("文档：报告第 5 节写明要重启游戏", "重启游戏" in report and "不需要重新换算" in report)
check("文档：报告条目数写成 132 条", "**132 条**" in report)
check("文档：报告校验表含 _verify25100.py", "_verify25100.py" in report)
check("文档：报告产物节没有残留占位",
      "__DLL_" not in report and "__ZIP_" not in report and "__BAK__" not in report)

check("报告：dll 体积与真实一致", "{:,}".format(dll_size) in report)
check("报告：dll SHA 与真实一致", dll_sha in report)
check("报告：zip 体积与真实一致", "{:,}".format(zip_size) in report)
check("报告：zip SHA 与真实一致", zip_sha in report)

# ---------- 汇总 ----------
print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
if FAIL:
    print("失败 %d 项：" % len(FAIL))
    for f in FAIL:
        print("  - " + f)
    sys.exit(1)
