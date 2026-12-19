# -*- coding: utf-8 -*-
"""v2.50.115 离线验收：修复原生设置页签注入的反射/组件类型错误。"""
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

# 1. 反编译事实（来自游戏 3.4.0 r150 Assembly-CSharp.dll）
# PauseSettingButton.name 继承自 UnityEngine.Object（不是声明字段）。
# SettingsTabButton.index 继承自 GeneralPauseButton（也不是声明字段）。
# 两个 prefab 的第一个 Component 都是 RectTransform，不能用 GetComponent(typeof(Component)) 取业务组件。
check("不再读取不存在的 name 字段", 'AccessTools.Field(btn, "name")' not in g and "fSettingName" not in g)
check("用 UnityEngine.Object.name 取行名", "string name = row.name;" in g)
check("缓存正确的按钮/页签业务类型", "buttonType = AccessTools.TypeByName(\"PauseSettingButton\")" in g
      and "tabType = AccessTools.TypeByName(\"SettingsTabButton\")" in g)
check("页签按 SettingsTabButton 取组件", "tabGo.GetComponent(tabType) as Component" in g)
check("行按 PauseSettingButton 取组件", "go.GetComponent(buttonType) as Component" in g)
check("不再用 prefab 的首个 Component 猜类型", "GetComponent(typeof(Component))" not in g)
check("index 从 GeneralPauseButton 基类读", 'AccessTools.Field(AccessTools.TypeByName("GeneralPauseButton"), "index")' in g)

# 2. List<T> 类型必须匹配：settingsTabs 是 List<List<PauseSettingButton>>，不能塞 List<object>
check("创建与游戏同型的行列表", "Activator.CreateInstance(tabsList.GetType().GetGenericArguments()[0])" in g)
check("行列表元素仍是 object 时不通过", "var newRows = new List<object>();" not in g)

# 3. 补丁发现加固：显式标注三个目标方法与三个回调
check("三个 TargetMethod 显式标注", g.count("[HarmonyTargetMethod]") == 3, g.count("[HarmonyTargetMethod]"))
check("GenerateSettings Postfix 显式标注", "[HarmonyPostfix]\n            private static void Postfix(object __instance)" in g)
check("UpdateSetting Prefix 显式标注", "[HarmonyPrefix]\n            private static bool Prefix(object __instance, object[] __args)" in g)
check("SelectTab Postfix 显式标注", "[HarmonyPostfix]\n            private static void Postfix(object __instance, int index, bool force)" in g)

# 4. 诊断可观测性：之前 Reflect 静默 false，日志一行都没有
for msg in ["游戏 UI 类型未找到", "反射缺少必要字段", "注入前置对象为空",
            "页签列表类型不匹配", "页签组件类型不匹配", "行组件类型不匹配"]:
    check("诊断：" + msg, msg in g)

# 5. 原生显示细节：Action/Text 收箭头，Int 按上下限显示箭头
check("Action/Text 隐藏左右箭头", "if (typeStr == \"Action\") HideArrows(row);" in g
      and "private static void HideArrows(object row)" in g)
check("Int 按上下限刷新箭头", "SetIntArrows(row, display, rawMin, rawMax);" in g
      and "private static void SetIntArrows(object row, float display, float rawMin, float rawMax)" in g)

# 6. 原有 v2.50.114 契约不回退
check("三个补丁仍在", all(x in g for x in ["class GenerateSettingsPatch", "class UpdateSettingPatch", "class SelectTabPatch"]))
check("devmode_ 前缀拦截仍在", 'NamePrefix = "devmode_"' in g and "StartsWith(NamePrefix" in g)
check("Prefix return false 仍在", "return false;" in g)
check("TMP 输入框仍在", '"TMPro.TMP_InputField, Unity.TextMeshPro"' in g and '"onEndEdit"' in g)
check("幂等判断仍在", "c.name == TabKey" in g)
check("动作仍接真实实现", "Main.SaveSettings()" in g and "Main.ConvertPlanets" in g and "Main.DisableTripleBall()" in g)

print("\n==== 结果：%d PASS / %d FAIL ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
