# -*- coding: utf-8 -*-
"""一次性补丁：整理器改造（每个替换都断言恰好命中 1 次，任一不命中就整体不写盘）。
 1) mir 修成真镜像（旧实现读「已改写」的前格，转角会一路累积放大，实测永远只会更糟）
 2) 新增 mirseg（局部镜像，保幅 → 节奏严格不变）
 3) 手法加 Cost：同分时优先选「不动节奏」的
 4) 允许有界平台步（等分不增）逃出局部极小
"""
import io

SRC = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\src"
HARNESS = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tests\untangle-harness"

U1_OLD = """        private struct Move
        {
            internal int Kind;      // 0 = rot（尾部旋转）1 = mir（尾部镜像）2 = seg（分段旋转）
            internal int K;         // rot：旋转 K 个步进角；seg：段长
            internal float Theta;   // seg：旋转角度
            internal string Name;
        }"""
U1_NEW = """        private struct Move
        {
            internal int Kind;      // 0 = rot 1 = mir 2 = seg 3 = mirseg
            internal int K;         // rot：旋转 K 个步进角；seg / mirseg：段长
            internal float Theta;   // seg：旋转角度
            internal int Cost;      // 0 = 保幅（转角幅度不变 → 节奏严格不变）1 = 改幅（会动 1~2 格时长）
            internal string Name;
        }"""

U2_OLD = """            internal int MaxRounds = 6;                // 两族手法最多交替几轮"""
U2_NEW = """            internal int MaxRounds = 6;                // 两族手法最多交替几轮
            internal int PlateauPatience = 25;          // 允许连续走多少步「等分不增」（逃局部极小；0 = 只接受严格下降）"""

U3_OLD = """        private static List<Move> BuildMoves(float step, int planets)
        {
            List<Move> moves = new List<Move>();
            for (int k = 1; k <= planets; k++)
            {
                moves.Add(new Move { Kind = 0, K = k, Name = "rot" + k });
            }

            moves.Add(new Move { Kind = 1, Name = "mir" });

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
                        Name = "seg" + length + "@" + theta.ToString("+0;-0"),
                    });
                }
            }

            return moves;
        }"""
U3_NEW = """        // 手法分两族（Cost 决定同分时的优先级，保幅的排在前面）：
        //   保幅族（Cost 0）：mir（尾部整镜像）、mirseg（局部镜像）—— 只把转角「取反」，幅度一律不变，
        //                     每格时长随之不变（节奏分毫不动），只是把局部的左右翻过来；
        //   改幅族（Cost 1）：rot（尾部旋转）、seg（分段旋转）—— 会改接缝处 1~2 格的转角幅度
        //                     （时长跟着变），但擅长整体搬家，是够不到远处接缝时的唯一手段。
        // rot/mir 作用于整条尾部；seg/mirseg 只动中间一段，j+L 之后的整条尾部被平移到旁边（形状不变）。
        private static List<Move> BuildMoves(float step, int planets)
        {
            List<Move> moves = new List<Move>();
            for (int k = 1; k <= planets; k++)
            {
                moves.Add(new Move { Kind = 0, K = k, Cost = 1, Name = "rot" + k });
            }

            moves.Add(new Move { Kind = 1, Cost = 0, Name = "mir" });

            int[] mirrorLengths = { 2, 4, 8, 16, 32, 64, 128, 256 };
            foreach (int length in mirrorLengths)
            {
                moves.Add(new Move { Kind = 3, K = length, Cost = 0, Name = "mirseg" + length });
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
        }"""

U4_OLD = """        // 只改「接缝 j 那一个拐弯」，其余结构保留；结果写进 dst（长度须与 angles 一致）。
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
            }
            else if (move.Kind == 1)
            {
                float cur = dst[j];
                for (int t = j + 1; t < n; t++)
                {
                    if (dst[t] == Midspin || dst[t - 1] == Midspin)
                    {
                        continue;
                    }

                    cur = Mod360(cur - Mod360(dst[t] - dst[t - 1]));
                    dst[t] = cur;
                }
            }
            else
            {
                int hi = Math.Min(j + move.K, n - 1);
                for (int t = j; t <= hi; t++)
                {
                    if (dst[t] != Midspin)
                    {
                        dst[t] = Mod360(dst[t] + move.Theta);
                    }
                }
            }
        }"""
U4_NEW = """        // 只改「接缝 j 处的拐弯」，其余结构保留；结果写进 dst（长度须与 angles 一致）。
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
        }"""

U5_OLD = """        // 与参考实现一致的择优顺序：打分 → 接缝靠后优先 → 手法名更短优先 → 名字字典序。
        private static bool Better(double count, int j, string name, double bestCount, int bestJ, string bestName)
        {
            if (bestName == null)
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

            if (name.Length != bestName.Length)
            {
                return name.Length < bestName.Length;
            }

            return string.CompareOrdinal(name, bestName) < 0;
        }"""
U5_NEW = """        // 择优顺序：打分 → 接缝靠后优先 → 保幅优先（同分先选不动节奏的手法） → 手法名更短 → 字典序。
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
        }"""

U6_OLD = """            HashSet<string> tried = new HashSet<string>(StringComparer.Ordinal);
            int madeHere = 0;"""
U6_NEW = """            HashSet<string> tried = new HashSet<string>(StringComparer.Ordinal);
            int madeHere = 0;
            int plateauSteps = 0;"""
U6_PRE = """        private static float[] Greedy(Runner r, float[] start, List<Move> plans, int window, int maxEdits,
            List<string> edits, ref Score currentScore, Scratch main)
        {
            float[] current = start;
            HashSet<string> tried = new HashSet<string>(StringComparer.Ordinal);
            int madeHere = 0;"""

U7A_OLD = """                bool aborted = false;
                r.HasBest = false;
                double bestTotal = double.MaxValue;
                int bestJ = -1;
                string bestName = null;"""
U7A_NEW = """                bool aborted = false;
                r.HasBest = false;
                double bestTotal = double.MaxValue;
                int bestJ = -1;
                Move? bestMove = null;"""

U7B_OLD = """                        if (Better(r.CandidateScore.Total, j, move.Name, bestTotal, bestJ, bestName))
                        {
                            bestTotal = r.CandidateScore.Total;
                            bestJ = j;
                            bestName = move.Name;
                            r.CandidateBuffer.CopyTo(r.BestBuffer, 0);
                            r.HasBest = true;
                        }"""
U7B_NEW = """                        if (Better(r.CandidateScore.Total, j, move, bestTotal, bestJ, bestMove))
                        {
                            bestTotal = r.CandidateScore.Total;
                            bestJ = j;
                            bestMove = move;
                            r.CandidateBuffer.CopyTo(r.BestBuffer, 0);
                            r.HasBest = true;
                        }"""

U7C_OLD = """                if (!r.HasBest || bestJ < 0 || bestTotal >= currentScore.Total)
                {
                    break; // 没有严格下降 → 收工，绝不越理越乱
                }

                current = (float[])r.BestBuffer.Clone();
                edits.Add(bestJ + ":" + bestName);
                tried.Add(bestJ + ":" + bestName);
                madeHere++;
                r.Score(current, main, currentScore);"""
U7C_NEW = """                if (!r.HasBest || bestJ < 0 || !bestMove.HasValue)
                {
                    break;
                }

                if (bestTotal > currentScore.Total)
                {
                    break; // 绝不允许分数上升 —— 不会越理越乱
                }

                if (bestTotal == currentScore.Total)
                {
                    // 平台步：等分也能走，用来逃出局部极小（大谱面里「先搬家再解开」是常态）。
                    // 连续走太多步说明卡住了，收工。
                    if (plateauSteps >= r.O.PlateauPatience)
                    {
                        break;
                    }

                    plateauSteps++;
                }
                else
                {
                    plateauSteps = 0;
                    tried.Clear(); // 局面已经变好，之前踩过的「接缝+手法」可以再用
                }

                current = (float[])r.BestBuffer.Clone();
                edits.Add(bestJ + ":" + bestMove.Value.Name);
                tried.Add(bestJ + ":" + bestMove.Value.Name);
                madeHere++;
                r.Score(current, main, currentScore);"""

U8A_OLD = """                if (name.StartsWith("seg", StringComparison.Ordinal))
                {
                    segCount++;
                }"""
U8A_NEW = """                if (name.StartsWith("seg", StringComparison.Ordinal)
                    || name.StartsWith("mirseg", StringComparison.Ordinal))
                {
                    segCount++;
                }"""
U8B_OLD = """                sb.Append("尾旋 ").Append(tailCount);"""
U8B_NEW = """                sb.Append("整体 ").Append(tailCount);"""

S1_OLD = """        // 最多改多少处接缝。
        public int UntangleMaxEdits = 120;"""
S1_NEW = """        // 最多改多少处接缝。
        public int UntangleMaxEdits = 120;
        // 允许连续走多少步「等分不增」的接缝（逃出局部极小；大谱面里「先搬家再解开」是常态）。
        // 0 = 只接受严格下降。改动永远只让缠绕数不增，所以不会越理越乱。
        public int UntanglePlateauSteps = 25;"""

M1_OLD = """					TimeBudgetSeconds = Settings.UntangleMaxSeconds,
					MaxEdits = Settings.UntangleMaxEdits,
				},"""
M1_NEW = """					TimeBudgetSeconds = Settings.UntangleMaxSeconds,
					MaxEdits = Settings.UntangleMaxEdits,
					PlateauPatience = Settings.UntanglePlateauSteps,
				},"""

H1_OLD = """        int maxEdits = 120;
        int planets = 3;"""
H1_NEW = """        int maxEdits = 120;
        int plateau = 25;
        int planets = 3;"""
H2_OLD = """            if (a == "--maxedits") { maxEdits = int.Parse(args[++i], CultureInfo.InvariantCulture); continue; }"""
H2_NEW = """            if (a == "--maxedits") { maxEdits = int.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--plateau") { plateau = int.Parse(args[++i], CultureInfo.InvariantCulture); continue; }"""
H3_OLD = """            MaxEdits = maxEdits,"""
H3_NEW = """            MaxEdits = maxEdits,
            PlateauPatience = plateau,"""

JOBS = [
    (SRC + r"\LevelUntangler.cs", [("U1 Move 结构", U1_OLD, U1_NEW),
                                   ("U2 Options 平台步预算", U2_OLD, U2_NEW),
                                   ("U3 手法集", U3_OLD, U3_NEW),
                                   ("U4 Apply（真镜像 + 局部镜像）", U4_OLD, U4_NEW),
                                   ("U5 Better 择优", U5_OLD, U5_NEW),
                                   ("U6 Greedy 平台步计数", U6_OLD, U6_NEW),
                                   ("U7a 候选声明", U7A_OLD, U7A_NEW),
                                   ("U7b 择优赋值", U7B_OLD, U7B_NEW),
                                   ("U7c 接受规则", U7C_OLD, U7C_NEW),
                                   ("U8a 手法分类", U8A_OLD, U8A_NEW),
                                   ("U8b 摘要文案", U8B_OLD, U8B_NEW)]),
    (SRC + r"\Settings.cs", [("S1 平台步设置项", S1_OLD, S1_NEW)]),
    (SRC + r"\Main.cs", [("M1 传入平台步预算", M1_OLD, M1_NEW)]),
    (HARNESS + r"\Program.cs", [("H1 平台步变量", H1_OLD, H1_NEW),
                                ("H2 --plateau 参数", H2_OLD, H2_NEW),
                                ("H3 传入 Options", H3_OLD, H3_NEW)]),
]

out = []
ok = True
texts = {}
for path, pairs in JOBS:
    with io.open(path, "r", encoding="utf-8-sig") as fh:
        text = fh.read()
    for name, old, new in pairs:
        n = text.count(old)
        if n != 1:
            out.append("FAIL %-28s %s 命中 %d 次" % (name, path.split("\\")[-1], n))
            ok = False
            continue
        text = text.replace(old, new, 1)
        out.append("ok   %-28s %s" % (name, path.split("\\")[-1]))
    texts[path] = text

if ok:
    for path, _ in JOBS:
        with io.open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(texts[path])
    out.append("全部写盘完成")
else:
    out.append("有失败项 → 一个文件都没写")

res = "\n".join(out)
io.open(SRC + r"\_patch_untangler_log.txt", "w", encoding="utf-8").write(res)
print(res.encode("utf-8", "replace").decode("ascii", "replace"))
