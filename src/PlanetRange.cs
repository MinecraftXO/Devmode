using System;
using System.Collections.Generic;

namespace ADOFAIMemorySwitches
{
    // 区间转换的纯逻辑（不依赖 UnityEngine / 游戏程序集，可被离线宿主 tests/untangle-harness
    // 与模组同一份源码编译对拍）。
    //
    // 语法（spec 第 7 条）：
    //   "1:100:3"            第 1..100 格 → 3 球
    //   "50::"               第 50 格到末尾 → 目标球数（第三段省略时取默认目标球数）
    //   ":100:3"             第 1..100 格 → 3 球（起点省略 = 第 1 格）
    //   "1:50:3, 60:120:4"   多段；后面的覆盖前面的
    //   "80"                 第 80 格到末尾 → 目标球数
    // 区间外保持原球数；留空（或全部无法解析）= 整谱转换。
    internal static class PlanetRange
    {
        internal const int MinPlanets = 2;
        internal const int MaxPlanets = 8;

        internal sealed class Range
        {
            internal int Start = 1;    // 含，1 基
            internal int End;          // 含；<= 0 表示到末格
            internal int Planets = 3;  // 目标球数

            internal string Describe()
            {
                return Start + ":" + (End <= 0 ? string.Empty : End.ToString()) + ":" + Planets;
            }
        }

        // 解析区间输入。返回 null 表示「整谱转换」（留空 / 没有任何有效区间）。
        // note 里回带被忽略的非法片段，供面板提示。
        internal static List<Range> Parse(string text, int defaultPlanets, out string note)
        {
            note = string.Empty;
            if (string.IsNullOrWhiteSpace(text))
            {
                return null;
            }

            List<Range> list = new List<Range>();
            List<string> bad = new List<string>();
            string[] tokens = text.Split(
                new[] { ',', ';', '，', '；', '、', ' ', '\t', '\n', '\r' },
                StringSplitOptions.RemoveEmptyEntries);
            for (int t = 0; t < tokens.Length; t++)
            {
                string token = tokens[t];
                string[] parts = token.Split(':');
                if (parts.Length == 0 || parts.Length > 3)
                {
                    bad.Add(token);
                    continue;
                }

                int start = 1;
                int end = 0;
                int planets = defaultPlanets;
                bool ok = true;
                if (parts[0].Length > 0 && !int.TryParse(parts[0], out start))
                {
                    ok = false;
                }

                if (ok && parts.Length >= 2 && parts[1].Length > 0 && !int.TryParse(parts[1], out end))
                {
                    ok = false;
                }

                if (ok && parts.Length >= 3 && parts[2].Length > 0 && !int.TryParse(parts[2], out planets))
                {
                    ok = false;
                }

                if (!ok || start < 1 || planets < MinPlanets || planets > MaxPlanets)
                {
                    bad.Add(token);
                    continue;
                }

                list.Add(new Range { Start = start, End = end, Planets = planets });
            }

            if (bad.Count > 0)
            {
                note = "（已忽略无法解析的区间：" + string.Join("、", bad.ToArray()) + "）";
            }

            return list.Count == 0 ? null : list;
        }

        // 按区间算出「每格目标球数」（长度 length + 1，索引 0 = 起始状态）。
        // ranges 为 null / 空 → 整谱转换：第 1 格起到末格全换成 toPlanets。
        // inRange[i] = 这一格是否属于转换区间（事件清理要按它区分「区间内重算」与「区间外原样」）。
        internal static int[] BuildTargets(int[] planetFrom, int length, int toPlanets, List<Range> ranges,
            out bool[] inRange)
        {
            int[] planetTo = new int[length + 1];
            inRange = new bool[length + 1];

            bool anyRange = ranges != null && ranges.Count > 0;
            if (!anyRange)
            {
                for (int i = 0; i <= length; i++)
                {
                    planetTo[i] = i == 0 ? planetFrom[i] : toPlanets;
                    inRange[i] = true;
                }

                return planetTo;
            }

            for (int i = 0; i <= length; i++)
            {
                planetTo[i] = planetFrom[i];
            }

            for (int r = 0; r < ranges.Count; r++)
            {
                Range range = ranges[r];
                if (range == null || range.Planets < MinPlanets)
                {
                    continue;
                }

                int start = Math.Max(1, range.Start);
                int end = range.End <= 0 ? length : Math.Min(length, range.End);
                for (int i = start; i <= end; i++)
                {
                    planetTo[i] = range.Planets;
                    inRange[i] = true;
                }
            }

            return planetTo;
        }

        // 区间摘要（写给面板 / 日志）。
        internal static string Describe(List<Range> ranges)
        {
            if (ranges == null || ranges.Count == 0)
            {
                return string.Empty;
            }

            List<string> parts = new List<string>(ranges.Count);
            for (int i = 0; i < ranges.Count; i++)
            {
                parts.Add(ranges[i].Describe());
            }

            return string.Join(", ", parts.ToArray());
        }
    }
}
