using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace ADOFAIMemorySwitches
{
    // ===== v2.50.20 倍频保拍重铺（用户口径「倍频器你要做到节奏不变，轨道变，BPM变」）=====
    //
    // 取代 v2.50.18/19 的「纯 SetSpeed 快速通过」（那段会让段内点击偏离音乐）。
    // 原理（离线原型 tools/_beatlock_proto.py 在 CI-X 上验证：全谱 610 个 floor 进入时刻偏差 0.000e+00 s）：
    //
    //   游戏按「每格转角」算拍数（反编译 CalculateFloorEntryTimes 31162-31190）：
    //     每格拍数 = mod(180 − 转角 − inv, 360)/180（CW；CCW/Twirl 时 = mod(180 + 转角 − inv, 360)/180，
    //     swept≈0 强制 2 拍；midspin 格 0 拍；inv = 180·(p−2)/p，3 球 = 60°）。
    //   ⇒ 拍数与转角一一对应。要让「段内每格的**绝对点击时刻**不变」同时「BPM ×M」，唯有把段内每格
    //     拍数同倍 ×M —— 而拍数×M 唯一确定新转角（mod 360）：
    //       CW:  turn' ≡ 180 − inv − 180·M·b   (mod 360)
    //       CCW: turn' ≡ 180·M·b − 180 + inv   (mod 360)   （isCCW 是运行状态，Twirl 本格生效，见 23289）
    //   ⇒ 段内轨道形状随之改变（实测缠绕团展开成规整六边形/阶梯路径），BPM ×M 与拍数 ×M 相消，
    //     每一次点击都落在原来的音乐时刻上。
    //
    // 边界与随动（全部逐条验证过，别回退）：
    //   1) 段尾转角变了 ⇒ 后邻格拍数会坏。修法：余段 angleData 整体 +Δ（Δ = 段尾新−旧转角差，mod 360）
    //      —— 余段每格转角不变 ⇒ 拍数不变，整段刚体旋转+平移（游戏从 angleData 递推摆格，自动成立）。
    //   2) midspin(999) 是哨兵值：Δ 变换必须跳过；midspin 格与其后邻格拍数公式特殊（num3≡0 / 0 拍），
    //      一律当阻塞格把密块拆段。
    //   3) 前一个 span 的 Δ 已叠加到当前 angleData ⇒ 后续 span 的 Δ 基准必须取「当前值」；段尾旧点
    //      E_old 也必须取「当前几何」的坐标。用原始值当基准 → 跨 span 拍数漂移（原型实测 +0.15s）。
    //   4) 段内作者变速：Multiplier 型与 ×M 可交换、不动；Bpm 型（绝对 BPM）在段内 beatsPerMinute ×M
    //      （正是用户口径的「BPM变」）；段内 Pause 的 duration（拍）×M。**缩放范围按最终 span 划，
    //      不按密块划** —— midspin 簇在块内但不在任何 span 里，BPM 没 ×M，缩放了就会漂移（实测 +0.15s）。
    //   5) 段内事件：angleOffset / duration（按拍计时）×M（floor==段首且 angleOffset<0 的除外——
    //      它们在进段前生效）。playDuration(毫秒)/trackColorAnimDuration(墙钟秒) 不是拍，不动。
    //   6) 插入的 in/out SetSpeed：in 放段首（ao 取段首作者变速最大 ao+1，保证在作者 Bpm 型之后生效）、
    //      out 放段尾+1（ao 取作者变速最小 ao−1，保证先于作者 Bpm 型；段尾是谱末格时放 floor=n，无害）。
    //   7) 装饰随动：余段是刚体变换 T（绕段尾旧点旋转 Δ + 平移到新点），世界装饰（非 stickToFloor、
    //      非锁屏 parallax）最近格落在段尾之后的按 T 搬家；relativeTo=Global 的 MoveCamera（floor>段尾）同理。
    //      格子世界坐标用**游戏口径**：步 i→i+1 = (cos a[i]°, sin a[i]°)（getVectorFromAngle(90−a) 反解），
    //      midspin 步 = 上一方向反向（exitangle=entryangle）。LevelUntangler.Walk 是镜像口径，只用于密度。
    //
    // 时间轴自检放在**改完之后**跑（v2.50.19 的教训：自检先跑等于没跑）。
    internal static class BeatLockRetile
    {
        internal sealed class Outcome
        {
            internal bool Ok;
            internal bool Changed;
            internal string Note = string.Empty;
            internal int Spans;
            internal int SpanTiles;
            internal int SkippedMiniSpans;
            internal int AnchorsMoved;
            internal int KeptAsIs;
            internal int KeptOriginalSpeed;
            internal double MaxDriftSeconds;
        }

        private const double Eps = 1e-9;

        internal static Outcome Run(object levelData, List<float> angleList,
            List<TrackDensityAnimator.DenseRun> chunks, List<SnowflakeDetector.Range> snowflakes, float multiplier,
            double convRate, float sourceBpmMin)
        {
            Outcome outcome = new Outcome();
            int n = angleList.Count;
            if (n < 16 || chunks == null || chunks.Count == 0)
            {
                outcome.Ok = true;
                outcome.Note = "倍频规整：无密区。";
                return outcome;
            }

            float m = multiplier > 1.01f ? multiplier : 2f;
            float[] orig = angleList.ToArray();

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                outcome.Ok = true;
                outcome.Note = "倍频规整：读不到事件表，跳过。";
                return outcome;
            }

            // ---- 事件普查 ----
            HashSet<int> twirls = new HashSet<int>();
            Dictionary<int, List<SpeedInfo>> authorSpeed = new Dictionary<int, List<SpeedInfo>>();
            Dictionary<int, List<object>> pauseActions = new Dictionary<int, List<object>>();
            Dictionary<int, List<object>> eventsByFloor = new Dictionary<int, List<object>>();
            List<int[]> multiPlanet = new List<int[]>();   // [floor, planets]
            foreach (object action in events)
            {
                string type = GameBindings.GetActionEventType(action);
                int floor = GameBindings.GetActionFloor(action);
                if (type == "Twirl")
                {
                    twirls.Add(floor);
                    continue;
                }

                if (type == "MultiPlanet")
                {
                    multiPlanet.Add(new[] { floor, ParsePlanets(GameBindings.GetActionValue(action, "planets")) });
                }
                else if (type == "SetSpeed" && floor >= 0 && floor < n)
                {
                    string speedType = (GameBindings.GetActionValue(action, "speedType") ?? "").ToString() ?? "";
                    bool isMult = speedType.IndexOf("multiplier", StringComparison.OrdinalIgnoreCase) >= 0;
                    double value = isMult
                        ? GameBindings.GetActionDouble(action, "bpmMultiplier", 1.0)
                        : GameBindings.GetActionDouble(action, "beatsPerMinute", 120.0);
                    if (!authorSpeed.TryGetValue(floor, out List<SpeedInfo> list))
                    {
                        list = new List<SpeedInfo>();
                        authorSpeed[floor] = list;
                    }

                    list.Add(new SpeedInfo { AngleOffset = GameBindings.GetActionDouble(action, "angleOffset", 0.0), IsMultiplier = isMult, Value = value, Action = action });
                }
                else if (type == "Pause" && floor >= 0 && floor < n)
                {
                    if (!pauseActions.TryGetValue(floor, out List<object> list))
                    {
                        list = new List<object>();
                        pauseActions[floor] = list;
                    }

                    list.Add(action);
                    continue;   // Pause 不进 eventsByFloor：duration 由专门分支缩放，避免双倍
                }

                if (floor >= 0 && floor < n)
                {
                    if (!eventsByFloor.TryGetValue(floor, out List<object> list))
                    {
                        list = new List<object>();
                        eventsByFloor[floor] = list;
                    }

                    list.Add(action);
                }
            }

            foreach (KeyValuePair<int, List<SpeedInfo>> pair in authorSpeed)
            {
                pair.Value.Sort((a, b) => a.AngleOffset.CompareTo(b.AngleOffset));
            }

            // 每格球数（MultiPlanet 事件在本格生效）
            int[] planetsAt = new int[n];
            int curPlanets = 2;
            for (int f = 0; f < n; f++)
            {
                foreach (int[] mp in multiPlanet)
                {
                    if (mp[0] == f)
                    {
                        curPlanets = mp[1];
                    }
                }

                planetsAt[f] = curPlanets;
            }

            // ---- v2.50.23 源谱 BPM 门控（用户口径「如果两球的某段轨道 <=200，那三球版就用原速和轨道」）----
            // 成品有效 BPM 时间轴（含换算插的 SetSpeed(multiplier=rate) 与作者变速）；
            // 两球源谱口径 BPM = 有效 BPM ÷ rate。≤ sourceBpmMin 的段保持原速原轨道，不进 A/B 候选。
            double rate = convRate > 0.01 ? convRate : 2.0 / 3.0;
            double baseBpm = GameBindings.GetSongBpm(levelData);
            double[] effBpm = new double[n];
            double curBpm = baseBpm > 1 ? baseBpm : 120.0;
            for (int f = 0; f < n; f++)
            {
                if (authorSpeed.TryGetValue(f, out List<SpeedInfo> speedsHere))
                {
                    foreach (SpeedInfo si in speedsHere)
                    {
                        curBpm = si.IsMultiplier ? curBpm * si.Value : si.Value;
                    }
                }

                effBpm[f] = curBpm;   // floor f 的变速影响 f 之后的路段（与游戏 ApplyEventsToFloors 一致）
            }

            // ---- 旧拍数 / 旧时刻（改写前测） ----
            double[] oldBeats = ComputeBeats(orig, twirls, planetsAt);
            double[] oldTimes = ComputeEntryTimes(levelData, orig, twirls, planetsAt,
                authorSpeed, pauseActions, null, null, null, m);

            // ---- 逐块拆 span 并重铺 ----
            List<object> created = new List<object>();
            HashSet<object> scaledPauseSet = new HashSet<object>();
            HashSet<object> scaledBpmSet = new HashSet<object>();
            int totalTiles = 0;
            int movedAnchors = 0;
            List<string> spanNotes = new List<string>();

            // ---- 第一遍：收集全部「可重铺候选」（块 + 合格子段），不在此时改写 ----
            List<List<int[]>> candidates = new List<List<int[]>>();
            foreach (TrackDensityAnimator.DenseRun chunk in chunks)
            {
                int lo = Math.Max(1, chunk.Start);
                int hi = chunk.End;
                if (SnowflakeDetector.Overlaps(snowflakes, chunk.Start, hi))
                {
                    continue;
                }

                // v2.50.23 源谱 BPM 门控（用户口径「两球的某段轨道 <=200 → 三球版用原速和轨道」）：
                // 源谱口径 BPM = 成品有效 BPM ÷ rate。≤ 上限的段不重铺不提速（淡出照插）。
                int gateFloor = Math.Min(Math.Max(1, lo), n - 1);
                double srcBpm = effBpm[gateFloor] / rate;
                if (srcBpm <= sourceBpmMin)
                {
                    outcome.KeptOriginalSpeed++;
                    continue;
                }

                // 末块特例：hi == n-1 时 out 事件放 floor=n（其后无 interval，无害）
                if (hi + 1 >= n && hi != n - 1)
                {
                    continue;
                }

                // 拆子段：阻塞格 = midspin / 前驱 midspin / 球数切换 / 拍数 > 2/M
                List<int[]> segs = new List<int[]>();
                int s = -1;
                for (int i = lo; i <= hi; i++)
                {
                    bool blocked = orig[i] >= 998.5f
                        || (i >= 1 && orig[i - 1] >= 998.5f)
                        || planetsAt[i] != planetsAt[lo]
                        || oldBeats[i] > 2.0 / m + Eps;
                    if (!blocked && s < 0)
                    {
                        s = i;
                    }

                    if (blocked && s >= 0)
                    {
                        segs.Add(new[] { s, i - 1 });
                        s = -1;
                    }
                }

                if (s >= 0)
                {
                    segs.Add(new[] { s, hi });
                }

                List<int[]> valid = new List<int[]>();
                foreach (int[] seg in segs)
                {
                    if (seg[1] - seg[0] + 1 < 8)
                    {
                        outcome.SkippedMiniSpans++;
                        continue;
                    }

                    valid.Add(seg);
                }

                if (valid.Count > 0)
                {
                    candidates.Add(valid);
                }
            }

            // ---- 第二遍：用户口径「段A不加速，段B加速，那下一个段A也要不加速，段B就要加速」——
            // 候选按 floor 顺序排好后，偶数位 = A（完全保持原样：不动轨道不动节奏不插变速），
            // 奇数位 = B（倍频重铺：BPM×M + 拍数×M 相消，时刻逐格不变、轨道变规整）。
            for (int ci = 0; ci < candidates.Count; ci++)
            {
                if (ci % 2 == 0)
                {
                    outcome.KeptAsIs++;
                    continue;
                }

                foreach (int[] seg in candidates[ci])
                {
                    int sLo = seg[0], sHi = seg[1];
                    // 段内作者 Bpm 型变速 ×M、Pause duration ×M（与段内 BPM×M 相消，时刻不变）
                    for (int f = sLo; f <= sHi; f++)
                    {
                        if (authorSpeed.TryGetValue(f, out List<SpeedInfo> speeds))
                        {
                            foreach (SpeedInfo si in speeds)
                            {
                                if (!si.IsMultiplier && !scaledBpmSet.Contains(si.Action))
                                {
                                    scaledBpmSet.Add(si.Action);
                                    GameBindings.SetActionValue(si.Action, "beatsPerMinute", si.Value * m);
                                }
                            }
                        }

                        if (pauseActions.TryGetValue(f, out List<object> pauses))
                        {
                            foreach (object pa in pauses)
                            {
                                if (!scaledPauseSet.Contains(pa))
                                {
                                    scaledPauseSet.Add(pa);
                                    double du = GameBindings.GetActionDouble(pa, "duration", 0.0);
                                    GameBindings.SetActionValue(pa, "duration", du * m);
                                }
                            }
                        }
                    }

                    // 当前几何（含前序 span 的 Δ）下的段尾旧点 + 当前段尾值（Δ 基准）
                    TilesGame(null, angleList, out double[] cxs, out double[] cys);
                    double eOldX = cxs[sHi], eOldY = cys[sHi];
                    float beforeHi = angleList[sHi];

                    // 重铺：拍数 ×M 的唯一转角解（CCW/Twirl 用另一支公式）
                    double inv = 180.0 * (planetsAt[sLo] - 2) / planetsAt[sLo];
                    bool ccw = CountTwirlsBefore(twirls, sLo) % 2 == 1;
                    double prev = angleList[sLo - 1];
                    for (int i = sLo; i <= sHi; i++)
                    {
                        if (twirls.Contains(i))
                        {
                            ccw = !ccw;
                        }

                        double b = m * oldBeats[i];
                        double turnRaw = Math.Abs(b - 2.0) < 1e-6
                            ? (ccw ? 180.0 + inv : 180.0 - inv)
                            : (ccw ? 180.0 * b - 180.0 + inv : 180.0 - inv - 180.0 * b);
                        prev = Mod360(prev + turnRaw);
                        angleList[i] = (float)Math.Round(prev, 2);
                    }

                    // 余段 Δ 刚性变换（midspin 哨兵不动；Δ 以当前值为基准）
                    double delta = Mod360(angleList[sHi] - beforeHi);
                    if (delta > 180.0)
                    {
                        delta -= 360.0;
                    }

                    for (int i = sHi + 1; i < n; i++)
                    {
                        if (angleList[i] >= 998.5f)
                        {
                            continue;
                        }

                        angleList[i] = (float)Math.Round(Mod360(angleList[i] + delta), 2);
                    }

                    // 段内事件：angleOffset / duration ×M（段首 angleOffset<0 的在进段前生效，不动）
                    for (int f = sLo; f <= sHi; f++)
                    {
                        if (!eventsByFloor.TryGetValue(f, out List<object> list))
                        {
                            continue;
                        }

                        foreach (object action in list)
                        {
                            double ao = GameBindings.GetActionDouble(action, "angleOffset", 0.0);
                            bool scale = f > sLo || ao >= 0.0;
                            if (scale && Math.Abs(ao) > Eps)
                            {
                                GameBindings.SetActionValue(action, "angleOffset", ao * m);
                            }

                            if (scale && GameBindings.GetActionValue(action, "duration") != null)
                            {
                                double du = GameBindings.GetActionDouble(action, "duration", 0.0);
                                if (Math.Abs(du) > Eps)
                                {
                                    GameBindings.SetActionValue(action, "duration", du * m);
                                }
                            }
                        }
                    }

                    // in/out SetSpeed（ao 规则见文件头 6)
                    double aoIn = 0.0;
                    if (authorSpeed.TryGetValue(sLo, out List<SpeedInfo> inSpeeds))
                    {
                        foreach (SpeedInfo si in inSpeeds)
                        {
                            aoIn = Math.Max(aoIn, si.AngleOffset + 1.0);
                        }
                    }

                    double aoOut = 0.0;
                    int outFloor = sHi + 1;
                    if (outFloor < n && authorSpeed.TryGetValue(outFloor, out List<SpeedInfo> outSpeeds))
                    {
                        aoOut = outSpeeds[0].AngleOffset - 1.0;
                    }

                    object speedIn = GameBindings.CreateAction(sLo, "SetSpeed", new Dictionary<string, object>
                    {
                        { "speedType", "Multiplier" },
                        { "bpmMultiplier", (double)m },
                        { "angleOffset", aoIn },
                    });
                    object speedOut = GameBindings.CreateAction(outFloor, "SetSpeed", new Dictionary<string, object>
                    {
                        { "speedType", "Multiplier" },
                        { "bpmMultiplier", 1.0 / m },
                        { "angleOffset", aoOut },
                    });
                    if (speedIn != null)
                    {
                        created.Add(speedIn);
                    }

                    if (speedOut != null)
                    {
                        created.Add(speedOut);
                    }

                    // 装饰 / Global 镜头随动：余段刚体变换 T（新几何下的最近格判定）
                    TilesGame(null, angleList, out double[] nxs, out double[] nys);
                    double eNewX = nxs[sHi], eNewY = nys[sHi];
                    double th = delta * Math.PI / 180.0;
                    double ct = Math.Cos(th), st = Math.Sin(th);
                    movedAnchors += TransformWorldAnchors(levelData, events, nxs, nys, sHi,
                        eOldX, eOldY, eNewX, eNewY, ct, st);

                    outcome.Spans++;
                    totalTiles += sHi - sLo + 1;
                    spanNotes.Add(sLo + "~" + sHi);
                }
            }

            if (outcome.Spans == 0)
            {
                outcome.Ok = true;
                outcome.Note = outcome.KeptAsIs > 0
                    ? "倍频规整：候选 " + outcome.KeptAsIs + " 段全部落在 A 位（A/B 交替规律的第 1 段不加速），轨道与节奏原样。"
                    : "倍频规整：没有可处理的密区段（源谱 BPM ≤ " + sourceBpmMin.ToString("0.#", CultureInfo.InvariantCulture)
                      + " 用原速 / midspin / 球数切换 / 拍数上限 / 雪花段全部让位）。";
                return outcome;
            }

            // 角度写回 + 新事件并入（floor 排序、同 floor 稳定保持创建顺序 ⇒ 同格 out 先于下一块 in）
            GameBindings.SetAngleData(levelData, angleList);
            if (created.Count > 0)
            {
                List<object> merged = events.Cast<object>()
                    .Concat(created)
                    .Select((action, index) => new { action, index })
                    .OrderBy(pair => GameBindings.GetActionFloor(pair.action))
                    .ThenBy(pair => pair.index)
                    .Select(pair => pair.action)
                    .ToList();
                events.Clear();
                foreach (object action in merged)
                {
                    events.Add(action);
                }
            }

            // ---- 时间轴自检（改完之后跑；v2.50.19 教训） ----
            double[] newTimes = ComputeEntryTimes(levelData, angleList.ToArray(), twirls, planetsAt,
                authorSpeed, pauseActions, created, scaledBpmSet, scaledPauseSet, m);
            double maxDrift = 0.0;
            for (int i = 0; i <= n; i++)
            {
                maxDrift = Math.Max(maxDrift, Math.Abs(newTimes[i] - oldTimes[i]));
            }

            outcome.MaxDriftSeconds = maxDrift;
            outcome.SpanTiles = totalTiles;
            outcome.AnchorsMoved = movedAnchors;
            outcome.Ok = true;
            outcome.Changed = true;
            outcome.Note = "倍频规整（A/B 交替：A 段不加速保持原样、B 段倍频重铺，本曲 B 段 "
                + outcome.Spans + " 段 / A 段 " + outcome.KeptAsIs + " 段"
                + (outcome.KeptOriginalSpeed > 0
                    ? "；另有 " + outcome.KeptOriginalSpeed + " 段源谱 BPM ≤ "
                      + sourceBpmMin.ToString("0.#", CultureInfo.InvariantCulture) + " 用原速原轨道"
                    : "") + "）："
                + string.Join("、", spanNotes.ToArray()) + " 进段 ×" + m.ToString("0.##", CultureInfo.InvariantCulture)
                + "（BPM 变）+ 段内轨道逐格 " + m.ToString("0.##", CultureInfo.InvariantCulture)
                + " 倍拍重铺（轨道变），点击时刻与音乐逐格一致（自检偏差 "
                + maxDrift.ToString("0.000", CultureInfo.InvariantCulture) + "s）"
                + (movedAnchors > 0 ? "；装饰/镜头随动 " + movedAnchors + " 处" : "")
                + (outcome.SkippedMiniSpans > 0
                    ? "；" + outcome.SkippedMiniSpans + " 小段跳过（midspin/球数切换/拍数上限）"
                    : "")
                + "。";
            return outcome;
        }

        // ---- 游戏口径摆格：步 i→i+1 = (cos a[i]°, sin a[i]°)，midspin 步 = 上一方向反向 ----
        private static void TilesGame(object unused, List<float> anglesList, out double[] xs, out double[] ys)
        {
            int n = anglesList.Count;
            xs = new double[n + 1];
            ys = new double[n + 1];
            double la = 0.0;
            for (int i = 0; i < n; i++)
            {
                float aRaw = anglesList[i];
                double a = aRaw >= 998.5f ? la + 180.0 : aRaw;
                a = Mod360(a);
                double r = a * Math.PI / 180.0;
                xs[i + 1] = xs[i] + Math.Cos(r);
                ys[i + 1] = ys[i] + Math.Sin(r);
                la = a;
            }
        }

        // ---- 装饰 / Global 镜头随动：最近格 > 段尾 的世界锚点按 T 刚体搬家 ----
        private static int TransformWorldAnchors(object levelData, IList events, double[] xs, double[] ys,
            int hi, double eOldX, double eOldY, double eNewX, double eNewY, double ct, double st)
        {
            int moved = 0;
            IList decos = GameBindings.GetLevelDecorations(levelData);
            if (decos != null)
            {
                foreach (object deco in decos)
                {
                    object stick = GameBindings.GetActionValue(deco, "stickToFloor");
                    if (stick is bool && (bool)stick)
                    {
                        continue;   // 贴格装饰跟格走，游戏自己处理
                    }

                    if (IsScreenLocked(GameBindings.GetActionValue(deco, "parallax")))
                    {
                        continue;   // 锁屏幕演出层与世界坐标无关
                    }

                    if (NearestFloor(xs, ys, deco) <= hi)
                    {
                        continue;
                    }

                    if (ApplyRigid(deco, eOldX, eOldY, eNewX, eNewY, ct, st))
                    {
                        moved++;
                    }
                }
            }

            if (events != null)
            {
                foreach (object action in events)
                {
                    if (GameBindings.GetActionEventType(action) != "MoveCamera")
                    {
                        continue;
                    }

                    int floor = GameBindings.GetActionFloor(action);
                    if (floor <= hi)
                    {
                        continue;
                    }

                    object relativeTo = GameBindings.GetActionValue(action, "relativeTo");
                    if (relativeTo == null || relativeTo.ToString() != "Global")
                    {
                        continue;   // Tile/Player/LastPosition 锚定的事件跟着格子走，自动成立
                    }

                    if (ApplyRigid(action, eOldX, eOldY, eNewX, eNewY, ct, st))
                    {
                        moved++;
                    }
                }
            }

            return moved;
        }

        private static bool IsScreenLocked(object parallax)
        {
            if (parallax == null)
            {
                return false;
            }

            if (parallax is IList list && list.Count >= 2)
            {
                double a = ToDouble(list[0], 0.0), b = ToDouble(list[1], 0.0);
                return Math.Abs(a) >= 100.0 && Math.Abs(b) >= 100.0;
            }

            double v = ToDouble(parallax, 0.0);
            return Math.Abs(v) >= 100.0;
        }

        private static int NearestFloor(double[] xs, double[] ys, object anchor)
        {
            object pos = GameBindings.GetActionValue(anchor, "position");
            double px = 0.0, py = 0.0;
            if (pos is IList list && list.Count >= 2)
            {
                px = ToDouble(list[0], 0.0);
                py = ToDouble(list[1], 0.0);
            }

            int best = 0;
            double bestD2 = double.MaxValue;
            for (int k = 0; k < xs.Length; k++)
            {
                double d2 = (xs[k] - px) * (xs[k] - px) + (ys[k] - py) * (ys[k] - py);
                if (d2 < bestD2)
                {
                    bestD2 = d2;
                    best = k;
                }
            }

            return best;
        }

        // p' = E_new + R(Δ)·(p − E_old)，R = 标准逆时针旋转阵（游戏步向 = (cos a, sin a)，a 增 = 逆时针）
        private static bool ApplyRigid(object anchor, double eOldX, double eOldY,
            double eNewX, double eNewY, double ct, double st)
        {
            object pos = GameBindings.GetActionValue(anchor, "position");
            if (!(pos is IList list) || list.Count < 2)
            {
                return false;
            }

            if (list[0] == null || list[1] == null)
            {
                return false;   // [null, y] 等轴锁定量不动
            }

            double px = ToDouble(list[0], 0.0), py = ToDouble(list[1], 0.0);
            double dx = px - eOldX, dy = py - eOldY;
            double nx = eNewX + dx * ct - dy * st;
            double ny = eNewY + dx * st + dy * ct;
            try
            {
                list[0] = Convert.ChangeType(Math.Round(nx, 4), list[0].GetType(), CultureInfo.InvariantCulture);
                list[1] = Convert.ChangeType(Math.Round(ny, 4), list[1].GetType(), CultureInfo.InvariantCulture);
                return true;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static double ToDouble(object value, double fallback)
        {
            try
            {
                return value == null ? fallback : Convert.ToDouble(value, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        // ---- 拍数模型（与游戏逐格同口径，见文件头） ----
        // v2.50.65：SpeedRotationSplit（速度/轨道旋转拆格）也要用这份每格拍数，
        // 所以从 private 放开成 internal —— 公式只有这一份，别处不要再实现一遍。
        internal static double[] ComputeBeats(float[] angles, HashSet<int> twirls, int[] planetsAt)
        {
            int n = angles.Length;
            double[] entry = new double[n];
            double[] exit = new double[n];
            entry[0] = 270.0;
            exit[0] = angles[0] >= 998.5f ? entry[0] : Mod360(90.0 - angles[0]);
            for (int i = 1; i < n; i++)
            {
                entry[i] = Mod360(exit[i - 1] + 180.0);
                exit[i] = angles[i] >= 998.5f ? entry[i] : Mod360(90.0 - angles[i]);
            }

            double[] beats = new double[n];
            bool ccw = false;
            for (int i = 0; i < n; i++)
            {
                if (twirls.Contains(i))
                {
                    ccw = !ccw;
                }

                if (angles[i] >= 998.5f)
                {
                    beats[i] = 0.0;   // midspin：两击同时，0 拍
                    continue;
                }

                double sweptRaw;
                if (i == 0)
                {
                    sweptRaw = ccw ? entry[0] - exit[0] : exit[0] - entry[0];
                }
                else
                {
                    bool prevMid = angles[i - 1] >= 998.5f;
                    double num3 = prevMid
                        ? 0.0
                        : 180.0 * (planetsAt[i] - 2) / planetsAt[i] * (ccw ? -1.0 : 1.0);
                    sweptRaw = ccw ? entry[i] + num3 - exit[i] : exit[i] - entry[i] - num3;
                }

                double swept = Mod360(sweptRaw);
                beats[i] = swept < 1e-6 || swept > 360.0 - 1e-6 ? 2.0 : swept / 180.0;
            }

            return beats;
        }

        // ---- floor 进入时刻（自检用）：作者变速时间轴 + 我们插入的 in/out + Pause extraBeats ----
        private static double[] ComputeEntryTimes(object levelData, float[] angles, HashSet<int> twirls,
            int[] planetsAt, Dictionary<int, List<SpeedInfo>> authorSpeed, Dictionary<int, List<object>> pauseActions,
            List<object> createdSpeeds, HashSet<object> scaledBpm, HashSet<object> scaledPause, float m)
        {
            int n = angles.Length;
            double[] beats = ComputeBeats(angles, twirls, planetsAt);
            float baseBpm = GameBindings.GetSongBpm(levelData);
            double[] times = new double[n + 1];
            double cur = baseBpm <= 0.0 ? 120.0 : baseBpm;
            for (int f = 0; f < n; f++)
            {
                // 同格事件按 angleOffset 排序后依序生效（游戏 ApplyEventsToFloors 同口径）。
                // 之前作者变速全排在我们插入的 in/out 之前——段尾 aoOut 比同格作者变速小时模型就算错
                // （CI-X 实测自检误报 4.442s，真实成品逐格 0 漂移）。
                bool hasAuthor = authorSpeed.TryGetValue(f, out List<SpeedInfo> speeds);
                List<double> aos = new List<double>();
                List<object> items = new List<object>();    // SpeedInfo（作者）或 action（我们插入的）
                if (hasAuthor)
                {
                    foreach (SpeedInfo si in speeds)
                    {
                        aos.Add(si.AngleOffset);
                        items.Add(si);
                    }
                }

                if (createdSpeeds != null)
                {
                    foreach (object action in createdSpeeds)
                    {
                        if (GameBindings.GetActionFloor(action) == f)
                        {
                            aos.Add(GameBindings.GetActionDouble(action, "angleOffset", 0.0));
                            items.Add(action);
                        }
                    }
                }

                if (items.Count > 0)
                {
                    // 插入排序：稳定（同 ao 保持创建顺序），数量很小无所谓性能
                    for (int a = 1; a < items.Count; a++)
                    {
                        double ao = aos[a];
                        object it = items[a];
                        int b = a - 1;
                        while (b >= 0 && aos[b] > ao)
                        {
                            aos[b + 1] = aos[b];
                            items[b + 1] = items[b];
                            b--;
                        }

                        aos[b + 1] = ao;
                        items[b + 1] = it;
                    }

                    foreach (object item in items)
                    {
                        if (item is SpeedInfo si)
                        {
                            double v = si.Value;
                            if (!si.IsMultiplier && scaledBpm != null && scaledBpm.Contains(si.Action))
                            {
                                v *= m;
                            }

                            cur = si.IsMultiplier ? cur * v : v;
                        }
                        else
                        {
                            cur *= GameBindings.GetActionDouble(item, "bpmMultiplier", 1.0);
                        }
                    }
                }

                double extra = 0.0;
                if (pauseActions.TryGetValue(f, out List<object> pauses))
                {
                    foreach (object pa in pauses)
                    {
                        double du = GameBindings.GetActionDouble(pa, "duration", 0.0);
                        extra += du * (scaledPause != null && scaledPause.Contains(pa) ? m : 1.0);
                    }
                }

                times[f + 1] = times[f] + (beats[f] + extra) * 60.0 / cur;
            }

            return times;
        }

        private static double Mod360(double v)
        {
            return (v % 360.0 + 360.0) % 360.0;
        }

        private static int CountTwirlsBefore(HashSet<int> twirls, int floor)
        {
            int count = 0;
            foreach (int t in twirls)
            {
                if (t < floor)
                {
                    count++;
                }
            }

            return count;
        }

        private static int ParsePlanets(object value)
        {
            if (value == null)
            {
                return 2;
            }

            if (value is int)
            {
                return (int)value;
            }

            string s = value.ToString();
            if (int.TryParse(s, out int num))
            {
                return num;
            }

            switch (s)
            {
                case "TwoPlanets": return 2;
                case "ThreePlanets": return 3;
                case "FourPlanets": return 4;
                case "FivePlanets": return 5;
                default: return 3;
            }
        }

        private class SpeedInfo
        {
            internal double AngleOffset;
            internal bool IsMultiplier;
            internal double Value;
            internal object Action;
        }
    }
}
