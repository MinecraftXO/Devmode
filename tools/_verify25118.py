# -*- coding: utf-8 -*-
"""v2.50.118 离线验收：原生设置页箭头可点击 + 文本输入框不再 NullReference。"""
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

# 1. 点击箭头没反应的根因：注入行没走 SetFocus(false)，SelectTab 也不选行 ⇒ selectedIndex=-1 时
#    UpdateSelectedSetting 直接 return。修法：注入时收起全部箭头，进入 devmode 页强制选中首行。
check("反射行 SetFocus 与菜单 Select", "mSelectRow = AccessTools.Method(settingsMenuType, \"Select\", new[] { typeof(int), typeof(bool) })" in g
      and "mRowSetFocus = AccessTools.Method(buttonType, \"SetFocus\", new[] { typeof(bool) })" in g)
check("注入后收起每行焦点/箭头", "mRowSetFocus?.Invoke(row, new object[] { false });" in g)
check("进入页签强制选中首行", "mSelectRow?.Invoke(__instance, new object[] { 0, true });" in g)
check("点击有诊断日志", '"[游戏设置] 拦截 " + name + "，action="' in g)

# 2. 文本输入框：同一个 GameObject 上叠加 Image 失败（Graphic 不允许叠加）⇒ NullReference。
#    直接拿原生 Text 当 targetGraphic，不再 AddComponent<Image>。
check("不再叠加 Image", "AddComponent<Image>()" not in g and "Image bg =" not in g)
check("Text 直接当 targetGraphic", "input.targetGraphic = valueLabel;" in g and "valueLabel.raycastTarget = true;" in g)
check("仍用原生 InputField/单行", "input.textComponent = valueLabel;" in g
      and "InputField.LineType.SingleLine" in g and "TMPro.TMP_InputField" not in g)

# 3. v2.50.117 常用项契约不回退
start = g.index("internal static readonly List<Item> Items = new List<Item>")
end = g.index("// ===== 反射缓存 =====")
items = g[start:end]
check("原生页仍是 9 项", items.count("new Item(") == 9, items.count("new Item("))
check("Debug/不死仍在", '"EnableDebug"' in items and '"EnableImmortal"' in items)
check("devmode_ 前缀拦截仍在", 'NamePrefix = "devmode_"' in g and "StartsWith(NamePrefix" in g)
check("三个补丁仍在", all(x in g for x in ["class GenerateSettingsPatch", "class UpdateSettingPatch", "class SelectTabPatch"]))
check("本地化字体与 Action 居中仍在", "ApplyLocalizedFont" in g and "ApplyActionLayout" in g)
check("行列表类型与游戏同型", "Activator.CreateInstance(tabsList.GetType().GetGenericArguments()[0])" in g)
check("三个 TargetMethod 显式标注", g.count("[HarmonyTargetMethod]") == 3, g.count("[HarmonyTargetMethod]"))

# 4. 版本与文档
info = open(root + "Info.json", encoding="utf-8").read()
readme = open(root + "README.md", encoding="utf-8").read()
notes = open(root + "docs/更新说明.md", encoding="utf-8").read()
check("Info.json 版本 2.50.118", '"Version": "2.50.118"' in info)
check("README 第 152 条", "152. **原生设置页箭头点不了**" in readme)
check("更新说明头 v2.50.118", notes.splitlines()[0].startswith("# devmode 更新说明（最新 v2.50.118）"))
check("更新说明新增 v2.50.118 小节", "## v2.50.118" in notes)
dist_info = os.path.join(root, "dist", "devmode", "Info.json")
if os.path.exists(dist_info):
    check("dist Info.json 同步 2.50.118", '"Version": "2.50.118"' in open(dist_info, encoding="utf-8").read())

print("\n==== 结果：%d PASS / %d FAIL ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
