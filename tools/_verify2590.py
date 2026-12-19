# -*- coding: utf-8 -*-
"""v2.50.90 校验：把「允许编辑普通官谱」这个死开关接到运行时。

断言分九组：
  1. 设置字段（默认值 + 迁移标记）；
  2. 候选判据（不再硬排除 scnGame、按两类官谱分派）；
  3. 提取入口自己二次判档（不能只靠按钮可用性）；
  4. 面板按钮的「任一开关」口径；
  5. 暂停菜单覆盖判据不再叠 EnableNeoCosmosEditor（否定断言）；
  6. 一次性迁移只抬「旧的 false」；
  7. 不回退（v2.50.88 / 89 成果）；
  8. 版本与产物（三处六件哈希一致）；
  9. 文档与交付报告。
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


settings_src = read(os.path.join("src", "Settings.cs"))
official = read(os.path.join("src", "OfficialEditorService.cs"))
main_src = read(os.path.join("src", "Main.cs"))
island = read(os.path.join("src", "IslandManager.cs"))
frame = read(os.path.join("src", "FrameRateOverride.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

predicate = between(official, "internal static bool IsCurrentSceneOfficialCopyCandidate()",
                    "internal void TrackCurrentOfficialScene()")
open_fn = between(official, "internal bool OpenCurrentSceneOfficialLevel()", "internal void RestoreOfficialLevel()")
override_fn = between(main_src, "internal static bool ShouldOverrideSceneOfficialEditorButton()",
                      "internal static bool OpenCurrentSceneOfficialLevel()")
migrate = between(main_src, "if (!settings.OfficialLevelEditorWiredMigrated)", "private static string SaveConversionFile")
panel_switch = between(main_src, "Settings.EnableOfficialLevelEditor = UmmTheme.Switch", "Settings.EnableNeoCosmosEditor = UmmTheme.Switch")

# ---------- 1. 设置字段 ----------
check("设置：字段默认值改为 true", "public bool EnableOfficialLevelEditor = true;" in settings_src)
check("设置：新增一次性迁移标记", "public bool OfficialLevelEditorWiredMigrated;" in settings_src)
check("设置：注释写明「以前没有任何代码读它」", "没有任何代码读它" in settings_src)
check("设置：另一个开关的默认值未被动过", "public bool EnableNeoCosmosEditor = true;" in settings_src)

# ---------- 2. 候选判据 ----------
check("判据：不再硬排除 scnGame（否定断言）", 'sceneName == "scnGame"' not in predicate)
check("判据：仍然排除 scnEditor（编辑器里不该再提取）", 'sceneName == "scnEditor"' in predicate)
check("判据：仍然要求「是官谱」（IsOfficialLevel 或新宇宙场景）",
      "GameBindings.IsOfficialLevel()" in predicate and "GameBindings.IsNeoCosmosScene(sceneName)" in predicate)
check("判据：非官谱仍然返回 false（否定分支存在）",
      "if (!GameBindings.IsOfficialLevel() && !GameBindings.IsNeoCosmosScene(sceneName))" in predicate
      and "return false;" in predicate)
check("判据：按新宇宙 / 普通官谱分派给两个不同的开关",
      "settings.EnableNeoCosmosEditor" in predicate and "settings.EnableOfficialLevelEditor" in predicate)
check("判据：设置还没读进来时不擅自关入口（settings == null 放行）",
      "if (settings == null)" in predicate)
check("判据：设置读取来自 Main.Settings", "Settings settings = Main.Settings;" in predicate)

# ---------- 3. 提取入口二次判档 ----------
check("入口：调用 IsCurrentSceneOfficialCopyCandidate 再判一次",
      "if (!IsCurrentSceneOfficialCopyCandidate())" in open_fn)
check("入口：先判「是不是官谱场景」，再判档位开关（顺序断言）",
      -1 < open_fn.find("if (!isOfficialScene)") < open_fn.find("if (!IsCurrentSceneOfficialCopyCandidate())"))
check("入口：被开关挡住时有独立提示文案",
      "编辑入口在设置里关掉了" in open_fn)
check("入口：两个提示文案不是同一个（能区分「不是官谱」与「开关关了」）",
      open_fn.count("当前不是可提取的官谱场景") == 1)

# ---------- 4. 面板按钮 ----------
check("面板：按钮可用状态改成「任一开关开着」",
      "Enabled && (Settings.EnableNeoCosmosEditor || Settings.EnableOfficialLevelEditor)" in main_src)
check("面板：旧的「只认特殊官谱开关」写法已消失（否定断言）",
      "GUI.enabled = Enabled && Settings.EnableNeoCosmosEditor;" not in main_src)
check("面板：开关说明不再写「scnGame 官谱也能进编辑器改」",
      "scnGame 官谱也能进编辑器改" not in main_src)
check("面板：新说明写清会出「关卡编辑器」按钮",
      "关卡编辑器" in panel_switch and "暂停菜单" in panel_switch)

# ---------- 5. 暂停菜单覆盖判据 ----------
check("覆盖：ShouldOverride 不再叠 EnableNeoCosmosEditor（否定断言）",
      "EnableNeoCosmosEditor" not in override_fn)
check("覆盖：改为只依赖 Enabled + 候选判据",
      "return Enabled && OfficialEditorService.IsCurrentSceneOfficialCopyCandidate();" in override_fn)

# ---------- 6. 迁移 ----------
check("迁移：标记先置位再改值",
      -1 < migrate.find("settings.OfficialLevelEditorWiredMigrated = true;")
      < migrate.find("if (!settings.EnableOfficialLevelEditor)"))
check("迁移：只抬 false，不覆盖已是 true 的",
      "if (!settings.EnableOfficialLevelEditor)" in migrate and "settings.EnableOfficialLevelEditor = true;" in migrate)
check("迁移：有日志说明「此前没有效果」", "此前该开关没有效果" in migrate)
check("迁移：排在 TrackAnimAheadMoreMigrated 块之后（同一轮里不会互相挡）",
      -1 < main_src.find("if (!settings.TrackAnimAheadMoreMigrated)")
      < main_src.find("if (!settings.OfficialLevelEditorWiredMigrated)"))

# ---------- 7. 不回退 ----------
check("不回退：v2.50.89 帧率让位仍在", "ContestedFramesBeforeYield = 3;" in frame and "yielded = true;" in frame)
check("不回退：v2.50.88 面板不透明仍在", "FillPanel(new Rect(0f, 0f, LeftPanelWidth" in island)
check("不回退：v2.50.88 编辑期收起文案仍在", "HideMapLabels" in island and "RestoreMapLabels" in island)
check("不回退：v2.50.87 判定提示让位仍在", "internal bool IsEditorActive" in island)
check("不回退：官谱编辑卡三件按钮仍在面板上",
      all(k in main_src for k in ["把当前官谱提取成关卡库关卡并打开编辑",
                                  "导出当前特殊官谱照片 / 贴图资源",
                                  "原场景预览（保留兔子 / 蜗牛 / 特效）"]))

# ---------- 8. 版本与产物 ----------
check("版本：Info.json 已是 2.50.90", '"Version": "2.50.90"' in info)
dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zp = os.path.join(ROOT, "dist", "devmode-2.50.90-update.zip")
check("产物：dll 存在且体积为 416256", os.path.exists(dll) and os.path.getsize(dll) == 416256)
check("产物：zip 存在且体积为 365012", os.path.exists(zp) and os.path.getsize(zp) == 365012)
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
    check("产物：dll 的 SHA256 前缀为 da40e880",
          sha(open(dll, "rb").read()).startswith("da40e880"))

# ---------- 9. 文档与交付报告 ----------
check("文档：README 已有第 124 条", "124. **「面板上的开关」也可能是空的" in readme)
check("文档：README 条目数没有重复编号", readme.count("124. **") == 1)
check("文档：更新说明标题已升到 2.50.90", note.startswith("# devmode 更新说明（最新 v2.50.90）"))
check("文档：更新说明新增小节写清「两条入口」",
      "## v2.50.90" in note and "关卡编辑器" in note and "Ctrl+F12" in note)
check("文档：更新说明写了「不用重新换算」", "不用重新换算" in note)
check("文档：更新说明写了开关以前没生效", "没有任何代码读它" in note)

report_path = os.path.join(ROOT, "交付报告-v2.50.90.md")
check("报告：已改名为 v2.50.90", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.90.md")
    check("报告：0 节标题带本版版本号",
          "## 0. " in report and "（v2.50.90）" in report)
    check("报告：产物表写下 zip 的 SHA256 前缀", "72d03b4f124791f5" in report)
    check("报告：产物表写下 dll 的 SHA256 前缀", "da40e880e2246686" in report)
    check("报告：第 6 节条目数已抬到 124", "（**124 条**）" in report)
    check("报告：校验表已收录 _verify2590.py", "_verify2590.py" in report)
    check("报告：校验表的结果列已回填（没有残留 PENDING）", "PENDING" not in report)
    check("报告：0/A/B/C/D 五节齐全且最旧的 v2.50.85 已移出窗口",
          all(("## %s. " % k) in report for k in ["0", "A", "B", "C", "D"])
          and "（v2.50.85）" not in report.split("## 1. 主线一")[0])
    check("报告：主线二已覆盖本版", "v2.50.90" in between(report, "## 2. 主线二", "## 3. 主线三"))
    check("报告：验收步骤写了 Esc →「关卡编辑器」", "关卡编辑器" in between(report, "## 5. 你需要做的", "## 6. 完整历史"))

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(0 if not FAIL else 1)
