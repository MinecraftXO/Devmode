using System;
using System.Collections;
using System.Collections.Generic;

namespace ADOFAIMemorySwitches
{
    // 「雪花段」检测（v2.50.9）—— 用户口径（原话「雪花判断就是检测一个有规律的图形并且节奏差不多一样那就是雪花」）。
    //
    // 背景：v2.49.9 的「轨道拼成规律图形（雪花）就保留作者运镜」一直靠**整谱级启发式**（有作者运镜就算），
    // 当时纯几何认不出规律图形（一笔画路径的旋转对称覆盖率最高仅 0.152，tools/_fig.py）。
    // 本检测按用户定义补上了「节奏」维度，在真实谱面上标定通过（tools 对拍：39 张工坊谱 3 张命中局部小段；
    // CI-X 三球的缠绕段（用户点名要淡出的）正确排除；长直道/梳齿路正确排除；Heaven's Gateway 的螺旋花纹正确命中）。
    //
    // 四条判据（滑动窗口 W=36 格，全部满足才算雪花窗口）：
    //   1) 节奏均匀：窗口内每格拍长（60/BPM，SetSpeed 时间线）max/min ≤ 1.4；
    //   2) 图形周期重复：turn 角序列（angleData 本身就是每格相对转角）按 motif 长 L 周期重复
    //      （L ∈ {4,6,8,9,12,18}，配对转角差 ≤ 15° 的覆盖率 ≥ 85%，至少 3 个重复）；
    //   3) 图形真的在转弯：单个 motif 的绝对转角总量 ≥ 40°（排除恒 0 的直道）；
    //   4) 方向散开：窗口内走行方向（几何位移的 8 象限）≥ 5 个方向、且每个方向 ≥ 3 格
    //      （排除「直道 + 周期性 1 格小抖动 / 周期掉头」的梳齿路 —— 那是路不是图形）。
    //
    // 用途：雪花段内模组不插手（不插轨道淡出、不插堆叠运镜）——作者的规律图形 + 均匀节奏是刻意演出。
    internal static class SnowflakeDetector
    {
        internal struct Range
        {
            internal int Start;
            internal int End;
        }

        internal sealed class Options
        {
            internal bool Enabled = true;
            internal int WindowSize = 36;
            internal int MinSegment = 24;
            // motif 候选长度：窗口至少要容下 3 个重复。
            internal int[] MotifLengths = { 4, 6, 8, 9, 12, 18 };
            internal float AngleTolerance = 15f;      // 配对转角差容差（度）
            internal float CoverageMin = 0.85f;       // 周期重复覆盖率
            internal float RhythmMaxRatio = 1.4f;     // 窗口内每格拍长 max/min 上限（「节奏差不多一样」）
            internal float MinMotifTurn = 40f;        // 单个 motif 绝对转角总量下限（度）
            internal int MinDirectionBins = 5;        // 方向散开：8 象限里至少几个方向
            internal int MinTilesPerBin = 3;          // 每个方向至少几格
        }

        // floor 是否落在任一雪花段内。
        internal static bool IsInside(List<Range> ranges, int floor)
        {
            if (ranges == null || floor < 0)
            {
                return false;
            }

            for (int i = 0; i < ranges.Count; i++)
            {
                if (floor >= ranges[i].Start && floor <= ranges[i].End)
                {
                    return true;
                }
            }

            return false;
        }

        // 与 TrackDensityAnimator / 运镜模块的区间重叠判断：[aStart,aEnd] 与任一雪花段相交。
        internal static bool Overlaps(List<Range> ranges, int start, int end)
        {
            if (ranges == null || ranges.Count == 0)
            {
                return false;
            }

            for (int i = 0; i < ranges.Count; i++)
            {
                if (end >= ranges[i].Start && start <= ranges[i].End)
                {
                    return true;
                }
            }

            return false;
        }

        // 从关卡数据读角度 + SetSpeed 时间线后走纯几何检测。读不到就返回空（不报错，调用方照常干活）。
        internal static List<Range> Find(object levelData, Options options)
        {
            if (options == null || !options.Enabled || levelData == null)
            {
                return null;
            }

            try
            {
                string legacyNote;
                List<float> angleList = GameBindings.EnsureAngleData(levelData, out legacyNote);
                if (angleList == null || angleList.Count < 8)
                {
                    return null;
                }

                int n = angleList.Count;
                float[] angles = angleList.ToArray();
                float[] seconds = TileSeconds(levelData, n, angles);
                return FindPure(angles, seconds, options);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 每格拍长（秒）：每格 1 拍 = 60/BPM；SetSpeed 事件在「球到达该格」时生效（与 CameraFollowGenerator 同一语义）。
        private static float[] TileSeconds(object levelData, int n, float[] angles)
        {
            double bpm = GameBindings.GetSongBpm(levelData);
            if (bpm <= 0.0)
            {
                bpm = 120.0;
            }

            // 同一 floor 取最后一个 SetSpeed。
            Dictionary<int, object> speedAtFloor = new Dictionary<int, object>();
            IList events = GameBindings.GetLevelEvents(levelData);
            if (events != null)
            {
                foreach (object action in events)
                {
                    if (GameBindings.GetActionEventType(action) == "SetSpeed")
                    {
                        int floor = GameBindings.GetActionFloor(action);
                        if (floor >= 0 && floor < n)
                        {
                            speedAtFloor[floor] = action;
                        }
                    }
                }
            }

            float[] seconds = new float[n];
            for (int i = 0; i < n; i++)
            {
                object speedAction;
                if (speedAtFloor.TryGetValue(i, out speedAction))
                {
                    // speedType 是枚举不是字符串（CameraFollowGenerator 411-426 的教训）：
                    // 用 ActionTextContains 做「包含 bpm」判断，否则缺省按 Multiplier 连乘会把 BPM 算翻倍。
                    if (GameBindings.ActionTextContains(speedAction, "speedType", "bpm"))
                    {
                        double beatsPerMinute = GameBindings.GetActionDouble(speedAction, "beatsPerMinute", bpm);
                        if (beatsPerMinute > 0)
                        {
                            bpm = beatsPerMinute;
                        }
                    }
                    else
                    {
                        bpm *= GameBindings.GetActionDouble(speedAction, "bpmMultiplier", 1.0);
                    }
                }

                seconds[i] = bpm > 0 ? (float)(60.0 / bpm) : 0.5f;
            }

            return seconds;
        }

        // 纯几何 + 节奏检测（零 Unity 依赖，可离线对拍）。
        internal static List<Range> FindPure(float[] angles, float[] tileSeconds, Options options)
        {
            if (options == null)
            {
                options = new Options();
            }

            List<Range> ranges = new List<Range>();
            int n = angles == null ? 0 : angles.Length;
            int w = Math.Max(12, options.WindowSize);
            if (n < w + 4 || tileSeconds == null || tileSeconds.Length < n)
            {
                return ranges;
            }

            // 每格走行方向的 8 象限编号（-1 = midspin/原地，无方向）。
            int[] bins = DirectionBins(angles, n);

            bool[] qualified = new bool[n];
            int lastStart = n - w;
            for (int i = 0; i <= lastStart; i++)
            {
                // 1) 节奏均匀。
                float minSec = float.MaxValue;
                float maxSec = 0f;
                for (int k = i; k < i + w; k++)
                {
                    float s = tileSeconds[k];
                    if (s <= 0f)
                    {
                        minSec = 0f;
                        break;
                    }

                    if (s < minSec)
                    {
                        minSec = s;
                    }

                    if (s > maxSec)
                    {
                        maxSec = s;
                    }
                }

                if (minSec <= 0f || maxSec / minSec > options.RhythmMaxRatio)
                {
                    continue;
                }

                // 4) 方向散开（先查，比 motif 对比便宜）。
                int[] binCount = new int[8];
                for (int k = i; k < i + w - 1; k++)
                {
                    if (bins[k] >= 0)
                    {
                        binCount[bins[k]]++;
                    }
                }

                int spread = 0;
                for (int b = 0; b < 8; b++)
                {
                    if (binCount[b] >= Math.Max(1, options.MinTilesPerBin))
                    {
                        spread++;
                    }
                }

                if (spread < Math.Max(2, options.MinDirectionBins))
                {
                    continue;
                }

                // 2) + 3) motif 周期重复且真的在转弯。
                if (!IsPeriodic(angles, i, w, options))
                {
                    continue;
                }

                for (int k = i; k < i + w; k++)
                {
                    qualified[k] = true;
                }
            }

            // 合并成段（短于 MinSegment 的丢弃）。
            int start = -1;
            for (int k = 0; k <= n; k++)
            {
                bool q = k < n && qualified[k];
                if (q && start < 0)
                {
                    start = k;
                }

                if (!q && start >= 0)
                {
                    if (k - start >= Math.Max(4, options.MinSegment))
                    {
                        Range range = new Range();
                        range.Start = start;
                        range.End = k - 1;
                        ranges.Add(range);
                    }

                    start = -1;
                }
            }

            return ranges;
        }

        private static bool IsPeriodic(float[] angles, int i, int w, Options options)
        {
            float tol = Math.Max(1f, options.AngleTolerance);
            int[] motifs = options.MotifLengths == null || options.MotifLengths.Length == 0
                ? new[] { 4, 6, 8, 9, 12, 18 }
                : options.MotifLengths;
            for (int m = 0; m < motifs.Length; m++)
            {
                int len = motifs[m];
                if (len < 2 || w / len < 3)
                {
                    continue;
                }

                // 单个 motif 的绝对转角总量（要有「图形感」就得真的在转）。
                float turnSum = 0f;
                for (int k = i; k < i + len; k++)
                {
                    if (angles[k] != 999f)
                    {
                        turnSum += Math.Abs(Normalize180(angles[k]));
                    }
                }

                if (turnSum < options.MinMotifTurn)
                {
                    continue;
                }

                // 配对比较：位置 p 与 p+len 的转角差 ≤ 容差。允许少量 midspin/例外（cmp - 2 个）。
                int compared = 0;
                int matched = 0;
                for (int p = i; p < i + w - len; p++)
                {
                    float a1 = angles[p];
                    float a2 = angles[p + len];
                    if (a1 == 999f || a2 == 999f)
                    {
                        continue;
                    }

                    compared++;
                    if (Math.Abs(Normalize180(a2 - a1)) <= tol)
                    {
                        matched++;
                    }
                }

                if (compared >= w - len - 2 && matched / (float)compared >= options.CoverageMin)
                {
                    return true;
                }
            }

            return false;
        }

        private static int[] DirectionBins(float[] angles, int n)
        {
            int[] bins = new int[n];
            double x = 0.0;
            double y = 0.0;
            double px = 0.0;
            double py = 0.0;
            for (int k = 0; k < n; k++)
            {
                float a = angles[k];
                if (a == 999f)
                {
                    bins[k] = -1;
                    continue;
                }

                double rad = a * Math.PI / 180.0;
                x = px + Math.Cos(rad);
                y = py + Math.Sin(rad);
                double dx = x - px;
                double dy = y - py;
                if (dx == 0.0 && dy == 0.0)
                {
                    bins[k] = -1;
                }
                else
                {
                    double deg = Math.Atan2(dy, dx) * 180.0 / Math.PI;
                    if (deg < 0)
                    {
                        deg += 360.0;
                    }

                    bins[k] = (int)(((deg + 22.5) % 360.0) / 45.0) & 7;
                }

                px = x;
                py = y;
            }

            return bins;
        }

        private static float Normalize180(float a)
        {
            while (a <= -180f)
            {
                a += 360f;
            }

            while (a > 180f)
            {
                a -= 360f;
            }

            return a;
        }
    }
}
