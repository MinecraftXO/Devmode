using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace ADOFAIMemorySwitches
{
    // 旧格式谱面（ADOFAI 的 isOldLevel）在磁盘上只有 pathData 字符串，没有 angleData 数组。
    //
    // 游戏自己的加载逻辑（反编译 Assembly-CSharp.decompiled.cs，LevelData.LoadLevel 167722-167741）：
    //     if (dict.ContainsKey("pathData")) {
    //         if (isOldLevel) { pathData = ...; angleData = new List<float>(); }          // ← 清成 0 格
    //         else            { angleData = MigratePathData(dict["pathData"]); pathData = ""; }
    //     }
    // 而 isOldLevel 的判定（167692-167698）是：version < 5，或谱面里 legacySpriteTiles == true
    // —— `EncodeToDictionary` 里 `legacySpriteTiles` 就是 isOldLevel 本身（167647）。
    //
    // 于是「远古谱面（version<5）」和「现代谱面但作者开了旧版方块贴图（legacySpriteTiles=true）」
    // 这两类，游戏的 angleData 永远是 0 格，模组读 angleData 一律失败 →
    // 「球数互转失败：无法读取 angleData，或谱面太短。」
    // 实测工坊 124 张里 40 张中招（13 张 version<5 + 27 张 legacySpriteTiles=true）。
    //
    // 本类逐行镜像 FloorHelper.MigratePathData / TryGetPathInDegrees（171596-171658）：
    // 纯函数、零 Unity 依赖，可以拿真实谱面离线对拍
    // （往返验证：真实 angleData → 反查 pathData 字符 → 迁移回角度，逐格一致 12/12）。
    internal static class PathDataMigrator
    {
        // 已知字符 = 绝对方向（度），'!' 是整圈（新格式里的 999）。
        // 表里没有的字符按「相对上一格转了多少度」处理。
        internal static float[] Migrate(string pathData)
        {
            if (string.IsNullOrEmpty(pathData))
            {
                return null;
            }

            float[] result = new float[pathData.Length];
            float last = 0f;
            for (int i = 0; i < pathData.Length; i++)
            {
                char c = pathData[i];
                float angle;
                if (!TryGetAngle(c, out angle))
                {
                    angle = last + RelativeAngle(c);
                }

                result[i] = angle;
                last = angle;
            }

            return result;
        }

        // 游戏原实现：angle = num + c switch { '5' => 72f, ... , _ => 0f }
        // （'_' 那一支含各种未知字符，结果是「沿用上一格方向」。）
        private static float RelativeAngle(char c)
        {
            switch (c)
            {
                case '5':
                    return 72f;
                case '6':
                    return -72f;
                case '7':
                    return 52f;
                case '8':
                    return -52f;
                case '9':
                    return -30f;
                case 'h':
                    return 120f;
                case 'j':
                    return -120f;
                case 't':
                    return 60f;
                case 'y':
                    return 300f;
                default:
                    return 0f;
            }
        }

        internal static bool TryGetAngle(char c, out float angle)
        {
            switch (c)
            {
                case 'R': angle = 0f; return true;
                case 'E': angle = 45f; return true;
                case 'U': angle = 90f; return true;
                case 'Q': angle = 135f; return true;
                case 'L': angle = 180f; return true;
                case 'Z': angle = 225f; return true;
                case 'D': angle = 270f; return true;
                case 'C': angle = 315f; return true;
                case 'B': angle = 300f; return true;
                case 'T': angle = 60f; return true;
                case 'G': angle = 120f; return true;
                case 'F': angle = 240f; return true;
                case 'J': angle = 30f; return true;
                case 'H': angle = 150f; return true;
                case 'N': angle = 210f; return true;
                case 'M': angle = 330f; return true;
                case 'p': angle = 15f; return true;
                case 'o': angle = 75f; return true;
                case 'q': angle = 105f; return true;
                case 'W': angle = 165f; return true;
                case 'x': angle = 195f; return true;
                case 'V': angle = 255f; return true;
                case 'Y': angle = 285f; return true;
                case 'A': angle = 345f; return true;
                case '!': angle = 999f; return true;
                default: angle = 0f; return false;
            }
        }

        // ── 反方向：角度 → pathData 字符串 ────────────────────────────────────────────
        // 用途（v2.50.97）：旧格式谱面（isOldLevel，磁盘上只有 pathData + legacySpriteTiles）
        // 被换算后，成品不能再一律写成新版 angleData —— 那样整关的方块会从「旧版贴图」变成新版贴图，
        // 用户口径「场景转换器跟旧版格式关卡不兼容，导致路径轨道被存进新版 adofai 文件格式」。
        // 这里按 Migrate 的同一张表反查字符，把换算后的角度照样写回 pathData。
        //
        // 表里只有 15° 网格上的绝对方向（外加 '!' = 999 整圈）⇒ 换算后落在网格外的角度
        // （典型是 2→3 球：15° 系列 ×2/3 = 10°）**没有字符可表达**，此时返回 null，
        // 调用方必须退回新版格式，不能硬写一个近似值把轨道弄歪。
        private const float AbsoluteTolerance = 0.01f;

        private static Dictionary<int, char> absoluteChars;

        private static Dictionary<int, char> AbsoluteChars
        {
            get
            {
                if (absoluteChars != null)
                {
                    return absoluteChars;
                }

                var table = new Dictionary<int, char>();
                // 与 TryGetAngle 的绝对方向表同源（少掉 '!'，它单独处理）。
                const string candidates = "REUQLZDCBFGJHNMpoqWxVYA";
                for (int i = 0; i < candidates.Length; i++)
                {
                    float angle;
                    if (TryGetAngle(candidates[i], out angle) && angle < 999f)
                    {
                        table[(int)Math.Round(angle)] = candidates[i];
                    }
                }

                absoluteChars = table;
                return absoluteChars;
            }
        }

        // 角度序列 → pathData。任何一个角度不在 15° 网格上（或不是 999）就返回 null。
        internal static string Encode(IList<float> angles)
        {
            if (angles == null || angles.Count == 0)
            {
                return null;
            }

            var builder = new StringBuilder(angles.Count);
            for (int i = 0; i < angles.Count; i++)
            {
                char c;
                if (!TryGetChar(angles[i], out c))
                {
                    return null;
                }
                builder.Append(c);
            }

            return builder.ToString();
        }

        private static bool TryGetChar(float angle, out char c)
        {
            c = '\0';
            if (float.IsNaN(angle) || float.IsInfinity(angle))
            {
                return false;
            }

            if (Math.Abs(angle - 999f) <= AbsoluteTolerance)
            {
                c = '!';
                return true;
            }

            float normalized = angle % 360f;
            if (normalized < 0f)
            {
                normalized += 360f;
            }

            int key = (int)Math.Round(normalized);
            if (Math.Abs(normalized - key) > AbsoluteTolerance)
            {
                return false;
            }

            return AbsoluteChars.TryGetValue(key, out c);
        }

        // ── 直接改最终 JSON：新型谱面 → 旧型谱面 ──────────────────────────────────────
        // json 里把 "angleData": [...] 换成 "pathData": "<字符>", 并把 legacySpriteTiles 置 true
        // —— 这正是游戏自己保存旧版风格关卡时写出来的形状（version 15 也可以带 legacySpriteTiles，
        // 读盘时 isOldLevel 由 legacySpriteTiles 决定，随后走 pathData 分支）。
        // 返回 null = 不转换（找不到 angleData / legacySpriteTiles，或角度落不到网格上），
        // 调用方保持原样即可，绝不产生半新半旧的谱面。
        internal static string ToLegacyJson(string json)
        {
            if (string.IsNullOrEmpty(json))
            {
                return null;
            }

            int keyAt = json.IndexOf("\"angleData\"", StringComparison.Ordinal);
            if (keyAt < 0)
            {
                return null;
            }

            // 已经有 pathData 就说明这份 json 不是「纯新版形状」（可能半新半旧），
            // 再塞一个 pathData 键会变成重复键 ⇒ 直接放弃，保持原样。
            if (json.IndexOf("\"pathData\"", StringComparison.Ordinal) >= 0)
            {
                return null;
            }

            int openAt = json.IndexOf('[', keyAt);
            if (openAt < 0)
            {
                return null;
            }

            int closeAt = json.IndexOf(']', openAt);
            if (closeAt < 0)
            {
                return null;
            }

            var angles = new List<float>();
            string body = json.Substring(openAt + 1, closeAt - openAt - 1);
            string[] parts = body.Split(',');
            for (int i = 0; i < parts.Length; i++)
            {
                string piece = parts[i].Trim();
                if (piece.Length == 0)
                {
                    continue;
                }
                float value;
                if (!float.TryParse(piece, NumberStyles.Float, CultureInfo.InvariantCulture, out value))
                {
                    return null;
                }
                angles.Add(value);
            }

            string path = Encode(angles);
            if (string.IsNullOrEmpty(path))
            {
                return null;
            }

            int legacyAt = json.IndexOf("\"legacySpriteTiles\"", StringComparison.Ordinal);
            if (legacyAt < 0)
            {
                return null;
            }
            int colonAt = json.IndexOf(':', legacyAt);
            if (colonAt < 0)
            {
                return null;
            }

            // 第一处替换：legacySpriteTiles 的布尔值 → true。只换这一个 token，其余字段一个字不动。
            int valueStart = colonAt + 1;
            while (valueStart < json.Length && char.IsWhiteSpace(json[valueStart]))
            {
                valueStart++;
            }
            int valueEnd = valueStart;
            while (valueEnd < json.Length && char.IsLetter(json[valueEnd]))
            {
                valueEnd++;
            }
            if (valueEnd <= valueStart)
            {
                return null;
            }

            var withLegacy = new StringBuilder(json.Length + 8);
            withLegacy.Append(json, 0, valueStart);
            withLegacy.Append("true");
            withLegacy.Append(json, valueEnd, json.Length - valueEnd);
            string swapped = withLegacy.ToString();

            // 第二处替换：angleData 数组（键名一起）→ pathData 字符串。
            int keyAt2 = swapped.IndexOf("\"angleData\"", StringComparison.Ordinal);
            if (keyAt2 < 0)
            {
                return null;
            }
            int openAt2 = swapped.IndexOf('[', keyAt2);
            int closeAt2 = openAt2 < 0 ? -1 : swapped.IndexOf(']', openAt2);
            if (openAt2 < 0 || closeAt2 < 0)
            {
                return null;
            }

            var final = new StringBuilder(swapped.Length + path.Length);
            final.Append(swapped, 0, keyAt2);
            final.Append("\"pathData\": \"");
            final.Append(path);
            final.Append('"');
            final.Append(swapped, closeAt2 + 1, swapped.Length - closeAt2 - 1);
            return final.ToString();
        }
    }
}
