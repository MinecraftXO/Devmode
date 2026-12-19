# -*- coding: utf-8 -*-
"""v2.50.116 离线验收：原生设置页的字体/字号/位置对齐游戏原生控件。"""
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

# 1. 反编译事实：原生 GenerateSettings 对 label/valueLabel/tab label 调 RDString.SetLocalizedFont。
#    漏掉这步时 prefab 的拉丁字形沿用大号手写体，中文回退成另一种字号 —— 截图里的 "Gay"/"Build"。
check("反射 RDString.SetLocalizedFont", 'AccessTools.Method(rdString, "SetLocalizedFont", new[] { typeof(Text) })' in g)
check("反射 RDString.Get(on/off)", 'AccessTools.Method(rdString, "Get", new[] { typeof(string), typeof(Dictionary<string, object>) })' in g)
check("存在 ApplyLocalizedFont 助手", "private static void ApplyLocalizedFont(Text text)" in g
      and "mSetLocalizedFont.Invoke(null, new object[] { text })" in g)
check("页签文字本地化", 'tabLabelText.text = "devmode"; ApplyLocalizedFont(tabLabelText);' in g)
check("行标签本地化", "label.text = it.label; ApplyLocalizedFont(label);" in g)
check("值标签本地化", "ApplyLocalizedFont(fSettingValueLabel.GetValue(row) as Text);" in g)
check("Bool 值用游戏原语 on/off", "value.text = OnOffText(v);" in g
      and '"pauseMenu.settings.on"' in g and '"pauseMenu.settings.off"' in g)

# 2. 文本框：原生 valueLabel 本身就是 Text，直接复用并本地化；不再新建 TMP 默认字体。
check("不再新建 TMP_InputField", "TMPro.TMP_InputField" not in g and "m_TextComponent" not in g)
check("不再隐藏 valueLabel", "valueLabel.gameObject.SetActive(false)" not in g)
check("复用原生 valueLabel 挂 InputField", "InputField input = valueGo.GetComponent<InputField>();" in g
      and "input.textComponent = valueLabel;" in g)
check("输入框不抢导航键", "input.navigation = new Navigation { mode = Navigation.Mode.None };" in g)
check("输入写回并保存", "input.onEndEdit.AddListener" in g and "Main.SaveSettings();" in g)

# 3. 行布局：Action 照原生拉伸+居中；箭头必须 ScaleXY(0,0)（SetFocus 会重新 SetActive(true)）。
check("Action 行原生居中布局", "private static void ApplyActionLayout(object row)" in g
      and "rt.offsetMax = new Vector2(-rt.offsetMin.x, rt.offsetMax.y);" in g
      and "label.alignment = TextAnchor.MiddleCenter;" in g)
check("箭头按 ScaleXY(0,0) 收起", "new Vector3(0f, 0f, 1f)" in g and "private static void ScaleArrows(object row, bool visible)" in g)
check("Text 行借用 Keys 左对齐隐藏箭头", ': it.kind == Kind.Action ? "Action" : "Keys";' in g
      and "else if (it.kind == Kind.Text) ScaleArrows(row, false);" in g)
check("Int 行按上下限刷新箭头", "SetIntArrows(row, display, rawMin, rawMax);" in g)

# 4. v2.50.114/115 的契约不回退
check("三个补丁仍在", all(x in g for x in ["class GenerateSettingsPatch", "class UpdateSettingPatch", "class SelectTabPatch"]))
check("devmode_ 前缀拦截仍在", 'NamePrefix = "devmode_"' in g and "StartsWith(NamePrefix" in g)
check("组件类型按业务类取", "tabGo.GetComponent(tabType) as Component" in g and "go.GetComponent(buttonType) as Component" in g)
check("行列表类型与游戏同型", "Activator.CreateInstance(tabsList.GetType().GetGenericArguments()[0])" in g)
check("三个 TargetMethod 显式标注", g.count("[HarmonyTargetMethod]") == 3, g.count("[HarmonyTargetMethod]"))
check("幂等判断仍在", "c.name == TabKey" in g)
check("动作仍接真实实现", "Main.ConvertPlanets" in g and "Main.DisableTripleBall()" in g)

print("\n==== 结果：%d PASS / %d FAIL ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
