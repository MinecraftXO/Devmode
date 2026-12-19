# -*- coding: utf-8 -*-
"""v2.50.96 校验：帧率诊断（先量清楚「谁在吃帧」）。

断言分七组：
  1. 采样：滑窗 240 帧 / 1 秒聚合 / 60fps 阈值 / 30 秒限流，参数都在；
  2. 计时：BeginModTick 在 TickUntangleJob 之前、EndModTick 在 if (Enabled) 之外（顺序断言）；
  3. 否定：每帧路径里不许出现 FindObjectsOfType（普查只在按钮回调里做一次）；
  4. 判据三档：<0.5ms / <10% / 否则，文案与分支都在；「其余」不许假装知道分项；
  5. 面板与不回退：诊断两行 + 快照按钮；v2.50.92 帧率不让位 / v2.50.94-95 补开链路未回退；
  6. 版本与产物：Info.json 2.50.96、dll / zip 体积与哈希、zip 六件、三处六件 SHA256 全等；
  7. 文档三件：更新说明 v2.50.96 小节、README 条目 130、报告 0/A/B/C/D。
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


def sha(data):
    return hashlib.sha256(data).hexdigest()


fb = read(os.path.join("src", "FrameBudget.cs"))
maincs = read(os.path.join("src", "Main.cs"))
settings = read(os.path.join("src", "Settings.cs"))
framerate = read(os.path.join("src", "FrameRateOverride.cs"))
reopen = read(os.path.join("src", "EditorReopenAfterExtract.cs"))
ffx = read(os.path.join("src", "SceneFfxEventExporter.cs"))
guard = read(os.path.join("src", "StartupGuard.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))
report = read("交付报告-v2.50.96.md")

# ---------- 1. 采样参数 ----------
check("采样：滑窗 240 帧", "private const int WindowFrames = 240;" in fb)
check("采样：每 1 秒聚合一次", "private const float AggregateSeconds = 1f;" in fb)
check("采样：低帧率阈值 16.7 ms（≈60 fps）", "private const float SlowFrameMs = 16.7f;" in fb)
check("采样：日志 30 秒限流（诊断自己不许刷日志）", "private const float SlowReportSeconds = 30f;" in fb)
check("采样：用 unscaledDeltaTime（不受暂停 / 倍速影响）", "Time.unscaledDeltaTime" in fb)
check("采样：分位靠排序取中位与 p95（不是平均值）",
      "Array.Sort(sortBuffer, 0, filled);" in fb
      and "sortBuffer[filled / 2]" in fb and "filled * 0.95f" in fb)

# ---------- 2. 计时范围 ----------
check("计时：BeginModTick 只调一次", maincs.count("FrameBudget.BeginModTick();") == 1)
check("计时：EndModTick 只调一次", maincs.count("FrameBudget.EndModTick();") == 1)
check("计时：BeginModTick 在 TickUntangleJob 之前（顺序断言）",
      maincs.index("FrameBudget.BeginModTick();") < maincs.index("TickUntangleJob();"))
check("计时：EndModTick 在 EditorReopenAfterExtract.Tick() 之后（顺序断言）",
      maincs.index("FrameBudget.EndModTick();") > maincs.index("EditorReopenAfterExtract.Tick();"))
check("计时：EndModTick 在 if (Enabled) 之外（紧跟 OnUpdate 的收尾大括号）",
      "FrameBudget.EndModTick();\n\t}" in maincs)
check("计时：用 Stopwatch.GetTimestamp（纳秒级，不用 Time 累加）",
      "System.Diagnostics.Stopwatch.GetTimestamp()" in fb
      and "System.Diagnostics.Stopwatch.Frequency" in fb)

# ---------- 3. 否定：每帧路径不许普查对象 ----------
end_tick = between(fb, "internal static void EndModTick()", "private static void Aggregate(")
aggregate = between(fb, "private static void Aggregate(float realtime)", "// 只在面板按钮按下时调用")
check("否定：EndModTick 里没有 FindObjectsOfType（每帧路径必须干净）",
      "FindObjectsOfType" not in end_tick)
check("否定：Aggregate 里没有 FindObjectsOfType", "FindObjectsOfType" not in aggregate)
check("否定：全文件只有一处真正的 FindObjectsOfType 调用",
      fb.count("Object.FindObjectsOfType(type)") == 1)
check("普查只在按钮回调里：CaptureSnapshot 才调 Describe -> Count",
      "internal static string CaptureSnapshot()" in fb and "Count(type, out total, out active);" in fb)

# ---------- 4. 判据三档 ----------
check("判据：<0.5 ms 定为「瓶颈不在本模组」",
      "ModTickAverageMs < 0.5f" in fb and "视帧瓶颈不在本模组" in fb)
check("判据：占比 <10% 定为「只占一小块」", "share < 10f" in fb and "本模组只占一小块" in fb)
check("判据：其余分支如实说「本模组是主要开销」并要求回传数字",
      "本模组是主要开销，请把这个数字发我" in fb)
check("判据：显式写出「其余」= 帧时间 − 我们（不假装知道分项）",
      "帧时间 − 我们" in fb)
check("口径：帧时间以中位数为准（不是平均）", "MedianFrameMs" in fb and "P95FrameMs" in fb)

# ---------- 5. 面板与不回退 ----------
check("面板：卡片项数 2 → 3", '"帧率与标题栏", "3 项"' in maincs)
check("面板：有「帧率诊断」小节标题", "帧率诊断（只读）" in maincs)
check("面板：两行实时数字直接读聚合缓存（OnGUI 零分配）",
      "FrameBudget.DisplayLine" in maincs and "FrameBudget.VerdictLine" in maincs)
check("面板：有「抓一份性能快照」按钮且调 CaptureSnapshot",
      "抓一份性能快照（写进日志）" in maincs and "FrameBudget.CaptureSnapshot();" in maincs)
check("不回退：v2.50.92 帧率仍不让位（没有 yielded = true）",
      "yielded = true" not in framerate and "Yielded" in framerate)
check("不回退：v2.50.94/95 补开链路仍在",
      "GameBindings.OpenLevelInEditor(path)" in reopen
      and "EditorReopenAfterExtract.Tick();" in maincs
      and "public bool ReopenOfficialLevelInEditor = true;" in settings)
check("不回退：StartupGuard 与六类 ffx 映射仍在",
      "StatesCheckpoint = 3" in guard
      and all('AddType("%s"' % c in ffx for c in
              ("ffxFlash", "ffxJerkCam", "ffxCamRestore", "ffxHueSpriteTween", "ffxFadeIn", "ffxSpriteRotate")))
check("不回退：帧率覆盖的目标值仍是面板权威（TargetFrameRate 默认 1000）",
      "public int TargetFrameRate = 1000;" in settings)

# ---------- 6. 版本与产物 ----------
check("版本：Info.json 是 2.50.96", '"Version": "2.50.96"' in info)
check("版本：Info.json 保持 CRLF 9 处",
      io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.96-update.zip"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

check("产物：dist/devmode/devmode.dll 存在", os.path.exists(os.path.join(ROOT, dll_rel)))
check("产物：zip 存在", os.path.exists(os.path.join(ROOT, zip_rel)))

dll_bytes = open(os.path.join(ROOT, dll_rel), "rb").read()
dll_sha = sha(dll_bytes)
zip_bytes = open(os.path.join(ROOT, zip_rel), "rb").read()
zip_sha = sha(zip_bytes)
dll_size = len(dll_bytes)
zip_size = len(zip_bytes)

six = ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]
with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
    names = sorted(n.replace("\\", "/") for n in zf.namelist() if not n.endswith("/"))
    check("产物：zip 恰好六件", names == sorted(six))
    check("产物：zip 内 Info.json 是 2.50.96", b'"Version": "2.50.96"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 130", "130. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.96 小节",
          "## v2.50.96" in zf.read("更新说明.md").decode("utf-8"))

if os.path.isdir(GAME):
    for name in six:
        a = os.path.join(ROOT, "dist", "devmode", name)
        b = os.path.join(GAME, name)
        ok = os.path.exists(a) and os.path.exists(b) and sha(open(a, "rb").read()) == sha(open(b, "rb").read())
        check("部署：%s 与 dist 一致" % name, ok)
    with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
        for name in six:
            ok = sha(zf.read(name)) == sha(open(os.path.join(ROOT, "dist", "devmode", name), "rb").read())
            check("zip：%s 与 dist 逐字节相同" % name, ok)

# dll 里必须真的有新文案（UTF-16LE，.NET 元数据 #US 堆）
for text in ("视帧瓶颈不在本模组", "抓一份性能快照（写进日志）", "性能快照｜", "帧率诊断（只读）"):
    check("dll 文案：%s" % text, text.encode("utf-16-le") in dll_bytes)

# ---------- 7. 文档 ----------
check("文档：更新说明标题写最新 v2.50.96", "（最新 v2.50.96）" in note)
check("文档：更新说明有 v2.50.96 小节", "## v2.50.96" in note)
check("文档：更新说明写明清掉锁的证据（targetFrameRate=1000 / VSync=0）",
      "targetFrameRate=1000 / VSync=0" in note)
check("文档：更新说明写明第三方探针实测 27~43ms 与 17ms",
      "27~43ms" in note and "13~19ms" in note)
check("文档：更新说明写明不改任何游戏行为", "只读，不碰画质设置" in note)

check("文档：README 条目 130 存在且仅 1 次", readme.count("130. **") == 1)
check("文档：README 130 标题点明「先分清被锁住和每帧用完」",
      "130. **「帧率低」先分清「被锁住」和「每帧已经用完了」" in readme)
check("文档：README 130 记下 Stopwatch 计时必须在 if (Enabled) 之外",
      "之外/之前" in readme)
check("文档：README 末行是本条教训（校验 _verify2596）",
      "tools/_verify2596.py" in readme
      and readme.rstrip().split("\n")[-1].lstrip().startswith("**教训：①「低帧率」是一个结论"))

check("文档：报告标题是 v2.50.96 版", "# devmode v2.50.96 交付报告" in report)
check("文档：报告 0/A/B/C/D 五节齐全且各 1 次",
      report.count("## 0. 本版在做什么") == 1
      and report.count("## A. 上一版回顾") == 1
      and report.count("## B. 上一版回顾") == 1
      and report.count("## C. 上一版回顾") == 1
      and report.count("## D. 上一版回顾") == 1)
check("文档：报告不再有 v2.50.91 那一节（已移出窗口）",
      "官谱开局停在「预备」不动（v2.50.91）" not in report)
check("文档：报告第 6 节写成 130 条", "**130 条**" in report)
check("文档：报告 0.1 节引用日志原文（锁早就解开了）",
      "帧率：已接管 targetFrameRate=1000 / VSync=0（接管前 10000 / 1）" in report)
check("文档：报告 0.2 节有帧间隔 / 脚本 Tick / 默认头像动效三行数据",
      "27~43 ms" in report and "17~20 ms" in report and "13~19 ms" in report)
check("文档：报告 0.4 节记下 ParticleSystem / Animator 的 CS0246",
      "CS0246" in report)
check("文档：报告 0.5 节记下 SpeedNumberIcon 94 次刷屏",
      "94 次" in report)
check("文档：报告校验表含 _verify2596.py", "_verify2596.py" in report)
check("文档：报告校验表里没有残留占位", "PENDING" not in report and "__RESULT__" not in report)
check("文档：报告产物节没有残留占位", "__DLL_" not in report and "__ZIP_" not in report and "__BAK__" not in report)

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
