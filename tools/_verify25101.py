# -*- coding: utf-8 -*-
"""v2.50.101 校验：三段帧时间探针（脚本 / 收尾 / 等待）。

断言分九组：
  1. 新文件：`FramePhaseProbe.cs` 存在，三个锚点全名照抄源码；
  2. 失败安全：注入裹 catch、失败不 SetPlayerLoop、失败标记 Unavailable；
  3. 不踩 Unity 内部数组：subSystemList 必须「构造新数组再赋回」；
  4. 采样节奏：一帧三个样本同槽位，槽位推进只能在帧尾；
  5. 判据三档齐全；
  6. FrameBudget 接线：聚合里调、属性、日志行、快照；
  7. Main 接线：Install 在 Load、结构快照字段、面板那一行；
  8. 不回退：v2.50.99/100 的结论与稳定器、按场景、接管都还在；
  9. 版本产物与文档三件。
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


probe_rel = os.path.join("src", "FramePhaseProbe.cs")
probe = read(probe_rel) if os.path.exists(os.path.join(ROOT, probe_rel)) else ""
budget = read(os.path.join("src", "FrameBudget.cs"))
maincs = read(os.path.join("src", "Main.cs"))
info = read("Info.json")
report = read("交付报告-v2.50.101.md") if os.path.exists(os.path.join(ROOT, "交付报告-v2.50.101.md")) else ""

# ---------- 1. 新文件与锚点 ----------
check("探针：FramePhaseProbe.cs 存在", os.path.exists(os.path.join(ROOT, probe_rel)))
check("探针：命名空间是 ADOFAIMemorySwitches", "namespace ADOFAIMemorySwitches" in probe)
check("探针：锚点 Update.ScriptRunBehaviourUpdate 照抄",
      '"UnityEngine.PlayerLoop.Update+ScriptRunBehaviourUpdate"' in probe)
check("探针：锚点 PreLateUpdate.ScriptRunBehaviourLateUpdate 照抄",
      '"UnityEngine.PlayerLoop.PreLateUpdate+ScriptRunBehaviourLateUpdate"' in probe)
check("探针：锚点 PostLateUpdate.PlayerSendFrameComplete 照抄",
      '"UnityEngine.PlayerLoop.PostLateUpdate+PlayerSendFrameComplete"' in probe)
check("探针：用 PlayerLoop.GetCurrentPlayerLoop 取当前循环",
      "PlayerLoop.GetCurrentPlayerLoop()" in probe and "PlayerLoop.SetPlayerLoop(loop)" in probe)
check("探针：三个 mark 方法都是无参 void（PlayerLoopSystem.UpdateFunction 签名）",
      "private static void MarkScriptStart()" in probe
      and "private static void MarkLateEnd()" in probe
      and "private static void MarkFrameEnd()" in probe)

# ---------- 2. 失败安全 ----------
check("安全：Install 整体裹 try/catch", "try" in between(probe, "internal static void Install()", "private enum InsertMode"))
check("安全：注入失败写日志并说明游戏行为不变",
      "PlayerLoop 注入失败" in probe and "游戏行为不变" in probe)
check("安全：SetPlayerLoop 只在三个锚点至少命中一个时才调用",
      "if (!okScript && !okLate && !okFrame)" in probe
      and probe.find("PlayerLoop.SetPlayerLoop(loop);") > probe.find("if (!okScript && !okLate && !okFrame)"))

# ---------- 3. 不踩 Unity 内部数组 ----------
loop_body = between(probe, "private static bool InsertRecursive", "// ---- 三个探针")
check("数组：构造新数组再赋回（rebuilt.ToArray）", "node.subSystemList = rebuilt.ToArray();" in loop_body)
check("数组：子树替换也重建父数组（rebuilt[i] = child）", "rebuilt[i] = child;" in probe)
check("数组：不直接改 subSystemList 元素（否定）",
      "subSystemList[i] = addition" not in probe and "subSystemList[i] = system" not in probe)

# ---------- 4. 采样节奏 ----------
frame_end_body = between(probe, "private static void MarkFrameEnd()", "private static void Push(")
check("节奏：槽位推进在 MarkFrameEnd",
      "sampleIndex = (sampleIndex + 1) % MaxSamples;" in frame_end_body)
agg_body = between(probe, "internal static void Aggregate(float realtime)", "private static string Verdict()")
check("节奏：聚合里不许推进槽位（否定）", "sampleIndex" not in agg_body)
check("节奏：样本不足 30 帧不出数", "if (sampleCount < 30)" in agg_body)

# ---------- 5. 判据 ----------
check("判据：等待段最大且超 35% ⇒ CPU 在等", "CPU 在等 —— 上限由渲染/限帧决定" in probe)
check("判据：脚本段过半 ⇒ 找那个模组", "脚本开销为主 —— 找那个模组" in probe)
check("判据：收尾段 ≥40% ⇒ UI 太肥", "UI 收尾为主 —— Canvas 太肥" in probe)
check("判据：都不大时也给一句结论", "三段都不大 —— 分散开销" in probe)
check("文案：分段行格式照抄源码",
      '"分段：脚本 "' in probe and '" / 收尾 "' in probe and '" / 等待 "' in probe and '" ms（三段合计 "' in probe)

# ---------- 6. FrameBudget 接线 ----------
check("接线：FrameBudget 聚合里调用探针", "FramePhaseProbe.Aggregate(realtime);" in budget)
check("接线：FrameBudget 暴露 PhaseLine", "internal static string PhaseLine { get; private set; }" in budget)
check("接线：低帧日志带上分段",
      '(string.IsNullOrEmpty(PhaseLine) ? "" : "｜" + PhaseLine)' in budget)
check("接线：快照带上分段或安装失败原因",
      'sb.Append("｜分段探针=")' in budget and "FramePhaseProbe.InstallNote" in budget)

# ---------- 7. Main 接线 ----------
check("接线：Main.Load 里调 Install", "FramePhaseProbe.Install();" in maincs)
check("接线：结构快照字段 structPhaseLine", "private static string structPhaseLine = \"\";" in maincs)
check("接线：RefreshStructSnapshot 赋值", "structPhaseLine = FrameBudget.PhaseLine ?? \"\";" in maincs)
check("接线：面板画出分段行", "if (structPhaseLine.Length > 0)" in maincs)

# ---------- 8. 不回退 ----------
check("不回退：帧率接管仍在（FrameRateOverride.cs）", os.path.exists(os.path.join(ROOT, "src", "FrameRateOverride.cs")))
check("不回退：接管每帧调用仍在 try 里", "frameRateOverride?.Update(Settings);" in maincs)
check("不回退：面板只有一个「解除帧率限制」开关",
      maincs.count('UmmTheme.Switch(Settings.EnableFrameRateOverride, "解除帧率限制"') == 1)
check("不回退：「关闭 VSync」不再作为控件出现（否定）",
      'UmmTheme.Switch(Settings.DisableVSync' not in maincs)
check("不回退：IMGUI 结构稳定器仍在", "private static void RefreshStructSnapshot()" in maincs
      and "private static void CloseOrphanGroups()" in maincs
      and "pendingPanelTab" in maincs and "pendingCardExpanded" in maincs)
check("不回退：面板体 try/finally 兜底仍在", "UmmTheme.OpenGroupCount" in maincs and "openScrolls" in maincs)
check("不回退：按场景统计仍在", "SceneTableLine" in budget and "NoteScene" in budget)
check("不回退：官谱补开仍在", os.path.exists(os.path.join(ROOT, "src", "EditorReopenAfterExtract.cs")))
check("不回退：旧格式迁移仍在", os.path.exists(os.path.join(ROOT, "src", "PathDataMigrator.cs")))
check("不回退：README 条目 133 已写", "133. **" in read("README.md"))

# ---------- 9. 版本与产物 ----------
check("版本：Info.json 是 2.50.101", '"Version": "2.50.101"' in info)
check("版本：Info.json 保持 CRLF 9 处", io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.101-update.zip"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

check("产物：dll 存在", os.path.exists(os.path.join(ROOT, dll_rel)))
check("产物：zip 存在", os.path.exists(os.path.join(ROOT, zip_rel)))

dll_bytes = open(os.path.join(ROOT, dll_rel), "rb").read()
dll_sha = sha_bytes(dll_bytes)
zip_bytes = open(os.path.join(ROOT, zip_rel), "rb").read()
zip_sha = sha_bytes(zip_bytes)
dll_size = len(dll_bytes)
zip_size = len(zip_bytes)

check("产物：dll 体积 453,632", dll_size == 453632)
check("产物：zip 体积 402,045", zip_size == 402045)
check("产物：dll 里含 FramePhaseProbe 类名（UTF-8 #Strings）", b"FramePhaseProbe" in dll_bytes)
check("产物：dll 里含分段文案（UTF-16LE #US）", "分段：脚本 ".encode("utf-16-le") in dll_bytes)

six = ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]
with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
    names = sorted(n.replace("\\", "/") for n in zf.namelist() if not n.endswith("/"))
    check("产物：zip 恰好六件", names == sorted(six))
    check("产物：zip 内 Info.json 是 2.50.101", b'"Version": "2.50.101"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 133", "133. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.101 小节",
          "## v2.50.101" in zf.read("更新说明.md").decode("utf-8"))
    check("zip：六件与 dist 逐字节相同",
          all(sha_bytes(zf.read(n)) == sha_file(os.path.join(ROOT, "dist", "devmode", n)) for n in six))

if os.path.isdir(GAME):
    check("部署：六件与 dist 逐字节相同",
          all(os.path.exists(os.path.join(GAME, n))
              and sha_file(os.path.join(GAME, n)) == sha_file(os.path.join(ROOT, "dist", "devmode", n))
              for n in six))

# ---------- 文档三件 ----------
check("文档：报告 0/A/B/C/D 五节齐",
      "## 0. 本版在做什么" in report and "## A. 回顾（v2.50.100）" in report
      and "## B. 回顾（v2.50.99）" in report and "## C. 回顾（v2.50.96）" in report
      and "## D. 回顾（v2.50.95）" in report)
check("文档：报告里 v2.50.94 已移出窗口", "## D. 回顾（v2.50.94）" not in report)
check("文档：报告写明真凶是 LevelLibrary 玩家框", "默认头像动效" in report and "LevelLibrary" in report)
check("文档：报告写明对照实验与备份名", "settings.txt.bak_devmode_20261101_204833" in report)
check("文档：报告写明本次没有游玩场景", "scnSplash" in report and "scnLevelSelect" in report)
check("文档：报告写明三个实现坑", "subSystemList" in report and "槽位推进只能放在帧尾" in report)
check("文档：报告第 5 节写明要重启游戏", "重启游戏" in report and "不需要重新换算" in report)
check("文档：报告条目数写成 133 条", "**133 条**" in report)
check("文档：报告校验表含 _verify25101.py", "_verify25101.py" in report)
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
