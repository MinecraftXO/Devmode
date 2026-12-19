using System;
using System.Collections.Generic;
using System.Reflection;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.UI;

namespace ADOFAIMemorySwitches
{
    internal sealed class GameTitleOverride
    {
        // v2.50.57 掉帧修复（用户报「更改标题后的掉帧」）。旧行为每 0.5 秒：
        //   ① 两次**全场景** FindObjectsOfType（Text + TMP_Text，都遍历全部对象、分配大数组）；
        //   ② 对命中的 TMP 文本**无条件**写 text —— TMP 的 text setter 没有值相等检查，
        //      每次赋值都 SetAllDirty → 重建整段文本网格（毫秒级）⇒ 每秒两次卡顿尖峰。
        //   ③ TMP_Text.text 的 PropertyInfo 每轮 GetProperty 重新反射查找。
        // 现在拆两层：高频（0.5s）只**复核已命中**的组件（游戏某些时刻会把标题改回去，变了才写回），
        // 低频（3s）才全场景扫一次、只为发现场景切换后出现的新标题对象；写入一律「值变了才写」；
        // 反射与正则全部静态化。
        private readonly Dictionary<Component, string> originals = new Dictionary<Component, string>();
        private static PropertyInfo tmpTextProperty;
        private static readonly Regex VersionRegex = new Regex(@"v\d+\.\d+", RegexOptions.Compiled);
        private static readonly Regex BuildRegex = new Regex(@"\d+\.\d+", RegexOptions.Compiled);
        private float nextScan;
        private float nextVerify;

        internal void Update(Settings settings)
        {
            if (settings == null || !settings.EnableGameTitle) { Restore(); return; }
            string title = settings.GameTitleText ?? string.Empty;

            // 高频轻复核：只读已命中的几个组件（通常 1~3 个），发现游戏把标题改回去才写回。
            if (Time.unscaledTime >= nextVerify)
            {
                nextVerify = Time.unscaledTime + 0.5f;
                VerifyAndReapply(title);
            }

            // 低频全扫：只为发现场景切换后出现的新标题对象（0.5s → 3s，v2.50.57）。
            if (Time.unscaledTime < nextScan)
            {
                return;
            }

            nextScan = Time.unscaledTime + 3f;
            ScanAll(title);
        }

        private void ScanAll(string title)
        {
            foreach (Text text in UnityEngine.Object.FindObjectsOfType<Text>())
            {
                if (text == null || string.IsNullOrEmpty(text.text) || !IsTitle(text.text, text.gameObject.name, text.rectTransform))
                {
                    continue;
                }

                if (originals.ContainsKey(text))
                {
                    // 已登记：只在整个标题文本真的被游戏改回去时才写（Text 的 setter 有值检查也要省）。
                    if (text.text != title)
                    {
                        text.text = title;
                    }

                    continue;
                }

                originals[text] = text.text;
                text.text = title;
            }

            PropertyInfo property = ResolveTmpProperty();
            if (property == null)
            {
                return;
            }

            foreach (Component component in UnityEngine.Object.FindObjectsOfType(property.DeclaringType))
            {
                string current = property.GetValue(component, null) as string;
                RectTransform rect = component.transform as RectTransform;
                if (string.IsNullOrEmpty(current) || !IsTitle(current, component.gameObject.name, rect))
                {
                    continue;
                }

                if (originals.ContainsKey(component))
                {
                    // v2.50.57 关键：TMP 的 text setter 没有值相等检查，无条件赋值每轮都重建网格 —— 值没变就不碰。
                    if (current != title)
                    {
                        property.SetValue(component, title, null);
                    }

                    continue;
                }

                originals[component] = current;
                property.SetValue(component, title, null);
            }
        }

        private void VerifyAndReapply(string title)
        {
            if (originals.Count == 0)
            {
                return;
            }

            List<Component> dead = null;
            foreach (KeyValuePair<Component, string> pair in originals)
            {
                Component component = pair.Key;
                if (component == null)
                {
                    // Unity 伪 null：场景切换后销毁的残留，收集起来统一移除（不能在 foreach 里改字典）。
                    if (dead == null)
                    {
                        dead = new List<Component>();
                    }

                    dead.Add(component);
                    continue;
                }

                if (component is Text legacy)
                {
                    if (legacy.text != title)
                    {
                        legacy.text = title;
                    }

                    continue;
                }

                PropertyInfo property = ResolveTmpProperty();
                if (property == null || !property.DeclaringType.IsInstanceOfType(component))
                {
                    continue;
                }

                string current = property.GetValue(component, null) as string;
                if (current != title)
                {
                    property.SetValue(component, title, null);
                }
            }

            if (dead != null)
            {
                foreach (Component removed in dead)
                {
                    originals.Remove(removed);
                }
            }
        }

        // TMP_Text.text 的反射只查一次（v2.50.57：旧行为每轮全扫都 GetProperty 重新找）。
        private static PropertyInfo ResolveTmpProperty()
        {
            if (tmpTextProperty == null)
            {
                Type tmpType = Type.GetType("TMPro.TMP_Text, Unity.TextMeshPro");
                if (tmpType == null)
                {
                    return null;
                }

                tmpTextProperty = tmpType.GetProperty("text", BindingFlags.Instance | BindingFlags.Public);
            }

            return tmpTextProperty;
        }

        private static bool IsTitle(string text, string objectName, RectTransform rect)
        {
            string value = (text ?? string.Empty).ToLowerInvariant();
            string name = (objectName ?? string.Empty).ToLowerInvariant();
            // 匹配游戏标题/版本号，避免误覆盖其他 mod 文本
            // v3.3.1 (Steam) 或 r150 (commit, date) 格式
            bool hasVersionNum = VersionRegex.IsMatch(value);
            return value.Contains("alpha") || value.Contains("beta") ||
                name.Contains("version") ||
                (value.Contains("build") && BuildRegex.IsMatch(value)) ||
                hasVersionNum ||
                (rect != null && rect.anchorMin.x > 0.75f && rect.anchorMin.y > 0.75f);
        }

        internal void Restore()
        {
            foreach (KeyValuePair<Component, string> pair in originals)
            {
                if (pair.Key == null)
                {
                    continue;
                }

                if (pair.Key is Text legacy)
                {
                    legacy.text = pair.Value;
                    continue;
                }

                PropertyInfo property = ResolveTmpProperty();
                if (property != null && property.DeclaringType.IsInstanceOfType(pair.Key))
                {
                    property.SetValue(pair.Key, pair.Value, null);
                }
            }

            originals.Clear();
            nextScan = 0f;
            nextVerify = 0f;
        }
    }
}
