using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 毫秒判定状态文字（左上角常驻）。
    // 原先由 F12 选项面板顺带绘制；F12 面板移除后独立成一个组件，
    // 显隐由 Ctrl+Shift+H 或 UMM 面板里的开关控制（Settings.ShowMsJudgeIndicator）。
    internal sealed class JudgementIndicatorOverlay : MonoBehaviour
    {
        private static Font cjkFont;
        private static GUIStyle cachedStyle;

        private void OnGUI()
        {
            if (!Main.Enabled || Main.Settings == null)
            {
                return;
            }

            if (Main.Settings.MsJudgeMode == 0 || !Main.Settings.ShowMsJudgeIndicator)
            {
                return;
            }

            // v2.50.87：岛屿编辑器开着就让位。两者都锚在左上角 (12,10)/(12,12)，
            // 同帧画出来就是一团糊字（用户实测「在有些地方按 M 会这样」）。
            // 编辑时球被固定、不产生判定，这行提示本来也没有意义。
            if (Main.IslandEditorActive)
            {
                return;
            }

            if (cachedStyle == null)
            {
                cachedStyle = new GUIStyle(GUI.skin.label);
                Font font = GetCjkFont();
                if (font != null)
                {
                    cachedStyle.font = font;
                }
                cachedStyle.normal.textColor = new Color(0.8f, 0.95f, 1f, 0.95f);
            }

            GUI.Label(new Rect(12f, 12f, 900f, 24f),
                "毫秒判定模式已生效：" + MsJudgement.ModeOptions[Main.Settings.MsJudgeMode] + "（Ctrl+Shift+H 隐藏）",
                cachedStyle);
        }

        private static Font GetCjkFont()
        {
            if (cjkFont != null)
            {
                return cjkFont;
            }

            string[] names = new string[] { "Microsoft YaHei", "微软雅黑", "SimHei", "黑体", "Microsoft JhengHei", "Noto Sans CJK SC", "Arial" };
            foreach (string name in names)
            {
                try
                {
                    Font font = Font.CreateDynamicFontFromOSFont(name, 16);
                    if (font != null)
                    {
                        cjkFont = font;
                        Prewarm(font);
                        return font;
                    }
                }
                catch
                {
                }
            }

            return null;
        }

        // 一次性把可能显示的字符栅格化，避免运行中动态扩图集导致掉帧。
        private static void Prewarm(Font font)
        {
            try
            {
                string text = "毫秒判定模式已生效：（Ctrl+Shift+H 隐藏）" + string.Join("", MsJudgement.ModeOptions);
                const int batch = 100;
                for (int i = 0; i < text.Length; i += batch)
                {
                    font.RequestCharactersInTexture(text.Substring(i, Mathf.Min(batch, text.Length - i)));
                }
            }
            catch
            {
            }
        }
    }
}
