# -*- coding: utf-8 -*-
"""v2.50.117 离线验收：原生设置页只保留常用项，完整功能仍在 Ctrl+F12 面板。"""
import os
import sys

PASS, FAIL = 0, 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, detail)


root = "C:/Users/miden/Documents/ChatGPT/冰与火devmod/"
g = open(root + "src/GameSettingsIntegration.cs", encoding="utf-8").read()
main = open(root + "src/Main.cs", encoding="utf-8").read()

start = g.index("internal static readonly List<Item> Items = new List<Item>")
end = g.index("// ===== 反射缓存 =====")
items = g[start:end]

check("原生页签只保留 9 项", items.count("new Item(") == 9, items.count("new Item("))
for field in ["EnableDebug", "EnableImmortal", "EnableIsDev", "EnableFrameRateOverride",
              "EnableGameTitle", "GameTitleText", "EnableOfficialLevelEditor",
              "ReopenOfficialLevelInEditor", "act:SaveSettings"]:
    check("保留常用项 " + field, '"' + field + '"' in items)

check("不再塞三球子区到原生页签", "【三球】" not in items)
check("不再塞球外观/可访问性等长尾项", "EnableBallVisualScale" not in items
      and "EnableAccessibility" not in items and "EnableAprilFoolSwirl" not in items)
check("三球/长尾功能代码未删（动作仍在）", all(x in g for x in [
    "case \"act:ConvertPlanets\"", "case \"act:RestoreChart\"", "case \"act:FfxScan\"",
    "case \"act:PerfSnapshot\"", "case \"act:UpdateCheck\""]))
check("Ctrl+F12 面板仍在且保留不死开关", "EnableImmortal" in main and "OnGUI" in main)

# 前几版的契约不回退
check("devmode_ 前缀拦截仍在", 'NamePrefix = "devmode_"' in g and "StartsWith(NamePrefix" in g)
check("三个补丁仍在", all(x in g for x in ["class GenerateSettingsPatch", "class UpdateSettingPatch", "class SelectTabPatch"]))
check("本地化字体与原生 InputField 仍在", "ApplyLocalizedFont" in g and "input.textComponent = valueLabel;" in g
      and "TMPro.TMP_InputField" not in g)
check("Action 居中与箭头 ScaleXY 仍在", "ApplyActionLayout" in g and "new Vector3(0f, 0f, 1f)" in g)
check("行列表类型与游戏同型", "Activator.CreateInstance(tabsList.GetType().GetGenericArguments()[0])" in g)
check("三个 TargetMethod 显式标注", g.count("[HarmonyTargetMethod]") == 3, g.count("[HarmonyTargetMethod]"))

# 版本与文档
info = open(root + "Info.json", encoding="utf-8").read()
readme = open(root + "README.md", encoding="utf-8").read()
notes = open(root + "docs/更新说明.md", encoding="utf-8").read()
check("Info.json 版本 2.50.117", '"Version": "2.50.117"' in info)
check("README 第 151 条", "151. **原生设置页只保留常用项**" in readme)
check("更新说明头 v2.50.117", notes.splitlines()[0].startswith("# devmode 更新说明（最新 v2.50.117）"))
check("更新说明新增 v2.50.117 小节", "## v2.50.117" in notes)
dist_info = os.path.join(root, "dist", "devmode", "Info.json")
if os.path.exists(dist_info):
    check("dist Info.json 同步 2.50.117", '"Version": "2.50.117"' in open(dist_info, encoding="utf-8").read())

print("\n==== 结果：%d PASS / %d FAIL ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
