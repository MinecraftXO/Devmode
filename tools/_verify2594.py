# -*- coding: utf-8 -*-
"""v2.50.94 校验：官谱提取进编辑器后，等读完盘再用 scnEditor.OpenLevel 开第二遍。

断言分七组：
  1. 新模块存在，且补开调用走的是 GameBindings.OpenLevelInEditor（= 换算那条 scnEditor.OpenLevel）；
  2. 判据顺序：路径判据 → isLoading 判据 → 稳定计时 → 未保存改动 → 才动手（顺序断言 + 否定断言）；
  3. 反注入：GameBindings.OpenEditorFile 里不许加补开（只在官谱提取这一条路上登记）；
  4. 接线：Settings / 面板开关 / 卡片项数 / Main.OnUpdate / OfficialEditorService 四处齐备；
  5. 不回退：v2.50.90 开关仍被读、v2.50.92 StartupGuard 仍挂、v2.50.93 六类 ffx 映射仍在、
     Main.OpenLevelViaEditor 的「已在编辑器里就走 OpenLevelInEditor」未被改掉；
  6. 版本与产物：Info.json 2.50.94、dll / zip 体积与哈希、zip 六件、三处六件 SHA256 全等；
  7. 文档三件：更新说明小节、README 条目 128、交付报告 0/A/B/C/D 与真实哈希。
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
report = read("交付报告-v2.50.94.md")

# ---------- 1. 模块与调用路径 ----------
check("模块：EditorReopenAfterExtract 存在", "internal static class EditorReopenAfterExtract" in reopen)
check("模块：提供 Queue / Tick / Cancel",
      "internal static void Queue(string levelPath)" in reopen
      and "internal static void Tick()" in reopen
      and "internal static void Cancel()" in reopen)
check("模块：有 IsPending 供状态行使用", "internal static bool IsPending" in reopen)
check("调用：补开走 GameBindings.OpenLevelInEditor（= 换算那条 scnEditor.OpenLevel）",
      "GameBindings.OpenLevelInEditor(path)" in reopen)
check("否定：模块自己不直接调 scnEditor.OpenLevel 的反射成员（统一从 GameBindings 走）",
      "Invoke(" not in reopen and "AccessTools" not in reopen)

# ---------- 2. 判据与顺序 ----------
path_idx = reopen.index("GameBindings.GetEditorLiveLevelPath()")
loading_idx = reopen.index("GameBindings.IsEditorLoading()")
dirty_idx = reopen.index("GameBindings.IsEditorDirty()")
open_idx = reopen.index("GameBindings.OpenLevelInEditor(path)")
check("顺序：先判当前谱面路径，再判 isLoading（路径在 LoadLevel 之前就有值）",
      path_idx < loading_idx)
check("顺序：isLoading 判据在「动手重开」之前", loading_idx < open_idx)
check("顺序：未保存改动判据在「动手重开」之前（有改动就不许重开）", dirty_idx < open_idx)
check("否定：有未保存改动时必须 return（不是继续往下开）",
      "GameBindings.IsEditorDirty()" in reopen
      and reopen.index("GameBindings.IsEditorDirty()") < reopen.index("return;", reopen.index("GameBindings.IsEditorDirty()")))

settle = between(reopen, "private const float SettleSeconds", "private const float GiveUpSeconds")
check("参数：稳定计时 0.75 秒", "= 0.75f" in settle)
give = between(reopen, "private const float GiveUpSeconds", "private const float CheckIntervalSeconds")
check("参数：超时 120 秒放弃", "= 120f" in give)
check("参数：检查间隔 0.25 秒", "private const float CheckIntervalSeconds = 0.25f" in reopen)
check("时间源：用 unscaledTime（暂停/缩放不影响判定）",
      "Time.unscaledTime" in reopen and "Time.time " not in reopen)
check("顺序：超时判定在动手之前", reopen.index("GiveUpSeconds)") < open_idx)
check("顺序：先 Cancel 再调用（避免重入同一个 pending）",
      reopen.index("Cancel();", reopen.index("string path = pendingPath")) < open_idx)
check("异常：整个 Tick 有 try/catch 包裹且出错即 Cancel",
      "catch (Exception error)" in reopen and "Cancel();\n                Main.LogDev(\"官谱提取" in reopen)

# ---------- 3. 反注入 ----------
check("否定：GameBindings 里没有 Queue 调用（补开只在官谱提取那一条路上登记）",
      "EditorReopenAfterExtract.Queue" not in bindings)
check("接线：Queue 只在 OfficialEditorService 里调用一次",
      reopen is not None and official.count("EditorReopenAfterExtract.Queue(") == 1
      and "EditorReopenAfterExtract.Queue(" not in maincs)
check("接线：Queue 排在 OpenEditorFile 之后（先打开，再登记补开）",
      official.index("GameBindings.OpenEditorFile(export.AdofaiPath)") < official.index("EditorReopenAfterExtract.Queue("))
check("接线：设置关闭时不登记（判据是语义值，不是档位号）",
      "Main.Settings.ReopenOfficialLevelInEditor" in official)

# ---------- 4. 绑定 / 设置 / 面板 / 挂载 ----------
check("绑定：scnGame.isLoading 字段已绑", 'AccessTools.Field(scnGameClass, "isLoading")' in bindings)
check("绑定：scnEditor.unsavedChanges 属性已绑",
      'AccessTools.Property(editorType, "unsavedChanges")' in bindings)
for fn in ("internal static bool HasEditorCustomLevel()",
           "internal static bool IsEditorLoading()",
           "internal static bool IsEditorDirty()"):
    check("绑定：%s 存在" % fn, fn in bindings)
loading_fn = between(bindings, "internal static bool IsEditorLoading()", "internal static bool IsEditorDirty()")
check("绑定：IsEditorLoading 绑不到字段时 fail-open 返回 false",
      "scnGameIsLoadingField == null" in loading_fn and "return false;" in loading_fn)
dirty_fn = between(bindings, "internal static bool IsEditorDirty()", "// ADOBase.RestartScene()")
check("绑定：IsEditorDirty 绑不到属性时返回 false（不因缺失就放弃补开）",
      "scnEditorUnsavedChangesProperty == null" in dirty_fn and "return false;" in dirty_fn)

check("设置：ReopenOfficialLevelInEditor 默认 true",
      "public bool ReopenOfficialLevelInEditor = true;" in settings)
check("面板：开关文案「提取后自动再开一遍」",
      'UmmTheme.Switch(Settings.ReopenOfficialLevelInEditor, "提取后自动再开一遍"' in maincs)
check("面板：官谱与编辑器卡片项数改为 3 项",
      'CardGroup("basic.editor", "官谱与编辑器", "3 项"' in maincs)
check("挂载：Main.OnUpdate 调 EditorReopenAfterExtract.Tick()",
      "EditorReopenAfterExtract.Tick();" in maincs
      and maincs.index("EditorReopenAfterExtract.Tick();") > maincs.index("StartupGuard.Tick();"))

# ---------- 5. 不回退 ----------
check("不回退：v2.50.90 的 EnableOfficialLevelEditor 仍被读",
      "settings.EnableOfficialLevelEditor" in official)
check("不回退：v2.50.92 的 StartupGuard 仍在 Tick",
      "StartupGuard.Tick();" in maincs and "StatesCheckpoint = 3" in guard)
check("不回退：v2.50.93 的六类 ffx 映射仍在",
      all('AddType("%s"' % c in ffx for c in
          ("ffxFlash", "ffxJerkCam", "ffxCamRestore", "ffxHueSpriteTween", "ffxFadeIn", "ffxSpriteRotate")))
check("不回退：Main.OpenLevelViaEditor 的「已在编辑器就走 OpenLevelInEditor」仍在",
      "GameBindings.IsLevelEditor() && GameBindings.OpenLevelInEditor(path)" in maincs)
check("不回退：OpenEditorFile 仍走 GoToLevelEditor（第一次打开是唯一出口，不改）",
      "goToLevelEditor.Invoke(adoBase, null);" in bindings)

# ---------- 6. 版本与产物 ----------
check("版本：Info.json 是 2.50.94", '"Version": "2.50.94"' in info)
check("版本：Info.json 保持 CRLF 9 处",
      io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.94-update.zip"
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
    check("产物：zip 内 Info.json 是 2.50.94", b'"Version": "2.50.94"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 128", "128. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.94 小节",
          "## v2.50.94" in zf.read("更新说明.md").decode("utf-8"))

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
check("文档：更新说明标题写最新 v2.50.94", "（最新 v2.50.94）" in note)
check("文档：更新说明有 v2.50.94 小节", "## v2.50.94" in note)
check("文档：更新说明写明「等它把谱面读完再用 scnEditor.OpenLevel 开第二遍」",
      "scnEditor.OpenLevel" in note and "第二遍" in note)
check("文档：更新说明写明开关与默认开启", "提取后自动再开一遍" in note and "默认开启" in note)

check("文档：README 条目 128 存在且仅 1 次", readme.count("128. **") == 1)
check("文档：README 条目 128 讲的是「抢在读盘之前定编辑态」",
      "抢在读盘之前把编辑态定下来" in readme)
check("文档：README 末行是本条的教训（校验 _verify2594）",
      readme.rstrip().split("\n")[-1].lstrip().startswith("**教训：判断「能不能重开」")
      and "tools/_verify2594.py" in readme)

check("文档：报告标题是 v2.50.94 版", "# devmode v2.50.94 交付报告" in report)
check("文档：报告 0/A/B/C/D 五节齐全且各 1 次",
      report.count("## 0. 本版在做什么") == 1
      and report.count("## A. 上一版回顾") == 1
      and report.count("## B. 上一版回顾") == 1
      and report.count("## C. 上一版回顾") == 1
      and report.count("## D. 上一版回顾") == 1)
check("文档：报告不再有 v2.50.89 那一节（已移出窗口）",
      "解除帧率限制」把别人的锁帧顶掉" not in report)
check("文档：报告第 6 节写成 128 条", "**128 条**" in report)
check("文档：报告 0.2 节写明 isLoading 是「读盘结束」判据",
      "scnGame.isLoading == false" in report and "不能只看路径" in report)
check("文档：报告写明有未保存改动就不动", "unsavedChanges" in report)
check("文档：报告校验表含 _verify2594.py", "_verify2594.py" in report)
check("文档：报告校验表里没有残留 PENDING 占位", "PENDING" not in report)
check("文档：报告里 v2.50.92 的引用已改指 B 节（A 节已让给 93）",
      "见 **B** 节" in report and "已被 v2.50.92 推翻**，见 **A** 节" not in report)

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
