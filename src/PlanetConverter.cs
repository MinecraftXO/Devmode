using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;

namespace ADOFAIMemorySwitches
{
    // 任意球数互转（2↔3↔4…）：严格移植 qwertycxz/ADOFAI-2PlanetsTo3Planets 的换算算法。
    //
    // 与早期实现的关键差异：
    //   1. 逐格换算时，前一格角度取「已换算过」的值（早期实现取原始角度，导致从第 3 格起累积偏移）；
    //   2. 球数变化处自动插入 SetSpeed(bpmMultiplier = 旧球数/新球数) 与 MultiPlanet，节奏与 BPM 感知不变；
      //      v2.50.31 起扩成统一公式：作者原生换球段（谱里自带的 变三球/变两球）同样在换球点做速度衔接，
    //      否则整谱变速会把原生三球段拖慢 1.5 倍（实测 3540508961 谱尾漂移 +52.6s）；
    //   3. 处理 Hold 时长换算，以及动作事件上 beatsAhead/beatsBehind/beatsPerMinute/duration 等倍率字段。
    //
    // 算法要点（from → to）：
    //   from_degree = (from - 2) * 180 / from，to_degree = (to - 2) * 180 / to，rate = from / to
    //   非 midspin：degree = (degree - from_degree) * rate + to_degree
    //   midspin  ：degree = degree * rate
    //   新角度 = 前一格新角度 + 180 - degree（顺时针） / degree + 前一格新角度 + 180（逆时针）
    internal static class PlanetConverter
    {
        private const float Midspin = 999f;
        private const int MaxPlanets = 8;

        // 按「时间量」缩放的字段：都是「拍 / 角度」为单位的量（换算后 1 拍 = 1/rate 格，乘 rate 才等效）。
        //
        // 【angleOffset 为什么必须在这里】v2.50.1 补 —— 之前漏了它，实测 CI-X 有 2151 处非零、
        // 等于全谱的动作/特效/装饰动画整体错位。
        //   游戏 `ApplyEventsToFloors`（反编译 23228-23273）把同一格上的事件按 angleOffset 排序后，
        //   相邻两值之差就决定该段的秒数：
        //       float num45 = 60f / bpm;                                        // 秒/拍
        //       float num53 = (下个 angleOffset - 本个 angleOffset) / 180f * num45;
        //   ⇒ **angleOffset 是「以度表示的格内时刻」（180° = 1 拍），不是空间偏移**。
        //   它在编辑器里看着像角度偏移，只是因为它同时被用来旋转事件图标（反编译 166010）。
        //   换算把 BPM 压成 ×rate（2→3 即 0.6667）⇒ 秒/拍变成 1/rate 倍 ⇒ angleOffset 不乘 rate，
        //   每个事件的格内时刻就被拉长 1/rate 倍，整谱与音乐脱节（实测漂移均值 2.3s、最大 102s）。
        //
        // 注意：RepeatEvents 的 repetitions 是「重复次数」（个数，游戏侧 GetInt 读），不在下表 ——
        // 参考实现把它也乘了 rate，导致被重复复制出来的事件（红旋转等）少 1/3，见 ScaleRepeats 的注释。
        // 也**别**把这些加进来（它们不是拍/角度量）：playDuration（毫秒→秒，反编译 68401）、
        // trackColorAnimDuration（墙钟秒）、gapLength / floorCount / trackPulseLength（格数）、repetitions（次数）。
        private static readonly string[] MultiplierKeys =
        {
            "beatsAhead", "beatsBehind", "beatsPerMinute", "duration", "holdMidSoundDelay", "angleOffset"
        };

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal int ConvertedFloors;      // 真正改了球数的格数（区间外不算）
            internal int TotalFloors;          // 全谱格数
            internal int InsertedEvents;
            internal int RemovedEvents;
            internal int Midspins;             // 源谱里的中旋格数
            internal int SpecialTurns;         // 源谱里非 90° 整数倍的转角（60° 类特殊处理）
            internal int SnappedAngles;        // 实际被吸附回网格的处数
            internal int AvoidedTurnarounds;   // 吸附时避开「退化角」的处数（否则会被游戏当成 2 拍整圈掉头）
            internal double SourceBeats;       // 源谱总旋转量（拍）
            internal double TargetBeats;       // 换算后总旋转量（拍）；应等于 SourceBeats × 目标球数倍率
            internal int ScaledRepeats;        // 换算过间距的重复事件数
            internal int ScaledAngleOffsets;   // 换算过格内时刻（angleOffset）的事件数
            internal int NativeSpeedFixes;     // 作者原生换球点上做的速度衔接数（v2.50.31）
            internal int CameraAdapted;        // position 偏移按新几何旋转的运镜数（v2.50.4）
            internal int CameraSkipped;        // 无法适配而原样保留的运镜数（LastPosition / 无 position 等）
            internal string RangeNote = string.Empty;
            internal int PotentialDuplicates;  // 完全重合的格（轨道重复）
            internal int PotentialTangles;     // 近距缠绕
            internal string OverlapFloors = string.Empty;
        }

        private sealed class HoldInfo
        {
            internal int Index;
            internal double Degree;
        }

        private sealed class SpeedInfo
        {
            internal int Index;
            internal string SpeedType;
        }

        private sealed class PlanetEventInfo
        {
            internal int Planets;
        }

        internal static Result Convert(object levelData, int fromPlanets, int toPlanets)
        {
            return Convert(levelData, fromPlanets, toPlanets, true, false);
        }

        // 兼容旧签名（不保留重复事件结构 = 参考算法行为）。Main 走下面带 preserveRepeats 的版本。
        internal static Result Convert(object levelData, int fromPlanets, int toPlanets, bool snapToLattice)
        {
            return Convert(levelData, fromPlanets, toPlanets, snapToLattice, false);
        }

        // snapToLattice：把结果角度吸附到「目标球数允许的角度网格」（步长 90 / 目标球数）。
        // 参考算法假设 2 球转角都是 90° 的倍数，源谱里若有 60°/120° 转角会算出 40°/80° 这类
        // 网格外角度 —— 那种谱面在游戏里球无法正确落地（节奏错位、球不转），吸附后仍是合法网格。
        // preserveRepeats：RepeatEvents 的「次数」原样保留（只换算按拍的 interval），详见 ScaleRepeats。
        internal static Result Convert(object levelData, int fromPlanets, int toPlanets, bool snapToLattice, bool preserveRepeats)
        {
            return Convert(levelData, fromPlanets, toPlanets, snapToLattice, preserveRepeats, null, true);
        }

        // ranges：区间转换（见 PlanetRange）；null / 空 = 整谱转换，与参考工具行为一致。
        // adaptCameraLayout：换算时把作者 MoveCamera 的 position 偏移按新几何旋转（v2.50.4，见 AdaptCameraLayout）。
        internal static Result Convert(object levelData, int fromPlanets, int toPlanets, bool snapToLattice,
            bool preserveRepeats, List<PlanetRange.Range> ranges, bool adaptCameraLayout)
        {
            Result result = new Result();
            if (levelData == null)
            {
                result.Message = "当前没有可转换的关卡数据（需在 scnGame 中游玩关卡）。";
                return result;
            }

            if (fromPlanets == toPlanets)
            {
                result.Message = "起始球数与目标球数相同，无需转换。";
                return result;
            }

            if (fromPlanets < 2 || toPlanets < 2 || fromPlanets > MaxPlanets || toPlanets > MaxPlanets)
            {
                result.Message = "球数需在 2-" + MaxPlanets + " 之间。";
                return result;
            }

            // 旧格式谱面（version < 5，或现代谱面作者打开了 legacySpriteTiles）在游戏加载后 angleData 是
            // 0 格、只有 pathData —— 直接读 angleData 会一律失败。先按游戏自身规则迁移出角度再换算。
            string legacyNote;
            List<float> angleData = GameBindings.EnsureAngleData(levelData, out legacyNote);
            if (angleData == null || angleData.Count < 2)
            {
                result.Message = "无法读取 angleData，或谱面太短。" + GameBindings.DescribeAngleDataProblem(levelData);
                return result;
            }

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                result.Message = "无法读取关卡事件列表（游戏版本可能不兼容）。";
                return result;
            }

            Session session = new Session(angleData, events, fromPlanets, toPlanets, snapToLattice, preserveRepeats,
                ranges, adaptCameraLayout);
            Result converted = session.Run();
            if (converted.Ok && !string.IsNullOrEmpty(legacyNote))
            {
                converted.Message = legacyNote + " " + converted.Message;
            }

            return converted;
        }

        private sealed class Session
        {
            private readonly List<float> angleData;
            private readonly IList events;
            private readonly int length;
            private readonly int fromPlanets;
            private readonly int toPlanets;

            private readonly HashSet<int> twirls = new HashSet<int>();
            private readonly Dictionary<int, HoldInfo> holds = new Dictionary<int, HoldInfo>();
            private readonly Dictionary<int, SpeedInfo> accelerates = new Dictionary<int, SpeedInfo>();
            private readonly Dictionary<int, PlanetEventInfo> multiplanetFloors = new Dictionary<int, PlanetEventInfo>();
            private readonly List<int> originalMultiplanetFloors = new List<int>();

            private int[] planetFrom;
            private int[] planetTo;
            private int insertedEvents;
            private int removedEvents;
            private readonly bool snapToLattice;
            private readonly bool preserveRepeats;
            private readonly List<PlanetRange.Range> ranges;
            private bool[] inRange;
            private int snappedAngles;
            private int turnaroundAvoided;
            // 时间轴自检（v2.49.6）：换算必须满足「成品每格旋转量 = rate × 源谱每格旋转量」。
            // 吸附、退化角强制整圈等任何改动 degree 的行为都会破坏它，所以每格两边都累加、最后比对。
            private double sourceBeats;
            private double targetBeats;
            private int scaledRepeats;
            private int scaledAngleOffsets;
            private int midspins;
            private int specialTurns;
            private int nativeSpeedFixes;   // 作者原生换球点（变三球/变两球）上做的速度衔接数（v2.50.31）
            // 运镜适配（v2.50.4）：换算改变每格旋转量 → 同一处的轨道走向可能完全不同，
            // 作者按旧布局取的景（MoveCamera 的 position 偏移）必须旋到新方向。
            private readonly bool adaptCameraLayout;
            private List<float> sourceAngles;   // 必须在 ConvertAngles 改写 angleData 之前抓快照
            private int cameraAdapted;
            private int cameraKept;      // 换算后球仍在画面内 / 短出画过场 → 原样保留（v2.50.5 / v2.50.10）
            private int cameraFollowBall; // 源谱里球就不在画面内的长演出 → 改写为跟球（v2.50.10 用户拍板「彻底跟球」）
            private int cameraSkipped;

            internal Session(List<float> angleData, IList events, int fromPlanets, int toPlanets, bool snapToLattice,
                bool preserveRepeats, List<PlanetRange.Range> ranges, bool adaptCameraLayout)
            {
                this.angleData = angleData;
                this.events = events;
                this.length = angleData.Count;
                this.fromPlanets = fromPlanets;
                this.toPlanets = toPlanets;
                this.snapToLattice = snapToLattice;
                this.preserveRepeats = preserveRepeats;
                this.ranges = ranges;
                this.adaptCameraLayout = adaptCameraLayout;
            }

            internal Result Run()
            {
                CollectEvents();
                BuildPlanetMap();
                CountSourceSpecialities();
                ScaleEventMultipliers();
                ScaleRepeats();
                sourceAngles = new List<float>(angleData);   // ConvertAngles 会就地改写，先留底
                ConvertAngles();
                if (adaptCameraLayout)
                {
                    AdaptCameraLayout();
                }

                CleanupEvents();

                int converted = 0;
                for (int i = 1; i <= length; i++)
                {
                    if (planetTo[i] != planetFrom[i])
                    {
                        converted++;
                    }
                }

                LevelUntangler.Audit audit = LevelUntangler.Inspect(angleData.ToArray(), null);

                Result result = new Result
                {
                    Ok = true,
                    ConvertedFloors = converted,
                    TotalFloors = length,
                    InsertedEvents = insertedEvents,
                    RemovedEvents = removedEvents,
                    Midspins = midspins,
                    SpecialTurns = specialTurns,
                    SnappedAngles = snappedAngles,
                    AvoidedTurnarounds = turnaroundAvoided,
                    SourceBeats = sourceBeats,
                    TargetBeats = targetBeats,
                    ScaledRepeats = scaledRepeats,
                    ScaledAngleOffsets = scaledAngleOffsets,
                    NativeSpeedFixes = nativeSpeedFixes,
                    CameraAdapted = cameraAdapted,
                    CameraSkipped = cameraSkipped,
                    RangeNote = PlanetRange.Describe(ranges),
                    PotentialDuplicates = audit.Duplicates,
                    PotentialTangles = audit.Tangles,
                    OverlapFloors = audit.Floors,
                };

                StringBuilder message = new StringBuilder();
                message.Append("已按 ").Append(fromPlanets).Append(" 球 → ").Append(toPlanets).Append(" 球换算");
                if (!string.IsNullOrEmpty(result.RangeNote))
                {
                    message.Append("（区间 ").Append(result.RangeNote).Append("）");
                }

                message.Append("：转换 ").Append(converted).Append(" 格（全谱 ").Append(length)
                    .Append(" 格），新增事件 ").Append(insertedEvents)
                    .Append(" 个，清理旧事件 ").Append(removedEvents).Append(" 个。");

                message.Append(" 源谱：中旋 ").Append(midspins).Append(" 格");
                if (specialTurns > 0)
                {
                    message.Append("、非 90° 整数倍转角 ").Append(specialTurns).Append(" 格（60° 类特殊处理");
                    if (snappedAngles > 0)
                    {
                        message.Append("，网格吸附 ").Append(snappedAngles).Append(" 处");
                        if (turnaroundAvoided > 0)
                        {
                            message.Append("（其中 ").Append(turnaroundAvoided).Append(" 处避开退化角，没有被当成 2 拍掉头）");
                        }
                    }
                    else
                    {
                        message.Append("，结果仍落在网格上");
                    }

                    message.Append("）");
                }
                else if (snappedAngles > 0)
                {
                    message.Append("、网格吸附 ").Append(snappedAngles).Append(" 处");
                }

                message.Append("。");

                // 时间轴自检：换算的唯一硬不变量是「成品每格旋转量 = rate × 源谱每格旋转量」，
                // 等价于总旋转量成比例。任何改动 degree 的步骤（角度吸附、退化角强制整圈、
                // Hold 时长改写）都会在这里现形 —— 成品时间轴一旦不成比例，就和原曲全程错位。
                if (sourceBeats > 1e-6)
                {
                    double rate = (double)fromPlanets / toPlanets;
                    double expected = sourceBeats * rate;
                    double deviation = expected > 1e-9 ? (targetBeats - expected) / expected * 100.0 : 0.0;
                    message.Append(" 时间轴自检：源谱 ").Append(sourceBeats.ToString("F3"))
                        .Append(" 拍 → 换算后 ").Append(targetBeats.ToString("F3"))
                        .Append(" 拍（倍率 ×").Append(rate.ToString("F4"))
                        .Append("，偏差 ").Append(deviation.ToString("+0.00;-0.00;0.00")).Append("%）。");
                    if (Math.Abs(deviation) > 0.5)
                    {
                        message.Append(" ⚠ 时间轴偏差过大：成品节奏会与原曲错位，请检查 Settings.xml 里的")
                            .Append(" PlanetConvertSnapToLattice（应为 false）。");
                    }
                }

                if (preserveRepeats)
                {
                    message.Append(" 重复事件 ").Append(scaledRepeats)
                        .Append(" 个已按拍换算间距（repetitions 次数原样保留）。");
                }

                // v2.50.1：angleOffset 是「格内时刻」（180° = 1 拍），必须跟 BPM 一起乘倍率。
                // 漏掉它会让动作/特效/歌词框整体拖慢 1/rate 倍（2→3 球即慢 1.5 倍），和音乐全程错位。
                if (scaledAngleOffsets > 0)
                {
                    message.Append(" 格内时刻 angleOffset ").Append(scaledAngleOffsets)
                        .Append(" 处已按倍率换算（未换算会让动作、特效、歌词框与音乐错位）。");
                }

                // v2.50.31：作者原生换球段（谱里自带的 变三球/变两球）的速度衔接。
                // 不补的话整谱变速会把这些段拖慢/拖快，音乐在段内错位且越拖越远。
                if (nativeSpeedFixes > 0)
                {
                    message.Append(" 原生换球衔接 ").Append(nativeSpeedFixes)
                        .Append(" 处已补速度（作者自带的变三球/变两球段落按源谱原速播放，不被整谱变速拖慢）。");
                }

                // v2.50.5：只修「换算后球会跑出画面」的作者运镜，其余原样保留（用户口径
                // 「有些的镜头作者自己弄的不要改，就只要会超出屏幕的，球尽量居中」）。
                // v2.50.10 追加（用户拍板「彻底跟球」）：源谱里球就不在画面内的长演出改写为跟球。
                if (cameraFollowBall > 0)
                {
                    message.Append(" 运镜：").Append(cameraFollowBall)
                        .Append(" 处作者长演出（球出画 ≥ ").Append(Main.Settings == null ? 8f : Main.Settings.AuthorPerfMinBeats)
                        .Append(" 拍）已改为跟球运镜（镜头回到球上持续跟随，zoom 保留作者取景）");
                    if (cameraAdapted + cameraKept > 0)
                    {
                        message.Append("；");
                    }
                }

                if (cameraAdapted > 0)
                {
                    if (cameraFollowBall == 0)
                    {
                        message.Append(" 运镜：");
                    }

                    message.Append(cameraAdapted)
                        .Append(" 处换算后球会跑出画面，已修正（先把偏移随轨道走向旋转，球仍出屏再把镜头往球收）");
                    if (cameraKept > 0)
                    {
                        message.Append("；");
                    }
                }

                if (cameraKept > 0)
                {
                    if (cameraFollowBall == 0 && cameraAdapted == 0)
                    {
                        message.Append(" 运镜：");
                    }

                    message.Append(cameraKept).Append(" 处作者取景原样保留");
                }

                if (cameraSkipped > 0)
                {
                    message.Append(cameraAdapted + cameraKept + cameraFollowBall > 0 ? "；" : " 运镜：")
                        .Append(cameraSkipped).Append(" 处为跟球/相对上一事件的形态，无需也不会干预");
                }

                if (cameraAdapted + cameraKept + cameraSkipped + cameraFollowBall > 0)
                {
                    message.Append("。");
                }

                if (audit.Duplicates > 0 || audit.Tangles > 0)
                {
                    message.Append(" ⚠ 潜在轨道重叠：完全重合格 ").Append(audit.Duplicates)
                        .Append(" 处、近距缠绕 ").Append(audit.Tangles).Append(" 处");
                    if (!string.IsNullOrEmpty(audit.Floors))
                    {
                        message.Append("（如楼层 ").Append(audit.Floors).Append("）");
                    }

                    message.Append("。");
                }
                else
                {
                    message.Append(" 轨道无重复、无缠绕。");
                }

                result.Message = message.ToString();
                return result;
            }

            // ---------------- 1. 收集事件 ----------------

            private void CollectEvents()
            {
                for (int i = 0; i < events.Count; i++)
                {
                    object action = events[i];
                    if (action == null)
                    {
                        continue;
                    }

                    string eventType = GameBindings.GetActionEventType(action);
                    if (string.IsNullOrEmpty(eventType))
                    {
                        continue;
                    }

                    int floor = GameBindings.GetActionFloor(action);
                    switch (eventType)
                    {
                        case "Twirl":
                            if (floor >= 0)
                            {
                                twirls.Add(floor);
                            }
                            break;
                        case "Hold":
                            holds[floor] = new HoldInfo
                            {
                                Index = i,
                                Degree = GameBindings.GetActionDouble(action, "duration", 0.0) * 360.0,
                            };
                            break;
                        case "MultiPlanet":
                            multiplanetFloors[floor] = new PlanetEventInfo { Planets = ParsePlanets(action) };
                            originalMultiplanetFloors.Add(floor);
                            break;
                        case "SetSpeed":
                            accelerates[floor] = new SpeedInfo
                            {
                                Index = i,
                                // speedType 在游戏里是枚举，必须走 GetActionText（ToString）而不是 as string，
                                // 否则读到 null、后续「是否 Multiplier」的判断全部落空。
                                SpeedType = GameBindings.GetActionText(action, "speedType"),
                            };
                            break;
                    }
                }
            }

            private static int ParsePlanets(object action)
            {
                object value = GameBindings.GetActionValue(action, "planets");
                if (value == null)
                {
                    return 2;
                }

                string text = value as string;
                if (!string.IsNullOrEmpty(text))
                {
                    if (int.TryParse(text, out int parsed))
                    {
                        return parsed;
                    }

                    switch (text)
                    {
                        case "TwoPlanets": return 2;
                        case "ThreePlanets": return 3;
                        case "FourPlanets": return 4;
                        case "FivePlanets": return 5;
                        case "SixPlanets": return 6;
                        case "SevenPlanets": return 7;
                        case "EightPlanets": return 8;
                        default: return 2;
                    }
                }

                try
                {
                    // 注意：本类自身有 Convert(...) 方法，会遮蔽 System.Convert，必须全限定。
                    return System.Convert.ToInt32(value);
                }
                catch (Exception)
                {
                    return 2;
                }
            }

            // ---------------- 2. 每格球数表 ----------------

            private void BuildPlanetMap()
            {
                planetFrom = new int[length + 1];
                int current = fromPlanets;
                for (int i = 0; i <= length; i++)
                {
                    if (multiplanetFloors.TryGetValue(i, out PlanetEventInfo info) && info.Planets >= 2)
                    {
                        current = info.Planets;
                    }

                    planetFrom[i] = current;
                }

                // 目标球数：整谱转换 = 第 1 格起到末格全换（参考工具行为）；
                // 有区间 = 区间内换成该区间的球数、区间外原样保持（spec 第 7 条）。
                planetTo = PlanetRange.BuildTargets(planetFrom, length, toPlanets, ranges, out inRange);
            }

            // 源谱「特殊处」统计（必须在换算前跑）：中旋格数、非 90° 整数倍的转角数。
            // 参考算法假设 2 球转角都是 90° 的倍数；非 90° 倍数（60°/120°…）换算后会落到
            // 目标球数网格之外，只能靠网格吸附归位 —— 就是 spec 里说的「60° 特殊处理」。
            private void CountSourceSpecialities()
            {
                for (int i = 0; i < length; i++)
                {
                    if (angleData[i] == Midspin)
                    {
                        midspins++;
                        continue;
                    }

                    if (i == 0 || angleData[i - 1] == Midspin)
                    {
                        continue;
                    }

                    double turn = Math.Abs(Mod(angleData[i] - angleData[i - 1] + 180.0, 360.0) - 180.0);
                    double rest = Mod(turn, 90.0);
                    if (rest > 1e-6 && Math.Abs(rest - 90.0) > 1e-6)
                    {
                        specialTurns++;
                    }
                }
            }

            // ---------------- 3. 动作事件倍率缩放 ----------------

            private void ScaleEventMultipliers()
            {
                for (int i = 0; i < events.Count; i++)
                {
                    object action = events[i];
                    if (action == null)
                    {
                        continue;
                    }

                    int floor = GameBindings.GetActionFloor(action);
                    if (floor < 0 || floor > length)
                    {
                        continue;
                    }

                    double rate = (double)planetFrom[floor] / planetTo[floor];
                    if (Math.Abs(rate - 1.0) < 1e-9)
                    {
                        continue;
                    }

                    // Pause（暂停 N 拍）的 duration **照常乘倍率** —— 这才是「原速停顿」：
                    // 换算在球数变化的那一格插入了 SetSpeed(bpmMultiplier = rate)，于是换算后每拍的实际秒数
                    // 变成原来的 1/rate 倍；duration 也乘 rate 正好抵消，换算前后这一处暂停的**实时秒数完全一致**
                    // （占多少拍会变，但那无所谓）。
                    // v2.49.0 曾试过「保持作者原值、不缩放」，实测停顿被拉长到原谱的 1.5 倍，已否决；v2.49.1 起恢复缩放。
                    foreach (string key in MultiplierKeys)
                    {
                        object value = GameBindings.GetActionValue(action, key);
                        if (value == null)
                        {
                            continue;
                        }

                        // 只统计「真的动过」的格内时刻，方便换算消息里给出证据（0 缩放等于没动）。
                        if (key == "angleOffset"
                            && Math.Abs(GameBindings.GetActionDouble(action, key, 0.0)) > 1e-9)
                        {
                            scaledAngleOffsets++;
                        }

                        GameBindings.SetActionValue(action, key, ScaleNumeric(value, rate));
                    }
                }
            }

            // ---------------- 3b. 重复事件（RepeatEvents）的换算 ----------------
            //
            // 游戏侧（dnlib 实证）RepeatType{Beat=0, Floor=1}：
            //   Beat 型：重复次数 = repetitions（GetInt 读），间距按「拍」算（interval，GetFloat 读）；
            //   Floor 型：重复次数 = floorCount，间距 = interval（按「格」算）。
            // 所以 repetitions 是「个数」，不是时间量：参考实现把它一并乘了 rate（128 → 85.33），
            // 引擎按取整只触发 85 次 → 被重复复制出来的 Twirl（编辑器里的红旋转）等事件整批少 1/3。
            // 这里：次数原样保留；Beat 型的 interval ×rate（换算后 1 拍 = 1/rate 格，乘 rate 才等效）。
            private void ScaleRepeats()
            {
                if (!preserveRepeats)
                {
                    return;
                }

                for (int i = 0; i < events.Count; i++)
                {
                    object action = events[i];
                    if (action == null || GameBindings.GetActionEventType(action) != "RepeatEvents")
                    {
                        continue;
                    }

                    int floor = GameBindings.GetActionFloor(action);
                    if (floor < 0 || floor > length)
                    {
                        continue;
                    }

                    double rate = (double)planetFrom[floor] / planetTo[floor];
                    if (Math.Abs(rate - 1.0) < 1e-9)
                    {
                        continue;
                    }

                    // 按格重复（Floor）的 interval 是格数，直接保留；只有按拍重复才换算间距。
                    if (IsFloorRepeat(GameBindings.GetActionText(action, "repeatType")))
                    {
                        continue;
                    }

                    object interval = GameBindings.GetActionValue(action, "interval");
                    if (interval == null)
                    {
                        continue;
                    }

                    GameBindings.SetActionValue(action, "interval", ScaleNumeric(interval, rate));
                    scaledRepeats++;
                }
            }

            // repeatType 在游戏里是 RepeatType 枚举（Beat=0 / Floor=1），谱面 JSON 里是字符串，
            // 走 GetActionText（内部 ToString）两种形态都能读到；读不到（缺字段）时按枚举默认值 Beat 处理。
            private static bool IsFloorRepeat(string repeatType)
            {
                return !string.IsNullOrEmpty(repeatType)
                    && repeatType.IndexOf("floor", StringComparison.OrdinalIgnoreCase) >= 0;
            }

            // ---------------- 4. 逐格换算角度 ----------------

            private void ConvertAngles()
            {
                bool clockwise = true;
                float oldAngle = Midspin;
                int oldPlanets = fromPlanets;

                for (int i = 0; i < length; i++)
                {
                    if (twirls.Contains(i))
                    {
                        clockwise = !clockwise;
                    }

                    float angle = angleData[i];
                    if (angle != Midspin)
                    {
                        if (i > 0)
                        {
                            ComputeAngle(i, angle, clockwise, oldAngle, oldPlanets);
                        }

                        oldAngle = angle;
                        oldPlanets = planetTo[i];
                    }
                }
            }

            private void ComputeAngle(int index, float angle, bool clockwise, float oldAngle, int oldPlanets)
            {
                bool midspin = angleData[index - 1] == Midspin;
                double baseAngle = midspin ? oldAngle : oldAngle + 180.0;
                double degree = Mod(Math.Round(clockwise ? baseAngle - angle : angle - baseAngle, 2), 360.0);
                if (degree == 0.0)
                {
                    degree = 360.0;
                }

                int from = planetFrom[index];
                int to = planetTo[index];
                if (from != to)
                {
                    // degree 此刻 = 源谱这一格的旋转量（度数，0 已被换成 360）；下面会被就地改写成
                    // 目标球数的旋转量。留一份原始值给时间轴自检用。
                    double sourceSwept = degree;
                    double fromDegree = (from - 2) * 180.0 / from;
                    double toDegree = (to - 2) * 180.0 / to;
                    double rate = (double)from / to;
                    degree = midspin ? degree * rate : (degree - fromDegree) * rate + toDegree;

                    // 网格吸附（**默认关闭**，见 Settings.PlanetConvertSnapToLattice 的说明）：
                    // 这里的 degree 会在函数末尾被用来「从上格递推重建」本格角度，于是成品的每格
                    // 旋转量恰好 = degree - invAngle。所以只要动了 degree，每格旋转量就跟着变，
                    // 而「每格旋转量 = rate × 源谱旋转量」是换算唯一的硬不变量 —— 吸附 = 逐格累积
                    // 的节奏误差（实测 CETX-X：不吸附 132.25 s、吸附 143.50 s，源谱 132.38 s）。
                    // 保留此分支只为诊断对比：默认 false，面板无入口，不要打开。
                    if (snapToLattice && to > 0)
                    {
                        double lattice = 90.0 / to;

                        // 「退化角」：swept = (degree - invAngle) mod 360 恰为 0 时，游戏会把它当作
                        // 整圈掉头并强制 2 拍（反编译 CalculateSingleFloorAngleLength：|swept| <= 1e-6
                        // 或 >= 2π-eps → num2 = 2π 且 cf.turnaround = true）。3 球是 60°、4 球是 90°。
                        // 吸附落在这里的代价最大（0.125 拍的小碎步 → 2 拍全旋），所以下面要挪开。
                        double invAngle = (to - 2) * 180.0 / to;

                        // 沿用 C# 默认的 Math.Round（银行家舍入，ToEven），保证吸附分支只把
                        // 「本来就不在网格上」的角度挪动、不额外改写中点两侧的格点。
                        double snapped = Math.Round(degree / lattice) * lattice;

                        double snappedSwept = Mod(snapped - invAngle, 360.0);
                        if (snappedSwept <= 1e-6 || snappedSwept >= 360.0 - 1e-6)
                        {
                            // 退而求其次：在相邻两个格点里挑「swept 更接近未吸附值」的那个。
                            double up = Mod(snapped + lattice, 360.0);
                            double down = Mod(snapped - lattice, 360.0);
                            double target = Mod(degree - invAngle, 360.0);

                            double upGap = Math.Abs(Mod(Mod(up - invAngle, 360.0) - target, 360.0));
                            double downGap = Math.Abs(Mod(Mod(down - invAngle, 360.0) - target, 360.0));
                            upGap = Math.Min(upGap, 360.0 - upGap);
                            downGap = Math.Min(downGap, 360.0 - downGap);

                            snapped = upGap <= downGap ? up : down;
                            turnaroundAvoided++;
                        }

                        if (Math.Abs(snapped - degree) > 1e-6)
                        {
                            degree = Mod(snapped, 360.0);
                            snappedAngles++;
                        }
                    }

                    if (holds.TryGetValue(index, out HoldInfo hold))
                    {
                        double holdDegree = degree + (hold.Degree + (degree <= fromDegree ? 360.0 : 0.0)) * rate;
                        degree = Mod(holdDegree, 360.0);
                        double duration = Math.Floor((holdDegree - (degree <= toDegree ? 360.0 : 0.0)) / 360.0);
                        object holdAction = GetEvent(hold.Index);
                        if (holdAction != null)
                        {
                            GameBindings.SetActionValue(holdAction, "duration", (int)duration);
                        }
                    }

                    // 时间轴自检：源谱旋转量 vs 换算后旋转量（1 拍 = 180°，与游戏 AngleToTime 同口径）。
                    // ⚠ 这里**不能**直接把 degree 当旋转量。degree = mod(180 + 上格角 − 本格角, 360)，
                    // 是个与球数无关的量；游戏反编译 CalculateSingleFloorAngleLength 里，本格真正走的
                    // 旋转量是 swept = mod(degree − invAngle(球数), 360)，invAngle(3 球) = 60°。
                    // v2.49.6 漏减这一项，于是 3 球成品每格凭空多算 60°：CI-X 609 格 → 假报
                    // 465.333 拍（真值 265.333），偏差 +75.38%，把「换算没坏」误报成「比例不对」。
                    sourceBeats += ActualSwept(sourceSwept, fromDegree, midspin) / 180.0;
                    targetBeats += ActualSwept(degree, toDegree, midspin) / 180.0;
                }

                // 变速补偿统一公式（v2.50.31 重写；旧判据「成品换球才补偿」漏掉了作者原生换球段）：
                //
                // 换算系数 c = 成品这一格相对源谱需要的 BPM 因子：
                //   源球数 == 目标球数（作者原生段，如谱里自带的 变三球 段）→ 1（必须按源谱原速播放）；
                //   否则 → from/to（2→3 = 2/3：成品 BPM 压到源谱的 2/3 才能与源谱同时长）。
                //
                // 成品在格 index 需要的乘数变化 = c[index] / c[上一格]：
                //   · 只有成品换球（整谱 2→3 的第 1 格）→ = previousTo/to，与旧实现完全一致；
                //   · 只有源谱换球（作者原生 变三球/变两球）→ 进原生段 ×(to/from) 补回、出原生段
                //     ×(from/to) 再压下 —— 不补的话模组第 1 格的 ×2/3 会把作者原生三球段拖慢
                //     1.5 倍（实测 3540508961：7 个原生段，谱尾漂移 +52.6s，音乐全程错位）；
                //   · 成品与源谱同时换 → 合并因子（旧实现按 previousTo/to 算是错的）。
                //
                // v2.49.2 的「二次换算不连乘」守卫被此式自然吸收：对已是目标球数的谱再换算时
                // c 恒为 1 → rate = 1 → 不插事件也不改作者乘数。
                //
                // 作者自带的 Multiplier 型 SetSpeed 按同一因子缩放；Bpm 型（绝对 BPM）不用缩放 ——
                // 它直接定死绝对速度，而 ScaleEventMultipliers 已把它的 beatsPerMinute 按
                // planetFrom/planetTo（= c[index]）缩放，成品落到 c[index] × 源谱 BPM，正好是需求值。
                bool midspinPrev = midspin && index >= 2;
                int previousTo = midspinPrev ? planetTo[index - 2] : planetTo[index - 1];
                int previousFrom = midspinPrev ? planetFrom[index - 2] : planetFrom[index - 1];
                double cNow = planetFrom[index] == to ? 1.0 : (double)planetFrom[index] / to;
                double cPrev = previousFrom == previousTo ? 1.0 : (double)previousFrom / previousTo;
                // 注意：本方法上方 from != to 分支已有一个局部变量 rate（角度换算倍率），
                // 这里的衔接因子必须另起名字，否则 CS0136。
                double linkRate = cNow / cPrev;
                bool productSwitch = to != oldPlanets && planetFrom[index] != to;
                bool speedChange = Math.Abs(linkRate - 1.0) > 1e-9;
                if (productSwitch || speedChange)
                {
                    if (speedChange && accelerates.TryGetValue(index, out SpeedInfo speed)
                        && IsMultiplierSpeed(speed.SpeedType))
                    {
                        object speedAction = GetEvent(speed.Index);
                        if (speedAction != null)
                        {
                            double multiplier = GameBindings.GetActionDouble(speedAction, "bpmMultiplier", 1.0) * linkRate;
                            GameBindings.SetActionValue(speedAction, "bpmMultiplier", multiplier);
                        }
                    }
                    else if (speedChange && !accelerates.ContainsKey(index))
                    {
                        AddEvent(index, "SetSpeed", new Dictionary<string, object>
                        {
                            { "speedType", "Multiplier" },
                            { "bpmMultiplier", linkRate },
                            { "beatsPerMinute", 100 },
                        });
                    }

                    if (productSwitch)
                    {
                        AddEvent(index, "MultiPlanet", new Dictionary<string, object> { { "planets", to } });
                    }

                    // 统计：纯源谱换球点（作者原生 变三球/变两球）上做的速度衔接数，写给换算报告。
                    if (speedChange && previousFrom != planetFrom[index])
                    {
                        nativeSpeedFixes++;
                    }
                }

                double lastAngle = midspin && index >= 2 ? angleData[index - 2] : angleData[index - 1] + 180.0;
                double newAngle = Mod(Math.Round(clockwise ? lastAngle - degree : degree + lastAngle, 2), 360.0);
                angleData[index] = (float)Math.Round(newAngle, 2);
            }

            // ---------------- 4b. 作者运镜按新几何适配（v2.50.4 建，v2.50.5 按用户口径收窄） ----------------
            //
            // 游戏侧证据（ffxCameraPlus.StartEffect，反编译 69028-69062）：
            //   CamMovementType.Tile    → finalPos = 偏移 + floorPos（世界轴直接相加，不随轨道朝向旋转）；
            //   CamMovementType.Global  → finalPos = 偏移（世界轴绝对点）；
            //   CamMovementType.Player  → finalPos = 偏移（跟球模式，镜头永远钉在球旁固定偏移处）。
            // 换算不变量「成品每格旋转量 = rate × 源谱」⇒ 同一格的轨道走向换算后可能完全不同。
            //
            // v2.50.5 用户口径（原话）：「有些的镜头作者自己弄的不要改，就只要会超出屏幕的，球尽量居中」。
            // ⇒ 只干预**换算后球会跑出画面**的镜头；其余一律原样保留：
            //   1) Player / LastPosition / 无 relativeTo / 无 position → 不碰（Player 是跟球，球的屏幕位置恒定）；
            //   2) 源谱里球本来就不在画面内（作者故意拍景）→ 不碰；
            //   3) 换算后球仍在画面内 → 不碰；
            //   4) 换算后球出画面 → 修：先把偏移按轨道走向夹角 Δ 旋转（保留作者的取景关系），
            //      仍出画面再把镜头往球收（球距屏心压到 ≤ 半屏一半 =「球尽量居中」）。
            // 屏幕矩形（反编译 25920 / 69147）：orthographicSize = 5 × userSizeMultiplier × (zoom/100)，
            // userSizeMultiplier 按 1；半高 = 5 × zoom/100，半宽 = 半高 × 16/9。
            private void AdaptCameraLayout()
            {
                List<UnityEngine.Vector2> sourcePos = BuildPositions(sourceAngles);
                List<UnityEngine.Vector2> convertedPos = BuildPositions(angleData);

                // zoom 时间线：每个 MoveCamera 的 zoom（百分比）→ zoomSize = zoom/100，
                // 状态型（不写 zoom 的镜头事件沿用之前的 zoomSize）。
                List<KeyValuePair<int, float>> zoomTimeline = new List<KeyValuePair<int, float>>();
                for (int i = 0; i < events.Count; i++)
                {
                    object scan = events[i];
                    if (scan == null || GameBindings.GetActionEventType(scan) != "MoveCamera")
                    {
                        continue;
                    }

                    object zoomValue = GameBindings.GetActionValue(scan, "zoom");
                    if (zoomValue == null)
                    {
                        continue;
                    }

                    float zoomFactor = (float)(GameBindings.GetActionDouble(scan, "zoom", 100.0) / 100.0);
                    if (zoomFactor < 0.2f)
                    {
                        zoomFactor = 0.2f;
                    }

                    zoomTimeline.Add(new KeyValuePair<int, float>(GameBindings.GetActionFloor(scan), zoomFactor));
                }

                zoomTimeline.Sort((a, b) => a.Key.CompareTo(b.Key));

                for (int i = 0; i < events.Count; i++)
                {
                    object action = events[i];
                    if (action == null || GameBindings.GetActionEventType(action) != "MoveCamera")
                    {
                        continue;
                    }

                    string relativeTo = GameBindings.GetActionText(action, "relativeTo");
                    bool isTile = relativeTo == "Tile";
                    bool isGlobal = relativeTo == "Global";
                    if (!isTile && !isGlobal)
                    {
                        // Player（跟球，球恒在固定屏幕偏移）/ LastPosition / 缺省（运行时才继承）→ 不碰。
                        cameraSkipped++;
                        continue;
                    }

                    object rawPosition = GameBindings.GetActionValue(action, "position");
                    if (!(rawPosition is UnityEngine.Vector2 position)
                        || float.IsNaN(position.x) || float.IsNaN(position.y))
                    {
                        cameraSkipped++;
                        continue;
                    }

                    int floor = Math.Min(GameBindings.GetActionFloor(action), length - 1);
                    double rate = (double)planetFrom[floor] / planetTo[floor];
                    if (Math.Abs(rate - 1.0) < 1e-9)
                    {
                        continue;   // 区间外 / 源球数就是目标球数：几何没变
                    }

                    double duration = GameBindings.GetActionDouble(action, "duration", 0.0);
                    int convertedSpan = Math.Max(1, (int)Math.Round(duration));
                    int sourceSpan = Math.Max(1, (int)Math.Round(duration / rate));

                    // 本事件生效期间的 zoomSize：自己写了 zoom 用自己的，否则用之前最近的镜头事件留下的。
                    object ownZoom = GameBindings.GetActionValue(action, "zoom");
                    float zoomFactor = 1f;
                    if (ownZoom != null)
                    {
                        zoomFactor = (float)(GameBindings.GetActionDouble(action, "zoom", 100.0) / 100.0);
                        if (zoomFactor < 0.2f)
                        {
                            zoomFactor = 0.2f;
                        }
                    }
                    else
                    {
                        for (int z = zoomTimeline.Count - 1; z >= 0; z--)
                        {
                            if (zoomTimeline[z].Key <= floor)
                            {
                                zoomFactor = zoomTimeline[z].Value;
                                break;
                            }
                        }
                    }

                    float halfH = 5f * zoomFactor;
                    float halfW = halfH * (16f / 9f);
                    float limitW = halfW * 0.9f;
                    float limitH = halfH * 0.9f;
                    float centerW = halfW * 0.5f;
                    float centerH = halfH * 0.5f;

                    UnityEngine.Vector2 sourceMid = sourcePos[Math.Min(floor + sourceSpan / 2, length - 1)];
                    UnityEngine.Vector2 sourceFar = sourcePos[Math.Min(floor + sourceSpan, length - 1)];
                    UnityEngine.Vector2 convertedMid = convertedPos[Math.Min(floor + convertedSpan / 2, length - 1)];
                    UnityEngine.Vector2 convertedFar = convertedPos[Math.Min(floor + convertedSpan, length - 1)];

                    UnityEngine.Vector2 sourceCam = isTile ? sourcePos[floor] + position : position;
                    if (!InRect(sourceCam, sourceMid, limitW, limitH) || !InRect(sourceCam, sourceFar, limitW, limitH))
                    {
                        // 作者在源谱里就没把球框进画面。v2.50.10 用户拍板「彻底跟球」：
                        // 长演出（球出画 ≥ AuthorPerfMinBeats 成品拍，如 CI-X 开场 29 拍看「灵魂」飞天）
                        // 改写成 relativeTo=Player + position=[0,0]，镜头回到球上持续跟随，zoom 保留作者取景，
                        // 下一个作者镜头事件照常接管；短急甩 / 快速过场仍原样保留（v2.50.5 口径）。
                        if (Main.Settings != null && Main.Settings.AuthorPerfFollowBall
                            && duration >= Main.Settings.AuthorPerfMinBeats)
                        {
                            GameBindings.SetActionValue(action, "relativeTo", "Player");
                            GameBindings.SetActionValue(action, "position", UnityEngine.Vector2.zero);
                            // v2.49.x 固定 1 拍回锚；v2.50.14（用户口径「强制的视角要提前做的自然一点，
                            // 不然疑惑闪左闪右」）改 AuthorPerfReturnBeats（默认 4 拍）：1 拍从几十格外
                            // 拽回球 = 急闪，4 拍是「球出画多等一小会儿」换「回中不闪」的折中，可调。
                            double returnBeats = Main.Settings.AuthorPerfReturnBeats > 0.5f
                                ? Main.Settings.AuthorPerfReturnBeats : 4.0;
                            GameBindings.SetActionValue(action, "duration", returnBeats);
                            // v2.50.16（用户口径「让运镜更自然一点」）：缺省 ease = Linear = 静止→全速→急停；
                            // InOutQuad 让回锚的起步和到位都缓下来。
                            GameBindings.SetActionValue(action, "ease", "InOutQuad");
                            cameraFollowBall++;
                        }
                        else
                        {
                            cameraKept++;
                        }

                        continue;
                    }

                    UnityEngine.Vector2 convertedCamOriginal = isTile ? convertedPos[floor] + position : position;
                    if (InRect(convertedCamOriginal, convertedMid, limitW, limitH)
                        && InRect(convertedCamOriginal, convertedFar, limitW, limitH))
                    {
                        // 换算后球仍在画面内 → 作者运镜原样保留。
                        cameraKept++;
                        continue;
                    }

                    // 球会出画面 → 修。第一步：偏移按轨道走向夹角 Δ 旋转（Global 先按新方块位置重锚定），
                    // 保留作者「沿轨道看」的取景关系。
                    UnityEngine.Vector2 sourceDir = DirectionAt(sourcePos, floor, sourceSpan);
                    UnityEngine.Vector2 convertedDir = DirectionAt(convertedPos, floor, convertedSpan);
                    double delta = 0.0;
                    if (sourceDir.sqrMagnitude > 1e-9f && convertedDir.sqrMagnitude > 1e-9f)
                    {
                        delta = Math.Atan2(convertedDir.y, convertedDir.x) - Math.Atan2(sourceDir.y, sourceDir.x);
                    }

                    UnityEngine.Vector2 newOffset;
                    if (isTile)
                    {
                        newOffset = Math.Abs(delta) > 0.5 * Math.PI / 180.0 ? Rotate(position, delta) : position;
                    }
                    else
                    {
                        newOffset = Math.Abs(delta) > 0.5 * Math.PI / 180.0
                            ? convertedPos[floor] + Rotate(position - sourcePos[floor], delta)
                            : position;
                    }

                    // 第二步：旋转后球仍出画面 → 镜头往球收（球距屏心 ≤ 半屏一半，「球尽量居中」）。
                    UnityEngine.Vector2 camAfterRotate = isTile ? convertedPos[floor] + newOffset : newOffset;
                    UnityEngine.Vector2 ballWorst =
                        Excess(camAfterRotate, convertedMid, limitW, limitH)
                        >= Excess(camAfterRotate, convertedFar, limitW, limitH) ? convertedMid : convertedFar;
                    if (!InRect(camAfterRotate, ballWorst, limitW, limitH))
                    {
                        UnityEngine.Vector2 relative = camAfterRotate - ballWorst;
                        float scale = 1f;
                        if (Math.Abs(relative.x) > centerW)
                        {
                            scale = Math.Min(scale, centerW / Math.Abs(relative.x));
                        }

                        if (Math.Abs(relative.y) > centerH)
                        {
                            scale = Math.Min(scale, centerH / Math.Abs(relative.y));
                        }

                        UnityEngine.Vector2 camCentered = ballWorst + relative * scale;
                        newOffset = isTile ? camCentered - convertedPos[floor] : camCentered;
                    }

                    GameBindings.SetActionValue(action, "position", newOffset);
                    cameraAdapted++;

                    // 显式非 0 的 rotation（取景朝向）同步加 Δ。
                    object rawRotation = GameBindings.GetActionValue(action, "rotation");
                    if (rawRotation != null && Math.Abs(delta) > 0.5 * Math.PI / 180.0)
                    {
                        double rotationValue = GameBindings.GetActionDouble(action, "rotation", 0.0);
                        if (Math.Abs(rotationValue) > 1e-3)
                        {
                            GameBindings.SetActionValue(action, "rotation", (float)(rotationValue + delta * 180.0 / Math.PI));
                        }
                    }
                }
            }

            // 屏幕内判定（带余量的矩形）。
            private static bool InRect(UnityEngine.Vector2 cam, UnityEngine.Vector2 ball, float limitW, float limitH)
            {
                return Math.Abs(ball.x - cam.x) <= limitW && Math.Abs(ball.y - cam.y) <= limitH;
            }

            // 球出画面的「超出程度」（归一化），用于挑最坏的球位置。
            private static float Excess(UnityEngine.Vector2 cam, UnityEngine.Vector2 ball, float limitW, float limitH)
            {
                float ex = Math.Abs(ball.x - cam.x) / limitW;
                float ey = Math.Abs(ball.y - cam.y) / limitH;
                return Math.Max(ex, ey);
            }

            // 游戏口径的方块坐标：pos[k+1] − pos[k] = (cos a, sin a)，a = angleData[k]（度）。
            // 依据：InstantiateFloatFloors 里 num3 = (0 − angle + 90)·π/180，
            // getVectorFromAngle(num3, radius) = (sin·r, cos·r) ⇒ (cos a, sin a)。
            // angleData[k] == Midspin（中旋）不前进，与前一格同位置。
            private static List<UnityEngine.Vector2> BuildPositions(List<float> angles)
            {
                List<UnityEngine.Vector2> positions = new List<UnityEngine.Vector2>(angles.Count)
                {
                    UnityEngine.Vector2.zero,
                };

                for (int k = 1; k < angles.Count; k++)
                {
                    float angle = angles[k - 1];
                    if (angle == Midspin)
                    {
                        positions.Add(positions[k - 1]);
                        continue;
                    }

                    double rad = angle * Math.PI / 180.0;
                    positions.Add(positions[k - 1] + new UnityEngine.Vector2((float)Math.Cos(rad), (float)Math.Sin(rad)));
                }

                return positions;
            }

            // 事件期间轨道走向：从 floor 往前 span 格；退化（全是中旋）退回来向。
            private static UnityEngine.Vector2 DirectionAt(List<UnityEngine.Vector2> positions, int floor, int span)
            {
                int target = Math.Min(floor + span, positions.Count - 1);
                UnityEngine.Vector2 delta = positions[target] - positions[floor];
                if (delta.sqrMagnitude > 1e-9f)
                {
                    return delta;
                }

                int previous = Math.Max(floor - 1, 0);
                delta = positions[floor] - positions[previous];
                return delta;
            }

            private static UnityEngine.Vector2 Rotate(UnityEngine.Vector2 vector, double rad)
            {
                double cos = Math.Cos(rad);
                double sin = Math.Sin(rad);
                return new UnityEngine.Vector2(
                    (float)(vector.x * cos - vector.y * sin),
                    (float)(vector.x * sin + vector.y * cos));
            }

            // ---------------- 5. 清理无用事件 ----------------

            private void CleanupEvents()
            {
                List<object> toRemove = new List<object>();

                // 参考工具在收集阶段就把所有原始 MultiPlanet 记为「无用」，最后统一移除；
                // 换算后的球数由新插入的 MultiPlanet（+ SetSpeed）决定，因此这里一律移除原始事件。
                foreach (int floor in originalMultiplanetFloors)
                {
                    if (floor < 0 || floor > length)
                    {
                        continue;
                    }

                    // 区间外保持原球数：那里的作者 MultiPlanet 必须留下（否则会丢掉换球点）。
                    if (inRange != null && !inRange[floor])
                    {
                        continue;
                    }

                    // 源谱这一格本来就等于目标球数 = 本格无需换算（v2.49.3 修）。
                    // 这种格子上方不会再补插新的 MultiPlanet（见 ComputeAngle 的同一判据），
                    // 所以必须留下作者的：否则「删了又不补」= 成品整张谱都没有换球事件，
                    // 游戏按默认 2 球去读三球的角度数据 → 加载/播放直接失败。
                    // 触发场景：对已经是三球的成品（_三球）再换算一次（此时全谱 planetFrom == planetTo）。
                    if (floor < planetFrom.Length && floor < planetTo.Length && planetFrom[floor] == planetTo[floor])
                    {
                        continue;
                    }

                    object action = FindEventAt(floor, "MultiPlanet");
                    if (action != null && !toRemove.Contains(action))
                    {
                        toRemove.Add(action);
                    }
                }

                // 倍率变成 1 的 Multiplier 型 SetSpeed。
                for (int i = 0; i < events.Count; i++)
                {
                    object action = events[i];
                    if (action == null || toRemove.Contains(action))
                    {
                        continue;
                    }

                    if (GameBindings.GetActionEventType(action) != "SetSpeed")
                    {
                        continue;
                    }

                    string speedType = GameBindings.GetActionText(action, "speedType");
                    if (!IsMultiplierSpeed(speedType))
                    {
                        continue;
                    }

                    int speedFloor = GameBindings.GetActionFloor(action);
                    if (inRange != null && (speedFloor < 0 || speedFloor > length || !inRange[speedFloor]))
                    {
                        continue;
                    }

                    if (Math.Abs(GameBindings.GetActionDouble(action, "bpmMultiplier", 1.0) - 1.0) < 1e-9)
                    {
                        toRemove.Add(action);
                    }
                }

                foreach (object action in toRemove)
                {
                    // IList.Remove 返回 void（不是 bool），需先判断再移除。
                    if (!events.Contains(action))
                    {
                        continue;
                    }

                    events.Remove(action);
                    removedEvents++;
                }
            }

            // ---------------- 工具方法 ----------------

            private object GetEvent(int index)
            {
                if (index < 0 || index >= events.Count)
                {
                    return null;
                }

                return events[index];
            }

            private object FindEventAt(int floor, string eventType)
            {
                for (int i = 0; i < events.Count; i++)
                {
                    object action = events[i];
                    if (action == null)
                    {
                        continue;
                    }

                    if (GameBindings.GetActionFloor(action) == floor
                        && GameBindings.GetActionEventType(action) == eventType)
                    {
                        return action;
                    }
                }

                return null;
            }

            private void AddEvent(int floor, string eventType, Dictionary<string, object> data)
            {
                object created = GameBindings.CreateAction(floor, eventType, data);
                if (created == null)
                {
                    return;
                }

                events.Add(created);
                insertedEvents++;
            }

            private static double Mod(double value, double modulus)
            {
                double result = value % modulus;
                return result < 0 ? result + modulus : result;
            }

            // 与反编译 CalculateSingleFloorAngleLength 同口径：本格**实际**走掉的旋转量。
            //   swept = mod(S − invAngle, 360)   S = ComputeAngle 里的 degree（与球数无关）
            // 退化到 0 / 整圈时，游戏把这一格当成「整圈掉头」强制 2 拍（midspin 除外，记 0）。
            // invAngle(2 球) = 0°、3 球 = 60°、4 球 = 90°；midspin 那一格游戏不扣 invAngle。
            private static double ActualSwept(double s, double invAngle, bool midspin)
            {
                double swept = Mod(s - (midspin ? 0.0 : invAngle), 360.0);
                if (swept <= 1e-6 || swept >= 360.0 - 1e-6)
                {
                    return midspin ? 0.0 : 360.0;
                }
                return swept;
            }

            // speedType 判断：不区分大小写地看是否含 "multiplier"。
            // 游戏里 speedType 是枚举（ToString 得 "Bpm"/"Multiplier"），谱面 JSON 里是字符串，
            // 两种形态都能命中；只判 equals "Bpm" 会把读不到值的情况误当 Multiplier。
            private static bool IsMultiplierSpeed(string speedType)
            {
                return !string.IsNullOrEmpty(speedType)
                    && speedType.IndexOf("multiplier", StringComparison.OrdinalIgnoreCase) >= 0;
            }

            // 参考工具用 `value *= rate`（int * float → float），数值等价。
            // 这里保持数值一致，仅在「原值为整数且缩放后仍是整数值」时保留整数形态，
            // 其余情况回退为 double，避免像 duration 2 * 2/3 被截断成 1。
            private static object ScaleNumeric(object original, double factor)
            {
                double scaled = System.Convert.ToDouble(original) * factor;
                if (original is int || original is long || original is short || original is byte)
                {
                    double rounded = Math.Round(scaled);
                    if (Math.Abs(scaled - rounded) < 1e-9)
                    {
                        return (int)rounded;
                    }
                }

                return scaled;
            }
        }
    }
}
