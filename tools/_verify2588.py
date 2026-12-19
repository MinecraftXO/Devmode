# -*- coding: utf-8 -*-
"""v2.50.88 校验：面板不透明 + 编辑期收起世界地图入口文案。

断言分七组：面板底色、文案收起（含「只关渲染组件、不关 GameObject」的取舍）、
还原链路、每帧补扫、不回退、产物与版本、文档。顺序类断言一律用 index 比较。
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
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

# ---------- 1. 面板底色 ----------
fill = between(src, "private static Texture2D PanelFill", "private static void FillPanel")
check("面板：PanelFill 走 1x1 贴图且 hideFlags 防回收",
      "new Texture2D(1, 1)" in fill and "HideFlags.HideAndDontSave" in fill)
check("面板：底色不透明（alpha 写死 1f，两套主题都要）",
      fill.count(", 1f)") >= 2 and "0.043f, 0.047f, 0.059f, 1f" in fill
      and "0.965f, 0.969f, 0.976f, 1f" in fill)
check("面板：深浅跟 UMM 皮肤走，且靠缓存标记重刷（换主题不会用旧色）",
      "UmmTheme.Ensure()" in fill and "panelFillDark != UmmTheme.Dark" in fill
      and "panelFillReady" in fill)
check("面板：左右两块都先铺底再画 Box（顺序不能反）",
      -1 < src.find("FillPanel(new Rect(0f, 0f, LeftPanelWidth, Screen.height));")
      < src.find("GUI.Box(new Rect(0f, 0f, LeftPanelWidth, Screen.height), string.Empty);")
      and -1 < src.find("FillPanel(new Rect(Screen.width - RightPanelWidth, 0f")
      < src.find("GUI.Box(new Rect(Screen.width - RightPanelWidth, 0f"))

# ---------- 2. 文案收起：取舍 ----------
hide = between(src, "private void HideMapLabels()", "private void RestoreMapLabels()")
check("文案：TextMesh 走 GetComponent<Renderer>()（TextMesh 不是 Behaviour，没有 enabled）",
      "text.GetComponent<Renderer>()" in hide and "renderer.enabled = false" in hide)
check("文案：Canvas 文字走 Text.enabled = false",
      "UnityEngine.UI.Text" in hide and "text.enabled = false" in hide)
check("文案：全程不调 SetActive（不关别人的 GameObject / 不连点击区域一起关）",
      "SetActive" not in hide)
check("文案：必须属于当前场景（Resources.FindObjectsOfTypeAll 会捞到别的场景）",
      hide.count("target.scene != scene") == 2 and "scene.isLoaded" in hide)
check("文案：跳过本模组自己的标签（devmode_ 前缀）",
      hide.count('StartsWith("devmode_"') == 2)
check("文案：关键字表覆盖截图里的三处 + 英文兜底",
      all(k in src for k in ["关卡编辑器", "自定义关卡", "校准", "Level Editor", "Custom Level", "Calibration"]))
check("文案：关键字用不区分大小写的子串匹配（Trim 后判）",
      "StringComparison.OrdinalIgnoreCase" in between(src, "private static bool IsMapLabelText", "private void RestoreMapLabels")
      and "trimmed.Length == 0" in between(src, "private static bool IsMapLabelText", "private void RestoreMapLabels"))

# ---------- 3. 还原链路 ----------
restore = between(src, "private void RestoreMapLabels()", "private void DrawEditorOverlay")
check("还原：Renderer / Behaviour 两种都还原成进入前的值",
      "entry.Renderer.enabled = entry.WasEnabled" in restore
      and "entry.Behaviour.enabled = entry.WasEnabled" in restore)
check("还原：退出编辑器时调用",
      -1 < src.find("RestoreMapLabels();") and
      src.find("RestoreMapLabels();") < src.find('Main.LogDev("退出岛屿编辑器'))
check("还原：换场景清引用时也调用（防止带着隐藏状态切场景）",
      "RestoreMapLabels();" in between(src, "private void ClearSceneReferences()", "private static string DrawText"))
check("进入：EnterEditor 里 editorActive = true 之后立刻收一次",
      -1 < src.find("editorActive = true;") < src.find("HideMapLabels();", src.find("private void EnterEditor"))
      < src.find("Camera camera = Camera.main;", src.find("private void EnterEditor")))

# ---------- 4. 每帧补扫 ----------
tick = between(src, "internal void Update(Settings settings)", "private void UpdateIndependentGridInput")
check("补扫：每帧只在编辑期扫、间隔 1 秒",
      "editorActive && Time.realtimeSinceStartup >= nextLabelScanRealtime" in tick
      and "nextLabelScanRealtime = Time.realtimeSinceStartup + 1f;" in tick)
check("补扫：扫的仍是同一个 HideMapLabels（不做第二套识别）",
      tick.count("HideMapLabels();") == 1)

# ---------- 5. 不回退 ----------
check("不回退：v2.50.87 的 IsEditorActive 让位仍在",
      "internal bool IsEditorActive" in src)
check("不回退：v2.50.86 的落地白名单修复仍在",
      "NormalizeFreeroamFlags" in src and "freeroamGenerated" in src)
check("不回退：v2.50.85 的母版缓存仍在",
      "GetFloorTemplate" in src and "floorTemplateMaster" in src)
check("回退风险：没有把面板 Box 直接删掉（边框还在）",
      "GUI.Box(new Rect(0f, 0f, LeftPanelWidth, Screen.height), string.Empty);" in src)

# ---------- 6. 产物与版本 ----------
check("版本：Info.json 已是 2.50.88", '"Version": "2.50.88"' in info)
dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zp = os.path.join(ROOT, "dist", "devmode-2.50.88-update.zip")
check("产物：dll 存在且体积为 412672", os.path.exists(dll) and os.path.getsize(dll) == 412672)
check("产物：zip 存在且体积为 359569", os.path.exists(zp) and os.path.getsize(zp) == 359569)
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
        c = open(os.path.join(game, name), "rb").read() if os.path.exists(os.path.join(game, name)) else b""
        if not (sha(a) == sha(b) == sha(c)):
            same = False
    check("产物：zip / dist / 游戏目录 六件哈希全等", same)
    check("产物：dll 的 SHA256 前缀为 68e30850",
          sha(open(dll, "rb").read()).startswith("68e30850"))

# ---------- 7. 文档 ----------
check("文档：README 已有第 122 条", "122. **「面板后面的东西会透上来」" in readme)
check("文档：更新说明标题已升到 2.50.88", note.startswith("# devmode 更新说明（最新 v2.50.88）"))
check("文档：更新说明点明信息卡来自 LevelLibrary", "LevelLibrary" in note)
check("文档：更新说明写了「不用重新换算」", "不用重新换算" in note)
check("文档：README 记下「只关渲染组件不关 GameObject」的取舍",
      "只关 `Renderer` / `Text.enabled`，不 `SetActive(false)`" in readme)

# ---------- 8. 交付报告 ----------
report_path = os.path.join(ROOT, "交付报告-v2.50.88.md")
check("报告：已改名为 v2.50.88", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.88.md")
    check("报告：0 节标题带本版版本号",
          "## 0. " in report and "（v2.50.88）" in report)
    check("报告：产物表写下 zip 的 SHA256 前缀", "38c4d737a2329b75" in report)
    check("报告：第 6 节条目数已抬到 122", "（**122 条**）" in report)
    check("报告：校验表已收录 _verify2588.py", "_verify2588.py" in report)
    check("报告：0/A/B/C/D 五节齐全且最旧的 v2.50.83 已移出窗口",
          all(("## %s. " % k) in report for k in ["0", "A", "B", "C", "D"])
          and "补上许可证（Apache License 2.0）（v2.50.83）" not in report)
    check("报告：表格里没有残留的字面量换行（\\\\n）", chr(92) + "n| " not in report)

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(0 if not FAIL else 1)
