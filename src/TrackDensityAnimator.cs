using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;

namespace ADOFAIMemorySwitches
{
    // 「轨道密度高（更直接：**轨道重合**）就插轨道出现 / 消失事件」—— 用户需求（v2.49.9，v2.50.3 按新口径重做）。
    //
    // 让方块逐格出现、走过之后消失的是 **AnimateTrack**，不是 Hide：
    //   Hide（LevelEventType.Hide）的字段是 hideJudgment / hideTileIcon —— 它只管隐藏「判定文字」和「方块图标」，
    //   跟轨道本身没关系（反编译 Assembly-CSharp.decompiled.cs 22622-22626）。一开始照字面找 Hide 会做错。
    // AnimateTrack 的字段（反编译 22491-22505、22691-22700）：
    //   trackAnimation          = TrackAnimationType  （None / Assemble / Assemble_Far / Extend / Grow / Grow_Spin / Fade / Drop / Rise）
    //   trackDisappearAnimation = TrackAnimationType2 （None / Scatter / Scatter_Far / Retract / Shrink / Shrink_Spin / Fade）
    //   beatsAhead / beatsBehind = 发生前 / 过后多少 **拍** 播放出现 / 消失动画
    // 它是「状态型」事件：ApplyEventsToFloors 把 animationType / animationType2 存进循环变量，
    // 一直作用到后面每一格，直到下一个 AnimateTrack 改掉 —— 所以一段密区只需要「进区开、出区关」两个事件。
    //
    // v2.50.3 用户口径（原话「这种密度就要淡出淡入了，反正有轨道重合了就不可以……淡出的要根据密度来决定几拍，0.5~5」；
    // v2.50.6 追加「这个淡出的是 5~10 拍」→ 两档端点整体放慢为 5~10 拍）：
    //   1) 触发除了「拥挤度 ≥ MinCrowd」外，加**真重合**判据：非相邻两格中心距 < OverlapRadius（默认 0.9 格）
    //      —— 重合是最严重的密度，必须淡出，且拍数取最短档；
    //   2) 淡出 / 淡入拍数**按密度峰值自适应**：**重合邻居按 ×2 权重计入拥挤度**（重合比靠近严重），
    //      峰值刚到 MinCrowd → BeatsMax（默认 10 拍），峰值封顶 16 → BeatsMin（默认 5 拍），之间线性插值；
    //   3) **不再因作者用过 AnimateTrack 就整张跳过**：CI-X 作者本来就写了 6 个 Fade 管密区，
    //      整张跳过等于模组从来没干活。改成**段级合并**：
    //        - 作者事件落在段内 [onFloor, offFloor] → 这一段归作者，模组不插手；
    //        - 否则照插，且出区事件**恢复进入前的作者状态**（而不是无脑 None）——
    //          因为 AnimateTrack 是状态型事件，无脑 None 会把作者「延续到后面的演出」掐断。
    //
    // 判据（与 LevelUntangler 的 tangle 同源）：某格的「拥挤度」= 满足 |i-j| > Skip 且 距离 < Radius 的格数。
    internal static class TrackDensityAnimator
    {
        // 角度 999 = midspin（沿用上一格方向），与 LevelUntangler 保持一致。
        private const float Midspin = 999f;
        private const string AnimateEvent = "AnimateTrack";
        // 拥挤度封顶：再挤也就当 16，拍数插值区间就用 [MinCrowd, 16]。
        private const int CrowdCap = 16;

        internal sealed class Options
        {
            // 总开关。
            internal bool Enabled = true;
            // 「近距」判定半径（格）。相邻格间距恒为 1，所以 1.25 意味着「非相邻但几乎贴在一起」。
            internal float Radius = 1.25f;
            // 「真重合」判定半径（格）：非相邻两格中心距 < 它 = 轨道叠在一起，必须淡出。
            internal float OverlapRadius = 0.9f;
            // 索引差 <= Skip 的格算「本来就该挨着」（拐弯本身），不参与拥挤度统计。
            internal int Skip = 2;
            // 半径内至少这么多格才算「密格」。
            internal int MinCrowd = 3;
            // 密区至少连续这么多格才值得插事件（短促的挤一下不值得动）。
            internal int MinRun = 24;
            // 淡出 / 淡入拍数的两档端点（按密度峰值插值）。v2.50.6 用户口径：整体放慢为 5~10 拍。
            internal float BeatsMin = 5f;
            internal float BeatsMax = 10f;
            // 旧字段（v2.50.2 及以前直接用）：保留只为编译兼容，v2.50.3 起拍数走密度插值。
            internal float BeatsAhead = 3f;
            internal float BeatsBehind = 1.5f;
            // 动画类型名（必须与 TrackAnimationType / TrackAnimationType2 的枚举名一致，游戏 Decode 会 Enum.Parse）。
            internal string AppearAnimation = "Fade";
            internal string DisappearAnimation = "Fade";
            // ===== v2.50.27 其它段的「分散·近」出现（用户口径「其他的淡出淡入要就要轨道出现的分散，要近的」）=====
            // 非密区段的出现动画改用 Assemble（编辑器「分散·近」，格子从 ±4 格随机散点+随机旋转聚回原位；
            // Assemble_Far 是 ±8 的远档）。反编译坐实（ffxFloorAppearPlus）：Assemble 的初始散开由
            // FloorSetup（开局/重生 ScrubToTime）就位、不碰透明度 ⇒ 这些段**不能**再配 MoveTrack 预隐藏，
            // 否则格子聚回来仍是 opacity 0 隐形。只有 Fade 出现（opacity 补间）才需要预隐藏。
            internal string OthersAppearAnimation = "Assemble";
            // ===== v2.50.8 堆叠运镜（用户口径「轨道 5 个以上时向上或下，加一个运镜用玩家视角上/下 1 格」）=====
            // 密段里最挤处叠了 ≥ StackMinTracks 条轨道、且轨道穿段走向偏竖直（|Δy| ≥ StackMinTravelTiles 格）
            // 时：进段前插 MoveCamera(relativeTo=Player, position=[0,±StackCameraTiles])，镜头 = 球 + 上/下 1 格
            // 持续跟随；出段时回 [0,0]（球回画面中心）。
            internal bool StackCamera = true;
            internal int StackMinTracks = 5;
            internal float StackCameraTiles = 1f;
            internal float StackMinTravelTiles = 0.8f;
            // ===== v2.50.11 整块淡出（用户口径「要淡出就要淡 15 格，不要一段一段的」）=====
            // 相邻密段间隙 ≤ MergeGap 格就并进同一块；不足 ChunkTiles 格的块向后补齐。
            // 块内不再按带事件的格子断开（隐藏只影响轨道外观，格子上的事件照常触发）。
            internal int ChunkTiles = 15;
            internal int MergeGap = 6;
            // ===== v2.50.23 角度密度检测（用户口径「密度检测你用角度检测来推算出密不密，>=50 的密度就要淡出淡入」）=====
            // 密度 = 滑动 AngleWindow 格窗口内的平均每格转角（°/格）。>= AngleDensity 判为密格，
            // 连续 >= AngleWindow 格构成一段；密度越高淡出越快（0.5~3 格）、提前越多。
            // 几何拥挤度不再参与「判不判密」，但仍用于堆叠运镜的「叠了几条」统计。
            internal float AngleDensity = 50f;
            internal int AngleWindow = 8;
            internal float AngleDensityCap = 120f;
            // ===== v2.50.24 全谱通用淡出淡入（用户口径「不管是什么谱子，除了雪花和自己另外三球设置的
            // 淡出淡入，其他都设置 10 拍后淡出，淡入也一样，三球自己设置的淡入改为 5~7」）=====
            // 覆盖范围 = 全谱（除雪花段、作者真实动画段），不再只限密区。
            // v2.50.78：出现 / 消失的「朝前几格 / 走过几格」**全谱统一**（用户口径「不要一下子显示
            // 那么多，哪怕是聚拢也不行」）—— 所有段（含密格段的聚拢 / 淡入档）都读这一组值。
            // 单位是**拍**，由换算管线把「格」乘 convRate 折出来（成品里 1 格 = rate 拍，2→3 = 2/3）。
            internal float AheadBeats = 2.667f;
            internal float BehindBeats = 1.333f;
            // ===== v2.50.80 短段直接显示 + 淡出按密度 =====
            // 用户口径（2026-10-09）：「在短距离（15格以内）里的轨道可以直接显示，不用动画，但是要看
            // 密度怎么样，密度高淡出就快」。追问「15 格量的是什么」→ 用户选「**轨道路径的段长**」。
            // 短段（本段格数 ≤ ShortSegTiles）不再走「球到前 AheadBeats 出现」——因为一段 3 格的短段，
            // 它那 3 格会在同一个 4 格窗口里全部淡入完 ⇒ 整段提前亮（「太提前显示」的第二个来源）。
            // 改成提前量只留 DirectShowBeats（默认 3 格 = 2 拍，v2.50.84 由 1 格抬上来），到点瞬间亮起 = 「直接显示，不用动画」。
            internal bool ShortSegDirectShow = true;
            internal int ShortSegTiles = 15;
            // v2.50.84：短段这条「球前方的亮起线」由 1 格推到 3 格（用户「再早一点」，两块都提前）。
            // 3 格 × rate(2/3) = 2 拍；仍是「直接显示」口径（不做聚拢、不加长淡入），只是不再贴着球亮。
            internal float DirectShowBeats = 2f;
            // 消失时长是否按「段内密度峰值」插值（密度高 → 拍数小 → 淡出快），范围 = BeatsMin~BeatsMax
            // （= TrackAnimTilesMin/Max 格 × rate）。关掉 = 全谱统一 BehindBeats（v2.50.78 口径）。
            internal bool FadeOutByDensity = true;
            // ===== v2.50.81 长段出现提前量「按速度取 5~10 拍」=====
            // 用户口径（2026-10-17）：「三球的重叠检测要看什么时候轨道加载来适当显示，然后显示要
            // 5 拍到 10 拍，主要是要看速度」。三点确认：①5~10 拍 = **提前多少拍开始出现**；
            // ②**越快取越多拍**；③只套长段（短段仍直接显示）。
            // 速度 = 段首格的**生效 BPM**（作者 SetSpeed + 换算插入的 multiplier 逐格递推），
            // 以全谱 **p10~p90 分位**为映射端点（绝对阈值会被换算的 multiplier 连锁放大撑爆）。
            // v2.50.82：默认由 5~10 拍整体提前到 10~20 拍（用户「再提前一些」）；折格 15~30 格。
            // v2.50.84：再由 10~20 抬到 16~32 拍（用户「再早一点」，两块都提前）；折格 24~48 格。
            internal bool LongSegAheadBySpeed = true;
            internal float LongAheadBeatsMin = 16f;
            internal float LongAheadBeatsMax = 32f;
            // 换算倍率（from/to，2→3 = 2/3）：成品里 1 格 = rate 拍。报告里把拍数折回「格」用。
            internal double ConvRate = 2.0 / 3.0;
            // ===== v2.50.72 判密漏检根因修复（用户口径「轨道都挤在一起」「加强重叠段淡出」）=====
            // 换算把 angleData 整体 ×rate（2→3 球 rate = 2/3），**角度密度随之 ×rate**；
            // 但判密阈值 AngleDensity 是绝对值、没跟着缩放 ⇒ 换算件的密格检测系统性漏掉约 1/3。
            // 实测 oyasmy 2→3：原版密度均值 86.7°/格、换算后 57.1°/格（比值 0.659 ≈ 2/3）；
            // 阈值 50 时换算件只有 729/1095 格判为密格，而按 50×2/3 = 33.3 判是 1078/1095 ——
            // 与**原版**的 1078/1095 完全一致。BeatsMin / BeatsMax 早就乘了 convRate，唯独这里漏了。
            // 关掉 = 退回旧的「阈值就是绝对值」口径。
            internal bool RateScaleAngleDensity = true;
            // 真重合（非相邻两格中心距 < OverlapRadius）也直接判密格 —— 用户口径「有轨道重合了就不可以」。
            // v2.50.23 改成纯角度口径后，角度够不上阈值、但几何上已经叠在一起的段不会淡出；
            // 而换算会整体放大重叠（oyasmy 2→3：近距重叠对 1149 → 1946、完全重合格 39 → 132），
            // 这些段就漏在外面 = 用户看到的「那么多轨道挤在一起」。
            internal bool OverlapCountsAsDense = true;
            // ===== v2.50.73 聚合（聚拢）只在真重合时用（用户口径「这个要适当，有淡出的话就不必要聚拢了，
            // 如果重叠才聚拢」）=====
            // 承接 v2.50.30 用户口径「这些地方不用轨道聚合动画，只要淡出淡入就行，因为它不是很密」——
            // 密格段的**出现动画**原本一律用 Assemble（编辑器「分散·近」，格子从散点聚回原位 = 用户说的
            // 「聚拢」）。但 v2.50.72 把判密口径扩到「角度密度 ≥ 阈值（随倍率缩放）**或** 真重合」后，
            // 大量**纯角度密度高、几何上并不重叠**的段也被塞进聚合 ⇒ 用户看到不重叠的地方也在聚拢。
            // v2.50.74：判定是**逐格**的（不是段级）—— 只有该格自身「真重合」才进聚合格；
            // 段内含一个重合格并不会把整段拉成聚合（那正是 v2.50.73 在换算件上退化成
            //「全谱 84~88% 聚合、淡入只剩 2~12%」的原因，用户报「怎么没有淡入了」）。
            // 打开 = 密格只有自身真重合（非相邻中心距 < OverlapRadius）才用聚合，
            // 不重合的密格改用 Fade 淡入（淡出照旧按密度自适应），与「其它段」一致。
            // 关掉 = 退回 v2.50.72 口径（凡判密段都聚合）。
            internal bool AssembleOnlyWhenOverlap = true;
            // ===== v2.50.76 密集处出现动画可选（用户口径「三球在轨道密集的地方可以选择用聚拢」）=====
            // 密格（真重合）的出现动画：Assemble（分散·近，默认）/ Assemble_Far（分散·远）/ Fade（淡入）。
            // 选 Fade 时密集处完全不用聚拢（与不重合的密格统一走淡入淡出），预隐藏照 Fade 分支自动加。
            internal string DenseAppearAnimation = "Assemble";

            // v2.50.72：密区规整化（RegionRegularizer）与淡出编舞共用同一份判段选项，但两者的
            // 副作用完全不同 —— 规整化会**重铺几何**（动作者轨形），淡出只改外观。判密口径的修复
            // 只该作用于淡出，所以给规整化传一份「关掉新口径」的副本。
            internal Options Clone()
            {
                return (Options)MemberwiseClone();
            }
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal string Json;
            internal bool Changed;
            internal int Runs;        // 插入了几个密区
            internal int Floors;      // 覆盖了多少格
            internal int SkippedAuthor;  // 因作者 AnimateTrack 落在段内而放弃的段数
        }

        // 一段连续的密区（闭区间）+ 该段的密度峰值（含重合加成）。
        internal struct DenseRun
        {
            internal int Start;
            internal int End;
            internal int Peak;    // 段内最大拥挤度（几何口径，只供堆叠运镜等旧逻辑引用）
            // v2.50.23：段内最大「角度密度」（滑窗平均每格转角，°/格）—— 淡出时长 / 提前量都按它插值。
            internal float PeakDensity;
            internal bool Overlap; // 段内是否出现真重合
            // v2.50.8 堆叠运镜用：段内「真重合邻居数」的峰值（= 在最挤的那一格，有多少条轨道
            // 叠在它 0.9 格以内 —— 用户口径「轨道 5 个以上」），以及轨道穿过本段的净走向
            // （段末 y − 段首 y，格；|Δy| 够大 = 轨道在向上 / 向下穿）。
            internal int Stack;
            internal float TravelDy;
        }

        // v2.50.11 整块合并：相邻密段间隙 ≤ MergeGap 并成一块，不足 ChunkTiles 的向后补齐
        //（不越过下一块开头 / 谱尾）。v2.50.18 起抽成静态帮手 —— 密区规整化（RegionRegularizer）
        // 要对**同一批块**做几何重铺，两边必须用同一套块定义。
        internal static List<DenseRun> MergeIntoChunks(List<DenseRun> runs, Options options, int n)
        {
            List<DenseRun> chunks = new List<DenseRun>();
            if (runs == null || runs.Count == 0)
            {
                return chunks;
            }

            int chunkTiles = Math.Max(4, options.ChunkTiles);
            DenseRun cur = runs[0];
            for (int r = 1; r < runs.Count; r++)
            {
                int gap = runs[r].Start - cur.End - 1;
                if (gap <= Math.Max(0, options.MergeGap))
                {
                    cur.End = runs[r].End;
                    cur.Peak = Math.Max(cur.Peak, runs[r].Peak);
                    if (runs[r].PeakDensity > cur.PeakDensity)
                    {
                        cur.PeakDensity = runs[r].PeakDensity;
                    }

                    cur.Overlap = cur.Overlap || runs[r].Overlap;
                    cur.Stack = Math.Max(cur.Stack, runs[r].Stack);
                    if (Math.Abs(runs[r].TravelDy) > Math.Abs(cur.TravelDy))
                    {
                        cur.TravelDy = runs[r].TravelDy;
                    }
                }
                else
                {
                    chunks.Add(cur);
                    cur = runs[r];
                }
            }

            chunks.Add(cur);
            for (int c = 0; c < chunks.Count; c++)
            {
                DenseRun chunk = chunks[c];
                if (chunk.End - chunk.Start + 1 < chunkTiles)
                {
                    int wantEnd = chunk.Start + chunkTiles - 1;
                    int limit = c + 1 < chunks.Count ? chunks[c + 1].Start - 1 : n - 1;
                    chunk.End = Math.Min(wantEnd, Math.Max(limit, chunk.End));
                }

                chunks[c] = chunk;
            }

            return chunks;
        }

        // v2.50.74：逐格近距 / 真重合统计（纯几何，零 Unity 依赖）—— 从 FindDenseRuns 抽出来，
        // 让「聚合门控」（Run 里的格级判定）与「判密」（FindDenseRuns）共用**同一份**判据，
        // 避免两处各算一遍导致判据漂移。
        //   crowd           = 近距邻居数（真重合按 ×2 计入，封顶 CrowdCap）
        //   overlap         = 该格是否有真重合（非相邻中心距 < OverlapRadius）
        //   overlapNeighbors= 原始真重合邻居数（不含 ×2 加权，用户口径「轨道 5 个以上」数的就是它）
        internal static void ComputeProximity(double[] xs, double[] ys, Options options,
            out int[] crowd, out bool[] overlap, out int[] overlapNeighbors)
        {
            int n = xs == null ? 0 : xs.Length;
            crowd = new int[n];
            overlap = new bool[n];
            overlapNeighbors = new int[n];
            if (n < 2)
            {
                return;
            }

            if (options == null)
            {
                options = new Options();
            }

            double radius = options.Radius > 0.05f ? options.Radius : 1.25f;
            double overlapRadius = options.OverlapRadius > 0.05f ? options.OverlapRadius : 0.9f;
            int skip = Math.Max(1, options.Skip);

            // 网格单元边长 = 判定半径：两点距离 < 半径 ⇒ 单元索引最多差 1，扫 3×3 就够。
            Dictionary<long, List<int>> grid = new Dictionary<long, List<int>>();
            for (int i = 0; i < n; i++)
            {
                long key = CellKey(xs[i], ys[i], radius);
                List<int> bucket;
                if (!grid.TryGetValue(key, out bucket))
                {
                    bucket = new List<int>();
                    grid[key] = bucket;
                }

                bucket.Add(i);
            }

            double r2 = radius * radius;
            double or2 = overlapRadius * overlapRadius;
            for (int i = 0; i < n; i++)
            {
                int cx = (int)Math.Floor(xs[i] / radius);
                int cy = (int)Math.Floor(ys[i] / radius);
                int count = 0;
                int overlaps = 0;
                for (int ax = -1; ax <= 1; ax++)
                {
                    for (int ay = -1; ay <= 1; ay++)
                    {
                        List<int> bucket;
                        if (!grid.TryGetValue(CellKey(cx + ax, cy + ay), out bucket))
                        {
                            continue;
                        }

                        for (int b = 0; b < bucket.Count; b++)
                        {
                            int j = bucket[b];
                            if (Math.Abs(i - j) <= skip)
                            {
                                continue;
                            }

                            double dx = xs[i] - xs[j];
                            double dy = ys[i] - ys[j];
                            double d2 = dx * dx + dy * dy;
                            if (d2 < or2)
                            {
                                // 真重合：轨道叠在一起（用户口径「有轨道重合了就不可以」）。
                                // 权重 ×2 计入拥挤度 —— 重合比「靠近」严重，让密度自然分级。
                                overlaps++;
                                count += 2;
                            }
                            else if (d2 < r2)
                            {
                                count++;
                            }
                        }
                    }
                }

                crowd[i] = Math.Min(count, CrowdCap);
                overlap[i] = overlaps > 0;
                overlapNeighbors[i] = overlaps;
            }
        }

        // 纯几何：找出所有「密区」。零 Unity 依赖，可离线对拍。
        // protectedFloors（v2.50.5 引入）：带事件格子在段内断开。**v2.50.12 起调用方不再传**——
        // 隐藏只影响轨道外观（v2.50.7/v2.50.11 实锤），且 Plum - Nightingale 的 1229 个作者 MoveTrack
        // 把 58% 的格划成保护区，密段碎到全军覆没。参数保留只为兼容，等价于传 null。
        internal static List<DenseRun> FindDenseRuns(float[] angles, Options options, HashSet<int> protectedFloors = null)
        {
            List<DenseRun> runs = new List<DenseRun>();
            int n = angles == null ? 0 : angles.Length;
            if (n < 8)
            {
                return runs;
            }

            if (options == null)
            {
                options = new Options();
            }

            double[] xs;
            double[] ys;
            LevelUntangler.ComputeTiles(angles, out xs, out ys);

            int minRun = Math.Max(1, options.MinRun);

            int[] crowd;
            bool[] overlap;
            int[] overlapNeighbors;
            ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors);

            // ===== v2.50.23 角度密度（用户口径「密度检测你用角度检测来推算出密不密，>=50 的密度就要淡出淡入」）=====
            // 每格转角（带符号最短差；midspin 沿用上一格方向），滑动 AngleWindow 格窗口（居中）取平均。
            // 直道 ≈ 0°/格、正常段 29~49、缠绕团 40~58（CI-X 实测标定）。几何拥挤度不再参与判密，
            // 只保留给堆叠运镜的「叠了几条」统计（run.Stack）。
            // v2.50.24：计算抽到 ComputeAngleDensity（全谱通用淡出淡入也用同一套密度数字插值淡入提前量）。
            // v2.50.72：阈值改为「按换算倍率缩放」后再比（见 RateScaleAngleDensity 注释）。
            float angleThreshold = AngleThreshold(options);
            float[] density = ComputeAngleDensity(angles, options);

            int start = -1;
            // 子段累积（按保护格切开后）：segStart < 0 = 没有开着的子段。
            int segStart = -1;
            int segPeak = 0;
            float segPeakDensity = 0f;
            bool segOverlap = false;
            int segStack = 0;
            void CloseSegment(int endExclusive)
            {
                if (segStart < 0)
                {
                    return;
                }

                int segEnd = endExclusive - 1;
                // 角度口径的段长门槛：角度指标本身带窗口平滑，段长要求夹到窗口宽
                //（MinRun=24 的旧双档口径属于几何拥挤度，这里不再适用）。
                int required = Math.Max(4, Math.Min(minRun, Math.Max(4, options.AngleWindow)));
                if (segEnd - segStart + 1 >= required)
                {
                    DenseRun run = new DenseRun();
                    run.Start = segStart;
                    run.End = segEnd;
                    run.Peak = segPeak;
                    run.PeakDensity = segPeakDensity;
                    run.Overlap = segOverlap;
                    // v2.50.8：段内最挤处的「真重合邻居数」峰值 + 轨道穿段净走向（段末 y − 段首 y）。
                    run.Stack = segStack;
                    run.TravelDy = (float)(ys[Math.Min(segEnd, n - 1)] - ys[segStart]);
                    runs.Add(run);
                }

                segStart = -1;
                segPeak = 0;
                segPeakDensity = 0f;
                segStack = 0;
            }

            for (int i = 0; i <= n; i++)
            {
                // v2.50.23：角度密度判密（用户口径 >= 50°/格；v2.50.72 起阈值随换算倍率缩放）。
                // v2.50.72：**真重合也直接判密** —— 「有轨道重合了就不可以」。换算会整体放大重叠
                //（oyasmy 2→3：近距重叠对 1149→1946），靠角度够不上阈值的叠团必须靠这条兜住。
                bool isDense = i < n && (density[i] >= angleThreshold
                    || (options.OverlapCountsAsDense && overlap[i]));
                if (isDense)
                {
                    if (start < 0)
                    {
                        start = i;
                    }

                    // 子段：保护格不许进段（会被淡出藏掉），在此断开。
                    bool isProtected = protectedFloors != null && protectedFloors.Contains(i);
                    if (isProtected)
                    {
                        CloseSegment(i);
                        continue;
                    }

                    if (segStart < 0)
                    {
                        segStart = i;
                        segPeak = 0;
                        segPeakDensity = 0f;
                        segOverlap = false;
                        segStack = 0;
                    }

                    if (density[i] > segPeakDensity)
                    {
                        segPeakDensity = density[i];
                    }

                    segPeak = Math.Max(segPeak, crowd[i]);
                    if (overlap[i])
                    {
                        segOverlap = true;
                        // 原始重合邻居数（不含 ×2 加权）：用户口径「轨道 5 个以上」数的就是它。
                        segStack = Math.Max(segStack, overlapNeighbors[i]);
                    }

                    continue;
                }

                if (start >= 0)
                {
                    CloseSegment(i);
                    start = -1;
                }
            }

            return runs;
        }

        // v2.50.72：判密阈值的实际取值 —— 基础值（Settings.TrackAnimAngleDensity）按换算倍率缩放。
        // 依据：换算把 angleData 整体 ×rate，角度密度就是 ×rate；而 BeatsMin/BeatsMax 早就乘了
        // convRate，角度阈值漏了这一步 ⇒ 换算件的密格检测系统性漏掉约 1/3（oyasmy 2→3 实测：
        // 阈值 50 → 729/1095 密格；阈值 50×2/3 → 1078/1095，与原版的 1078/1095 完全一致）。
        internal static float AngleThreshold(Options options)
        {
            return ScaleByRate(options.AngleDensity > 1f ? options.AngleDensity : 50f, options);
        }

        // 密度插值上限（≥ 此值按最密档处理）—— 同样随倍率缩放，否则折算后最密档永远到不了。
        internal static float AngleCapThreshold(Options options)
        {
            float lo = options.AngleDensity > 1f ? options.AngleDensity : 50f;
            float hi = options.AngleDensityCap > lo ? options.AngleDensityCap : lo * 2f;
            return ScaleByRate(hi, options);
        }

        private static float ScaleByRate(float value, Options options)
        {
            if (options.RateScaleAngleDensity)
            {
                double rate = options.ConvRate > 0.01 && options.ConvRate < 100.0 ? options.ConvRate : 1.0;
                value = (float)(value * rate);
            }

            return value > 1f ? value : 1f;
        }

        // 角度密度 → [0,1]（阈值 AngleThreshold、上限 AngleCapThreshold）。密度越高 → 越接近 1。
        internal static float DensityFraction(float density, Options options)
        {
            float loD = AngleThreshold(options);
            float hiD = AngleCapThreshold(options);
            return Mathf01((density - loD) / (hiD - loD));
        }

        // 密度峰值 → 拍数：密度越低 → BeatsMax（最长档，3 格）、越密越快，最密 → BeatsMin（0.5 格）。
        // v2.50.23 用户口径「淡出的格子时间就 0.5~3」+「密度越高提前越高」。
        // v2.50.78 曾让淡出淡入主链路不再按密度插值；**v2.50.80 又按用户口径加回来了** ——
        // 现在除堆叠运镜（段的镜头时长）与段尾恢复外，段内**消失时长**也走它（「密度高淡出就快」）。
        internal static float BeatsForDensity(float density, Options options)
        {
            float lo = options.BeatsMin > 0.05f ? options.BeatsMin : 0.5f;
            float hi = options.BeatsMax > lo ? options.BeatsMax : lo + 0.1f;
            float t = DensityFraction(density, options);
            return hi - t * (hi - lo);
        }

        // v2.50.78：把「拍」折回「格」（成品里 1 格 = convRate 拍），只给报告文案用。
        private static float TilesOfBeats(float beats, Options options)
        {
            double rate = options.ConvRate;
            if (rate < 0.0001)
            {
                rate = 1.0;
            }

            return (float)(beats / rate);
        }

        // ===== v2.50.81 长段出现提前量「按速度取 5~10 拍」 =====
        // 一条 SetSpeed 的轻量快照（只留递推要用的三项）。
        private sealed class SpeedMark
        {
            internal double AngleOffset;
            internal bool IsMultiplier;
            internal double Value;
        }

        // 逐格生效 BPM（含作者 SetSpeed 与换算插入的 multiplier，按 angleOffset 排序递推；
        // 语义与 BeatLockRetile 的普查一致：floor f 的变速影响 f 及之后的格）。
        // 同时取全谱 p10 / p90 作为「速度 → 拍数」的映射端点 —— 绝对阈值不可用：
        // 换算的 multiplier 会连锁放大 BPM（Nightingale 换算件中位 480、p90 960）。
        private static void ComputeSpeedRange(Dictionary<int, List<SpeedMark>> marks, float baseBpm, int n,
            out float[] bpmAt, out float lo, out float hi)
        {
            bpmAt = new float[Math.Max(0, n)];
            double cur = baseBpm > 1f ? baseBpm : 120.0;
            for (int f = 0; f < n; f++)
            {
                if (marks != null && marks.TryGetValue(f, out List<SpeedMark> list) && list != null && list.Count > 0)
                {
                    list.Sort((a, b) => a.AngleOffset.CompareTo(b.AngleOffset));
                    for (int k = 0; k < list.Count; k++)
                    {
                        SpeedMark mark = list[k];
                        cur = mark.IsMultiplier ? cur * mark.Value : mark.Value;
                        if (cur < 1.0)
                        {
                            cur = 1.0;   // 防御：0 / 负数 multiplier 会让 BPM 变成 0 或负
                        }
                        else if (cur > 100000.0)
                        {
                            cur = 100000.0;
                        }
                    }
                }

                bpmAt[f] = (float)cur;
            }

            if (bpmAt.Length == 0)
            {
                lo = 120f;
                hi = 120f;
                return;
            }

            float[] sorted = (float[])bpmAt.Clone();
            Array.Sort(sorted);
            lo = PercentileOf(sorted, 0.10f);
            hi = PercentileOf(sorted, 0.90f);
        }

        private static float PercentileOf(float[] sorted, float q)
        {
            if (sorted == null || sorted.Length == 0)
            {
                return 0f;
            }

            int idx = (int)Math.Round((sorted.Length - 1) * q);
            if (idx < 0)
            {
                idx = 0;
            }
            else if (idx >= sorted.Length)
            {
                idx = sorted.Length - 1;
            }

            return sorted[idx];
        }

        // 生效 BPM → 出现提前量（拍）。慢端 = LongAheadBeatsMin，快端 = LongAheadBeatsMax；
        // 匀速谱（p10 ≈ p90）取两者中值，避免除零后整谱被推到某一端。
        internal static float AheadBeatsForSpeed(float bpm, float lo, float hi, Options options)
        {
            float a = options.LongAheadBeatsMin > 0.1f ? options.LongAheadBeatsMin : 5f;
            float b = options.LongAheadBeatsMax > a ? options.LongAheadBeatsMax : a + 0.1f;
            if (hi <= lo * 1.02f)
            {
                return (a + b) * 0.5f;
            }

            float t = (bpm - lo) / (hi - lo);
            if (t < 0f)
            {
                t = 0f;
            }
            else if (t > 1f)
            {
                t = 1f;
            }

            return a + t * (b - a);
        }

        // v2.50.24：把 v2.50.23 的滑动窗口角度密度计算抽出来，FindDenseRuns（堆叠运镜判段）
        // 和全谱通用淡出淡入（每段取峰值密度插值淡入提前量）共用同一套数字。
        internal static float[] ComputeAngleDensity(float[] angles, Options options)
        {
            int n = angles == null ? 0 : angles.Length;
            float[] empty = new float[Math.Max(0, n)];
            if (n == 0)
            {
                return empty;
            }

            int win = Math.Max(4, options.AngleWindow);
            float[] turns = new float[n];
            float prevDir = 0f;
            for (int i = 1; i < n; i++)
            {
                float a = angles[i] >= 998.5f ? prevDir : angles[i];
                float t = ((a - prevDir + 180f) % 360f + 360f) % 360f - 180f;
                turns[i] = Math.Abs(t);
                prevDir = a;
            }

            float[] density = new float[n];
            for (int i = 0; i < n; i++)
            {
                int dLo = Math.Max(1, i - win / 2);
                int dHi = Math.Min(n - 1, i + win / 2);
                double sum = 0;
                for (int j = dLo; j <= dHi; j++)
                {
                    sum += turns[j];
                }

                density[i] = (float)(sum / Math.Max(1, dHi - dLo + 1));
            }

            return density;
        }

        private static float Mathf01(float v)
        {
            return v < 0f ? 0f : (v > 1f ? 1f : v);
        }

        // 把密区变成 AnimateTrack 事件写进关卡。与其它模块一样：改的是内存里的 levelEvents，
        // 调用方随后 EncodeLevelData 落盘。
        // snowflakes（v2.50.9）：雪花段（规律图形 + 节奏均匀）内模组不插手 —— 不插淡出、不插堆叠运镜。
        internal static Result Run(object levelData, Options options, List<SnowflakeDetector.Range> snowflakes = null)
        {
            Result result = new Result();
            if (options == null)
            {
                options = new Options();
            }

            if (!options.Enabled)
            {
                result.Ok = true;
                result.Message = "轨道出现/消失事件已关闭。";
                return result;
            }

            if (levelData == null)
            {
                result.Ok = true;
                result.Message = "当前没有可读取的关卡数据，跳过轨道出现/消失事件。";
                return result;
            }

            string legacyNote;
            List<float> angleList = GameBindings.EnsureAngleData(levelData, out legacyNote);
            if (angleList == null || angleList.Count < 8)
            {
                result.Ok = false;
                result.Message = "读不到角度数据，无法判断轨道密度。";
                return result;
            }

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                result.Ok = false;
                result.Message = "无法读取关卡事件列表。";
                return result;
            }

            // 收集作者的 AnimateTrack（floor 升序）。v2.50.3 起不再整张跳过 ——
            // 作者事件落在段内才让段，其余段照插；出区时恢复进入前的作者状态。
            // v2.50.12：只有**真动画**（trackAnimation / trackDisappearAnimation 非 None）才让块 ——
            //   Plum - Nightingale 实测作者在 773 / 1100 / 1517 写的是 None/None + beatsAhead/Behind 的
            //   「状态复位」事件（什么动画都不放），却把 1512–1721 的 210 格大缠绕团整块判给了作者，
            //   一格淡出都没插。复位事件不管理轨道外观，块内遇到它照插不误；出块恢复逻辑仍看全部事件。
            List<int> authorFloors = new List<int>();
            List<int> authorManagedFloors = new List<int>();
            List<string> authorAppear = new List<string>();
            List<string> authorDisappear = new List<string>();
            List<object> authorRaw = new List<object>();
            // v2.50.81：顺路收集 SetSpeed —— 长段的出现提前量要按「该段生效 BPM」在 5~10 拍之间取。
            Dictionary<int, List<SpeedMark>> speedMarks = new Dictionary<int, List<SpeedMark>>();
            foreach (object action in events)
            {
                string eventType = GameBindings.GetActionEventType(action);
                if (eventType == "SetSpeed")
                {
                    int speedFloor = GameBindings.GetActionFloor(action);
                    if (speedFloor >= 0)
                    {
                        // 与 BeatLockRetile 的普查口径一致：Multiplier 型乘、Bpm 型绝对赋值；
                        // 同格多条按 angleOffset 排序（游戏 ApplyEventsToFloors 的顺序）。
                        string speedType = (GameBindings.GetActionValue(action, "speedType") ?? "").ToString() ?? "";
                        bool isMultiplier = speedType.IndexOf("multiplier", StringComparison.OrdinalIgnoreCase) >= 0;
                        double speedValue = isMultiplier
                            ? GameBindings.GetActionDouble(action, "bpmMultiplier", 1.0)
                            : GameBindings.GetActionDouble(action, "beatsPerMinute", 120.0);
                        if (!speedMarks.TryGetValue(speedFloor, out List<SpeedMark> speedList))
                        {
                            speedList = new List<SpeedMark>();
                            speedMarks[speedFloor] = speedList;
                        }

                        speedList.Add(new SpeedMark
                        {
                            AngleOffset = GameBindings.GetActionDouble(action, "angleOffset", 0.0),
                            IsMultiplier = isMultiplier,
                            Value = speedValue,
                        });
                    }

                    continue;
                }

                if (eventType == AnimateEvent)
                {
                    int floor = GameBindings.GetActionFloor(action);
                    authorFloors.Add(floor);
                    object appear = GameBindings.GetActionValue(action, "trackAnimation");
                    object disappear = GameBindings.GetActionValue(action, "trackDisappearAnimation");
                    string appearName = appear == null ? "None" : appear.ToString();
                    string disappearName = disappear == null ? "None" : disappear.ToString();
                    authorAppear.Add(appearName);
                    authorDisappear.Add(disappearName);
                    authorRaw.Add(action);
                    if (appearName != "None" || disappearName != "None")
                    {
                        authorManagedFloors.Add(floor);
                    }
                }
            }

            int n = angleList.Count;
            float[] angles = angleList.ToArray();
            // v2.50.81：逐格生效 BPM + 全谱 p10/p90（长段出现提前量的速度坐标）。
            float[] speedBpm;
            float speedLo;
            float speedHi;
            ComputeSpeedRange(speedMarks, GameBindings.GetSongBpm(levelData), n,
                out speedBpm, out speedLo, out speedHi);

            // v2.50.12：**不再按事件格切密段**。两个实锤废掉了 v2.50.5 的白名单保护：
            //   1) v2.50.7 反编译 + v2.50.11 实测：隐藏轨道**只影响外观**，格子上的事件照常触发
            //      （模组自己的整块预隐藏 MoveTrack opacity:0 就罩着带事件的格子，用户看后没意见）；
            //   2) Plum - Nightingale 实测：作者自带 1229 个 MoveTrack（1874 格里 1085 格被划成保护格），
            //      密段被切碎后全军覆没——609 格缠绕团只存活 101 格、4 段，截图花团（1231–1261）完全没淡出。
            //   保护当初防的「事件被藏废掉」并不存在，切碎反而把功能废掉（与 v2.50.5 当初废掉全保护是同一类错）。
            // v2.50.24：FindDenseRuns 只剩堆叠运镜在用（判「哪些段摆镜头」）；
            // 淡出淡入本身改走全谱通用编舞（见下方分段循环），没有密区也要插。
            List<DenseRun> runs = FindDenseRuns(angles, options);

            List<object> created = new List<object>();
            int covered = 0;
            int skippedAuthor = 0;
            int snowflakeTiles = 0;
            int hiddenRuns = 0;
            int hideCountFailed = 0;
            int stackCameras = 0;
            int stackCameraFailed = 0;
            float aheadUsedMin = float.MaxValue;
            float aheadUsedMax = float.MinValue;
            // v2.50.33 两档统计：密格段（重复轨道提示）命中段数。
            int denseSegments = 0;
            // v2.50.74：其中真正用聚合（聚拢）出现的段数（= 真重合的格）。
            int assembleSegments = 0;
            // v2.50.74：密格但不重合、出现改走 Fade 淡入的段数。
            int denseFadeSegments = 0;
            // v2.50.35 密格段恢复密度淡出（0.5~3 拍按密度自适应）的实测范围。
            float behindUsedMin = float.MaxValue;
            float behindUsedMax = float.MinValue;
            // v2.50.80：短段「直接显示」命中统计（段数 / 覆盖格数）与长段段数。
            int shortSegRuns = 0;
            int shortSegTiles = 0;
            int longSegRuns = 0;
            // v2.50.81：长段「按速度取 5~10 拍」的实测范围（拍）与参与的生效 BPM 范围，只给报告用。
            float longAheadMin = float.MaxValue;
            float longAheadMax = float.MinValue;
            float longBpmMin = float.MaxValue;
            float longBpmMax = float.MinValue;

            // ===== v2.50.24 全谱通用淡出淡入 =====
            // 用户口径（原话「不管是什么谱子，除了雪花和自己另外三球设置的淡出淡入，其他都设置
            // 10 拍后淡出，淡入也一样，三球自己设置的淡入改为 5~7」）：
            //   - 覆盖 = **全谱**，不再只限密区 —— v2.50.23 的「角度密度 ≥50°/格」判据会把
            //     「长弯道 + 零星交叉」的段漏掉（用户截图报的正是这种：整体平缓、局部交叉）。
            //   - 排除区（保持作者原样，模组不插手）：①雪花段；②作者 AnimateTrack 事件格本身；
            //     ③作者**真动画**的治理区间 [事件格, 下一个作者 AnimateTrack 事件格)
            //     （AnimateTrack 是状态型事件，真动画一直管到下一个作者事件为止）。
            //   - 每个非排除段：段首插「Fade 出现 + Fade 消失」（淡入提前 = 段内峰值密度插值 5~7 拍、
            //     淡出滞后 = 固定 10 拍）+ MoveTrack 整段预隐藏（提前 ahead+3 拍）；
            //     段尾（= 排除区开头）恢复作者状态，让雪花段 / 作者段接得上原有演出。
            //   - v2.50.33 两档（用户编辑器截图口径「把重复轨道提示的这些靠近聚拢改成 聚合/3拍」）：
            //     密格段（重复轨道提示命中）= 聚合 Assemble·动画节奏拍 3（不预隐藏）；
            //     其它段 = Fade 淡入 5~7 拍 + 球过后 3 拍淡出（v2.50.30 起 OthersAppear=Fade）。
            //     v2.50.35 把密格段消失改回 Fade（按密度 0.5~3 拍淡出）—— 33 的「消失关闭」让轨道
            //     走过不淡出、堆成画面上的白团（用户实拍口径「这些要淡出的要淡出」）。
            float[] density = ComputeAngleDensity(angles, options);
            bool[] excluded = new bool[n];
            List<int> authorSorted = new List<int>(authorFloors);
            authorSorted.Sort();
            HashSet<int> authorFloorSet = new HashSet<int>(authorSorted);
            Dictionary<int, int> authorIndexByFloor = new Dictionary<int, int>();
            for (int a = 0; a < authorFloors.Count; a++)
            {
                // 同一格有多个作者事件时取最后一个（后写的覆盖先写的）。
                authorIndexByFloor[authorFloors[a]] = a;
                excluded[authorFloors[a]] = true;
                skippedAuthor++;
            }

            foreach (int f in authorManagedFloors)
            {
                // 真动画治理区间：到下一个作者 AnimateTrack 事件（含 None/None 复位）为止。
                int next = n;
                int lo = 0;
                int hi = authorSorted.Count - 1;
                while (lo <= hi)
                {
                    int mid = (lo + hi) / 2;
                    if (authorSorted[mid] > f)
                    {
                        next = authorSorted[mid];
                        hi = mid - 1;
                    }
                    else
                    {
                        lo = mid + 1;
                    }
                }

                for (int t = f; t < next; t++)
                {
                    excluded[t] = true;
                }
            }

            if (snowflakes != null)
            {
                foreach (SnowflakeDetector.Range range in snowflakes)
                {
                    int from = Math.Max(0, range.Start);
                    int to = Math.Min(n - 1, range.End);
                    for (int t = from; t <= to; t++)
                    {
                        excluded[t] = true;
                    }

                    if (to >= from)
                    {
                        snowflakeTiles += to - from + 1;
                    }
                }
            }

            // 堆叠运镜：仍按密段逐段判定（段内最挤处的重合条数 + 穿段走向）。
            // v2.50.14：进段事件的提前量受「上一段的回中事件位置」约束 —— 上一段的 camOut 在
            // run.End+1、本段 camIn 提前 camBeats+1 拍触发，两段挨得近时 camIn 会**越过** camOut
            // 先触发：镜头先被拽向本段方向、下一格又被 camOut 拉回 0（实测 Nightingale floor
            // 324 [0,-1] 与 325 [0,0] 背靠背），正是「疑惑闪一下」的竖直版。提前拍数 ≤ 与上一
            // camOut 的格距，挤的时候就少提前、缓动照旧。
            // ===== v2.50.23「视角一直甩」根因修复（CETX-X 取证：16 对堆叠运镜里 9 对段内有作者
            // MoveCamera——堆叠把镜头摆到玩家视角上/下，作者取景又把它拽走，来回抢 = 甩；
            // 另有寿命 1/6/9 格的短命对、746/760 背靠背连锁）=====
            // 门控：作者运镜落在 [段起-6, 回中+6] → 让位；寿命 < 10 格不值得摆一次；
            // 与上一段回中点距 < 8 格 → 连锁甩尾，跳过。
            HashSet<int> authorCamFloors = new HashSet<int>();
            try
            {
                IList levelEvents = GameBindings.GetLevelEvents(levelData);
                if (levelEvents != null)
                {
                    foreach (object action in levelEvents)
                    {
                        if (GameBindings.GetActionEventType(action) == "MoveCamera")
                        {
                            int camFloor = GameBindings.GetActionFloor(action);
                            if (camFloor >= 0 && camFloor < n)
                            {
                                authorCamFloors.Add(camFloor);
                            }
                        }
                    }
                }
            }
            catch (Exception)
            {
                // 读不到事件表就不做门控（authorCamFloors 空 = 全部放行，退回旧行为）。
            }

            bool AuthorCamNear(int lo, int hi)
            {
                int from = Math.Max(0, lo);
                int to = Math.Min(n - 1, hi);
                for (int f = from; f <= to; f++)
                {
                    if (authorCamFloors.Contains(f))
                    {
                        return true;
                    }
                }

                return false;
            }

            int stackSkippedAuthor = 0;
            int stackSkippedShort = 0;
            int prevStackOffFloor = -1;
            for (int r = 0; r < runs.Count; r++)
            {
                DenseRun run = runs[r];
                if (!options.StackCamera || run.Stack < Math.Max(2, options.StackMinTracks)
                    || Math.Abs(run.TravelDy) < options.StackMinTravelTiles)
                {
                    continue;
                }

                if (SnowflakeDetector.Overlaps(snowflakes, run.Start, run.End))
                {
                    continue;
                }

                float camBeats = BeatsForDensity(run.PeakDensity, options);
                float camTiles = run.TravelDy > 0 ? options.StackCameraTiles : -options.StackCameraTiles;
                float camDuration = Math.Max(0.5f, camBeats * 0.5f);
                int camOffFloor = Math.Min(run.End + 1, n - 1);

                // v2.50.23 甩镜头门控：作者运镜处让位；寿命太短不摆；与上一回中点太近（连锁甩尾）跳过。
                if (camOffFloor - run.Start < 10)
                {
                    stackSkippedShort++;
                    continue;
                }

                if (AuthorCamNear(run.Start - 6, camOffFloor + 6))
                {
                    stackSkippedAuthor++;
                    continue;
                }

                if (prevStackOffFloor >= 0 && run.Start - prevStackOffFloor < 8)
                {
                    stackSkippedShort++;
                    continue;
                }

                float earlyBeats = camBeats + 1.0f;
                if (prevStackOffFloor >= 0)
                {
                    float room = run.Start - prevStackOffFloor;
                    if (earlyBeats > room)
                    {
                        earlyBeats = Math.Max(0f, room);
                    }
                }

                object camIn = BuildStackCameraEvent(run.Start, camTiles, camDuration,
                    -(double)earlyBeats * 180.0);
                object camOut = BuildStackCameraEvent(camOffFloor, 0f, camDuration, 0.0);
                if (camIn != null && camOut != null)
                {
                    created.Add(camIn);
                    created.Add(camOut);
                    stackCameras++;
                    prevStackOffFloor = camOffFloor;
                }
                else
                {
                    stackCameraFailed++;
                }
            }

            // 淡出 / 淡入：全谱分段（排除区 + 密/非密**逐格分级**切开），每段段首按档位开编舞。
            // v2.50.27 用户口径「其他的淡出淡入要就要轨道出现的分散，要近的」：分级从「按段峰值」
            // 改为逐格 —— FindDenseRuns 覆盖的格子 = 密度检测命中的「密格」（Fade 淡入 + 预隐藏 +
            // 密度自适应淡出），其余格子 = 「其他轨道」（Assemble「分散·近」出现、不预隐藏、固定淡出）。
            // 旧「按段峰值分级」的问题：整段只要有一处密就整段算密（本谱全谱峰值 ≥50 ⇒ 其它档永不触发）。
            bool[] denseTile = new bool[n];
            for (int r = 0; r < runs.Count; r++)
            {
                int from = Math.Max(0, runs[r].Start);
                int to = Math.Min(runs[r].End, n - 1);
                for (int t = from; t <= to; t++)
                {
                    denseTile[t] = true;
                }
            }

            // v2.50.73 引入、v2.50.74 改成**逐格**：记录「该格自身是否真重合」（非相邻中心距 <
            // OverlapRadius）。出现动画（聚合/聚拢）只在真重合的格上用，见 AssembleOnlyWhenOverlap。
            // v2.50.73 用的是「整段含重合 ⇒ 整段算重合」（`runs[r].Overlap`），换算件里几乎每段都
            // 含至少一个重合格 ⇒ 整段被拉成聚合、全谱 84~88% 聚合、淡入只剩 2~12%（用户报
            // 「怎么没有淡入了」）。这里改成逐格取该格自身的标志，判据与判密共用 ComputeProximity。
            double[] tileXs;
            double[] tileYs;
            LevelUntangler.ComputeTiles(angles, out tileXs, out tileYs);
            int[] tileCrowd;
            int[] tileNeighbors;
            bool[] overlapTile;
            ComputeProximity(tileXs, tileYs, options, out tileCrowd, out overlapTile, out tileNeighbors);

            int segS = -1;
            float segPeak = 0f;
            // v2.50.80：本段是否含「真重合」格（决定消失是否直接用最密档 —— 见 behind 的计算）。
            bool segOverlap = false;
            // v2.50.74：出现动画改成**格级**门控（用户口径「有淡出的话就不必要聚拢了，如果重叠才
            // 聚拢」）—— 0 = 密格且真重合（聚合/聚拢），1 = 密格但不重合（淡入，淡出仍按密度自适应），
            // 2 = 非密格（其它段）。v2.50.73 用的**段级**判定（段内含任一重合格就整段聚合）在换算件上
            // 退化成「几乎全谱聚合」：CI-X 实测 11/11 段聚合（覆盖 88%）、oyasmy 7/7 段（84%），
            // 淡入只剩 2~12% ⇒ 用户报「怎么没有淡入了」。逐格判定后只有真正重叠的格聚拢。
            int segTier = 2;
            int TierAt(int idx)
            {
                if (!denseTile[idx])
                {
                    return 2;
                }

                return options.AssembleOnlyWhenOverlap && !overlapTile[idx] ? 1 : 0;
            }

            for (int i = 0; i <= n; i++)
            {
                bool inSeg = i < n && !excluded[i];
                bool tierSwitch = inSeg && segS >= 0 && TierAt(i) != segTier;
                if (!inSeg || tierSwitch)
                {
                    if (segS < 0)
                    {
                        continue;
                    }

                    int segE = i - 1;
                    // ===== v2.50.35 密格段恢复淡出（用户 2026-09-27 游戏实拍口径「这些要淡出的要淡出」）=====
                    //   v2.50.33 按编辑器截图把密格段消失关了 ⇒ AnimateTrack 状态型、消失关闭后轨道走过
                    //   不淡出，越攒越多堆成画面上的白团（实拍 CI-X 蓝框）。改回：出现仍 = 聚合
                    //   （Assemble 分散·近），消失 = Fade。v2.50.78 起出现 / 消失范围全谱统一为
                    //   「球到前 4 格出现、走过 2 格消失」（含聚拢档），不再按密度自适应。
                    //   聚回由 FloorSetup 初始散开就位 ⇒ 仍不预隐藏。
                    // v2.50.78：出现 / 消失的「朝前几格 / 走过几格」**全谱统一**（用户口径
                    // 「就是不要一下子显示那么多，哪怕是聚拢也不行」）—— 所有档（密格段的聚拢 /
                    // 淡入档、以及其它段）都用同一组值，由管线按换算倍率折成拍
                    // （AheadBeats / BehindBeats = 格数 × convRate）。不再分档、不再按密度插值。
                    // v2.50.80：短段（轨道路径 ≤ ShortSegTiles 格）改走「直接显示」—— 提前量只留
                    // DirectShowBeats；长段仍按 AheadBeats。原因见 Options.ShortSegDirectShow 的注释：
                    // beatsAhead 是逐格生效的，短段那几格会在同一个窗口里全部淡入完 ⇒ 整段提前亮。
                    int segLen = segE - segS + 1;
                    bool shortSeg = options.ShortSegDirectShow && segLen <= options.ShortSegTiles;
                    // v2.50.81：长段的出现提前量改按「该段生效 BPM」取（越快越多拍）——
                    // 用户口径「显示要 5 拍到 10 拍，主要是要看速度」，v2.50.82 → 10~20、v2.50.84 → 16~32。
                    // 短段仍走直接显示（v2.50.84 起是 3 格 = 2 拍）。
                    // 速度取段首格：段内若有变速，段首决定整段的提前量（AnimateTrack 是逐格生效，
                    // 没有按格拆段的必要 —— 拆了反而会把长段切碎、重新引入「碎段整段提前亮」）。
                    float ahead;
                    if (shortSeg)
                    {
                        ahead = options.DirectShowBeats;
                    }
                    else if (options.LongSegAheadBySpeed)
                    {
                        ahead = AheadBeatsForSpeed(speedBpm[segS], speedLo, speedHi, options);
                        longAheadMin = Math.Min(longAheadMin, ahead);
                        longAheadMax = Math.Max(longAheadMax, ahead);
                        longBpmMin = Math.Min(longBpmMin, speedBpm[segS]);
                        longBpmMax = Math.Max(longBpmMax, speedBpm[segS]);
                    }
                    else
                    {
                        ahead = options.AheadBeats;
                    }
                    // v2.50.80：消失时长回到「按段内密度峰值插值」（用户口径「密度高淡出就快」）——
                    // 密度越高拍数越小（BeatsMin 0.5 格 ~ BeatsMax 3 格，管线已按换算倍率折成拍）。
                    // 真重合的段（几何上叠在一起）一律按最密档淡出：用户长期口径「有轨道重合了就不可以」
                    // —— 这类段的角度密度可能不高，若按密度插值会拿到最慢档（3 格），叠着的轨道会越攒越多。
                    float behind = options.FadeOutByDensity
                        ? BeatsForDensity(segOverlap ? float.MaxValue : segPeak, options)
                        : options.BehindBeats;
                    if (shortSeg)
                    {
                        shortSegRuns++;
                        shortSegTiles += segLen;
                    }
                    else
                    {
                        longSegRuns++;
                    }

                    aheadUsedMin = Math.Min(aheadUsedMin, ahead);
                    aheadUsedMax = Math.Max(aheadUsedMax, ahead);
                    behindUsedMin = Math.Min(behindUsedMin, behind);
                    behindUsedMax = Math.Max(behindUsedMax, behind);
                    string segAppear;
                    string segDisappear;
                    if (segTier == 0)
                    {
                        // v2.50.74：聚合（聚拢）只给**真重合的格**（用户口径「有淡出的话就不必要
                        // 聚拢了，如果重叠才聚拢」）。v2.50.76：出现方式改由用户选（聚拢·近 /
                        // 聚拢·远 / 淡入，见 Options.DenseAppearAnimation）—— 聚拢档不预隐藏
                        // （位移动画由 FloorSetup 初始散开就位），淡入档自动加 MoveTrack 预隐藏。
                        denseSegments++;
                        string denseAppear = string.IsNullOrEmpty(options.DenseAppearAnimation)
                            ? "Assemble"
                            : options.DenseAppearAnimation;
                        if (denseAppear == "Fade")
                        {
                            denseFadeSegments++;
                        }
                        else
                        {
                            assembleSegments++;
                        }

                        segAppear = denseAppear;
                        segDisappear = "Fade";
                    }
                    else if (segTier == 1)
                    {
                        // 密格但不重合：出现走淡入（同其它段）。
                        denseSegments++;
                        denseFadeSegments++;
                        segAppear = "Fade";
                        segDisappear = "Fade";
                    }
                    else
                    {
                        segAppear = options.OthersAppearAnimation;
                        segDisappear = options.DisappearAnimation;
                    }

                    object onEvent = BuildAnimateEvent(segS, segAppear, segDisappear, ahead, behind);
                    if (onEvent == null)
                    {
                        Main.LogDev("轨道出现/消失：第 " + segS + " 格的编舞事件构造失败，跳过这一段。");
                        segS = -1;
                        continue;
                    }

                    created.Add(onEvent);

                    // v2.50.7 预隐藏（关键修复）：反编译坐实 fxFloorAppearPlus 的出现动画只是
                    // 「把不透明度补间到 1」，预隐藏（FloorSetup 压到 0）只在拖进度条（ScrubToTime）时发生，
                    // 自然播放从不调用 ⇒ 「Fade 出现」插在本来可见的格子上等于什么都没做 —— 这正是
                    // 「密区插了事件却看不到淡出」的根因。真正可靠的预隐藏是作者自己在用的
                    // MoveTrack + opacity:0（v2.50.1 已验证按时生效）。段首提前 ahead+3 拍把整段压成透明，
                    // 之后的 AnimateTrack 出现动画才有东西可「显」（+3 拍余量保证预隐藏先于首次淡入完成）。
                    // v2.50.27：只有 Fade 出现需要预隐藏；Assemble 等位移动画由 FloorSetup 初始散开就位，
                    // 预隐藏把透明度压 0 会让聚回来的格子仍隐形 ⇒ 其它段（分散·近）跳过预隐藏。
                    if (segAppear == "Fade")
                    {
                        object hideEvent = BuildHideEvent(segS, segE, ahead + 3f);
                        if (hideEvent != null)
                        {
                            created.Add(hideEvent);
                            hiddenRuns++;
                        }
                        else
                        {
                            hideCountFailed++;
                        }
                    }

                    // 段尾恢复：仅当下一段是排除区（雪花 / 作者治理区间）时插——恢复作者状态接原有演出。
                    // 模组自己段与段的交界（密/非密切换）不插：下一段的段首事件紧接着就定义新状态，
                    // 恢复事件是冗余的。段尾是作者 AnimateTrack 事件格时也不插（作者事件就在那儿定义
                    // 状态，模组的恢复事件排在同格作者事件之后会把作者状态盖掉）。谱尾不插：状态延续到结尾。
                    int offFloor = i;
                    if (offFloor <= n - 1 && excluded[offFloor] && !authorFloorSet.Contains(offFloor))
                    {
                        string restoreAppear = "None";
                        string restoreDisappear = "None";
                        float restoreAhead = options.BeatsMax;
                        float restoreBehind = options.BeatsMax;
                        if (authorIndexByFloor.Count > 0)
                        {
                            // 最后一个 floor < offFloor 的作者事件 = offFloor 处（ absent 模组事件时）生效的作者状态。
                            int lo2 = 0;
                            int hi2 = authorSorted.Count - 1;
                            int found = -1;
                            while (lo2 <= hi2)
                            {
                                int mid = (lo2 + hi2) / 2;
                                if (authorSorted[mid] < offFloor)
                                {
                                    found = authorSorted[mid];
                                    lo2 = mid + 1;
                                }
                                else
                                {
                                    hi2 = mid - 1;
                                }
                            }

                            if (found >= 0)
                            {
                                int ai = authorIndexByFloor[found];
                                restoreAppear = authorAppear[ai];
                                restoreDisappear = authorDisappear[ai];
                                object aheadV = GameBindings.GetActionValue(authorRaw[ai], "beatsAhead");
                                object behindV = GameBindings.GetActionValue(authorRaw[ai], "beatsBehind");
                                if (aheadV != null && IsFiniteNumber(aheadV))
                                {
                                    restoreAhead = Convert.ToSingle(aheadV);
                                }

                                if (behindV != null && IsFiniteNumber(behindV))
                                {
                                    restoreBehind = Convert.ToSingle(behindV);
                                }
                            }
                        }

                        object offEvent = BuildAnimateEvent(offFloor, restoreAppear, restoreDisappear,
                            restoreAhead, restoreBehind);
                        if (offEvent != null)
                        {
                            created.Add(offEvent);
                        }
                    }

                    covered += segE - segS + 1;
                    segS = -1;
                    if (!inSeg)
                    {
                        continue;
                    }
                }

                if (inSeg)
                {
                    if (segS < 0)
                    {
                        segS = i;
                        segPeak = 0f;
                        segOverlap = false;
                        segTier = TierAt(i);
                    }

                    if (density[i] > segPeak)
                    {
                        segPeak = density[i];
                    }

                    if (overlapTile[i])
                    {
                        segOverlap = true;
                    }
                }
            }

            if (created.Count == 0)
            {
                result.Ok = true;
                result.SkippedAuthor = skippedAuthor;
                result.Message = "轨道出现/消失：全谱都被雪花段 / 作者自己的轨道动画覆盖（模组不插手）。";
                return result;
            }

            List<object> merged = events.Cast<object>()
                .Concat(created)
                .Select((action, index) => new { action, index })
                .OrderBy(pair => GameBindings.GetActionFloor(pair.action))
                .ThenBy(pair => pair.index)
                .Select(pair => pair.action)
                .ToList();

            try
            {
                events.Clear();
                foreach (object action in merged)
                {
                    events.Add(action);
                }
            }
            catch (Exception ex)
            {
                result.Ok = false;
                result.Message = "写回事件列表失败：" + ex.Message;
                return result;
            }

            result.Ok = true;
            result.Changed = true;
            result.Runs = hiddenRuns + hideCountFailed;
            result.Floors = covered;
            result.SkippedAuthor = skippedAuthor;
            result.Json = GameBindings.EncodeLevelData(levelData);
            result.Message = "轨道出现/消失（全谱通用编舞）：" + (hiddenRuns + hideCountFailed)
                + " 段（共 " + covered + " 格 / 全谱 " + n + " 格），判密口径：角度密度 ≥ "
                + AngleThreshold(options).ToString("0.#") + "°/格（基础 " + options.AngleDensity.ToString("0.#")
                + "° × 换算倍率 " + options.ConvRate.ToString("0.###") + "）"
                + (options.OverlapCountsAsDense
                    ? " 或 真重合（非相邻中心距 < " + options.OverlapRadius.ToString("0.##") + " 格）"
                    : "")
                + "，两档（用户 2026-09-27 口径；v2.50.74 聚合门控收到格级、v2.50.76 出现方式可选）：密格段（重复轨道提示）"
                + denseSegments + " 段（出现方式 "
                + (options.DenseAppearAnimation == "Fade" ? "淡入"
                    : (options.DenseAppearAnimation == "Assemble_Far" ? "聚拢·远" : "聚拢·近"))
                + "）= 聚拢 " + assembleSegments + " 段（真重合格："
                + (options.DenseAppearAnimation == "Fade"
                    ? "Fade 淡入 + 预隐藏"
                    : "球到前几格出现（v2.50.79：未到时刻由运行时守护压成透明，到点才聚回 + 淡入）")
                + "）"
                + (denseFadeSegments > 0
                    ? " + 淡入 " + denseFadeSegments + " 段（不重合，走 Fade）" : "")
                + "；出现（v2.50.78「不要一下子显示那么多」+ v2.50.80「短距离（15格以内）里的轨道可以"
                + "直接显示，不用动画」+ v2.50.84「再早一点」）：长段 "
                + longSegRuns + " 段球到前 "
                + (options.LongSegAheadBySpeed && longAheadMax > -9000f
                    ? longAheadMin.ToString("0.##") + " ~ " + longAheadMax.ToString("0.##")
                    : (aheadUsedMax < -9000f ? options.AheadBeats : aheadUsedMax).ToString("0.##"))
                + " 拍（≈ "
                + (options.LongSegAheadBySpeed && longAheadMax > -9000f
                    ? TilesOfBeats(longAheadMin, options).ToString("0.#") + " ~ "
                        + TilesOfBeats(longAheadMax, options).ToString("0.#")
                    : TilesOfBeats(options.AheadBeats, options).ToString("0.#"))
                + " 格）逐格出现"
                + (options.LongSegAheadBySpeed
                    ? "，提前量按段首生效 BPM 在 " + options.LongAheadBeatsMin.ToString("0.##") + " ~ "
                        + options.LongAheadBeatsMax.ToString("0.##") + " 拍之间取（本谱 "
                        + speedLo.ToString("0.#") + " ~ " + speedHi.ToString("0.#") + " BPM 分位标定"
                        + (longBpmMax > -9000f
                            ? "，实到 " + longBpmMin.ToString("0.#") + " ~ " + longBpmMax.ToString("0.#") + " BPM"
                            : "")
                        + "；越快越多拍）"
                    : "（v2.50.81 按速度取拍已关，统一 " + options.AheadBeats.ToString("0.##") + " 拍）")
                + "；"
                + "短段（≤ " + options.ShortSegTiles + " 格）" + shortSegRuns + " 段（" + shortSegTiles
                + " 格）走直接显示 —— 提前量只留 "
                + (aheadUsedMin > 9000f ? options.DirectShowBeats : aheadUsedMin).ToString("0.##")
                + " 拍（≈ " + TilesOfBeats(options.DirectShowBeats, options).ToString("0.#") + " 格）"
                + (options.ShortSegDirectShow ? "" : "［已关］")
                + "；消失 " + (behindUsedMin > 9000f ? options.BehindBeats : behindUsedMin).ToString("0.##")
                + " ~ " + (behindUsedMax < 0f ? options.BehindBeats : behindUsedMax).ToString("0.##")
                + " 拍按段内密度自适应（≈ "
                + TilesOfBeats(behindUsedMin > 9000f ? options.BehindBeats : behindUsedMin, options).ToString("0.#")
                + " ~ " + TilesOfBeats(behindUsedMax < 0f ? options.BehindBeats : behindUsedMax, options).ToString("0.#")
                + " 格，越密越快）"
                + (options.FadeOutByDensity ? "" : "［已关：统一 " + options.BehindBeats.ToString("0.##") + " 拍］")
                + "（MoveTrack 预隐藏 " + hiddenRuns + " 段压透明；Fade = 淡入，聚拢档由运行时守护负责"
                + "——v2.50.79 起不再依赖 seqID==0 的那次全谱刮擦）"
                + "；堆叠运镜 " + stackCameras + " 段（≥ " + options.StackMinTracks + " 条轨道叠在一起且向上/向下穿行"
                + "：进段前镜头摆到玩家视角上/下 " + options.StackCameraTiles.ToString("0.##") + " 格跟随，出段回中"
                + "；只在作者运镜不在场且段够长时才摆，防「视角一直甩」"
                + (stackSkippedAuthor > 0 ? "；作者运镜处让位 " + stackSkippedAuthor + " 段" : "")
                + (stackSkippedShort > 0 ? "；太短/太密连锁跳过 " + stackSkippedShort + " 段" : "") + "）"
                + (stackCameraFailed > 0 ? "；⚠ " + stackCameraFailed + " 段堆叠运镜事件构造失败" : "")
                + "（隐藏只影响轨道外观，格子上的事件照常触发）"
                + (hideCountFailed > 0 ? "；⚠ " + hideCountFailed + " 段预隐藏事件构造失败（这些段不会变透明）" : "")
                + (snowflakeTiles > 0 ? "；雪花段共 " + snowflakeTiles + " 格保持作者原样，没插手" : "")
                + (skippedAuthor > 0 ? "；作者自己的轨道动画 " + skippedAuthor + " 个事件格及其演出区间不插手" : "")
                + "。";
            return result;
        }

        private static bool IsFiniteNumber(object value)
        {
            try
            {
                double d = Convert.ToDouble(value);
                return !double.IsNaN(d) && !double.IsInfinity(d);
            }
            catch (Exception)
            {
                return false;
            }
        }

        // v2.50.7：段首「预隐藏」事件 —— MoveTrack 范围事件，opacity 0、不动位置（positionOffset 缺省
        // = disabled = 不移动），在球进段前 beats+3 拍把 [startFloor..endFloor] 整段压成透明。
        // angleOffset 单位是度（180° = 1 拍），写负值 = 提前；本事件在换算成品上生成，无需再乘倍率。
        private static object BuildHideEvent(int startFloor, int endFloor, float beatsAhead)
        {
            if (startFloor < 0 || endFloor < startFloor)
            {
                return null;
            }

            try
            {
                Dictionary<string, object> data = new Dictionary<string, object>
                {
                    { "startTile", new List<object> { 0, "ThisTile" } },
                    { "endTile", new List<object> { endFloor - startFloor, "ThisTile" } },
                    { "opacity", 0f },
                    { "duration", 0f },
                    { "angleOffset", -(double)(beatsAhead + 3.0) * 180.0 },
                };

                return GameBindings.CreateAction(startFloor, "MoveTrack", data);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // v2.50.8：堆叠运镜事件 —— MoveCamera(relativeTo=Player, position=[0, ±tiles])。
        // 反编译（69028-69110）坐实：Player 分支开 followMode、camParent 锚到球上，position 偏移
        // 在世界轴上**持续跟随**（镜头 = 球 + 偏移，向上/向下 1 格就是「玩家视角上/下移 1 格」），
        // 直到下一个 MoveCamera 接管 —— 所以出段时还要补一个 [0,0] 把镜头摆回球心。
        // tilesY = 0 表示回中事件。angleOffset 单位是度（180° = 1 拍）；本事件在换算成品上生成，无需再乘倍率。
        private static object BuildStackCameraEvent(int floor, float tilesY, float duration, double angleOffset)
        {
            if (floor < 0)
            {
                return null;
            }

            try
            {
                Dictionary<string, object> data = new Dictionary<string, object>
                {
                    { "relativeTo", "Player" },
                    { "position", new List<object> { 0f, tilesY } },
                    { "duration", duration },
                    // v2.50.16（用户口径「让运镜更自然一点」）：Linear 两端速度突变（静止→全速→急停）
                    // 就是「咯噔一下」；InOutQuad S 曲线起步缓、到位缓。出段 [0,0] 同理。
                    { "ease", "InOutQuad" },
                };
                if (Math.Abs(angleOffset) > 0.001)
                {
                    data["angleOffset"] = angleOffset;
                }

                return GameBindings.CreateAction(floor, "MoveCamera", data);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 一个 AnimateTrack 事件。appear / disappear 传枚举名字符串（"None" = 关掉该类动画）。
        // 走的是 CreateAction 的字典构造器分支（= 游戏的 Decode），枚举字符串会被 Enum.Parse 成内部形态。
        private static object BuildAnimateEvent(int floor, string appear, string disappear, float beatsAhead,
            float beatsBehind)
        {
            if (floor < 0)
            {
                return null;
            }

            Dictionary<string, object> data = new Dictionary<string, object>
            {
                { "trackAnimation", string.IsNullOrEmpty(appear) ? "None" : appear },
                { "trackDisappearAnimation", string.IsNullOrEmpty(disappear) ? "None" : disappear },
                { "beatsAhead", beatsAhead },
                { "beatsBehind", beatsBehind },
            };

            object created = GameBindings.CreateAction(floor, AnimateEvent, data);
            if (created == null)
            {
                return null;
            }

            return created;
        }

        private static long CellKey(double x, double y, double cell)
        {
            return CellKey((int)Math.Floor(x / cell), (int)Math.Floor(y / cell));
        }

        private static long CellKey(int cx, int cy)
        {
            return ((long)cx << 32) ^ (uint)cy;
        }
    }
}
