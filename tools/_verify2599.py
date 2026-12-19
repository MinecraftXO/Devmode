# -*- coding: utf-8 -*-
"""v2.50.99 校验：删掉面板「解除帧率限制 / 关闭 VSync / 目标帧率」三项（与整块帧率接管）。

断言分七组：
  1. 删除：`FrameRateOverride.cs` 必须不存在（否定断言）、`Main` 里零引用、面板三个控件不许再出现；
  2. 新面板：卡片改名「帧率诊断」+ 项数 1 项 + 一行只读真实值（读 Application / QualitySettings）；
  3. 顺序：只读真实值必须在 Divider 之前、在「帧率诊断（只读）」小节标题之前；
  4. 不回退：诊断两行 + 快照按钮仍在；FrameBudget / 补开链路 / 开局守卫 / 旧格式迁移都还在；
  5. 配置：Settings 三字段保留（不为孤儿键）+ 注释写明已停用；
  6. 版本与产物：Info.json 2.50.99、dll / zip 体积与哈希、zip 六件、三处六件 SHA256 全等；
  7. 文档三件：更新说明置顶 v2.50.99 小节、README 条目 131、报告 0/A/B/C/D 顺移后仍在窗口内。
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
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))
report = read("交付报告-v2.50.99.md")

# ---------- 1. 删除（否定断言） ----------
check("删除：src/FrameRateOverride.cs 必须不存在",
      not os.path.exists(os.path.join(ROOT, "src", "FrameRateOverride.cs")))
check("删除：Main.cs 里 frameRateOverride 零引用（否定）", "frameRateOverride" not in maincs)
check("删除：Main.cs 不再 new FrameRateOverride（否定）", "new FrameRateOverride" not in maincs)
check("删除：面板不再有「解除帧率限制」开关（否定）",
      "UmmTheme.Switch(Settings.EnableFrameRateOverride" not in maincs)
check("删除：面板不再有「关闭 VSync」开关（否定）",
      '"关闭 VSync", "垂直同步会把帧率' not in maincs)
check("删除：面板不再有「目标帧率」滑块（否定）",
      "UmmTheme.Slider(Settings.TargetFrameRate" not in maincs)

# 全工程不许再有「写 vSyncCount」的赋值（只允许读）
writers = []
src_dir = os.path.join(ROOT, "src")
for name in os.listdir(src_dir):
    if not name.endswith(".cs"):
        continue
    body = io.open(os.path.join(src_dir, name), encoding="utf-8").read()
    if "QualitySettings.vSyncCount =" in body:
        writers.append(name)
check("删除：全工程不再有 `QualitySettings.vSyncCount = …` 赋值（否定）", writers == [])

# ---------- 2. 新面板 ----------
check("面板：卡片改名「帧率诊断」且项数 1 项",
      'CardGroup("basic.framerate", "帧率诊断", "1 项", false)' in maincs)
card = between(maincs, 'CardGroup("basic.framerate"', "UmmTheme.EndCard();")
check("面板：卡片正文取到", len(card) > 200)
check("面板：只读行读 Application.targetFrameRate",
      "Application.targetFrameRate" in card)
check("面板：只读行读 QualitySettings.vSyncCount",
      "QualitySettings.vSyncCount" in card)
check("面板：只读行文案（前半）", "游戏本体当前：targetFrameRate=" in card)
check("面板：只读行文案（后半）", "（本模组不改写帧率）" in card)
check("面板：只读行是拼接实时值，不是写死常量",
      '+ Application.targetFrameRate' in card and '+ QualitySettings.vSyncCount' in card)
check("面板：正文里不再有 EnableFrameRateOverride（否定）", "EnableFrameRateOverride" not in card)

# ---------- 3. 顺序 ----------
check("顺序：只读真实值在 Divider 之前",
      0 <= card.find("游戏本体当前：targetFrameRate=") < card.find("UmmTheme.Divider()"))
check("顺序：只读真实值在「帧率诊断（只读）」小节标题之前",
      0 <= card.find("游戏本体当前：targetFrameRate=") < card.find('SectionLabel("帧率诊断（只读）")'))
check("配平：卡片正文 BeginBody / EndBody 各 1",
      card.count("UmmTheme.BeginBody();") == 1 and card.count("UmmTheme.EndBody();") == 1)

# ---------- 4. 不回退 ----------
check("不回退：诊断两行仍在",
      "FrameBudget.DisplayLine" in card and "FrameBudget.VerdictLine" in card)
check("不回退：快照按钮仍在", "FrameBudget.CaptureSnapshot()" in card)
check("不回退：FrameBudget 采样入口仍挂在 OnUpdate",
      "FrameBudget.BeginModTick" in maincs and "FrameBudget.EndModTick" in maincs)
check("不回退：EditorReopenAfterExtract 仍在且已挂 Tick",
      os.path.exists(os.path.join(ROOT, "src", "EditorReopenAfterExtract.cs"))
      and "EditorReopenAfterExtract.Tick()" in maincs)
check("不回退：StartupGuard 仍在且已挂 Tick", "StartupGuard.Tick()" in maincs)
check("不回退：旧格式谱面迁移文件仍在（v2.50.97）",
      os.path.exists(os.path.join(ROOT, "src", "PathDataMigrator.cs")))
fb = read(os.path.join("src", "FrameBudget.cs"))
check("不回退：FrameBudget 仍在用 Stopwatch 自计时",
      "Stopwatch.GetTimestamp()" in fb)
check("不回退：帧率诊断仍是只读（不写 Application.targetFrameRate 赋值）",
      "Application.targetFrameRate =" not in fb)

# ---------- 5. 配置 ----------
check("配置：EnableFrameRateOverride 字段保留", "public bool EnableFrameRateOverride;" in settings)
check("配置：DisableVSync 字段保留", "public bool DisableVSync = true;" in settings)
check("配置：TargetFrameRate 字段保留", "public int TargetFrameRate = 1000;" in settings)
check("配置：注释标了 v2.50.99 与「已不再读写」",
      "v2.50.99" in settings and "本模组已不再读写它们" in settings)

# ---------- 6. 版本与产物 ----------
check("版本：Info.json 是 2.50.99", '"Version": "2.50.99"' in info)
check("版本：Info.json 保持 CRLF 9 处",
      io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.99-update.zip"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

check("产物：dist/devmode/devmode.dll 存在", os.path.exists(os.path.join(ROOT, dll_rel)))
check("产物：zip 存在", os.path.exists(os.path.join(ROOT, zip_rel)))

dll_bytes = open(os.path.join(ROOT, dll_rel), "rb").read()
dll_sha = sha_bytes(dll_bytes)
zip_bytes = open(os.path.join(ROOT, zip_rel), "rb").read()
zip_sha = sha_bytes(zip_bytes)
dll_size = len(dll_bytes)
zip_size = len(zip_bytes)

check("产物：dll 体积 444,928", dll_size == 444928)
check("产物：zip 体积 392,981", zip_size == 392981)

six = ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]
with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
    names = sorted(n.replace("\\", "/") for n in zf.namelist() if not n.endswith("/"))
    check("产物：zip 恰好六件", names == sorted(six))
    check("产物：zip 内 Info.json 是 2.50.99", b'"Version": "2.50.99"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 131", "131. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.99 小节",
          "## v2.50.99" in zf.read("更新说明.md").decode("utf-8"))
    check("zip：六件与 dist 逐字节相同",
          all(sha_bytes(zf.read(n)) == sha_file(os.path.join(ROOT, "dist", "devmode", n)) for n in six))

if os.path.isdir(GAME):
    check("部署：六件与 dist 逐字节相同",
          all(os.path.exists(os.path.join(GAME, n))
              and sha_file(os.path.join(GAME, n)) == sha_file(os.path.join(ROOT, "dist", "devmode", n))
              for n in six))
else:
    check("部署：游戏目录不存在（跳过）", False)

# dll 里必须真的有新文案（UTF-16LE，.NET 元数据 #US 堆）
for text in ("游戏本体当前：targetFrameRate=", "（本模组不改写帧率）", "帧率诊断（只读）"):
    check("dll 文案：%s" % text, text.encode("utf-16-le") in dll_bytes)
# 删掉的面板文案不许再出现在 dll 里（注释不进 dll，只查字符串字面量）
for text in ("解除帧率限制", "关闭 VSync", "目标帧率"):
    check("dll 否定：不再有「%s」" % text, text.encode("utf-16-le") not in dll_bytes)
check("dll 否定：不再有 FrameRateOverride 类名（#Strings 堆，UTF-8，null 分隔）",
      b"\x00FrameRateOverride\x00" not in dll_bytes)
check("dll 保留：Settings 的 EnableFrameRateOverride 字段名还在（旧配置兼容）",
      b"\x00EnableFrameRateOverride\x00" in dll_bytes)

# ---------- 7. 文档 ----------
check("文档：更新说明标题写最新 v2.50.99", "（最新 v2.50.99）" in note)
check("文档：更新说明有 v2.50.99 小节", "## v2.50.99" in note)
check("文档：v2.50.99 小节排在最前（在 v2.50.96 小节之前）",
      0 <= note.find("## v2.50.99") < note.find("## v2.50.96"))
check("文档：更新说明写明判据（targetFrameRate=1000 / VSync=0）",
      "targetFrameRate=1000`" in note or "targetFrameRate=1000 / VSync=0" in note)
check("文档：更新说明写明「空操作」", "空操作" in note)
check("文档：更新说明写明 Settings 三字段保留", "三个字段保留" in note)
check("文档：更新说明给了「加回来」的判据", "targetFrameRate=60 / VSync=1" in note)
check("文档：更新说明附注了 2.50.97 / 2.50.98", "2.50.97" in note and "2.50.98" in note)

check("文档：README 条目 131 存在且仅 1 次", readme.count("131. **") == 1)
check("文档：README 131 标题点明「开关没用了」",
      "131. **「开关没用了」" in readme)
check("文档：README 131 记下判据是「比开关值与真实值」",
      "先比「开关的值」和「当前真实值」" in readme)
check("文档：README 131 记下 Settings 字段不删的理由",
      "孤儿" in readme)
check("文档：README 131 指向本次校验脚本", "_verify2599.py" in readme)

check("文档：报告标题是 v2.50.99", "# devmode v2.50.99 交付报告" in report)
for sec in ("## 0. 本版在做什么：删掉面板上", "## A. 回顾（v2.50.96）",
            "## B. 回顾（v2.50.95）", "## C. 回顾（v2.50.94）", "## D. 回顾（v2.50.93）"):
    check("文档：报告有 %r 节" % sec[:12], sec in report)
check("文档：v2.50.92 那节已移出回顾窗口（否定）",
      "## D. 上一版回顾：官谱提取出来" not in report)
check("文档：报告写清「空操作」判据", "空操作" in report)
check("文档：报告记下截图里的「本模组 2.05 ms（4.9%）」",
      "2.05 ms（4.9%）" in report)
check("文档：报告记下渲染对象数量（只记录不作结论）",
      "MeshRenderer 24472" in report and "只记录、不作结论" in report)
check("文档：报告第 5 节写明本版不用重算", "不需要重新换算、也不需要重提 1-X" in report)
check("文档：报告条目数写成 131 条", "**131 条**" in report)
check("文档：报告校验表含 _verify2599.py", "_verify2599.py" in report)
check("文档：报告校验表里没有残留占位", "PENDING" not in report and "__RESULT__" not in report)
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
