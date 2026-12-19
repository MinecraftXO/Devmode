using System;
using System.Globalization;

namespace ADOFAIMemorySwitches
{
    // 「白闪降档」—— 用户需求（v2.50.13，原话「有些光污染会导致轨道看不清，你可以降一点」）。
    //
    // 取证（Plum - Nightingale）：这版游戏没有 Bloom 滤镜（SetFilter 的 filter 全表 35 种里没有），
    // 光污染的真身是 **Flash 事件** —— 全屏色块叠层，Nightingale 有 100 个白色（ffffff）Flash
    // 跟着节拍刷屏（峰值不透明度 5~45%、个别 100%），白光把轨道糊掉。
    //
    // 处理：换算时把「亮色 Flash」的峰值不透明度**按比例压到上限**（同一事件的 startOpacity /
    // endOpacity 乘同一系数，保形——45→15、100→15，低于上限的一条不动）；
    // **暗色 Flash（黑场演出 / 场景切换压暗）一律不动**——那不是「光」污染，压了会毁掉作者演出。
    //
    // 只压不删：节拍闪光的节奏感还在（15% 的白光一闪而过），轨道始终看得清。
    internal static class FlashSoften
    {
        internal sealed class Options
        {
            internal bool Enabled = true;
            // 亮色 Flash 的峰值不透明度上限（%）。
            internal float MaxOpacity = 15f;
            // 「亮色」的感知亮度门槛（0~255）。
            internal float BrightLuma = 170f;
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal bool Changed;
            internal int Softened;   // 压档的 Flash 条数
            internal int BrightTotal; // 亮色 Flash 总数（含未超限的）
        }

        internal static Result Run(object levelData, Options options)
        {
            Result result = new Result();
            if (options == null)
            {
                options = new Options();
            }

            if (!options.Enabled)
            {
                result.Ok = true;
                result.Message = "白闪降档已关闭。";
                return result;
            }

            if (levelData == null)
            {
                result.Ok = true;
                result.Message = "当前没有可读取的关卡数据，跳过白闪降档。";
                return result;
            }

            System.Collections.IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                result.Ok = false;
                result.Message = "无法读取关卡事件列表。";
                return result;
            }

            float maxOpacity = options.MaxOpacity < 0f ? 15f : options.MaxOpacity;
            float brightLuma = options.BrightLuma < 0f ? 170f : options.BrightLuma;

            int softened = 0;
            int brightTotal = 0;
            foreach (object action in events)
            {
                if (GameBindings.GetActionEventType(action) != "Flash")
                {
                    continue;
                }

                // 亮色判定：start / end 颜色的感知亮度都要 ≥ 门槛（白闪两头都是亮的；
                // 「从黑淡入到白」这种半程压暗的不动——两头有一头暗就整体保守放过）。
                float startLuma = ColorLuma(GameBindings.GetActionValue(action, "startColor"));
                float endLuma = ColorLuma(GameBindings.GetActionValue(action, "endColor"));
                if (startLuma < 0f || endLuma < 0f || startLuma < brightLuma || endLuma < brightLuma)
                {
                    continue;
                }

                brightTotal++;
                object startRaw = GameBindings.GetActionValue(action, "startOpacity");
                object endRaw = GameBindings.GetActionValue(action, "endOpacity");
                float startOpacity = ToOpacity(startRaw);
                float endOpacity = ToOpacity(endRaw);
                float peak = Math.Max(startOpacity, endOpacity);
                if (peak <= maxOpacity)
                {
                    continue;
                }

                // 按比例压档（保形）：同一事件内 start / end 乘同一系数。
                float factor = maxOpacity / peak;
                if (startRaw != null)
                {
                    GameBindings.SetActionValue(action, "startOpacity", ScaleOpacity(startOpacity, factor));
                }

                if (endRaw != null)
                {
                    GameBindings.SetActionValue(action, "endOpacity", ScaleOpacity(endOpacity, factor));
                }

                softened++;
            }

            result.Ok = true;
            result.Softened = softened;
            result.BrightTotal = brightTotal;
            result.Changed = softened > 0;
            if (softened > 0)
            {
                result.Message = "白闪降档：" + softened + " 个亮色全屏 Flash 的峰值不透明度压到 ≤ "
                    + maxOpacity.ToString("0.#") + "%（共 " + brightTotal
                    + " 个亮色 Flash；黑场演出不动；只压不删，节拍闪光的手感保留）";
            }
            else
            {
                result.Message = "白闪降档：亮色 Flash " + brightTotal + " 个都没超过 "
                    + maxOpacity.ToString("0.#") + "%，不用压。";
            }

            return result;
        }

        // "RRGGBBAA" / "RRGGBB" / "#RRGGBB…"（取前 6 位十六进制）；读不出 → -1（保守放过）。
        private static float ColorLuma(object color)
        {
            string s = color as string;
            if (string.IsNullOrEmpty(s))
            {
                return -1f;
            }

            s = s.TrimStart('#');
            if (s.Length < 6 || !IsHex(s[0]) || !IsHex(s[1]) || !IsHex(s[2]) || !IsHex(s[3])
                || !IsHex(s[4]) || !IsHex(s[5]))
            {
                return -1f;
            }

            int r = int.Parse(s.Substring(0, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            int g = int.Parse(s.Substring(2, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            int b = int.Parse(s.Substring(4, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture);
            return 0.299f * r + 0.587f * g + 0.114f * b;
        }

        private static bool IsHex(char c)
        {
            return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
        }

        private static float ToOpacity(object raw)
        {
            try
            {
                double d = Convert.ToDouble(raw, CultureInfo.InvariantCulture);
                return (float)d;
            }
            catch (Exception)
            {
                return 0f;
            }
        }

        private static float ScaleOpacity(float value, float factor)
        {
            float scaled = value * factor;
            return scaled < 0f ? 0f : scaled;
        }
    }
}
