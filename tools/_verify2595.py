# -*- coding: utf-8 -*-
"""v2.50.95 校验：「提取后自动再开一遍」一次都没执行 —— 判据等错了 isLoading。

断言分七组：
  1. 绑定：读盘标志必须绑 scnEditor 自己的 isLoading；否定：不许再出现 scnGame 的 isLoading 读取；
  2. IsEditorLoading 实现：从编辑器实例取字段（不是从 customLevel 取）；
  3. 判据日志：每道门都走 Gate()，超时那行带「最后卡在」；否定：不许再有裸 return 静默等待；
  4. 硬兜底：18 秒仍报读盘 ⇒ 直接重开（参数与分支都在）；
  5. 不回退：v2.50.94 的补开调用 / Settings 开关 / Main.OnUpdate 挂载 / 路径判据顺序；
  6. 版本与产物：Info.json 2.50.95、dll / zip 体积与哈希、zip 六件、三处六件 SHA256 全等；
  7. 文档三件：更新说明 v2.50.95 小节、README 条目 129（且 128 的错判据已改口）、报告 0/A/B/C/D。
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


reopen = read(os.path.join("src", "EditorReopenAfterExtract.cs"))
bindings = read(os.path.join("src", "GameBindings.cs"))
official = read(os.path.join("src", "OfficialEditorService.cs"))
maincs = read(os.path.join("src", "Main.cs"))
settings = read(os.path.join("src", "Settings.cs"))
ffx = read(os.path.join("src", "SceneFfxEventExporter.cs"))
guard = read(os.path.join("src", "StartupGuard.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))
report = read("交付报告-v2.50.95.md")

# ---------- 1. 绑定：字段必须是 scnEditor 的 ----------
check("绑定：scnEditor.isLoading 已绑",
      'scnEditorIsLoadingField = AccessTools.Field(editorType, "isLoading");' in bindings)
check("绑定：字段声明改为 scnEditorIsLoadingField",
      "private static FieldInfo scnEditorIsLoadingField;" in bindings)
check("否定：不再绑/不再读 scnGame 的 isLoading（编辑器里它恒为 true）",
      "scnGameIsLoadingField" not in bindings
      and 'Field(scnGameClass, "isLoading")' not in bindings)
check("文档化：GameBindings 字段注释里写明「不要用 scnGame.isLoading」",
      "不要用 scnGame.isLoading" in bindings and "29041" in bindings)

# ---------- 2. IsEditorLoading 实现 ----------
loading_fn = between(bindings, "internal static bool IsEditorLoading()", "internal static bool IsEditorDirty()")
check("实现：先从编辑器实例取，而不是从 customLevel 取",
      "object editor = GetEditorInstance();" in loading_fn
      and "GetEditorCustomLevel()" not in loading_fn)
check("实现：读的是 scnEditorIsLoadingField",
      "scnEditorIsLoadingField.GetValue(editor)" in loading_fn)
check("实现：绑不到字段时 fail-open 返回 false",
      "scnEditorIsLoadingField == null" in loading_fn and "return false;" in loading_fn)
loading_doc = between(bindings, "// 编辑器是否正在读盘", "internal static bool IsEditorDirty()")
check("实现：注释写明 v2.50.95 的坑（scnGame.isLoading 在编辑器里恒为 true）",
      "恒为 true" in loading_doc or "恒 true" in loading_doc)

# ---------- 3. 判据日志 ----------
check("日志：Gate() 助手存在且做去重（同一句只写一次）",
      "private static void Gate(string reason, float now, bool resetMatch)" in reopen
      and "string.Equals(lastGate, reason, StringComparison.Ordinal)" in reopen)
gate_calls = reopen.count("Gate(")
check("日志：四处判据都走 Gate（进场景 / 有 customLevel / 路径匹配 / 读盘）",
      gate_calls >= 5 and "Gate(\"还没进到关卡编辑器场景\"" in reopen
      and "Gate(\"编辑器里还没有当前关卡对象\"" in reopen
      and "编辑器里当前谱面还不是刚导出的那份" in reopen
      and "Gate(\"编辑器报「正在读盘」\"" in reopen)
check("日志：超时那行带「最后卡在」",
      "最后卡在：" in reopen and "没有记录" in reopen)
check("否定：路径不匹配时不许再静默 return（必须有 Gate）",
      "!SamePath(livePath, pendingPath))\n                {\n                    Gate(" in reopen)
check("否定：读盘分支不许再只是 matchedSince = -1f 就走",
      "bool loading = GameBindings.IsEditorLoading();" in reopen)

# ---------- 4. 硬兜底 ----------
stuck = between(reopen, "private const float StuckLoadingSeconds", "private const float CheckIntervalSeconds")
check("参数：硬兜底阈值 18 秒", "= 18f" in stuck)
check("兜底：只在路径已对上、人还在编辑器里时才计时（loadingSince 在路径判据之后）",
      reopen.index("bool loading = GameBindings.IsEditorLoading();") > reopen.index("SamePath(livePath, pendingPath)"))
check("兜底：触发时写日志再动手（不是静默）",
      "不再等，直接重开一遍" in reopen)
check("兜底：loading 结束后把 loadingSince 清回 -1（不会跨次累积）",
      "loadingSince = -1f;\n                lastGate = null;" in reopen)
check("参数：稳定计时仍 0.75 秒、超时仍 120 秒",
      "private const float SettleSeconds = 0.75f" in reopen
      and "private const float GiveUpSeconds = 120f" in reopen)

# ---------- 5. 不回退 ----------
path_idx = reopen.index("GameBindings.GetEditorLiveLevelPath()")
loading_idx = reopen.index("GameBindings.IsEditorLoading()")
dirty_idx = reopen.index("GameBindings.IsEditorDirty()")
open_idx = reopen.index("GameBindings.OpenLevelInEditor(path)")
check("不回退：路径判据仍在 isLoading 之前", path_idx < loading_idx)
check("不回退：未保存改动判据仍在动手之前", dirty_idx < open_idx)
check("不回退：补开仍走 GameBindings.OpenLevelInEditor（= 换算那条 scnEditor.OpenLevel）",
      "GameBindings.OpenLevelInEditor(path)" in reopen)
check("不回退：Queue 仍只在 OfficialEditorService 调用一次",
      official.count("EditorReopenAfterExtract.Queue(") == 1
      and "EditorReopenAfterExtract.Queue" not in bindings)
check("不回退：设置开关 ReopenOfficialLevelInEditor 默认 true",
      "public bool ReopenOfficialLevelInEditor = true;" in settings)
check("不回退：面板开关仍在", 'Settings.ReopenOfficialLevelInEditor, "提取后自动再开一遍"' in maincs)
check("不回退：Main.OnUpdate 仍挂 Tick",
      "EditorReopenAfterExtract.Tick();" in maincs
      and maincs.index("EditorReopenAfterExtract.Tick();") > maincs.index("StartupGuard.Tick();"))
check("不回退：v2.50.92 StartupGuard 仍在 / v2.50.93 六类 ffx 映射仍在",
      "StatesCheckpoint = 3" in guard
      and all('AddType("%s"' % c in ffx for c in
              ("ffxFlash", "ffxJerkCam", "ffxCamRestore", "ffxHueSpriteTween", "ffxFadeIn", "ffxSpriteRotate")))
check("不回退：OpenEditorFile 仍走 GoToLevelEditor（第一次打开是唯一出口）",
      "goToLevelEditor.Invoke(adoBase, null);" in bindings)

# ---------- 6. 版本与产物 ----------
check("版本：Info.json 是 2.50.95", '"Version": "2.50.95"' in info)
check("版本：Info.json 保持 CRLF 9 处",
      io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.95-update.zip"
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
    check("产物：zip 内 Info.json 是 2.50.95", b'"Version": "2.50.95"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 129", "129. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.95 小节",
          "## v2.50.95" in zf.read("更新说明.md").decode("utf-8"))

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

# ---------- 7. 文档 ----------
check("文档：更新说明标题写最新 v2.50.95", "（最新 v2.50.95）" in note)
check("文档：更新说明有 v2.50.95 小节", "## v2.50.95" in note)
check("文档：更新说明写明两个同名字段与「恒为 true」",
      "scnGame.isLoading" in note and "scnEditor.isLoading" in note and "一直是 `true`" in note)
check("文档：更新说明写明三道日志与硬兜底",
      "最后卡在" in note and "18 秒" in note)

check("文档：README 条目 129 存在且仅 1 次", readme.count("129. **") == 1)
check("文档：README 129 标题点明 scnGame.isLoading 不是编辑器读盘标志",
      "129. **`scnGame.isLoading` 不是「编辑器在读盘」" in readme)
check("文档：README 128 的错判据已改口（指向条目 129）",
      "起初写成了 `scnGame.isLoading`，见条目 129" in readme
      and "可靠组合 = `scnGame.isLoading == false`" not in readme)
check("文档：README 末行是本条教训（校验 _verify2595）",
      "tools/_verify2595.py" in readme and readme.rstrip().split("\n")[-1].lstrip().startswith("**教训：同名字段先问"))

check("文档：报告标题是 v2.50.95 版", "# devmode v2.50.95 交付报告" in report)
check("文档：报告 0/A/B/C/D 五节齐全且各 1 次",
      report.count("## 0. 本版在做什么") == 1
      and report.count("## A. 上一版回顾") == 1
      and report.count("## B. 上一版回顾") == 1
      and report.count("## C. 上一版回顾") == 1
      and report.count("## D. 上一版回顾") == 1)
check("文档：报告不再有 v2.50.90 那一节（已移出窗口）",
      "这个开关从来没生效过（v2.50.90）" not in report)
check("文档：报告第 6 节写成 129 条", "**129 条**" in report)
check("文档：报告 0.2 节用表格对比两个 isLoading",
      "scnGame.isLoading`（22235）" in report and "scnEditor.isLoading`（38738）" in report)
check("文档：报告写明 120 秒超时的那行日志", "等了 120 秒仍没等到" in report)
check("文档：报告校验表含 _verify2595.py", "_verify2595.py" in report)
check("文档：报告校验表里没有残留 PENDING 占位", "PENDING" not in report)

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
