# -*- coding: utf-8 -*-
"""v2.50.87 校验：按 M 后左上角文字糊成一片 —— 两个 overlay 抢同一像素位置。

断言分六组：让位判据（源码）、位置事实、不回退、版本与产物、文档、报告。
顺序类断言一律用 index 比较，不用「字符串存在」糊过去。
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


src = read(os.path.join("src", "IslandManager.cs"))
judge = read(os.path.join("src", "JudgementIndicatorOverlay.cs"))
main_src = read(os.path.join("src", "Main.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

# ---------- 1. 让位判据 ----------
check("源码：IslandManager 暴露只读 IsEditorActive",
      "internal bool IsEditorActive" in src and "get { return editorActive; }" in src)
check("源码：IsEditorActive 是只读属性（无 setter）",
      "set {" not in between(src, "internal bool IsEditorActive", "private void DrawEditorOverlay")
      and "set{" not in between(src, "internal bool IsEditorActive", "private void DrawEditorOverlay"))
check("源码：Main.IslandEditorActive 汇总包含空判",
      "internal static bool IslandEditorActive" in main_src
      and "islandManager != null && islandManager.IsEditorActive" in main_src)

on_gui = between(judge, "private void OnGUI()", "private static Font GetCjkFont()")
check("判定提示：编辑器激活时直接返回", "if (Main.IslandEditorActive)" in on_gui)
check("判定提示：让位判断在样式构造之前（不白建 GUIStyle）",
      -1 < on_gui.find("Main.IslandEditorActive") < on_gui.find("cachedStyle == null"))
check("判定提示：让位判断在原有开关判断之后（原开关语义不变）",
      -1 < on_gui.find("Main.Settings.MsJudgeMode == 0") < on_gui.find("Main.IslandEditorActive"))
check("判定提示：只在 OnGUI 一处判断，不散落",
      judge.count("Main.IslandEditorActive") == 1)

# ---------- 2. 位置事实（不改位置，只让位） ----------
check("位置：判定提示仍锚在 (12,12)（本版没搬位置）",
      "new Rect(12f, 12f, 900f, 24f)" in judge)
check("位置：编辑器左面板仍锚在 (12,10)",
      "GUILayout.BeginArea(new Rect(12f, 10f, LeftPanelWidth - 24f" in src)
check("位置：全项目左上角锚点只有这两处",
      len([l for l in (src.splitlines() + judge.splitlines() + main_src.splitlines())
           if "new Rect(12f, 1" in l or "BeginArea(new Rect(12f, 1" in l]) == 2)

# ---------- 3. 不回退 ----------
check("不回退：编辑器标题已去掉硬编码版本 2.10.6",
      "devmode 2.10.6" not in src)
check("不回退：编辑器标题仍在", 'GUILayout.Label("岛屿编辑器 - 添加");' in src)
check("不回退：v2.50.86 落地白名单还在", "NormalizeFreeroamFlags(floor, true);" in src)
check("不回退：v2.50.86 落点基准还在", "SyncFloorAnchor(floor);" in src)
check("不回退：v2.50.85 母版缓存还在", "GetFloorTemplate()" in src)

# ---------- 4. 版本与产物 ----------
check("Info.json 版本 2.50.87", '"Version": "2.50.87"' in info)

dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zip_path = os.path.join(ROOT, "dist", "devmode-2.50.87-update.zip")
check("产物：devmode.dll 已生成", os.path.exists(dll))
check("产物：zip 已生成", os.path.exists(zip_path))
if os.path.exists(dll):
    check("产物：dll 体积 410,624", os.path.getsize(dll) == 410624)
    check("产物：dll 的 SHA256 前缀 5fc7b42e",
          hashlib.sha256(open(dll, "rb").read()).hexdigest().startswith("5fc7b42e"))
if os.path.exists(zip_path):
    check("产物：zip 体积 357,154", os.path.getsize(zip_path) == 357154)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        check("zip：六件齐全", sorted(names) == sorted(
            ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]))
        inner_readme = z.read("README.md").decode("utf-8")
        inner_note = z.read("更新说明.md").decode("utf-8")
        check("zip：README 内含第 121 条", "121. **「两个 overlay 抢同一个像素位置」" in inner_readme)
        check("zip：更新说明含 v2.50.87 小节", "## v2.50.87" in inner_note)
        check("zip：Info.json 为 2.50.87", '"Version": "2.50.87"' in z.read("Info.json").decode("utf-8"))
        check("zip：LICENSE / NOTICE 与根目录逐字节一致",
              hashlib.sha256(z.read("LICENSE")).hexdigest() == hashlib.sha256(open(os.path.join(ROOT, "LICENSE"), "rb").read()).hexdigest()
              and hashlib.sha256(z.read("NOTICE")).hexdigest() == hashlib.sha256(open(os.path.join(ROOT, "NOTICE"), "rb").read()).hexdigest())

game = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
if os.path.exists(os.path.join(game, "devmode.dll")):
    a = open(dll, "rb").read()
    b = open(os.path.join(game, "devmode.dll"), "rb").read()
    check("部署：游戏目录 dll 与 dist 逐字节一致", hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest())
    check("部署：游戏目录文档与 dist 逐字节一致",
          all(hashlib.sha256(open(os.path.join(game, n), "rb").read()).hexdigest()
              == hashlib.sha256(open(os.path.join(ROOT, "dist", "devmode", n), "rb").read()).hexdigest()
              for n in ("README.md", "更新说明.md", "Info.json", "LICENSE", "NOTICE")))

# ---------- 5. 文档 ----------
check("README：第 121 条指向校验脚本", "_verify2587.py" in readme)
check("README：写明两个坐标 (12,12) / (12,10)", "(12,12)" in readme and "(12,10)" in readme)
check("README：写明只有开了毫秒判定才叠",
      "MsJudgeMode != 0 && ShowMsJudgeIndicator" in readme)
check("更新说明：首行版本已抬到 2.50.87", note.startswith("# devmode 更新说明（最新 v2.50.87）"))
check("更新说明：写明「不用重新换算」", "不用重新换算" in note)
check("更新说明：写明退出后自动恢复", "自动恢复" in note)

# ---------- 6. 交付报告 ----------
report_path = os.path.join(ROOT, "交付报告-v2.50.87.md")
check("报告：已改名为 v2.50.87", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.87.md")
    check("报告：0 节标题带本版版本号", "（v2.50.87）" in report)
    check("报告：第 6 节条目数已抬到 121", "（**121 条**）" in report)
    check("报告：校验表已收录 _verify2587.py", "_verify2587.py" in report)

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(1 if FAIL else 0)
