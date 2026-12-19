# -*- coding: utf-8 -*-
"""v2.50.74 补丁 B：把「逐格真重合」真正接上。

v2.50.73 的 overlapTile 是从 `runs[r].Overlap`（**段级**）派生的，格级门控必须换成该格自身的
overlap 标志。为此把 FindDenseRuns 里的几何统计抽成 ComputeProximity，供两处共用同一份判据。
"""
import io
import os
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
P = os.path.join(ROOT, "src", "TrackDensityAnimator.cs")

GEOM_OLD = """            double[] xs;
            double[] ys;
            LevelUntangler.ComputeTiles(angles, out xs, out ys);

            double radius = options.Radius > 0.05f ? options.Radius : 1.25f;
            double overlapRadius = options.OverlapRadius > 0.05f ? options.OverlapRadius : 0.9f;
            int skip = Math.Max(1, options.Skip);
            int minRun = Math.Max(1, options.MinRun);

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
            int[] crowd = new int[n];
            bool[] overlap = new bool[n];
            int[] overlapNeighbors = new int[n];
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
"""

GEOM_NEW = """            double[] xs;
            double[] ys;
            LevelUntangler.ComputeTiles(angles, out xs, out ys);

            int minRun = Math.Max(1, options.MinRun);

            int[] crowd;
            bool[] overlap;
            int[] overlapNeighbors;
            ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors);
"""

PROX_ANCHOR = """        // 纯几何：找出所有「密区」。零 Unity 依赖，可离线对拍。"""

PROX_NEW = """        // v2.50.74：逐格近距 / 真重合统计（纯几何，零 Unity 依赖）—— 从 FindDenseRuns 抽出来，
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

        // 纯几何：找出所有「密区」。零 Unity 依赖，可离线对拍。"""

TILE_OLD = """            bool[] denseTile = new bool[n];
            // v2.50.73：与 denseTile 平行，记录「该格所在的判密段是否含真重合」——
            // 出现动画（聚合/聚拢）只在真重合段用，见 Options.AssembleOnlyWhenOverlap。
            bool[] overlapTile = new bool[n];
            for (int r = 0; r < runs.Count; r++)
            {
                int from = Math.Max(0, runs[r].Start);
                int to = Math.Min(runs[r].End, n - 1);
                for (int t = from; t <= to; t++)
                {
                    denseTile[t] = true;
                    if (runs[r].Overlap)
                    {
                        overlapTile[t] = true;
                    }
                }
            }
"""

TILE_NEW = """            bool[] denseTile = new bool[n];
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
"""


def patch(path, pairs):
    raw = io.open(path, "rb").read().decode("utf-8")
    for i, (old, new) in enumerate(pairs):
        cnt = raw.count(old)
        if cnt != 1:
            print("!! 片段 %d 命中 %d 次（应为 1）" % (i + 1, cnt))
            sys.exit(1)
        raw = raw.replace(old, new)
    io.open(path, "wb").write(raw.encode("utf-8"))
    print("OK %s（%d 处）" % (os.path.basename(path), len(pairs)))


patch(P, [(GEOM_OLD, GEOM_NEW), (PROX_ANCHOR, PROX_NEW), (TILE_OLD, TILE_NEW)])

src = io.open(P, "rb").read().decode("utf-8")
checks = [
    ("ComputeProximity(xs, ys, options", 1),
    ("ComputeProximity(tileXs, tileYs, options", 1),
    ("internal static void ComputeProximity", 1),
    ("runs[r].Overlap", 0),
]
bad = 0
for needle, want in checks:
    got = src.count(needle)
    flag = "OK " if got == want else "!! "
    if got != want:
        bad += 1
    print("%s「%s」= %d（期望 %d）" % (flag, needle, got, want))
sys.exit(1 if bad else 0)
