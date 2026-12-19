using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Text;

namespace ADOFAIMemorySwitches
{
    // 轨道整理（去缠绕）：把球数互转后「糊在一起」的轨道用旋转 / 镜像理顺。
    //
    // 原理（与离线工具 tools/untangle.py 同一套算法，已逐格对拍通过）：
    //   - 轨道形状完全由 angleData（每格绝对方向）决定，相邻格间距恒为 1，按单位步长走一遍即得每格坐标；
    //     999（midspin）沿用上一格方向；
    //   - 某格落进「非相邻的旧轨道」里（间距 < Crowd）即为缠绕；索引差 <= Skip 的相邻格不算
    //     （紧邻那一格本来就该挨着，再前一格的近距离是拐弯本身，不是缠绕）；
    //   - 解缠绕 = 从该处之前的某个「接缝」j 起做刚性变换，只动接缝处的那一个拐弯，其余结构全保留：
    //       rotK  尾部整体旋转 K×(180/球数)：改朝向，保留尾部全部内部结构；
    //       mir   尾部镜像（转角取反）：所有转角幅度不变、只翻左右 —— 难度手感不变；
    //       seg   只旋转 [j, j+L] 这一段：段内结构完全不变，接缝 j 与 j+L+1 各改一个拐弯，
    //             于是 j+L 之后的整条尾部只是被「平移」到旁边（形状完全不变）；
    //   - 每一步都必须让打分严格下降，否则立刻停 —— 不会越理越乱（踩过的坑：不要求严格下降时会
    //     反复重写同一个接缝，实测密度 21% → 116%）；
    //   - 两族手法交替跑：尾旋擅长整体搬家、分段擅长局部挪开，单用一族会卡住；
    //   - 有秒级时间预算：算法「随时可停」，任何中间状态都是合法且比输入更好的轨道。
    //
    // 事件安全（用户要求「有事件的地方一定不能遮住」）—— 分两阶段跑，避免两个目标互相拉扯：
    //   阶段一「治挤」：目标只有缠绕数（全谱统计），把糊在一起的轨道理顺；
    //   阶段二「让事件」：只接受「缠绕数不增加、且遮挡数下降」的接缝改动，
    //                    也就是在保住阶段一成果的前提下把事件图标让开（代价用大权重压住）。
    //   角度改动本身不动事件 —— 事件挂在 floor 上自动跟随。
    internal static class LevelUntangler
    {
        internal const float Midspin = 999f;

        internal sealed class Options
        {
            internal int Planets = 3;                  // 目标球数（步进角 = 180/球数）
            internal float Crowd = 0.95f;              // 间距小于它 = 缠绕
            internal float EventClearance = 1f;        // 带事件的格子：间距小于它 = 挡住事件
            internal int Skip = 2;                     // 索引差 <= Skip 的格子互不判缠绕
            internal int Window = 24;                  // 每次向前回看的接缝窗口
            internal int MaxEdits = 120;               // 最多改多少处接缝
            internal int MaxRounds = 6;                // 两族手法最多交替几轮
            internal int PlateauPatience = 25;          // 允许连续走多少步「等分不增」（逃局部极小；0 = 只接受严格下降）
            internal bool MirrorOnly;                  // 只用保幅手法（mir / mirseg）：节奏严格不变，能解的缠绕较少
            internal double TimeBudgetSeconds = 8.0;   // 时间预算（秒），超了就带当前结果收工；<=0 表示不限时
            internal bool ProtectEvents = true;        // 是否启用「事件不能被遮住」这条约束
            internal double EventWeight = 1000.0;      // 阶段二里「一处遮挡」相对于「一处缠绕」的权重
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message = string.Empty;
            internal string EditLog = string.Empty;    // 接缝明细（j:手法），写进模组日志排查用
            internal float[] Angles;                   // 整理后的 angleData（没改善或失败时为 null）
            internal int TanglesBefore;
            internal int TanglesAfter;
            internal int OverlapsBefore;
            internal int OverlapsAfter;
            internal int EventFloors;
            internal int EditsCount;
            internal int TangleEdits;                  // 阶段一（治挤）改的接缝数
            internal int EventEdits;                   // 阶段二（让事件）改的接缝数
            internal string EditsSummary = string.Empty;
            internal double WidthBefore;
            internal double HeightBefore;
            internal double WidthAfter;
            internal double HeightAfter;
            internal double DensityBefore;
            internal double DensityAfter;
            internal double Seconds;
            internal bool BudgetExhausted;
        }

        // ---------------------------------------------------------------- 几何

        // 网格单元取 1.0：缠绕半径（<1）与事件半径（<=1）都只需要扫 ±1 格（9 格），
        // 而 0.5 时要扫 ±2 格（25 格）—— 查询是热点，这一步差 2.8 倍。
        // 半径超过 1 时 span 自动变大，语义不变。
        private const double Cell = 1.0;
        private const double CapPenalty = 1e9;   // 阶段二里「缠绕数超标」的惩罚，等于直接否决

        private sealed class Scratch
        {
            internal double[] Xs;
            internal double[] Ys;
            internal int[] Pending;

            internal Scratch(int n)
            {
                Xs = new double[n];
                Ys = new double[n];
                Pending = new int[n];
            }
        }

        // 角度值高度重复（基本是 15/30/45/60 度的倍数），三角函数查表缓存能省掉热循环里绝大部分 trig。
        private static readonly Dictionary<float, double> SinCache = new Dictionary<float, double>(512);
        private static readonly Dictionary<float, double> CosCache = new Dictionary<float, double>(512);

        private static double CachedSin(float degree)
        {
            double value;
            if (!SinCache.TryGetValue(degree, out value))
            {
                double r = (double)degree * Math.PI / 180.0;
                value = Math.Sin(r);
                SinCache[degree] = value;
            }

            return value;
        }

        private static double CachedCos(float degree)
        {
            double value;
            if (!CosCache.TryGetValue(degree, out value))
            {
                double r = (double)degree * Math.PI / 180.0;
                value = Math.Cos(r);
                CosCache[degree] = value;
            }

            return value;
        }

        // angleData -> 每格坐标（写进调用方给的缓冲区）。相邻格间距恒为 1；999 沿用上一格方向。
        // **坐标系与世界坐标一致**：游戏的 scrPlanet.ClockwiseAngleToVector(a) = (sin a, cos a)
        // （反编译 Assembly-CSharp.decompiled.cs 21845-21853），所以这里的 (x, y) 可以直接当世界坐标用
        // —— 这是「运镜可以按轨道方向偏移」的前提。
        internal static void Walk(float[] angles, double[] xs, double[] ys)
        {
            int n = angles.Length;
            xs[0] = 0.0;
            ys[0] = 0.0;
            double x = 0.0;
            double y = 0.0;
            float prev = 0f;
            for (int i = 1; i < n; i++)
            {
                float a = angles[i] == Midspin ? prev : angles[i];
                x += CachedSin(a);
                y += CachedCos(a);
                xs[i] = x;
                ys[i] = y;
                prev = a;
            }
        }

        // Walk 的便捷包装（自己分配缓冲）：给「轨道密度」「运镜前瞻」这类只需要「每格在哪」的调用方。
        internal static void ComputeTiles(float[] angles, out double[] xs, out double[] ys)
        {
            int n = angles == null ? 0 : angles.Length;
            xs = new double[n];
            ys = new double[n];
            if (n > 0)
            {
                Walk(angles, xs, ys);
            }
        }

        // 镜头前瞻偏移：沿「球接下来要走的方向」把镜头往前推一点，球就不必永远压在画面正中，
        // 前方的轨道也能多露出一些（用户要求「有空就要自己根据轨道的朝向、方向自己决定运镜」）。
        // 返回 false = 算不出方向（数据不足 / 两点重合），调用方应退回零偏移，不要瞎推。
        internal static bool LeadOffset(double[] xs, double[] ys, int floor, int lookahead, float lead,
            float maxLead, out float dx, out float dy)
        {
            dx = 0f;
            dy = 0f;
            if (xs == null || ys == null || xs.Length < 2 || xs.Length != ys.Length)
            {
                return false;
            }

            int n = xs.Length;
            int from = Math.Max(0, Math.Min(n - 1, floor));
            int to = Math.Max(from, Math.Min(n - 1, from + Math.Max(1, lookahead)));
            double vx = xs[to] - xs[from];
            double vy = ys[to] - ys[from];
            double len = Math.Sqrt(vx * vx + vy * vy);
            if (len < 1e-6)
            {
                return false;
            }

            double amount = Math.Min(Math.Max(0f, lead), Math.Max(0f, maxLead));
            if (amount <= 0.0)
            {
                return true;
            }

            dx = (float)(vx / len * amount);
            dy = (float)(vy / len * amount);
            return true;
        }

        // 0.5 单位网格，用于邻域「存在性」查询；只存索引，命中即返回。
        private sealed class PointGrid
        {
            private readonly Dictionary<long, List<int>> cells = new Dictionary<long, List<int>>();
            private readonly double[] xs;
            private readonly double[] ys;

            internal PointGrid(double[] xs, double[] ys)
            {
                this.xs = xs;
                this.ys = ys;
            }

            private static long Key(int cx, int cy)
            {
                return ((long)cx << 32) ^ (uint)cy;
            }

            internal void Add(int index)
            {
                int cx = (int)Math.Floor(xs[index] / Cell);
                int cy = (int)Math.Floor(ys[index] / Cell);
                long key = Key(cx, cy);
                List<int> list;
                if (!cells.TryGetValue(key, out list))
                {
                    list = new List<int>(2);
                    cells[key] = list;
                }

                list.Add(index);
            }

            // 半径 r 内是否存在满足「索引差 > minDiff」的点；selfIndex 传 -1 表示不做索引过滤。
            internal bool HasNear(double x, double y, double r, int selfIndex, int minDiff)
            {
                int cx = (int)Math.Floor(x / Cell);
                int cy = (int)Math.Floor(y / Cell);
                int span = (int)Math.Ceiling(r / Cell);
                double r2 = r * r;
                for (int dx = -span; dx <= span; dx++)
                {
                    for (int dy = -span; dy <= span; dy++)
                    {
                        List<int> list;
                        if (!cells.TryGetValue(Key(cx + dx, cy + dy), out list))
                        {
                            continue;
                        }

                        for (int k = 0; k < list.Count; k++)
                        {
                            int idx = list[k];
                            if (minDiff >= 0 && selfIndex >= 0 && Math.Abs(idx - selfIndex) <= minDiff)
                            {
                                continue;
                            }

                            double ddx = xs[idx] - x;
                            double ddy = ys[idx] - y;
                            if (ddx * ddx + ddy * ddy < r2)
                            {
                                return true;
                            }
                        }
                    }
                }

                return false;
            }
        }

        // ---------------------------------------------------------------- 打分

        private sealed class Score
        {
            internal int Tangles;
            internal int Overlaps;
            internal double Total;
            internal int FirstProblem = -1;

            internal void Reset()
            {
                Tangles = 0;
                Overlaps = 0;
                Total = 0.0;
                FirstProblem = -1;
            }
        }

        // 全谱打分：缠绕格数 + 权重 × 事件遮挡格数（权重 0 = 只看缠绕）。
        // tangleCap < int.MaxValue 时，缠绕数超过上限的候选直接否决（阶段二用来保住阶段一的成果）。
        private static void Measure(float[] angles, bool[] events, Options o, double eventWeight, int tangleCap,
            Scratch scratch, Score score)
        {
            int n = angles.Length;
            double[] xs = scratch.Xs;
            double[] ys = scratch.Ys;
            int[] pending = scratch.Pending;
            Walk(angles, xs, ys);

            score.Reset();
            PointGrid grid = new PointGrid(xs, ys);
            int head = 0;
            int tail = 0;

            int tangles = 0;
            int overlaps = 0;
            int firstTangle = -1;
            int firstOverlap = -1;
            bool trackOverlaps = events != null && eventWeight > 0.0;

            for (int i = 0; i < n; i++)
            {
                while (head < tail && pending[head] <= i - o.Skip)
                {
                    grid.Add(pending[head]);
                    head++;
                }

                if (i >= o.Skip)
                {
                    if (grid.HasNear(xs[i], ys[i], o.Crowd, -1, 0))
                    {
                        tangles++;
                        if (firstTangle < 0)
                        {
                            firstTangle = i;
                        }
                    }

                    if (trackOverlaps && events[i] && grid.HasNear(xs[i], ys[i], o.EventClearance, -1, 0))
                    {
                        overlaps++;
                        if (firstOverlap < 0)
                        {
                            firstOverlap = i;
                        }
                    }
                }

                pending[tail] = i;
                tail++;
            }

            score.Tangles = tangles;
            score.Overlaps = overlaps;
            score.Total = tangles + eventWeight * overlaps;
            if (tangles > tangleCap)
            {
                score.Total += CapPenalty;
            }

            // 阶段二优先盯事件，阶段一只盯缠绕。
            score.FirstProblem = trackOverlaps && firstOverlap >= 0 ? firstOverlap : firstTangle;
        }

        private static void Bounds(double[] xs, double[] ys, out double w, out double h)
        {
            double minX = double.MaxValue;
            double minY = double.MaxValue;
            double maxX = double.MinValue;
            double maxY = double.MinValue;
            for (int i = 0; i < xs.Length; i++)
            {
                if (xs[i] < minX) { minX = xs[i]; }
                if (xs[i] > maxX) { maxX = xs[i]; }
                if (ys[i] < minY) { minY = ys[i]; }
                if (ys[i] > maxY) { maxY = ys[i]; }
            }

            w = maxX - minX;
            h = maxY - minY;
        }

        // ---------------------------------------------------------------- 只读体检

        internal sealed class Audit
        {
            internal int Tiles;
            internal int Duplicates;   // 完全重合的格（同一坐标被 >= 2 格占用 = 轨道重复）
            internal int Tangles;      // 近距缠绕（与索引差 > Skip 的旧格间距 < Crowd）
            internal string Floors = string.Empty;   // 前若干「有问题」的楼层号
        }

        // 只读地走一遍几何，报「完全重合 / 近距缠绕」以及问题楼层号。
        // 判据与离线工具 tools/untangle.py 的 metrics()/flags_of() 一致（Crowd 0.95、Skip 2）；
        // 转换器的结构化报告用它（换算完先报潜在重叠，再交给整理器处理）。
        internal static Audit Inspect(float[] angles, Options options)
        {
            Audit audit = new Audit();
            if (angles == null || angles.Length == 0)
            {
                return audit;
            }

            Options o = options ?? new Options();
            int n = angles.Length;
            audit.Tiles = n;

            Scratch scratch = new Scratch(n);
            Walk(angles, scratch.Xs, scratch.Ys);

            // 完全重合：坐标量化到 1e-3 后统计出现次数 > 1 的位置。
            Dictionary<long, int> occupied = new Dictionary<long, int>(n);
            for (int i = 0; i < n; i++)
            {
                long key = ((long)(int)Math.Round(scratch.Xs[i] * 1000.0) << 32)
                    ^ (uint)(int)Math.Round(scratch.Ys[i] * 1000.0);
                int count;
                occupied.TryGetValue(key, out count);
                occupied[key] = count + 1;
            }

            foreach (KeyValuePair<long, int> pair in occupied)
            {
                if (pair.Value > 1)
                {
                    audit.Duplicates++;
                }
            }

            PointGrid grid = new PointGrid(scratch.Xs, scratch.Ys);
            int[] pending = scratch.Pending;
            int head = 0;
            int tail = 0;
            int tangles = 0;
            int maxFloors = 12;
            List<int> floors = new List<int>(maxFloors);
            for (int i = 0; i < n; i++)
            {
                while (head < tail && pending[head] <= i - o.Skip)
                {
                    grid.Add(pending[head]);
                    head++;
                }

                if (i >= o.Skip && grid.HasNear(scratch.Xs[i], scratch.Ys[i], o.Crowd, -1, 0))
                {
                    tangles++;
                    if (floors.Count < maxFloors)
                    {
                        floors.Add(i);
                    }
                }

                pending[tail] = i;
                tail++;
            }

            audit.Tangles = tangles;

            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < floors.Count; i++)
            {
                if (i > 0)
                {
                    sb.Append('、');
                }

                sb.Append(floors[i]);
            }

            if (tangles > floors.Count)
            {
                sb.Append('…');
            }

            audit.Floors = sb.ToString();
            return audit;
        }

        // ---------------------------------------------------------------- 变换

        // C# 的 % 对负数会给负值，统一到 [0, 360)。
        private static float Mod360(float value)
        {
            float m = value % 360f;
            if (m < 0f)
            {
                m += 360f;
            }

            return m;
        }

        private struct Move
        {
            internal int Kind;      // 0 = rot 1 = mir 2 = seg 3 = mirseg
            internal int K;         // rot：旋转 K 个步进角；seg / mirseg：段长
            internal float Theta;   // seg：旋转角度
            internal int Cost;      // 0 = 保幅（转角幅度不变 → 节奏严格不变）1 = 改幅（会动 1~2 格时长）
            internal string Name;
        }

        // 手法分两族（Cost 决定同分时的优先级，保幅的排在前面）：
        //   保幅族（Cost 0）：mir（尾部整镜像）、mirseg（局部镜像）—— 只把转角「取反」，幅度一律不变，
        //                     每格时长随之不变（节奏分毫不动），只是把局部的左右翻过来；
        //   改幅族（Cost 1）：rot（尾部旋转）、seg（分段旋转）—— 会改接缝处 1~2 格的转角幅度
        //                     （时长跟着变），但擅长整体搬家，是够不到远处接缝时的唯一手段。
        // rot/mir 作用于整条尾部；seg/mirseg 只动中间一段，j+L 之后的整条尾部被平移到旁边（形状不变）。
        private static List<Move> BuildMoves(float step, int planets, bool mirrorOnly)
        {
            List<Move> moves = new List<Move>();
            if (!mirrorOnly)
            {
                for (int k = 1; k <= planets; k++)
                {
                    moves.Add(new Move { Kind = 0, K = k, Cost = 1, Name = "rot" + k });
                }
            }

            moves.Add(new Move { Kind = 1, Cost = 0, Name = "mir" });

            int[] mirrorLengths = { 2, 4, 8, 16, 32, 64, 128, 256 };
            foreach (int length in mirrorLengths)
            {
                moves.Add(new Move { Kind = 3, K = length, Cost = 0, Name = "mirseg" + length });
            }

            if (mirrorOnly)
            {
                return moves;
            }

            float[] thetas = { step, 2f * step, 3f * step, -step, -2f * step, -3f * step };
            int[] lengths = { 4, 8, 16, 32 };
            foreach (float theta in thetas)
            {
                foreach (int length in lengths)
                {
                    moves.Add(new Move
                    {
                        Kind = 2,
                        K = length,
                        Theta = theta,
                        Cost = 1,
                        Name = "seg" + length + "@" + theta.ToString("+0;-0"),
                    });
                }
            }

            return moves;
        }

        // 只改「接缝 j 处的拐弯」，其余结构保留；结果写进 dst（长度须与 angles 一致）。
        //
        // 镜像族（mir / mirseg）以「有效方向」为基准：中旋（999）继承上一格方向，先摊平成 eff，
        // 再把 (j, hi] 区间的转角逐个取反（幅度不变 → 每格时长不变），hi 之后的尾部按原转角接回去
        // —— 于是 hi 之后的整条尾部只是被镜像后平移，形状与节奏都保住。
        // 关键：转角必须取自「原始 eff」，不能读改写后的前格 —— 旧实现读了改写值，转角会一路累积
        // 放大（实测 0/10/20/30/40 被变成 10/0/-30/-100，即 -10/-30/-70 的转角），根本不是在镜像。
        private static void Apply(float[] angles, int j, Move move, float step, float[] dst)
        {
            int n = angles.Length;
            Array.Copy(angles, dst, n);
            if (move.Kind == 0)
            {
                float delta = move.K * step;
                for (int t = j; t < n; t++)
                {
                    if (dst[t] != Midspin)
                    {
                        dst[t] = Mod360(dst[t] + delta);
                    }
                }

                return;
            }

            if (move.Kind == 2)
            {
                int hi = Math.Min(j + move.K, n - 1);
                for (int t = j; t <= hi; t++)
                {
                    if (dst[t] != Midspin)
                    {
                        dst[t] = Mod360(dst[t] + move.Theta);
                    }
                }

                return;
            }

            float prevEff = 0f;
            for (int t = 0; t < n; t++)
            {
                float raw = dst[t];
                float eff = raw == Midspin ? prevEff : raw;
                dst[t] = eff;
                prevEff = eff;
            }

            int mirrorHi = move.Kind == 1 ? n - 1 : Math.Min(j + move.K, n - 1);
            float cur = dst[j];
            float prevOrig = dst[j];
            for (int t = j + 1; t < n; t++)
            {
                float orig = dst[t];
                float turn = Mod360(orig - prevOrig);
                cur = t <= mirrorHi ? Mod360(cur - turn) : Mod360(cur + turn);
                dst[t] = cur;
                prevOrig = orig;
            }

            // 中旋格恢复成 999：它的方向本来就是继承来的，不写实值。
            for (int t = 0; t < n; t++)
            {
                if (angles[t] == Midspin)
                {
                    dst[t] = Midspin;
                }
            }
        }

        // ---------------------------------------------------------------- 求解

        private sealed class Runner
        {
            internal Options O;
            internal bool[] Events;
            internal float Step;
            internal Stopwatch Watch;
            internal Scratch MeasureScratch;
            internal float[] CandidateBuffer;
            internal float[] BestBuffer;
            internal bool HasBest;
            internal Score CandidateScore;
            internal double EventWeight;
            internal int TangleCap = int.MaxValue;
            internal bool Exhausted;
            internal long Evaluations;

            internal bool BudgetLeft()
            {
                if (Exhausted)
                {
                    return false;
                }

                if (O.TimeBudgetSeconds > 0.0 && Watch.Elapsed.TotalSeconds >= O.TimeBudgetSeconds)
                {
                    Exhausted = true;
                    return false;
                }

                return true;
            }

            internal void Score(float[] angles, Scratch scratch, Score score)
            {
                Measure(angles, Events, O, EventWeight, TangleCap, scratch, score);
            }
        }

        internal static Result Solve(float[] angles, bool[] eventFloors, Options options)
        {
            Result result = new Result();
            Stopwatch watch = Stopwatch.StartNew();
            Options o = options ?? new Options();
            try
            {
                if (angles == null || angles.Length < 4)
                {
                    result.Message = "轨道格数太少，无需整理。";
                    return result;
                }

                int n = angles.Length;
                bool[] events = o.ProtectEvents ? TrimEvents(eventFloors, n) : null;
                if (events != null)
                {
                    for (int i = 0; i < n; i++)
                    {
                        if (events[i])
                        {
                            result.EventFloors++;
                        }
                    }
                }

                Scratch main = new Scratch(n);
                Runner r = new Runner
                {
                    O = o,
                    Events = events,
                    Step = 180f / Math.Max(1, o.Planets),
                    Watch = watch,
                    MeasureScratch = new Scratch(n),
                    CandidateBuffer = new float[n],
                    BestBuffer = new float[n],
                    CandidateScore = new Score(),
                };

                List<Move> all = BuildMoves(r.Step, o.Planets, o.MirrorOnly);
                List<Move> tail = new List<Move>();
                foreach (Move move in all)
                {
                    if (move.Kind == 0 || move.Kind == 1)
                    {
                        tail.Add(move);
                    }
                }

                Score start = new Score();
                r.EventWeight = o.EventWeight;
                r.Score(angles, main, start);
                result.TanglesBefore = start.Tangles;
                result.OverlapsBefore = start.Overlaps;

                double w0;
                double h0;
                Bounds(main.Xs, main.Ys, out w0, out h0);
                result.WidthBefore = w0;
                result.HeightBefore = h0;
                result.DensityBefore = 100.0 * n / Math.Max(1.0, w0 * h0);

                float[] current = (float[])angles.Clone();
                List<string> edits = new List<string>();

                // 阶段一：治挤（目标只有缠绕数）。
                current = Optimize(r, current, all, tail, 0.0, int.MaxValue, edits, main);
                result.TangleEdits = edits.Count;

                // 阶段二：在约束「缠绕数不增加」的前提下把事件让开。
                Score afterTangles = new Score();
                r.EventWeight = o.EventWeight;
                r.TangleCap = int.MaxValue;
                r.Score(current, main, afterTangles);
                if (events != null && afterTangles.Overlaps > 0)
                {
                    float[] moved = Optimize(r, current, all, tail, o.EventWeight, afterTangles.Tangles, edits, main);
                    if (!ReferenceEquals(moved, current))
                    {
                        current = moved;
                    }
                }

                result.EditsCount = edits.Count;
                result.EventEdits = result.EditsCount - result.TangleEdits;
                result.EditsSummary = SummarizeEdits(edits);
                result.EditLog = string.Join("、", edits.ToArray());
                result.BudgetExhausted = r.Exhausted;

                Score finish = new Score();
                r.EventWeight = 0.0;
                r.TangleCap = int.MaxValue;
                r.Score(current, main, finish);
                result.TanglesAfter = finish.Tangles;
                result.OverlapsAfter = finish.Overlaps;

                double w1;
                double h1;
                Bounds(main.Xs, main.Ys, out w1, out h1);
                result.WidthAfter = w1;
                result.HeightAfter = h1;
                result.DensityAfter = 100.0 * n / Math.Max(1.0, w1 * h1);
                result.Seconds = watch.Elapsed.TotalSeconds;
                result.Ok = true;

                bool improved = result.TanglesAfter < result.TanglesBefore
                    || result.OverlapsAfter < result.OverlapsBefore;
                if (!improved)
                {
                    result.Angles = null;
                    result.Message = "轨道本来就没挤在一起（缠绕 " + result.TanglesBefore
                        + "，带事件格子 " + result.EventFloors + " 个），未做改动";
                    return result;
                }

                result.Angles = current;
                StringBuilder note = new StringBuilder();
                note.Append("缠绕 ").Append(result.TanglesBefore).Append(" → ").Append(result.TanglesAfter);
                if (events != null)
                {
                    note.Append("，事件遮挡 ").Append(result.OverlapsBefore).Append(" → ").Append(result.OverlapsAfter)
                        .Append("（带事件格子 ").Append(result.EventFloors).Append(" 个）");
                }

                note.Append("；外接 ").Append(w0.ToString("0")).Append("×").Append(h0.ToString("0"))
                    .Append(" → ").Append(w1.ToString("0")).Append("×").Append(h1.ToString("0"))
                    .Append("，密度 ").Append(result.DensityBefore.ToString("0.0")).Append("% → ")
                    .Append(result.DensityAfter.ToString("0.0")).Append("%")
                    .Append("；接缝 ").Append(result.EditsCount).Append(" 处（治挤 ").Append(result.TangleEdits);
                if (result.EventEdits > 0)
                {
                    note.Append(" + 让事件 ").Append(result.EventEdits);
                }

                note.Append("）");
                if (o.MirrorOnly)
                {
                    note.Append("；只用保幅手法（转角幅度一格未变，节奏严格保留）");
                }

                if (r.Exhausted)
                {
                    note.Append("；已到时间预算 ").Append(o.TimeBudgetSeconds.ToString("0.#")).Append(" 秒上限，先把当前最好的结果收下");
                }

                result.Message = note.ToString();
                return result;
            }
            catch (Exception ex)
            {
                result.Ok = false;
                result.Angles = null;
                result.Seconds = watch.Elapsed.TotalSeconds;
                result.Message = "轨道整理异常：" + ex.Message;
                return result;
            }
        }

        // 两族手法交替跑，直到都不再改善；返回改善后的角度数组（没改善时原样返回 start）。
        private static float[] Optimize(Runner r, float[] start, List<Move> all, List<Move> tail,
            double eventWeight, int tangleCap, List<string> edits, Scratch main)
        {
            r.EventWeight = eventWeight;
            r.TangleCap = tangleCap;

            float[] current = start;
            Score currentScore = new Score();
            r.Score(current, main, currentScore);

            // 平台步总预算：跨所有轮次、所有手法族共用一份，用完就再也不许走等分步。
            // 单份预算很关键 —— 否则「一族一轮 25 步」会被乘成 6×2×25 = 300 步，
            // 实测会为了 0 收益白改 300 处接缝，把本来挺规整的轨道搅乱。
            int plateauBudget = Math.Max(0, r.O.PlateauPatience);

            for (int round = 0; round < r.O.MaxRounds; round++)
            {
                bool improved = false;
                for (int family = 0; family < 2; family++)
                {
                    if (edits.Count >= r.O.MaxEdits || !r.BudgetLeft())
                    {
                        break;
                    }

                    List<Move> plans = family == 0 ? tail : all;
                    int win = family == 0 ? Math.Max(r.O.Window, 40) : r.O.Window;
                    float[] candidate = Greedy(r, current, plans, win, r.O.MaxEdits - edits.Count, edits, ref currentScore, main, ref plateauBudget);
                    if (candidate != null)
                    {
                        current = candidate;
                        improved = true;
                    }
                }

                if (!improved || currentScore.Total <= 0.0)
                {
                    break;
                }
            }

            return current;
        }

        // 一趟贪心：每步挑「让打分降得最多」的接缝 + 手法；绝不允许分数上升。
        //
        // 平台步（等分不增）是「借」出来的前瞻：从最后一次严格变好的状态（锚点）出发，最多借
        // PlateauPatience 步试探；期间只要出现严格变好，就把锚点前移、链长清零；预算借完还是一无所获，
        // 就把整条平台链连同这段修改一起撤回锚点。这样既能逃出局部极小，又不会留下无收益的乱改
        // （踩过的坑：平台步只借不还时，保幅模式在 CI-X 上白改 344 处接缝、缠绕只从 103 降到 95）。
        private static float[] Greedy(Runner r, float[] start, List<Move> plans, int window, int maxEdits,
            List<string> edits, ref Score currentScore, Scratch main, ref int plateauBudget)
        {
            int startEdits = edits.Count;
            float[] current = start;
            HashSet<string> tried = new HashSet<string>(StringComparer.Ordinal);

            float[] anchor = current;
            Score anchorScore = new Score();
            anchorScore.Tangles = currentScore.Tangles;
            anchorScore.Overlaps = currentScore.Overlaps;
            anchorScore.Total = currentScore.Total;
            anchorScore.FirstProblem = currentScore.FirstProblem;
            int anchorEdits = startEdits;
            int chain = 0;

            while (currentScore.Total > 0.0 && edits.Count - startEdits < maxEdits)
            {
                if (!r.BudgetLeft())
                {
                    break;
                }

                int first = currentScore.FirstProblem;
                if (first < 0)
                {
                    break;
                }

                bool aborted = false;
                r.HasBest = false;
                double bestTotal = double.MaxValue;
                int bestJ = -1;
                Move? bestMove = null;

                for (int j = first; j >= 1 && j > first - window; j--)
                {
                    foreach (Move move in plans)
                    {
                        if (tried.Contains(j + ":" + move.Name))
                        {
                            continue; // 只跳过「已经采纳过」的接缝+手法（与参考实现一致）
                        }

                        r.Evaluations++;
                        if ((r.Evaluations & 63) == 0 && !r.BudgetLeft())
                        {
                            aborted = true;
                            break;
                        }

                        Apply(current, j, move, r.Step, r.CandidateBuffer);
                        r.Score(r.CandidateBuffer, r.MeasureScratch, r.CandidateScore);
                        if (Better(r.CandidateScore.Total, j, move, bestTotal, bestJ, bestMove))
                        {
                            bestTotal = r.CandidateScore.Total;
                            bestJ = j;
                            bestMove = move;
                            r.CandidateBuffer.CopyTo(r.BestBuffer, 0);
                            r.HasBest = true;
                        }
                    }

                    if (aborted || (r.HasBest && bestTotal <= 0.0))
                    {
                        break;
                    }
                }

                if (!r.HasBest || bestJ < 0 || !bestMove.HasValue)
                {
                    break;
                }

                if (bestTotal > currentScore.Total)
                {
                    break; // 绝不允许分数上升 —— 不会越理越乱
                }

                if (bestTotal == currentScore.Total)
                {
                    if (chain >= r.O.PlateauPatience || plateauBudget <= 0)
                    {
                        // 前瞻一无所获：撤回锚点，这段平台步一并作废（不留无收益的乱改）。
                        Revert(currentScore, anchorScore, edits, anchorEdits);
                        current = anchor;
                        tried.Clear();
                        break;
                    }

                    chain++;
                    plateauBudget--;
                }

                current = (float[])r.BestBuffer.Clone();
                edits.Add(bestJ + ":" + bestMove.Value.Name);
                tried.Add(bestJ + ":" + bestMove.Value.Name);
                r.Score(current, main, currentScore);

                if (currentScore.Total < anchorScore.Total)
                {
                    // 严格变好：锚点前移，平台链清零，之前踩过的接缝重新解禁。
                    anchor = current;
                    anchorScore.Tangles = currentScore.Tangles;
                    anchorScore.Overlaps = currentScore.Overlaps;
                    anchorScore.Total = currentScore.Total;
                    anchorScore.FirstProblem = currentScore.FirstProblem;
                    anchorEdits = edits.Count;
                    chain = 0;
                    tried.Clear();
                }
            }

            return edits.Count > startEdits ? current : null;
        }

        // 把打分退回到锚点的值，并把锚点之后新增的接缝记录整段删掉。
        private static void Revert(Score currentScore, Score anchorScore, List<string> edits, int anchorEdits)
        {
            currentScore.Tangles = anchorScore.Tangles;
            currentScore.Overlaps = anchorScore.Overlaps;
            currentScore.Total = anchorScore.Total;
            currentScore.FirstProblem = anchorScore.FirstProblem;
            if (edits.Count > anchorEdits)
            {
                edits.RemoveRange(anchorEdits, edits.Count - anchorEdits);
            }
        }

        // 择优顺序：打分 → 接缝靠后优先 → 保幅优先（同分先选不动节奏的手法） → 手法名更短 → 字典序。
        private static bool Better(double count, int j, Move move, double bestCount, int bestJ, Move? bestMove)
        {
            if (!bestMove.HasValue)
            {
                return true;
            }

            if (count != bestCount)
            {
                return count < bestCount;
            }

            if (j != bestJ)
            {
                return j > bestJ;
            }

            if (move.Cost != bestMove.Value.Cost)
            {
                return move.Cost < bestMove.Value.Cost;
            }

            string name = move.Name;
            string bestName = bestMove.Value.Name;
            if (name.Length != bestName.Length)
            {
                return name.Length < bestName.Length;
            }

            return string.CompareOrdinal(name, bestName) < 0;
        }

        private static bool[] TrimEvents(bool[] floors, int n)
        {
            bool[] events = new bool[n];
            if (floors == null)
            {
                return events;
            }

            int count = Math.Min(floors.Length, n);
            for (int i = 0; i < count; i++)
            {
                events[i] = floors[i];
            }

            return events;
        }

        private static string SummarizeEdits(List<string> edits)
        {
            if (edits.Count == 0)
            {
                return string.Empty;
            }

            int tailCount = 0;
            int segCount = 0;
            foreach (string edit in edits)
            {
                int colon = edit.IndexOf(':');
                string name = colon >= 0 ? edit.Substring(colon + 1) : edit;
                if (name.StartsWith("seg", StringComparison.Ordinal)
                    || name.StartsWith("mirseg", StringComparison.Ordinal))
                {
                    segCount++;
                }
                else
                {
                    tailCount++;
                }
            }

            StringBuilder sb = new StringBuilder();
            if (tailCount > 0)
            {
                sb.Append("整体 ").Append(tailCount);
            }

            if (segCount > 0)
            {
                if (sb.Length > 0)
                {
                    sb.Append(" + ");
                }

                sb.Append("分段 ").Append(segCount);
            }

            return sb.ToString();
        }
    }
}
