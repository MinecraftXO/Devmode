using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using UnityEngine.UI;

namespace ADOFAIMemorySwitches
{
    // v2.50.114 引入，115 修反射，116 对齐字体/布局，117 精简常用项，118 修箭头点击：把 devmode 做成「游戏原生设置面板」里的一个页签。
    //
    // 架构（为什么这样，踩过的坑见 README 147 之后）：
    //   1. 游戏设置面板 SettingsMenu 从资源 "PauseMenuSettings" 生成一批 PauseSettingButton，
    //      按 name 硬编码 switch（UpdateSetting）读写各自字段。两套 UI 无法真正嵌套：
    //      游戏用 UGUI(Canvas)，devmode 用 UMM 的 IMGUI 顶级窗口 —— 所以不能把 IMGUI 塞进来。
    //   2. 做法是「复用游戏自己的控件」：Patch GenerateSettings 的 Postfix，往 settingsTabs /
    //      tabButtons 里追加一个 devmode 页签 + 一批 PauseSettingButton（直接 Instantiate 游戏的
    //      buttonPrefab / tabButtonPrefab）。这样外观、键盘导航、滚动、焦点、音效全部是原生的。
    //   3. Patch UpdateSetting 的 Prefix：name 以 "devmode_" 开头时，我们自己按字段名反射读写
    //      Main.Settings，更新 valueLabel，然后 return false 拦掉游戏原 switch（不碰它一行）。
    //   4. 文本项：游戏没有自由文本框（只有 Bool/Int/Enum/Keys/Action）。给这些行在运行时挂一个
    //      TMP_InputField，落在 valueLabel 所在的 RectTransform 上；onEndEdit 写回 Settings。
    //   5. 全部 fail-open：任何反射/构造失败都只记日志，游戏原生设置照常可用（不会被搞坏）。
    //
    // v2.50.117：原生页签只放常用项；三球与其余全部功能保留在 Ctrl+F12 后备面板，代码不删。
    internal static class GameSettingsIntegration
    {
        internal const string NamePrefix = "devmode_";
        private const string TabKey = "devmode";

        // 控件种类：Bool / Int（含 float, 用 scale 放大成整数）/ Action / Text
        internal enum Kind { Bool, Int, Action, Text }

        internal sealed class Item
        {
            internal string field;      // Main.Settings 上的字段名（Action 为方法 key）
            internal string label;      // 显示名
            internal Kind kind;
            internal bool triple;       // 是否三球子区
            internal float min, max, step, scale; // Int: 显示值=字段值*scale；step 为显示步
            internal string unit;
            internal Item(string f, string l, Kind k, bool tri = false,
                float mn = 0f, float mx = 1f, float st = 1f, float sc = 1f, string u = "")
            {
                field = f; label = l; kind = k; triple = tri;
                min = mn; max = mx; step = st; scale = sc; unit = u;
            }
        }

        // ===== 配置表：原生设置页只放常用项，完整功能仍保留在 Ctrl+F12 面板 =====
        // v2.50.117：106 项太长，按用户要求只留 Debug / 不死 / isDev / 帧率 / 标题 / 官谱编辑 / 保存等常用项。
        internal static readonly List<Item> Items = new List<Item>
        {
            new Item("EnableIsDev","开启 isDev",Kind.Bool),
            new Item("EnableImmortal","不死模式 (noFail)",Kind.Bool),
            new Item("EnableDebug","开启 Debug",Kind.Bool),
            new Item("EnableGameTitle","修改右上角游戏标题",Kind.Bool),
            new Item("GameTitleText","游戏标题文本",Kind.Text),
            new Item("EnableFrameRateOverride","解除帧率限制",Kind.Bool),
            new Item("EnableOfficialLevelEditor","允许编辑普通官谱",Kind.Bool),
            new Item("ReopenOfficialLevelInEditor","提取后再开一遍",Kind.Bool),
            new Item("act:SaveSettings","保存设置到 Settings.xml",Kind.Action),
        };

        // ===== 反射缓存 =====
        private static Type settingsMenuType;
        private static Type buttonType;
        private static Type tabType;
        private static FieldInfo fSettingsTabs, fTabButtons, fContent, fTabContainer, fButtonPrefab, fTabPrefab, fSelectedTab;
        private static MethodInfo mSelectTab, mSelectRow, mRowSetFocus, mSetLocalizedFont, mRDStringGet;
        private static FieldInfo fSettingType, fSettingLabel, fSettingValueLabel;
        private static FieldInfo fRightArrow, fLeftArrow, fMin, fMax, fChangeBy, fMult, fHasRange, fInitialValue, fCachedValue;
        private static bool reflected;
        private static readonly Dictionary<string, Item> byName = new Dictionary<string, Item>();
        private static readonly List<object> injectedButtons = new List<object>();
        private static readonly List<string> injectedNames = new List<string>();
        private static object injectedTabButton;
        private static int tabIndex = -1;
        private static readonly HashSet<string> writtenByUs = new HashSet<string>();

        internal static bool Ready => reflected;

        private static bool Reflect()
        {
            if (reflected) return true;
            try
            {
                settingsMenuType = AccessTools.TypeByName("SettingsMenu");
                buttonType = AccessTools.TypeByName("PauseSettingButton");
                tabType = AccessTools.TypeByName("SettingsTabButton");
                if (settingsMenuType == null || buttonType == null || tabType == null)
                {
                    Main.LogDev("[游戏设置] 游戏 UI 类型未找到，页签未注入。");
                    return false;
                }
                Type btn = buttonType;
                Type tab = tabType;
                fSettingsTabs = AccessTools.Field(settingsMenuType, "settingsTabs");
                fTabButtons = AccessTools.Field(settingsMenuType, "tabButtons");
                fContent = AccessTools.Field(settingsMenuType, "settingsScrollRectContent");
                fTabContainer = AccessTools.Field(settingsMenuType, "tabButtonsContainer");
                fButtonPrefab = AccessTools.Field(settingsMenuType, "buttonPrefab");
                fTabPrefab = AccessTools.Field(settingsMenuType, "tabButtonPrefab");
                fSelectedTab = AccessTools.Field(settingsMenuType, "selectedTab");
                mSelectTab = AccessTools.Method(settingsMenuType, "SelectTab", new[] { typeof(int), typeof(bool) });
                mSelectRow = AccessTools.Method(settingsMenuType, "Select", new[] { typeof(int), typeof(bool) });
                mRowSetFocus = AccessTools.Method(buttonType, "SetFocus", new[] { typeof(bool) });
                Type rdString = AccessTools.TypeByName("RDString");
                mSetLocalizedFont = rdString == null ? null : AccessTools.Method(rdString, "SetLocalizedFont", new[] { typeof(Text) });
                mRDStringGet = rdString == null ? null : AccessTools.Method(rdString, "Get", new[] { typeof(string), typeof(Dictionary<string, object>) });
                if (mSetLocalizedFont == null)
                    Main.LogDev("[游戏设置] RDString.SetLocalizedFont 未找到，行字体可能与原生不一致。");
                fSettingType = AccessTools.Field(btn, "type");
                fSettingLabel = AccessTools.Field(btn, "label");
                fSettingValueLabel = AccessTools.Field(btn, "valueLabel");
                fRightArrow = AccessTools.Field(btn, "rightArrow");
                fLeftArrow = AccessTools.Field(btn, "leftArrow");
                fMin = AccessTools.Field(btn, "minInt");
                fMax = AccessTools.Field(btn, "maxInt");
                fChangeBy = AccessTools.Field(btn, "changeBy");
                fMult = AccessTools.Field(btn, "multiplyBy");
                fHasRange = AccessTools.Field(btn, "hasRange");
                fInitialValue = AccessTools.Field(btn, "initialValue");
                fCachedValue = AccessTools.Field(btn, "CachedValue");
                if (fSettingsTabs == null || fTabButtons == null || fContent == null || fTabContainer == null
                    || fButtonPrefab == null || fTabPrefab == null || fSettingType == null
                    || fSettingLabel == null || fSettingValueLabel == null)
                {
                    Main.LogDev("[游戏设置] 反射缺少必要字段，页签未注入。");
                    return false;
                }
                byName.Clear();
                for (int i = 0; i < Items.Count; i++)
                {
                    string key = NamePrefix + Items[i].field;
                    if (!byName.ContainsKey(key)) byName[key] = Items[i];
                }
                reflected = true;
                return true;
            }
            catch (Exception e)
            {
                Main.LogDev("[游戏设置] 反射失败：" + e.GetType().Name + " " + e.Message);
                return false;
            }
        }

        // 原生 GenerateSettings 在设置完文本后对 label/valueLabel 调用 RDString.SetLocalizedFont。
        // 少这一步，注入行的拉丁字母会沿用 prefab 的大号手写体，字号和位置都与原生行对不上。
        private static void ApplyLocalizedFont(Text text)
        {
            if (text == null || mSetLocalizedFont == null) return;
            try { mSetLocalizedFont.Invoke(null, new object[] { text }); }
            catch (Exception e) { Main.LogDev("[游戏设置] 字体本地化失败：" + e.GetType().Name + " " + e.Message); }
        }

        private static string Loc(string key)
        {
            if (mRDStringGet == null || string.IsNullOrEmpty(key)) return null;
            try { return mRDStringGet.Invoke(null, new object[] { key, null }) as string; }
            catch (Exception) { return null; }
        }

        private static string OnOffText(bool v)
        {
            return Loc(v ? "pauseMenu.settings.on" : "pauseMenu.settings.off") ?? (v ? "开启" : "关闭");
        }

        // ===== 补丁 1：GenerateSettings Postfix —— 注入页签和按钮行 =====
        [HarmonyPatch]
        internal static class GenerateSettingsPatch
        {
            [HarmonyTargetMethod]
            private static MethodBase TargetMethod()
            {
                Type t = AccessTools.TypeByName("SettingsMenu");
                return t == null ? null : AccessTools.Method(t, "GenerateSettings");
            }

            [HarmonyPostfix]
            private static void Postfix(object __instance)
            {
                try { Inject(__instance); }
                catch (Exception e) { Main.LogDev("[游戏设置] 注入失败（不影响原生设置）：" + e.GetType().Name + " " + e.Message); }
            }
        }

        private static void Inject(object menu)
        {
            if (!Reflect()) return;
            object tabsObj = fSettingsTabs.GetValue(menu);
            object tabButtonsObj = fTabButtons.GetValue(menu);
            GameObject buttonPrefab = fButtonPrefab.GetValue(menu) as GameObject;
            GameObject tabPrefab = fTabPrefab.GetValue(menu) as GameObject;
            Transform tabContainer = fTabContainer.GetValue(menu) as Transform;
            Transform content = fContent.GetValue(menu) as Transform;
            if (tabsObj == null || tabButtonsObj == null || buttonPrefab == null || tabPrefab == null
                || tabContainer == null || content == null)
            {
                Main.LogDev("[游戏设置] 注入前置对象为空，页签未注入。");
                return;
            }

            // 幂等：同名页签已注入过就跳过
            var tabsList = tabsObj as System.Collections.IList;
            var btnList = tabButtonsObj as System.Collections.IList;
            if (tabsList == null || btnList == null)
            {
                Main.LogDev("[游戏设置] 页签列表类型不匹配，页签未注入。");
                return;
            }
            for (int i = 0; i < btnList.Count; i++)
            {
                Component c = btnList[i] as Component;
                if (c != null && c.name == TabKey) return;
            }

            // 页签按钮
            GameObject tabGo = UnityEngine.Object.Instantiate(tabPrefab, tabContainer);
            tabGo.name = TabKey;
            Component tabComp = tabGo.GetComponent(tabType) as Component;
            if (tabComp == null)
            {
                UnityEngine.Object.Destroy(tabGo);
                Main.LogDev("[游戏设置] 页签组件类型不匹配，未注入。");
                return;
            }
            FieldInfo tabLabel = AccessTools.Field(tabComp.GetType(), "label");
            Text tabLabelText = tabLabel?.GetValue(tabComp) as Text;
            if (tabLabelText != null) { tabLabelText.text = "devmode"; ApplyLocalizedFont(tabLabelText); }
            tabIndex = btnList.Count;
            FieldInfo tabIndexField = AccessTools.Field(AccessTools.TypeByName("GeneralPauseButton"), "index");
            if (tabIndexField != null) tabIndexField.SetValue(tabComp, tabIndex);
            else Main.LogDev("[游戏设置] 基类 index 字段未找到。");
            MethodInfo setFocus = AccessTools.Method(tabComp.GetType(), "SetFocus", new[] { typeof(bool), typeof(bool) });
            setFocus?.Invoke(tabComp, new object[] { false, false });
            btnList.Add(tabComp);
            injectedTabButton = tabComp;

            // 按钮行
            IList newRows = (IList)Activator.CreateInstance(tabsList.GetType().GetGenericArguments()[0]);
            injectedButtons.Clear();
            injectedNames.Clear();
            for (int i = 0; i < Items.Count; i++)
            {
                Item it = Items[i];
                GameObject go = UnityEngine.Object.Instantiate(buttonPrefab, content);
                Component row = go.GetComponent(buttonType) as Component;
                if (row == null)
                {
                    UnityEngine.Object.Destroy(go);
                    Main.LogDev("[游戏设置] 行组件类型不匹配，跳过 " + it.field + "。");
                    continue;
                }
                string name = NamePrefix + it.field;
                go.name = name;
                // Text 行借用原生 Keys：箭头收起但标签保持左对齐；Action 行照原生居中。
                string typeStr = it.kind == Kind.Bool ? "Bool" : it.kind == Kind.Int ? "Int"
                    : it.kind == Kind.Action ? "Action" : "Keys";
                fSettingType.SetValue(row, typeStr);
                if (it.kind == Kind.Action) ApplyActionLayout(row);
                else if (it.kind == Kind.Text) ScaleArrows(row, false);
                Text label = fSettingLabel.GetValue(row) as Text;
                if (label != null) { label.text = it.label; ApplyLocalizedFont(label); }
                ApplyLocalizedFont(fSettingValueLabel.GetValue(row) as Text);
                if (it.kind == Kind.Int)
                {
                    long rawMin = (long)Math.Round(it.min * it.scale);
                    long rawMax = (long)Math.Round(it.max * it.scale);
                    fMin.SetValue(row, (int)rawMin);
                    fMax.SetValue(row, (int)rawMax);
                    fChangeBy.SetValue(row, Math.Max(1, (int)Math.Round(it.step * it.scale)));
                    fMult?.SetValue(row, 0);
                    fHasRange?.SetValue(row, true);
                }
                if (it.kind == Kind.Text)
                {
                    AttachInput(go, row, it);
                }
                mRowSetFocus?.Invoke(row, new object[] { false });
                newRows.Add(row);
                injectedButtons.Add(row);
                injectedNames.Add(name);
            }
            tabsList.Add(newRows);
            Main.LogDev("[游戏设置] devmode 页签已注入：" + Items.Count + " 项（索引 " + tabIndex + "）。");
        }

        // 原生 GenerateSettings 用 transform.ScaleXY(0,0) 收箭头（只改 x/y）；SetFocus(true) 会重新 SetActive(true)，
        // 所以必须缩放为 0，不能只 SetActive(false)，也不能把 z 置 0。
        private static void ScaleArrows(object row, bool visible)
        {
            try
            {
                Vector3 scale = visible ? Vector3.one : new Vector3(0f, 0f, 1f);
                if (fLeftArrow != null)
                {
                    Button b = fLeftArrow.GetValue(row) as Button;
                    if (b != null) b.transform.localScale = scale;
                }
                if (fRightArrow != null)
                {
                    Button b = fRightArrow.GetValue(row) as Button;
                    if (b != null) b.transform.localScale = scale;
                }
            }
            catch (Exception) { }
        }

        // 复刻原生 Action 行：箭头缩放为 0 + label 拉伸到整行并居中。
        private static void ApplyActionLayout(object row)
        {
            ScaleArrows(row, false);
            Text label = fSettingLabel.GetValue(row) as Text;
            if (label == null) return;
            RectTransform rt = label.rectTransform;
            rt.offsetMax = new Vector2(-rt.offsetMin.x, rt.offsetMax.y);
            label.alignment = TextAnchor.MiddleCenter;
        }

        private static void SetIntArrows(object row, float display, float rawMin, float rawMax)
        {
            ScaleArrows(row, true); // 焦点切换后恢复尺寸，再按上下限收起
            try
            {
                if (fLeftArrow != null && display <= rawMin)
                {
                    Button b = fLeftArrow.GetValue(row) as Button;
                    if (b != null) b.transform.localScale = new Vector3(0f, 0f, 1f);
                }
                if (fRightArrow != null && display >= rawMax)
                {
                    Button b = fRightArrow.GetValue(row) as Button;
                    if (b != null) b.transform.localScale = new Vector3(0f, 0f, 1f);
                }
            }
            catch (Exception) { }
        }

        // 文本项：直接复用原生 valueLabel（字体/字号/位置已本地化），挂 UnityEngine.UI.InputField。
        // 之前新建 TMP_InputField + 默认 TMP 字体，拉丁字母被渲成大号手写体，和原生行完全不一致。
        private static void AttachInput(GameObject go, object row, Item it)
        {
            try
            {
                Text valueLabel = fSettingValueLabel.GetValue(row) as Text;
                if (valueLabel == null) return;
                GameObject valueGo = valueLabel.gameObject;
                // Text 本身就是 Graphic；同一个 GameObject 上再加 Image 会失败（Graphic 不允许叠加）⇒ NullReference。
                // 直接拿 Text 当 targetGraphic，并打开 raycast，字号/字体/位置全部沿用原生 valueLabel。
                valueLabel.raycastTarget = true;
                InputField input = valueGo.GetComponent<InputField>();
                if (input == null) input = valueGo.AddComponent<InputField>();
                input.targetGraphic = valueLabel;
                input.textComponent = valueLabel;
                input.lineType = InputField.LineType.SingleLine;
                input.caretColor = valueLabel.color;
                input.selectionColor = new Color(0.25f, 0.5f, 0.9f, 0.4f);
                input.navigation = new Navigation { mode = Navigation.Mode.None };
                input.text = GetStringField(it.field) ?? "";
                Item captured = it;
                input.onEndEdit.AddListener(s => { SetStringField(captured.field, s); Main.SaveSettings(); });
            }
            catch (Exception e)
            {
                Main.LogDev("[游戏设置] 文本输入框挂载失败 " + it.field + "：" + e.GetType().Name + " " + e.Message);
            }
        }

        // ===== 补丁 2：UpdateSetting Prefix —— 拦截 devmode_ 前缀 =====
        [HarmonyPatch]
        internal static class UpdateSettingPatch
        {
            [HarmonyTargetMethod]
            private static MethodBase TargetMethod()
            {
                Type t = AccessTools.TypeByName("SettingsMenu");
                if (t == null) return null;
                var ms = AccessTools.Method(t, "UpdateSetting");
                return ms;
            }

            // 用 __args 拿参数，避免依赖游戏私有枚举/类的编译期类型（object 参数 Harmony 不一定注入）。
            [HarmonyPrefix]
            private static bool Prefix(object __instance, object[] __args)
            {
                if (!Reflect()) return true;
                if (__args == null || __args.Length < 2) return true;
                Component row = __args[0] as Component;
                if (row == null) return true;
                string name = row.name;
                if (string.IsNullOrEmpty(name) || !name.StartsWith(NamePrefix, StringComparison.Ordinal)) return true;
                Item it;
                if (!byName.TryGetValue(name, out it)) return true;
                Main.LogDev("[游戏设置] 拦截 " + name + "，action=" + (__args.Length > 1 ? (__args[1]?.ToString() ?? "null") : "缺失"));
                int actionId = 0;
                try { actionId = Convert.ToInt32(__args[1]); }
                catch (Exception) { }
                try { Handle(__instance, row, it, (SettingsMenuAction)actionId); }
                catch (Exception e) { Main.LogDev("[游戏设置] 处理 " + name + " 失败：" + e.GetType().Name + " " + e.Message); }
                return false;
            }
        }

        internal enum SettingsMenuAction { Refresh = 0, Activate = 1, ActivateInfo = 2, Increment = 3, Decrement = 4 }

        private static void Handle(object menu, object row, Item it, SettingsMenuAction action)
        {
            if (it.kind == Kind.Action)
            {
                if (action == SettingsMenuAction.Activate || action == SettingsMenuAction.Increment)
                    RunAction(it.field);
                return;
            }
            if (it.kind == Kind.Text)
            {
                // 文本框由 TMP_InputField 自己处理；这里只保证 label 值不空
                return;
            }
            if (it.kind == Kind.Bool)
            {
                bool v = GetBoolField(it.field);
                if (action == SettingsMenuAction.Increment || action == SettingsMenuAction.Decrement)
                {
                    v = !v;
                    SetBoolField(it.field, v);
                    Main.SaveSettings();
                }
                Text value = fSettingValueLabel.GetValue(row) as Text;
                if (value != null) value.text = OnOffText(v);
                return;
            }
            if (it.kind == Kind.Int)
            {
                float fieldValue = GetFloatField(it.field);
                float display = fieldValue * it.scale;
                long rawMin = (long)Math.Round(it.min * it.scale);
                long rawMax = (long)Math.Round(it.max * it.scale);
                if (action == SettingsMenuAction.Increment || action == SettingsMenuAction.Decrement)
                {
                    float stepDisplay = Math.Max(1f, it.step * it.scale);
                    display += (action == SettingsMenuAction.Increment ? stepDisplay : -stepDisplay);
                    display = Mathf.Clamp(display, rawMin, rawMax);
                    SetFloatField(it.field, display / it.scale);
                    Main.SaveSettings();
                    fieldValue = GetFloatField(it.field);
                    display = fieldValue * it.scale;
                }
                Text value = fSettingValueLabel.GetValue(row) as Text;
                if (value != null)
                {
                    string s = it.scale >= 100f ? (display / 100f).ToString("0.00") : display.ToString("0");
                    value.text = s + (it.unit ?? "");
                }
                SetIntArrows(row, display, rawMin, rawMax);
                return;
            }
        }

        // ===== 字段读写（反射 Main.Settings）=====
        private static FieldInfo Field(string name)
        {
            if (Main.Settings == null) return null;
            return AccessTools.Field(Main.Settings.GetType(), name);
        }
        private static bool GetBoolField(string f)
        {
            FieldInfo fi = Field(f);
            return fi != null && fi.FieldType == typeof(bool) && (bool)fi.GetValue(Main.Settings);
        }
        private static void SetBoolField(string f, bool v)
        {
            FieldInfo fi = Field(f);
            if (fi != null && fi.FieldType == typeof(bool)) fi.SetValue(Main.Settings, v);
        }
        private static float GetFloatField(string f)
        {
            FieldInfo fi = Field(f);
            if (fi == null) return 0f;
            object v = fi.GetValue(Main.Settings);
            if (v is float) return (float)v;
            if (v is int) return (int)v;
            return 0f;
        }
        private static void SetFloatField(string f, float v)
        {
            FieldInfo fi = Field(f);
            if (fi == null) return;
            if (fi.FieldType == typeof(float)) fi.SetValue(Main.Settings, v);
            else if (fi.FieldType == typeof(int)) fi.SetValue(Main.Settings, Mathf.RoundToInt(v));
        }
        private static string GetStringField(string f)
        {
            FieldInfo fi = Field(f);
            if (fi == null || fi.FieldType != typeof(string)) return "";
            return (string)fi.GetValue(Main.Settings) ?? "";
        }
        private static void SetStringField(string f, string v)
        {
            FieldInfo fi = Field(f);
            if (fi != null && fi.FieldType == typeof(string)) fi.SetValue(Main.Settings, v ?? "");
        }

        private static void RunAction(string key)
        {
            try
            {
                switch (key)
                {
                    case "act:SaveSettings": Main.SaveSettings(); break;
                    case "act:PerfSnapshot": Main.LogDev("[游戏设置] 性能快照：" + FrameBudget.CaptureSnapshot()); break;
                    case "act:ExportEvents": Main.LogDev("[游戏设置] 导出事件：" + Main.ExportCurrentLevelData()); break;
                    case "act:CameraAudit": Main.LogDev("[游戏设置] 运镜体检：" + Main.AuditLiveLevel()); break;
                    case "act:UpdateBaseline": GameUpdateProbe.LastStatus = GameUpdateProbe.Capture(); break;
                    case "act:UpdateCheck": GameUpdateProbe.LastStatus = GameUpdateProbe.Check(); break;
                    case "act:FfxScan": FfxCoverage.Scan(); break;
                    case "act:FfxLog": FfxCoverage.LogSummary(); break;
                    case "act:ConvertPlanets":
                        int pf = (int)GetFloatField("PlanetConvertFrom");
                        int pt = (int)GetFloatField("PlanetConvertTo");
                        Main.LogDev("[游戏设置] 换算：" + Main.ConvertPlanets(pf, pt));
                        break;
                    case "act:RestoreChart": Main.LogDev("[游戏设置] 恢复：" + Main.DisableTripleBall()); break;
                    case "act:ExportCurrentLevel": Main.LogDev("[游戏设置] 导出：" + Main.ExportLevelZip()); break;
                }
            }
            catch (Exception e)
            {
                Main.LogDev("[游戏设置] 动作 " + key + " 失败：" + e.GetType().Name + " " + e.Message);
            }
        }

        // ===== 补丁 3：SelectTab Postfix —— 切页时同步 devmode 行的可见性与值 =====
        [HarmonyPatch]
        internal static class SelectTabPatch
        {
            [HarmonyTargetMethod]
            private static MethodBase TargetMethod()
            {
                Type t = AccessTools.TypeByName("SettingsMenu");
                return t == null ? null : AccessTools.Method(t, "SelectTab", new[] { typeof(int), typeof(bool) });
            }

            [HarmonyPostfix]
            private static void Postfix(object __instance, int index, bool force)
            {
                if (!Reflect() || tabIndex < 0) return;
                if (index != tabIndex) return;
                try
                {
                    for (int i = 0; i < injectedButtons.Count; i++)
                    {
                        object row = injectedButtons[i];
                        string name = injectedNames[i];
                        Item it;
                        if (!byName.TryGetValue(name, out it)) continue;
                        if (it.kind == Kind.Bool || it.kind == Kind.Int)
                            Handle(__instance, row, it, SettingsMenuAction.Refresh);
                    }
                    // 原生 SelectTab 不自动选中行：selectedIndex 常是 -1，箭头虽显示但点击 UpdateSelectedSetting 直接被跳过。
                    // 进 devmode 页时自动选中首行，箭头立刻可用；只做一次，不抢用户后续选择。
                    // 上一页残留的 selectedIndex 可能指向别的行 ⇒ 一律重置到首行，保证点击箭头操作的是眼前这行。
                    mSelectRow?.Invoke(__instance, new object[] { 0, true });
                }
                catch (Exception e)
                {
                    Main.LogDev("[游戏设置] 切页同步失败：" + e.GetType().Name + " " + e.Message);
                }
            }
        }

        // 供离线验收/诊断：返回配置摘要
        internal static string Describe()
        {
            int boolN = 0, intN = 0, textN = 0, actN = 0, tripleN = 0;
            for (int i = 0; i < Items.Count; i++)
            {
                Item it = Items[i];
                if (it.triple) tripleN++;
                if (it.kind == Kind.Bool) boolN++;
                else if (it.kind == Kind.Int) intN++;
                else if (it.kind == Kind.Text) textN++;
                else actN++;
            }
            return "devmode 页签 " + Items.Count + " 项：Bool " + boolN + " / Int " + intN
                + " / Text " + textN + " / Action " + actN + "（其中三球子区 " + tripleN + "）";
        }
    }
}
