using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;

namespace ADOFAIMemorySwitches
{
    // ===== v2.50.18 密区规整化（用户口径「运用旋转和倍频器让关卡变得更规整」；
    // ⚠ v2.50.19 推翻「节拍不变」假设并默认关闭，见下）=====
    //
    // 【v2.50.19 的硬结论（反编译 31162-31190 + CI-X 新旧成品对拍，别再犯）】
    //   游戏按「每格转角」算 hit 时刻：entryTime 累加
    //     GetTimeBetweenAngles(entry+num3, exit, speed, bpm, !isCCW)，
    //     num3 = GetInverseAnglePerBeatMultiplanet(p)·(isCCW?-1:+1)（midspin 特例见原码），
    //   即 每格拍数 = mod(180 − 本格转角 − inv, 360)/180（inv = π(p−2)/p，3 球 = 60°）。
    //   ⇒ **转角变 = 拍数变**，形状和节奏是一根锁链：「格数不变 ⇒ 节拍不变」是错的。
    //   CI-X 实测：重铺 6 块 208 格 → 209 格转角被改、208 格拍数被改、全谱净 +34.6 拍，
    //   用户实听「节奏不对」+ 编辑器里圆弧难看（「这个圆圈不要，原本好好的」）。
    //   ⇒ 默认关闭（Settings.EnableRegionRegularize = false + 一次性迁移）；面板/消息必须写明代价。
    //   另：Twirl 也救不了形状 —— isCCW 是「运行状态」（ApplyEventsToFloors 23160 只有 Twirl 翻它），
    //   与转角无关，翻的是行星绕向；且除转角 0°/180° 外 Twirl 会改该格拍数（3 球 60° 转角 1/3 ↔ 1 拍）。
    //
    // 离线取证（tools/_weave_sim.py / _regularize_sim.py，3701857619 实测）：
    //   1) 球链图案乱的根源是**轨道几何本身**（密缠段 95 格塞在一小团里），插 Twirl / 去作者 Twirl
    //      都救不了（三球链每拍重新锚定，Twirl 只翻本拍摆向）——要规整只能改几何；
    //   2) 三段圆弧合成可以精确命中「起点 + 终点位置 + 终点出向」三约束：格数不变、
    //      后邻格位置只依赖终点位置 ⇒ 全谱其他地方**空间**零漂移（实测 < 1.4e-6 格）
    //      —— 但被改转角的格**拍数会变**（见上），这是本功能与生俱来的代价；
    //   3) 重铺后该段不再是密区，密度淡出 / 堆叠运镜在**新几何**上自然不再命中（管线顺序：先重铺后淡出）；
    //   4) 救不动的段（含 midspin、求解失败、规整化关掉）→ 倍频快速通过：进段 SetSpeed(Multiplier ×N)、
    //      出段 ×(1/N)，相对节奏模式不变（整段统一变速），音乐对齐会偏——这是用户点名的取舍。
    //
    // 三球链几何依据（反编译 scrPlanet.MoveToNextFloor / PlanetarySystem，21310-21316、59376-59384）：
    //   GetInverseAnglePerBeatMultiplanet(N) = π(N−2)/N，多球行星按正 N 边形环绕；轨道几何改变后
    //   球链自然跟着新轨道走，无需额外处理。
    internal static class RegionRegularizer
    {
        internal sealed class Options
        {
            // 几何重铺总开关。
            internal bool Enabled = true;
            // 每格转角上限（度）：超过说明这段位移/方向需求太刁钻，硬铺会很难看，放弃改走倍频。
            internal float MaxTurnDeg = 70f;
            // 倍频快速通过总开关。
            internal bool SpeedUp = true;
            // 提速倍率（进段 ×它、出段 ×1/它，净值恒为 1）。
            internal float SpeedMultiplier = 2f;
            // v2.50.23 源谱 BPM 门控：换算倍率（from/to）与源谱口径 BPM 上限。
            // 段的两球源谱 BPM（= 成品有效 BPM ÷ ConvRate）≤ SpeedUpSourceBpmMin → 原速原轨道。
            internal double ConvRate = 2.0 / 3.0;
            internal float SpeedUpSourceBpmMin = 200f;
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal bool Changed;
            internal int Rewritten;
            internal int RewrittenTiles;
            internal int SpeedUps;
            internal int SkippedSnowflake;
            internal bool BeatLockOk = true;
            internal string BeatLockNote = string.Empty;
            internal string Message = string.Empty;
        }

        internal static Result Run(object levelData, TrackDensityAnimator.Options densityOptions,
            Options options, List<SnowflakeDetector.Range> snowflakes)
        {
            Result result = new Result();
            if (levelData == null || densityOptions == null || options == null
                || (!options.Enabled && !options.SpeedUp))
            {
                result.Ok = true;
                result.Message = "密区规整化：未启用。";
                return result;
            }

            string legacyNote;
            List<float> angleList = GameBindings.EnsureAngleData(levelData, out legacyNote);
            if (angleList == null || angleList.Count < 8)
            {
                result.Ok = true;
                result.Message = "密区规整化：读不到角度数据，跳过。";
                return result;
            }

            int n = angleList.Count;
            float[] angles = angleList.ToArray();

            // 与密度淡出同一批块定义（v2.50.18 抽出的共享帮手）。
            List<TrackDensityAnimator.DenseRun> runs = TrackDensityAnimator.FindDenseRuns(angles, densityOptions);
            if (runs.Count == 0)
            {
                result.Ok = true;
                result.Message = "密区规整化：无密区。";
                return result;
            }

            List<TrackDensityAnimator.DenseRun> chunks = TrackDensityAnimator.MergeIntoChunks(runs, densityOptions, n);

            // 作者 / 已有 SetSpeed 事件：v2.50.20 起不再是硬约束（Multiplier 型可交换、
            // Bpm 型由 BeatLockRetile 按段内 ×M 改写），普查移入 BeatLockRetile。

            double maxTurn = Math.Max(10.0, options.MaxTurnDeg) * Math.PI / 180.0;
            int rewrittenTiles = 0;
            List<TrackDensityAnimator.DenseRun> speedUpChunks = new List<TrackDensityAnimator.DenseRun>();

            foreach (TrackDensityAnimator.DenseRun chunk in chunks)
            {
                int lo = chunk.Start;
                int hi = chunk.End;
                if (SnowflakeDetector.Overlaps(snowflakes, lo, hi))
                {
                    result.SkippedSnowflake++;
                    continue;
                }

                bool rewritten = false;
                if (options.Enabled && lo >= 2 && hi < n)
                {
                    bool hasMidspin = false;
                    for (int j = lo; j <= hi; j++)
                    {
                        if (angles[j] >= 998.5f)
                        {
                            hasMidspin = true;
                            break;
                        }
                    }

                    if (!hasMidspin && SolveChunk(angles, lo, hi, maxTurn, out double[] newAngles))
                    {
                        for (int j = lo; j <= hi; j++)
                        {
                            double deg = newAngles[j - lo] * 180.0 / Math.PI;
                            deg %= 360.0;
                            if (deg < 0)
                            {
                                deg += 360.0;
                            }

                            angleList[j] = (float)deg;
                        }

                        rewritten = true;
                        rewrittenTiles += hi - lo + 1;
                        result.Rewritten++;
                    }
                }

                // 圆弧重铺没接住的块 → v2.50.20 倍频保拍重铺（见 BeatLockRetile 文件头；
                // 取代 v2.50.18/19 的纯 SetSpeed 快速通过 —— 那会让段内点击偏离音乐）
                if (!rewritten)
                {
                    speedUpChunks.Add(chunk);
                }
            }

            if (options.SpeedUp && options.SpeedMultiplier > 1.01f && speedUpChunks.Count > 0)
            {
                BeatLockRetile.Outcome beatLock = BeatLockRetile.Run(levelData, angleList, speedUpChunks,
                    snowflakes, options.SpeedMultiplier, options.ConvRate, options.SpeedUpSourceBpmMin);
                result.SpeedUps = beatLock.Spans;
                result.BeatLockNote = beatLock.Note;
                result.BeatLockOk = beatLock.Ok;
                if (beatLock.Changed)
                {
                    result.Changed = true;
                }
            }

            result.Ok = true;
            result.RewrittenTiles = rewrittenTiles;
            string rewriteNote = options.Enabled
                ? ("几何重铺 " + result.Rewritten + " 块（共 " + rewrittenTiles + " 格）→ 三段圆弧规整图形，格数 / 前后衔接精确不变；"
                   + "⚠ 被改转角的格拍数会变（游戏按转角算拍），这几段的对拍会相对音乐偏移")
                : "几何重铺未启用";
            string beatNote = options.SpeedUp
                ? (string.IsNullOrEmpty(result.BeatLockNote)
                    ? "；倍频规整未命中任何段"
                    : "；" + result.BeatLockNote)
                : "";
            string snowNote = result.SkippedSnowflake > 0
                ? "；雪花段 " + result.SkippedSnowflake + " 块保持作者原样"
                : "";
            result.Message = "密区规整化：" + rewriteNote + beatNote + snowNote;
            if (!result.BeatLockOk)
            {
                result.Ok = false;
                result.Message = "密区规整化失败：" + result.BeatLockNote;
            }

            return result;
        }

        // ===== 三段圆弧合成：把 [lo, hi] 的转角替换为「等曲率三段弧」，
        // 约束：起点 T_{lo-1} 与入向固定、终点 T_hi 与出向精确等于原值（后邻格零漂移），
        // 格数 = hi-lo+1 不变（⚠ 格数不变≠节拍不变：被改转角的格拍数会变，见文件头 v2.50.19 结论）。
        // 解法：末方向约束消元后对 (t1,t2) 做 2D 阻尼牛顿，
        // 多起点 + 绕数（额外整圈）+ 拆分模板搜索；任一 |每格转角| 超上限即弃。 =====
        private static bool SolveChunk(float[] angles, int lo, int hi, double maxTurn, out double[] newAngles)
        {
            newAngles = null;
            int k = hi - lo + 1;
            if (k < 8 || lo < 1)
            {
                return false;
            }

            double startX, startY;
            LevelUntangler.ComputeTiles(angles, out double[] xs, out double[] ys);
            startX = xs[lo - 1];
            startY = ys[lo - 1];
            double dIn = angles[lo - 1] * Math.PI / 180.0;          // 进入 T_{lo-1} 的方向
            double targetX = xs[hi];
            double targetY = ys[hi];
            double dOut = angles[hi] * Math.PI / 180.0;             // 原末段出向（保持与后邻格关系）
            double baseDdir = Math.Atan2(Math.Sin(dOut - dIn), Math.Cos(dOut - dIn));

            // 拆分模板： thirds / halves / quarters / 两端短过渡 / 全长中段。
            List<int[]> splitsList = new List<int[]>();
            int a = k / 3;
            splitsList.Add(new[] { a, a, k - 2 * a });
            splitsList.Add(new[] { k / 2, k / 4, k - k / 2 - k / 4 });
            splitsList.Add(new[] { k / 4, k / 2, k - k / 4 - k / 2 });
            splitsList.Add(new[] { k / 4, k / 4, k - k / 2 });
            splitsList.Add(new[] { 2, k - 4, 2 });
            splitsList.Add(new[] { k - 4, 2, 2 });
            splitsList.Add(new[] { 2, 2, k - 4 });

            double bestTurn = double.MaxValue;
            double[] bestAngles = null;
            foreach (int w in new[] { 0, 1, -1, 2, -2 })
            {
                double ddir = baseDdir + w * 2.0 * Math.PI;
                if (Math.Abs(ddir) > k * maxTurn)
                {
                    continue;
                }

                foreach (int[] splits in splitsList)
                {
                    if (splits[0] < 2 || splits[1] < 2 || splits[2] < 2 || splits[0] + splits[1] + splits[2] != k)
                    {
                        continue;
                    }

                    if (SolveSplit(splits, startX, startY, dIn, targetX, targetY, ddir, maxTurn,
                        out double[] turns, out double residual))
                    {
                        double turnUsed = Math.Max(Math.Abs(turns[0]), Math.Max(Math.Abs(turns[1]), Math.Abs(turns[2])));
                        if (turnUsed < bestTurn)
                        {
                            bestTurn = turnUsed;
                            List<double> acc = new List<double>(k);
                            double d = dIn;
                            for (int seg = 0; seg < 3; seg++)
                            {
                                for (int c = 0; c < splits[seg]; c++)
                                {
                                    d += turns[seg];
                                    acc.Add(d);
                                }
                            }

                            bestAngles = acc.ToArray();
                        }
                    }
                }
            }

            if (bestAngles == null)
            {
                return false;
            }

            newAngles = bestAngles;
            return true;
        }

        private static bool SolveSplit(int[] splits, double startX, double startY, double dIn,
            double targetX, double targetY, double ddirTarget, double maxTurn,
            out double[] turns, out double residual)
        {
            turns = null;
            residual = double.MaxValue;
            int m1 = splits[0], m2 = splits[1], m3 = splits[2];
            double bestR2 = double.MaxValue;
            double bestT1 = 0, bestT2 = 0, bestT3 = 0;
            double[] startsT1 = { -0.5, 0.5, 0.25, -0.25, 0.05, -0.05 };
            double[] startsT2 = { 0.5, -0.5, 0.25, -0.25 };

            foreach (double t1_0 in startsT1)
            {
                foreach (double t2_0 in startsT2)
                {
                    double t1 = t1_0, t2 = t2_0;
                    double lam = 1.0;
                    for (int iter = 0; iter < 80; iter++)
                    {
                        double t3 = (ddirTarget - t1 * m1 - t2 * m2) / m3;
                        Forward(splits, t1, t2, t3, startX, startY, dIn, out double x, out double y, out double _);
                        double rx = x - targetX, ry = y - targetY;
                        double r2 = rx * rx + ry * ry;
                        if (r2 < bestR2)
                        {
                            bestR2 = r2;
                            bestT1 = t1;
                            bestT2 = t2;
                            bestT3 = t3;
                        }

                        if (r2 < 1e-16)
                        {
                            break;
                        }

                        // 数值雅可比（t3 依赖 t1/t2，步进时同步重算）
                        double eps = 1e-6;
                        double t3b = (ddirTarget - (t1 + eps) * m1 - t2 * m2) / m3;
                        Forward(splits, t1 + eps, t2, t3b, startX, startY, dIn, out double x1, out double y1, out _);
                        Forward(splits, t1, t2 + eps, (ddirTarget - t1 * m1 - (t2 + eps) * m2) / m3,
                            startX, startY, dIn, out double x2, out double y2, out _);
                        double j11 = (x1 - x) / eps, j21 = (y1 - y) / eps;
                        double j12 = (x2 - x) / eps, j22 = (y2 - y) / eps;
                        double det = j11 * j22 - j12 * j21;
                        if (Math.Abs(det) < 1e-14)
                        {
                            t1 += 0.1;
                            t2 -= 0.1;
                            continue;
                        }

                        double dx = (-rx * j22 + ry * j12) / det;
                        double dy = (-ry * j11 + rx * j21) / det;
                        bool stepped = false;
                        for (int s = 0; s < 8; s++)
                        {
                            double n1 = t1 + lam * dx, n2 = t2 + lam * dy;
                            double n3 = (ddirTarget - n1 * m1 - n2 * m2) / m3;
                            Forward(splits, n1, n2, n3, startX, startY, dIn, out double nx, out double ny, out _);
                            double nrx = nx - targetX, nry = ny - targetY;
                            if (nrx * nrx + nry * nry < r2)
                            {
                                t1 = n1;
                                t2 = n2;
                                stepped = true;
                                break;
                            }

                            lam *= 0.5;
                        }

                        if (!stepped)
                        {
                            t1 += 0.07;
                            t2 -= 0.07;
                        }
                    }

                    if (bestR2 < 1e-18)
                    {
                        break;
                    }
                }

                if (bestR2 < 1e-18)
                {
                    break;
                }
            }

            if (bestR2 > 1e-14)
            {
                return false;
            }

            double ft1 = bestT1, ft2 = bestT2, ft3 = bestT3;
            if (Math.Abs(ft1) > maxTurn || Math.Abs(ft2) > maxTurn || Math.Abs(ft3) > maxTurn)
            {
                return false;
            }

            turns = new[] { ft1, ft2, ft3 };
            residual = Math.Sqrt(bestR2);
            return true;
        }

        private static void Forward(int[] splits, double t1, double t2, double t3,
            double startX, double startY, double dIn, out double x, out double y, out double d)
        {
            x = startX;
            y = startY;
            d = dIn;
            double[] turns = { t1, t2, t3 };
            for (int seg = 0; seg < 3; seg++)
            {
                for (int c = 0; c < splits[seg]; c++)
                {
                    d += turns[seg];
                    x += Math.Cos(d);
                    y += Math.Sin(d);
                }
            }
        }
    }
}
