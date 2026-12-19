using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    // v2.50.92：提取出来的谱面「比音乐还长」的兜底校验。
    //
    // 【为什么必须要有这一步】
    //   用户报「转换 1-x 后，开始就卡在这」。日志里抓到的现场：
    //       [devmode] 聚拢守护（准备）：起点 seqID=159（entryTime 97.2 s，全谱 185 格）
    //       SoundChannel.cpp(345) : An invalid seek position was passed to this function.
    //       [LevelLibrary] ChangeState: Checkpoint      ← 之后再没动过
    //   音频实测只有 81.60 秒，而谱面按当时的 bpm/速度事件推算要 102.8 秒 ⇒ 从第 159 格
    //   开始试玩时 song.time 落到音频之外 ⇒ Unity 拒绝 seek ⇒ 音频永远起不来 ⇒ 卡 Checkpoint。
    //   （卡在 Start 是另一条路，见 StartupGuard；这一条卡在 Checkpoint。）
    //
    // 【为什么速度事件会把它算长】
    //   官谱场景里 scrFloor.speed 只有零星几个值（1-X 只有第 161 格的 0.25），当 SetSpeed 写进去
    //   就让最后 24 格慢 4 倍（9.6 s → 38.4 s），总时长直接冲出音频。
    //   反编译坐实（68149-68157）：官谱的 ffxSpeed 只写 controller.d_speed（视觉/动画进度，见
    //   33908/49774/61908 的 `deltaSongPos * d_speed`），**不参与 CalculateFloorEntryTimes** ——
    //   所以这些「变速」对时间轴本来就不成立，写进谱面反而是错的。
    //
    // 【判定口径】分级降级，只在真的越界时动手：
    //   ① 推算时长 ≤ 音频 × 1.05  ⇒ 原样放行（绝大多数谱面走这里，零改动）；
    //   ② 否则先试着把全部 SetSpeed 摘掉重算，若 ≤ 音频 × 1.05 ⇒ 摘掉它们（保留 BPM）；
    //   ③ 还不达标 ⇒ 只报警不动内容 —— 那种情况说明 BPM 本身也错了，硬改会把对拍搞乱。
    internal static class LevelTimingSanity
    {
        // 超过音频的容忍比例：留 5% 余量给前奏/尾巴与舍入误差。
        private const double OverflowTolerance = 1.05;

        private sealed class SpeedEvent
        {
            internal int Start;
            internal int End;
            internal int Floor;
            internal bool IsMultiplier;
            internal double Value;
        }

        internal static string Verify(string json, float clipLength, UnityModManager.ModEntry.ModLogger logger, out string note)
        {
            note = null;
            if (string.IsNullOrEmpty(json) || clipLength <= 0.01f)
            {
                return json;
            }

            double baseBpm;
            int floors;
            if (!TryReadBaseBpm(json, out baseBpm) || baseBpm <= 0.0)
            {
                return json;
            }
            if (!TryReadFloorCount(json, out floors) || floors <= 0)
            {
                return json;
            }

            List<SpeedEvent> speeds = CollectSpeedEvents(json);
            double withSpeeds = EstimateSeconds(baseBpm, floors, speeds);
            double limit = clipLength * OverflowTolerance;

            if (withSpeeds <= limit)
            {
                // 正常情况：谱面不比音乐长，什么都不动。
                if (logger != null && speeds.Count > 0)
                {
                    logger.Log("时长校验：谱面推算 " + F(withSpeeds) + " s / 音频 " + F(clipLength)
                        + " s（含 " + speeds.Count + " 个速度事件），在容差内，未改动。");
                }
                return json;
            }

            double withoutSpeeds = EstimateSeconds(baseBpm, floors, null);
            if (withoutSpeeds <= limit)
            {
                string stripped = RemoveActions(json, speeds);
                if (stripped != null)
                {
                    note = "时长校验：谱面推算 " + F(withSpeeds) + " s 超过音频 " + F(clipLength)
                        + " s，已摘掉全部 " + speeds.Count + " 个速度事件（这些来自场景里的 d_speed，"
                        + "不参与时间轴），改后 " + F(withoutSpeeds) + " s";
                    if (logger != null)
                    {
                        logger.Log(note + "。");
                    }
                    return stripped;
                }
            }

            note = "时长校验警告：谱面推算 " + F(withSpeeds) + " s（摘掉速度事件后 " + F(withoutSpeeds)
                + " s）仍超过音频 " + F(clipLength) + " s —— BPM 本身可能取错了，未改动内容";
            if (logger != null)
            {
                logger.Log(note + "。");
            }
            return json;
        }

        // 按 bpm 与 SetSpeed 逐格累加（与游戏 CalculateFloorEntryTimes 同口径：
        // floor 上的速度事件影响**该格及之后**）。
        private static double EstimateSeconds(double baseBpm, int floors, List<SpeedEvent> speeds)
        {
            double currentBeatSeconds = 60.0 / baseBpm;
            double total = 0.0;
            int index = 0;
            List<SpeedEvent> ordered = speeds;
            if (ordered != null && ordered.Count > 1)
            {
                ordered = new List<SpeedEvent>(speeds);
                ordered.Sort(delegate (SpeedEvent a, SpeedEvent b) { return a.Floor.CompareTo(b.Floor); });
            }
            for (int floor = 0; floor < floors; floor++)
            {
                while (ordered != null && index < ordered.Count && ordered[index].Floor <= floor)
                {
                    SpeedEvent e = ordered[index];
                    if (e.IsMultiplier && e.Value > 0.0)
                    {
                        currentBeatSeconds = 60.0 / baseBpm / e.Value;
                    }
                    else if (!e.IsMultiplier && e.Value > 0.0)
                    {
                        currentBeatSeconds = 60.0 / e.Value;
                    }
                    index++;
                }
                total += currentBeatSeconds;
            }
            return total;
        }

        private static string F(double value)
        {
            return value.ToString("0.##", CultureInfo.InvariantCulture);
        }

        // ---------- JSON 读取（字符串级，不引入解析器：产物是游戏自己 Encode 出来的，格式稳定）----------

        private static bool TryReadBaseBpm(string json, out double bpm)
        {
            bpm = 0.0;
            int key = json.IndexOf("\"bpm\"", StringComparison.Ordinal);
            if (key < 0)
            {
                return false;
            }
            int colon = json.IndexOf(':', key);
            if (colon < 0)
            {
                return false;
            }
            int i = colon + 1;
            while (i < json.Length && (json[i] == ' ' || json[i] == '\t'))
            {
                i++;
            }
            int start = i;
            while (i < json.Length && (char.IsDigit(json[i]) || json[i] == '.' || json[i] == '-' || json[i] == '+' || json[i] == 'e' || json[i] == 'E'))
            {
                i++;
            }
            if (i <= start)
            {
                return false;
            }
            return double.TryParse(json.Substring(start, i - start), NumberStyles.Float, CultureInfo.InvariantCulture, out bpm);
        }

        private static bool TryReadFloorCount(string json, out int floors)
        {
            floors = 0;
            // pathData 优先：它是一串单字符方向，每字符一格，末格没有方向 ⇒ +1。
            int pathKey = json.IndexOf("\"pathData\"", StringComparison.Ordinal);
            if (pathKey >= 0)
            {
                int quote = json.IndexOf('"', json.IndexOf(':', pathKey) + 1);
                if (quote >= 0)
                {
                    int close = json.IndexOf('"', quote + 1);
                    if (close > quote)
                    {
                        int length = close - quote - 1;
                        if (length > 0)
                        {
                            floors = length + 1;
                            return true;
                        }
                    }
                }
            }

            int angleKey = json.IndexOf("\"angleData\"", StringComparison.Ordinal);
            if (angleKey < 0)
            {
                return false;
            }
            int bracket = json.IndexOf('[', angleKey);
            if (bracket < 0)
            {
                return false;
            }
            int depth = 0;
            int commas = 0;
            bool anyNumber = false;
            for (int i = bracket; i < json.Length; i++)
            {
                char c = json[i];
                if (c == '[')
                {
                    depth++;
                }
                else if (c == ']')
                {
                    depth--;
                    if (depth == 0)
                    {
                        floors = anyNumber ? commas + 1 : 0;
                        return floors > 0;
                    }
                }
                else if (depth == 1)
                {
                    if (c == ',')
                    {
                        commas++;
                    }
                    else if (!char.IsWhiteSpace(c))
                    {
                        anyNumber = true;
                    }
                }
            }
            return false;
        }

        // 扫出 actions 数组里所有 SetSpeed 对象（含在 json 中的位置，便于后续整段摘除）。
        private static List<SpeedEvent> CollectSpeedEvents(string json)
        {
            List<SpeedEvent> result = new List<SpeedEvent>();
            int actionsKey = json.IndexOf("\"actions\"", StringComparison.Ordinal);
            if (actionsKey < 0)
            {
                return result;
            }
            int bracket = json.IndexOf('[', actionsKey);
            if (bracket < 0)
            {
                return result;
            }

            int depth = 0;
            int objectStart = -1;
            for (int i = bracket; i < json.Length; i++)
            {
                char c = json[i];
                if (c == '"')
                {
                    // 跳过字符串，避免里面的 { } [ ] 干扰计数。
                    i++;
                    while (i < json.Length)
                    {
                        if (json[i] == '\\') { i += 2; continue; }
                        if (json[i] == '"') { break; }
                        i++;
                    }
                    continue;
                }
                if (c == '[')
                {
                    depth++;
                    continue;
                }
                if (c == ']')
                {
                    depth--;
                    if (depth <= 0)
                    {
                        break;
                    }
                    continue;
                }
                if (c == '{')
                {
                    if (depth == 1 && objectStart < 0)
                    {
                        objectStart = i;
                    }
                    continue;
                }
                if (c == '}')
                {
                    if (depth == 1 && objectStart >= 0)
                    {
                        int end = i + 1;
                        string body = json.Substring(objectStart, end - objectStart);
                        if (body.IndexOf("\"SetSpeed\"", StringComparison.Ordinal) >= 0)
                        {
                            SpeedEvent e = ParseSpeed(body, objectStart, end);
                            if (e != null)
                            {
                                result.Add(e);
                            }
                        }
                        objectStart = -1;
                    }
                    continue;
                }
            }
            return result;
        }

        private static SpeedEvent ParseSpeed(string body, int start, int end)
        {
            int floor = ReadInt(body, "\"floor\"", -1);
            if (floor < 0)
            {
                return null;
            }
            SpeedEvent e = new SpeedEvent();
            e.Start = start;
            e.End = end;
            e.Floor = floor;

            string type = ReadString(body, "\"speedType\"");
            if (!string.IsNullOrEmpty(type) && type.IndexOf("Multiplier", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                e.IsMultiplier = true;
                e.Value = ReadDouble(body, "\"bpmMultiplier\"", 1.0);
            }
            else
            {
                e.IsMultiplier = false;
                e.Value = ReadDouble(body, "\"beatsPerMinute\"", 0.0);
                if (e.Value <= 0.0)
                {
                    return null;
                }
            }
            if (e.IsMultiplier && e.Value <= 0.0)
            {
                return null;
            }
            return e;
        }

        private static int ReadInt(string body, string key, int fallback)
        {
            double value = ReadDouble(body, key, fallback);
            return (int)Math.Round(value);
        }

        private static double ReadDouble(string body, string key, double fallback)
        {
            int k = body.IndexOf(key, StringComparison.Ordinal);
            if (k < 0)
            {
                return fallback;
            }
            int colon = body.IndexOf(':', k);
            if (colon < 0)
            {
                return fallback;
            }
            int i = colon + 1;
            while (i < body.Length && (body[i] == ' ' || body[i] == '\t'))
            {
                i++;
            }
            int start = i;
            while (i < body.Length && (char.IsDigit(body[i]) || body[i] == '.' || body[i] == '-' || body[i] == '+' || body[i] == 'e' || body[i] == 'E'))
            {
                i++;
            }
            if (i <= start)
            {
                return fallback;
            }
            double parsed;
            return double.TryParse(body.Substring(start, i - start), NumberStyles.Float, CultureInfo.InvariantCulture, out parsed)
                ? parsed
                : fallback;
        }

        private static string ReadString(string body, string key)
        {
            int k = body.IndexOf(key, StringComparison.Ordinal);
            if (k < 0)
            {
                return null;
            }
            int quote = body.IndexOf('"', body.IndexOf(':', k) + 1);
            if (quote < 0)
            {
                return null;
            }
            int close = body.IndexOf('"', quote + 1);
            return close > quote ? body.Substring(quote + 1, close - quote - 1) : null;
        }

        // 从 actions 数组里摘掉指定对象：重建数组内容（保留其余动作原文），避免留下多余逗号。
        // 失败（定位不到数组边界）返回 null，调用方按「不改动」处理。
        private static string RemoveActions(string json, List<SpeedEvent> remove)
        {
            if (remove == null || remove.Count == 0)
            {
                return json;
            }
            int actionsKey = json.IndexOf("\"actions\"", StringComparison.Ordinal);
            if (actionsKey < 0)
            {
                return null;
            }
            int bracket = json.IndexOf('[', actionsKey);
            if (bracket < 0)
            {
                return null;
            }

            int depth = 0;
            int closeBracket = -1;
            for (int i = bracket; i < json.Length; i++)
            {
                char c = json[i];
                if (c == '"')
                {
                    i++;
                    while (i < json.Length)
                    {
                        if (json[i] == '\\') { i += 2; continue; }
                        if (json[i] == '"') { break; }
                        i++;
                    }
                    continue;
                }
                if (c == '[')
                {
                    depth++;
                    continue;
                }
                if (c == ']')
                {
                    depth--;
                    if (depth == 0)
                    {
                        closeBracket = i;
                        break;
                    }
                }
            }
            if (closeBracket < 0)
            {
                return null;
            }

            // 收集数组内所有顶层对象的区间，按原顺序重建。
            List<int[]> spans = new List<int[]>();
            depth = 0;
            int objectStart = -1;
            for (int i = bracket; i < closeBracket; i++)
            {
                char c = json[i];
                if (c == '"')
                {
                    i++;
                    while (i < closeBracket)
                    {
                        if (json[i] == '\\') { i += 2; continue; }
                        if (json[i] == '"') { break; }
                        i++;
                    }
                    continue;
                }
                if (c == '[') { depth++; continue; }
                if (c == ']') { depth--; continue; }
                if (c == '{')
                {
                    if (depth == 1 && objectStart < 0)
                    {
                        objectStart = i;
                    }
                    continue;
                }
                if (c == '}')
                {
                    if (depth == 1 && objectStart >= 0)
                    {
                        spans.Add(new[] { objectStart, i + 1 });
                        objectStart = -1;
                    }
                }
            }

            HashSet<int> removedStarts = new HashSet<int>();
            for (int i = 0; i < remove.Count; i++)
            {
                removedStarts.Add(remove[i].Start);
            }

            StringBuilder kept = new StringBuilder();
            int keptCount = 0;
            for (int i = 0; i < spans.Count; i++)
            {
                int start = spans[i][0];
                int end = spans[i][1];
                if (removedStarts.Contains(start))
                {
                    continue;
                }
                if (keptCount > 0)
                {
                    kept.Append(',');
                }
                kept.Append(json, start, end - start);
                keptCount++;
            }

            StringBuilder output = new StringBuilder(json.Length);
            output.Append(json, 0, bracket + 1);
            output.Append(kept.ToString());
            output.Append(json, closeBracket, json.Length - closeBracket);
            return output.ToString();
        }
    }
}
