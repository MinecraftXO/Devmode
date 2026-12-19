using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal static class SceneFloorEventExporter
    {
        // v2.50.42：SetPlanetRotation（旋转球）没有 ffx 组件 —— 游戏把事件参数逐格写到
        // scrFloor.planetEase / planetEaseParts / planetEasePartBehavior 上（反编译 22409-22412 / 22660-22662），
        // 星球绕格运动用 controller.rotationEase = floor.planetEase 做缓动（21343）。
        // 场景烘焙关卡里这些值直接序列化在每格 scrFloor 上 ⇒ 像速度一样按格排序、与运行状态比、变化处写事件。
        // 初值 = levelData.planetEase / planetEaseParts / planetEasePartBehavior（miscSettings 默认，运行时反射读取）。
        internal static string AppendPlanetRotationEvents(string levelJson, UnityModManager.ModEntry.ModLogger logger, out int eventCount)
        {
            eventCount = 0;
            Type floorType = AccessTools.TypeByName("scrFloor");
            FieldInfo sequenceField = floorType == null ? null : AccessTools.Field(floorType, "seqID");
            FieldInfo easeField = floorType == null ? null : AccessTools.Field(floorType, "planetEase");
            FieldInfo partsField = floorType == null ? null : AccessTools.Field(floorType, "planetEaseParts");
            FieldInfo behaviorField = floorType == null ? null : AccessTools.Field(floorType, "planetEasePartBehavior");
            // v2.50.45：「球换个方向」的真身是 Twirl 事件 —— ApplyEventsToFloors 里 case Twirl: flag=!flag，
            // 然后逐格 floor.isCCW = flag（scnGame 反编译 1135/1264）；相邻格 isCCW 不同时该格显示漩涡图标（scrFloor 910）。
            // 场景烘焙关把这个方向固化在每格 scrFloor.isCCW 上 ⇒ 逐格比对，方向翻转处写 Twirl（无参数）。
            FieldInfo ccwField = floorType == null ? null : AccessTools.Field(floorType, "isCCW");
            FieldInfo midSpinField = floorType == null ? null : AccessTools.Field(floorType, "midSpin");
            FieldInfo turnaroundField = floorType == null ? null : AccessTools.Field(floorType, "turnaround");
            if (floorType == null || sequenceField == null || easeField == null || partsField == null || behaviorField == null)
            {
                logger.Log("旋球扫描缺少 scrFloor.planetEase* 字段，跳过。");
                return levelJson;
            }

            // Ease 枚举在游戏程序集里、本项目不直接引用（全程 AccessTools），一律用枚举名字符串处理。
            string initialEase;
            int initialParts;
            string initialBehavior;
            ReadLevelDefaults(out initialEase, out initialParts, out initialBehavior);

            Scene scene = SceneManager.GetActiveScene();
            var measured = new List<FloorSample>();
            int midSpinCount = 0;
            int turnaroundCount = 0;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType, true))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != scene)
                {
                    continue;
                }
                int floorIndex;
                try
                {
                    floorIndex = Convert.ToInt32(sequenceField.GetValue(floor), CultureInfo.InvariantCulture);
                }
                catch (Exception)
                {
                    continue;
                }
                if (floorIndex < 0)
                {
                    continue;
                }
                FloorSample sample = new FloorSample();
                sample.SeqID = floorIndex;
                try
                {
                    string ease = EnumName(easeField.GetValue(floor));
                    int parts = Convert.ToInt32(partsField.GetValue(floor), CultureInfo.InvariantCulture);
                    string behavior = EnumName(behaviorField.GetValue(floor));
                    sample.Rotation = ease + "|" + parts.ToString(CultureInfo.InvariantCulture) + "|" + behavior;
                }
                catch (Exception)
                {
                    sample.Rotation = initialEase + "|" + initialParts.ToString(CultureInfo.InvariantCulture) + "|" + initialBehavior;
                }
                if (ccwField != null)
                {
                    try
                    {
                        sample.HasCcw = true;
                        sample.Ccw = Convert.ToBoolean(ccwField.GetValue(floor), CultureInfo.InvariantCulture);
                    }
                    catch (Exception)
                    {
                        sample.HasCcw = false;
                    }
                }
                measured.Add(sample);
                if (midSpinField != null)
                {
                    try
                    {
                        if (Convert.ToBoolean(midSpinField.GetValue(floor), CultureInfo.InvariantCulture))
                        {
                            midSpinCount++;
                        }
                    }
                    catch (Exception)
                    {
                    }
                }
                if (turnaroundField != null)
                {
                    try
                    {
                        if (Convert.ToBoolean(turnaroundField.GetValue(floor), CultureInfo.InvariantCulture))
                        {
                            turnaroundCount++;
                        }
                    }
                    catch (Exception)
                    {
                    }
                }
            }

            if (measured.Count == 0)
            {
                logger.Log("旋球扫描完成：没有可读的 scrFloor。");
                return levelJson;
            }

            measured.Sort((left, right) => left.SeqID.CompareTo(right.SeqID));
            var events = new StringBuilder();
            string state = initialEase + "|" + initialParts.ToString(CultureInfo.InvariantCulture) + "|" + initialBehavior;
            bool ccwState = false;      // ApplyEventsToFloors 里 flag14 初值 false（scnGame 1116）
            int twirlCount = 0;
            int lastFloor = int.MinValue;
            foreach (FloorSample entry in measured)
            {
                if (entry.SeqID == lastFloor)
                {
                    continue;   // 同一格重复只认第一条
                }
                lastFloor = entry.SeqID;
                if (!string.Equals(entry.Rotation, state, StringComparison.Ordinal))
                {
                    string[] parts3 = entry.Rotation.Split('|');
                    if (eventCount > 0)
                    {
                        events.Append(',');
                    }
                    events.Append("{\"floor\":").Append(entry.SeqID.ToString(CultureInfo.InvariantCulture))
                        .Append(",\"eventType\":\"SetPlanetRotation\",\"ease\":\"").Append(parts3[0])
                        .Append("\",\"easeParts\":").Append(parts3[1])
                        .Append(",\"easePartBehavior\":\"").Append(parts3[2]).Append("\"}");
                    eventCount++;
                    state = entry.Rotation;
                }
                if (entry.HasCcw && entry.Ccw != ccwState)
                {
                    if (eventCount > 0)
                    {
                        events.Append(',');
                    }
                    events.Append("{\"floor\":").Append(entry.SeqID.ToString(CultureInfo.InvariantCulture))
                        .Append(",\"eventType\":\"Twirl\"}");
                    eventCount++;
                    twirlCount++;
                    ccwState = entry.Ccw;
                }
            }

            // v2.50.44 诊断：把全部格的三元组直方图打进日志 —— 若场景里所有格都是默认值，
            // 说明这类官谱的旋球演出不是 per-floor 数据（场景动画 / 其它组件），扫描 0 命中是数据源问题不是 bug。
            var histogram = new Dictionary<string, int>();
            foreach (FloorSample entry in measured)
            {
                histogram[entry.Rotation] = (histogram.TryGetValue(entry.Rotation, out int c) ? c : 0) + 1;
            }
            var histParts = new List<KeyValuePair<string, int>>(histogram);
            histParts.Sort((a, b) => b.Value.CompareTo(a.Value));
            var histText = new StringBuilder();
            foreach (KeyValuePair<string, int> pair in histParts)
            {
                if (histText.Length > 0)
                {
                    histText.Append("、");
                }
                histText.Append(pair.Key).Append("×").Append(pair.Value.ToString(CultureInfo.InvariantCulture));
            }

            logger.Log("旋球扫描完成：读 " + measured.Count + " 格，初值 " + initialEase + "|"
                + initialParts.ToString(CultureInfo.InvariantCulture) + "|" + initialBehavior
                + "，写入 SetPlanetRotation " + (eventCount - twirlCount).ToString(CultureInfo.InvariantCulture)
                + " 个 + Twirl（方向翻转）" + twirlCount.ToString(CultureInfo.InvariantCulture)
                + " 个；分布：" + histText
                + "；midSpin " + midSpinCount.ToString(CultureInfo.InvariantCulture)
                + " 格、turnaround " + turnaroundCount.ToString(CultureInfo.InvariantCulture) + " 格。");
            if (eventCount == 0)
            {
                return levelJson;
            }
            return LevelJsonArrayAppender.Append(levelJson, "actions", events.ToString());
        }

        // v2.50.47：把「逐格序列化在 scrFloor 上」的其余事件一并还原。依据 = ApplyEventsToFloors 的落位与运行时分支：
        //   Pause(1141)    → extraBeats += duration（拍）、countdownTicks、angleCorrectionType；FreeRoam(1153) 同样写 extraBeats
        //                    （+= max(angleLength/π, duration−angleLength/π)）并设 freeroamSoundOn/OffBeat ⇒ 用后者区分两者；
        //   Multitap(1197) → tapsNeeded（默认 1）；MultiPlanet(561/621) → numPlanets（状态量，默认 2，midSpin 时写 prevfloor）；
        //   Hold(488/1171) → holdLength（本格局部，默认 -1，≥0 即有 Hold）、holdDistance=(duration×2+1)×mult/100、showHoldTiming；
        //   ScaleMargin(595) → marginScale（状态量，默认 1）；ScaleRadius → radiusScale（状态量，默认 1）；
        //   Hide(598) → hideJudgment/hideIcon（状态量）；TileDimensions(484) → lengthMult/widthMult（状态量，默认 1）；
        //   PositionTrack(22534-22585) → v2.50.61 改从「transform.position − walk 理论位置」检出（真载体是
        //                    transform，XT-X 实证阶梯式整数格偏移；offsetPos 在场景关加载时被 MakeLevel 清零
        //                    （30718），运行时值只反映动画瞬间，不可靠 —— 旧 offsetPos 检出已删），
        //                    startScale / opacityVal / rotationOffset / stickToFloor 同为逐格状态 ⇒ 变化处写事件。
        // SetSpeed（AddLoadedFloorEvents）与 SetPlanetRotation/Twirl（AppendPlanetRotationEvents）在别处，不重复。
        // AutoPlayTiles 会改玩法（自动演示），只计数不还原，避免误把关卡变成自动播放。
        internal static string AppendPerFloorEvents(string levelJson, UnityModManager.ModEntry.ModLogger logger, out string summary)
        {
            summary = null;
            Type floorType = AccessTools.TypeByName("scrFloor");
            FieldInfo seqField = floorType == null ? null : AccessTools.Field(floorType, "seqID");
            if (floorType == null || seqField == null)
            {
                logger.Log("逐格事件补全缺少 scrFloor.seqID，跳过。");
                return levelJson;
            }
            float tileSize = ReadTileSizeSafe();
            if (tileSize <= 0f)
            {
                logger.Log("逐格事件补全：读不到 tileSize，位置轨道不映射。");
            }

            FieldInfo F(string name) { return AccessTools.Field(floorType, name); }
            FieldInfo extraBeatsF = F("extraBeats");
            FieldInfo countdownF = F("countdownTicks");
            FieldInfo angleCorrF = F("angleCorrectionType");
            FieldInfo freeroamOnF = F("freeroamSoundOnBeat");
            FieldInfo freeroamOffF = F("freeroamSoundOffBeat");
            FieldInfo tapsF = F("tapsNeeded");
            FieldInfo planetsF = F("numPlanets");
            FieldInfo holdLenF = F("holdLength");
            FieldInfo holdDistF = F("holdDistance");
            FieldInfo holdTimingF = F("showHoldTiming");
            FieldInfo marginF = F("marginScale");
            FieldInfo radiusF = F("radiusScale");
            FieldInfo hideJudgF = F("hideJudgment");
            FieldInfo hideIconF = F("hideIcon");
            FieldInfo lengthMultF = F("lengthMult");
            FieldInfo widthMultF = F("widthMult");
            FieldInfo startScaleF = F("startScale");
            FieldInfo opacityF = F("opacityVal");
            FieldInfo rotationF = F("rotationOffset");
            FieldInfo stickF = F("stickToFloor");
            FieldInfo entryAngleF = F("entryangle");
            FieldInfo angleLengthF = F("angleLength");
            FieldInfo autoF = F("auto");
            // v2.50.69：位置轨道第 ⑥ 项（MoveTrack 时间窗）用 —— entryTime 是秒，×bpm/60 换拍。
            FieldInfo entryTimeF = F("entryTime");
            FieldInfo floorSpeedF = F("speed");
            // v2.50.71：静态位置轨道判据用 —— startPos 是游戏 PrepVfx（反编译 23882）在事件烘焙
            // **之后**重捕的静态参考位，已含 PositionTrack 的 offsetPos、不含 MoveTrack 的运行时补间。
            // ⇒ transform − startPos 非零 ⟺ 该格正被 MoveTrack（计时动画）搬动。
            FieldInfo startPosF = F("startPos");
            double bpmBeatsPerSecond = 0.0;
            try
            {
                Type conductorType2 = AccessTools.TypeByName("scrConductor");
                PropertyInfo conductorProp2 = AccessTools.Property(AccessTools.TypeByName("ADOBase"), "conductor");
                object conductor = conductorProp2 == null ? null : conductorProp2.GetValue(null, null);
                FieldInfo bpmField = conductorType2 == null ? null : AccessTools.Field(conductorType2, "bpm");
                if (conductor != null && bpmField != null)
                {
                    bpmBeatsPerSecond = Convert.ToDouble(bpmField.GetValue(conductor), CultureInfo.InvariantCulture) / 60.0;
                }
            }
            catch (Exception)
            {
                bpmBeatsPerSecond = 0.0;
            }

            Scene scene = SceneManager.GetActiveScene();
            var samples = new List<FloorPerSample>();
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType, true))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != scene)
                {
                    continue;
                }
                int seq;
                try
                {
                    seq = Convert.ToInt32(seqField.GetValue(floor), CultureInfo.InvariantCulture);
                }
                catch (Exception)
                {
                    continue;
                }
                if (seq < 0)
                {
                    continue;
                }
                FloorPerSample s = new FloorPerSample { SeqID = seq };
                s.ExtraBeats = ReadFloatField(extraBeatsF, floor, 0f);
                s.CountdownTicks = ReadIntField(countdownF, floor, 0);
                s.AngleCorrectionType = ReadFloatField(angleCorrF, floor, -1f);
                s.FreeroamOn = EnumName(freeroamOnF == null ? null : freeroamOnF.GetValue(floor), "None");
                s.FreeroamOff = EnumName(freeroamOffF == null ? null : freeroamOffF.GetValue(floor), "None");
                s.TapsNeeded = ReadIntField(tapsF, floor, 1);
                s.NumPlanets = ReadIntField(planetsF, floor, 2);
                s.HoldLength = ReadIntField(holdLenF, floor, -1);
                s.HoldDistance = ReadFloatField(holdDistF, floor, 0f);
                s.ShowHoldTiming = ReadBoolField(holdTimingF, floor, false);
                s.MarginScale = (float)ReadDoubleField(marginF, floor, 1.0);
                s.RadiusScale = ReadFloatField(radiusF, floor, 1f);
                s.HideJudgment = ReadBoolField(hideJudgF, floor, false);
                s.HideIcon = ReadBoolField(hideIconF, floor, false);
                s.LengthMult = ReadFloatField(lengthMultF, floor, 1f);
                s.WidthMult = ReadFloatField(widthMultF, floor, 1f);
                // v2.50.61：位置轨道的真载体 = 提取时刻的 transform.position（详见位置轨道段注释）。
                s.FloorPos = floor.transform.position;
                // v2.50.71：计时位移 = transform − startPos。非零 ⇒ 该格正被 MoveTrack 动画搬走，
                // 它的位移是**动画**不是静态布局 ⇒ 绝不能烘成 PositionTrack。
                if (startPosF != null && startPosF.GetValue(floor) is Vector3 sp)
                {
                    s.StartPos = sp;
                }
                else
                {
                    s.StartPos = floor.transform.position;   // 读不到就当没位移（保守：不因此误排除所有格子）
                }
                if (startScaleF != null && startScaleF.GetValue(floor) is Vector3 ss)
                {
                    s.StartScale = ss.x;
                }
                s.OpacityVal = ReadFloatField(opacityF, floor, 1f);
                s.RotationOffset = ReadFloatField(rotationF, floor, 0f);
                s.StickToFloor = ReadBoolField(stickF, floor, false);
                s.EntryAngle = ReadFloatField(entryAngleF, floor, 0f);
                s.AngleLength = ReadFloatField(angleLengthF, floor, 0f);
                s.Auto = ReadBoolField(autoF, floor, false);
                // v2.50.69：格起始时刻（拍）与格速度 —— MoveTrack 时间窗判据用。
                double entrySeconds = ReadDoubleField(entryTimeF, floor, 0.0);
                s.EntryBeats = bpmBeatsPerSecond > 1e-9 ? (float)(entrySeconds * bpmBeatsPerSecond) : 0f;
                s.Speed = ReadFloatField(floorSpeedF, floor, 1f);
                samples.Add(s);
            }

            if (samples.Count == 0)
            {
                logger.Log("逐格事件补全：没有可读的 scrFloor。");
                return levelJson;
            }
            samples.Sort((a, b) => a.SeqID.CompareTo(b.SeqID));

            var evts = new List<KeyValuePair<int, string>>();
            var counts = new SortedDictionary<string, int>();
            void Add(int floor, string type, string fields)
            {
                evts.Add(new KeyValuePair<int, string>(floor,
                    "{\"floor\":" + floor.ToString(CultureInfo.InvariantCulture) + ",\"eventType\":\"" + type + "\"" + fields + "}"));
                counts[type] = (counts.TryGetValue(type, out int c) ? c : 0) + 1;
            }
            void AppendAngleCorrection(StringBuilder fields, float value)
            {
                if (value < -0.5f || value > 2.5f || Math.Abs(value - Math.Round(value)) > 0.01f)
                {
                    return;   // 默认 -1 = 从未设置；其余按 AngleCorrectionDirection 枚举名写回
                }
                Type enumType = AccessTools.TypeByName("AngleCorrectionDirection");
                if (enumType == null)
                {
                    return;
                }
                object parsed = Enum.ToObject(enumType, (int)Math.Round(value));
                fields.Append(",\"angleCorrectionDir\":\"").Append(parsed.ToString()).Append('"');
            }

            // 状态机初值 = ApplyEventsToFloors 的局部状态初值（num7=2 / num8=1 / flag=false / scale=1 / opacity=1 …）
            int planetsState = 2;
            float marginState = 1f;
            float radiusState = 1f;
            bool hideJudgState = false;
            bool hideIconState = false;
            float lengthState = 1f;
            float widthState = 1f;
            Vector2 posState = Vector2.zero;
            // v2.50.62：位置轨道 walk 递推状态（walkPrev = 上一格理论位置，walkPrevSeq = 递推链上一格 seq）
            Vector2 walkPrev = Vector2.zero;
            int walkPrevSeq = int.MinValue;
            const float PositionEpsilon = 0.05f;   // 格；低于半成格的偏移视为浮点噪声
            int positionTrackSkippedByMoveTrack = 0;
            int positionTrackSkippedUntidy = 0;
            int positionTrackSkippedTiming = 0;   // v2.50.71：正被运行时计时动画（MoveTrack）搬动的格
            // v2.50.62：MoveTrack 动画覆盖格 —— ffxMoveFloorPlus（start..end 按 1+gapLength 步进，
            // 组件上 start/end 是已解析绝对格号）的位移已由 MoveTrack 事件表达（v2.50.42 还原），
            // 覆盖格上的 transform 位移（动画的累计效果）绝不能再烘成静态 PositionTrack。
            // XT-X 实锤：教程的轨道移动全是 MoveTrack 演示（129/136/139… 单格 +1/+2/+3，duration 1.5 拍），
            // v2.50.61 把它们的累计位移写成 27 处静态 PositionTrack ⇒ 编辑器里轨道先被钉到终态、
            // MoveTrack 再移一次 = 双倍位移，镜头/球/轨道三方错位（用户报「视角有问题」的根因）。
            //
            // v2.50.69 修正（用户口径「位置轨道都不能和移动轨道在同一个格子上，你看 XT-X」）：
            // v2.50.62 只按「**确切覆盖格**」排除（moveTrackCovered.Contains(seqID)），而现场数据是
            // **错格配对**：MoveTrack 挂在 floor 129、它搬动的效果落在紧随的 floor 130 上 ——
            // 129 不在 PositionTrack 格集合里 ⇒ 0 处命中，全部 17 个 PositionTrack 漏了出来，
            // 于是每格一张「静态 +1/+2/+3/+5」被烘死、MoveTrack 动画再叠一次 = 用户现在看到的重复。
            // 实测 floor 129→130 对：MoveTrack off y=1 / PositionTrack off y=1.000003（同一件事的两种表达）。
            // 修法：判据从「同一格」升级为「MoveTrack 位移 == PositionTrack 位移，且该格落在
            // MoveTrack 自己的动画时间窗内」。位移用「相对 MoveTrack 基准格的累计」，因为
            // PositionTrack 的 positionOffset 是**相对当前 posState 的增量**（22548 vector2 += ...），
            // 与 MoveTrack 的「绝对位移 +单位是格」（71016 targetPos = tileSize × 值）不是同一个基准，
            // 只有「相对 MoveTrack 基准格的累计位移」才和 MoveTrack 的 positionOffset 可直接比。
            // 时间窗取 [触发格 entry − 2 拍, 触发格 entry + duration + 2 拍]，宽一点也无害 ——
            // 判据要求「位移完全相等」，作者真有意在附近摆一个等量静态位移的概率极低。
            var moveTrackCovered = new HashSet<int>();
            var moveTrackWaves = new List<MoveTrackWave>();
            try
            {
                Type moveFloorType = AccessTools.TypeByName("ffxMoveFloorPlus");
                if (moveFloorType != null)
                {
                    FieldInfo moveStartF = AccessTools.Field(moveFloorType, "start");
                    FieldInfo moveEndF = AccessTools.Field(moveFloorType, "end");
                    FieldInfo moveGapF = AccessTools.Field(moveFloorType, "gapLength");
                    foreach (UnityEngine.Object found in UnityEngine.Object.FindObjectsOfType(moveFloorType, true))
                    {
                        Component moveComponent = found as Component;
                        if (moveComponent == null)
                        {
                            continue;
                        }
                        int moveStart = Convert.ToInt32(moveStartF?.GetValue(moveComponent), CultureInfo.InvariantCulture);
                        int moveEnd = Convert.ToInt32(moveEndF?.GetValue(moveComponent), CultureInfo.InvariantCulture);
                        int moveGap = moveGapF == null ? 0 : Convert.ToInt32(moveGapF.GetValue(moveComponent), CultureInfo.InvariantCulture);
                        int moveStep = Mathf.Max(1, 1 + moveGap);
                        for (int i = moveStart; i <= moveEnd; i += moveStep)
                        {
                            moveTrackCovered.Add(i);
                        }
                    }
                }
            }
            catch (Exception moveScanException)
            {
                logger.Log("逐格事件补全：MoveTrack 覆盖范围扫描失败（" + moveScanException.Message + "），位置轨道按无覆盖处理。");
            }
            // v2.50.69：MoveTrack 位移波（组件 targetPos / duration），用于位置轨道第 ⑥ 项判据。
            // 从组件读（不是解析 levelJson）：组件上的 targetPos 已 ×tileSize、duration 已 ×crotchet，
            // 与 SceneFfxEventExporter 写出 MoveTrack 事件的来源是同一批数据 ⇒ 天然一致。
            int moveTrackWaveCount;
            moveTrackWaves = CollectMoveTrackWaves(tileSize, samples, out moveTrackWaveCount);
            // 主循环按 seq 升序推进，累计器出队也按 seq ⇒ 先按触发格升序，保证「触发格 ≤ 本格」的并入顺序稳定。
            moveTrackWaves.Sort((a, b) => a.TriggerSeq.CompareTo(b.TriggerSeq));
            var moveTrackAccum = new MoveTrackAccumulator();
            int autoFloorCount = 0;
            bool positionTrackWarned = false;

            int lastSeq = int.MinValue;
            foreach (FloorPerSample s in samples)
            {
                if (s.SeqID == lastSeq)
                {
                    continue;   // 同一格重复只认第一条
                }
                lastSeq = s.SeqID;
                if (s.Auto)
                {
                    autoFloorCount++;
                }

                // 暂停 / 自由漫游（都在 extraBeats 上累计，用 freeroamSound*Beat 区分）
                if (extraBeatsF != null && Math.Abs(s.ExtraBeats) > 1e-4f)
                {
                    bool freeroam = (freeroamOnF != null && s.FreeroamOn != "None")
                        || (freeroamOffF != null && s.FreeroamOff != "None");
                    var fields = new StringBuilder();
                    if (freeroam)
                    {
                        // FreeRoam: extraBeats = max(angleLen/π, duration − angleLen/π) ⇒ duration = extraBeats + angleLen/π（GetInt 口径取整）
                        float beatsThisFloor = s.AngleLength / Mathf.PI;
                        int duration = Mathf.Max(2, Mathf.RoundToInt(s.ExtraBeats + beatsThisFloor));
                        fields.Append(",\"duration\":").Append(duration.ToString(CultureInfo.InvariantCulture));
                        if (s.CountdownTicks != 0)
                        {
                            fields.Append(",\"countdownTicks\":").Append(s.CountdownTicks.ToString(CultureInfo.InvariantCulture));
                        }
                        AppendAngleCorrection(fields, s.AngleCorrectionType);
                        if (s.FreeroamOn != "None")
                        {
                            fields.Append(",\"hitsoundOnBeats\":\"").Append(s.FreeroamOn).Append('"');
                        }
                        if (s.FreeroamOff != "None")
                        {
                            fields.Append(",\"hitsoundOffBeats\":\"").Append(s.FreeroamOff).Append('"');
                        }
                        Add(s.SeqID, "FreeRoam", fields.ToString());
                    }
                    else
                    {
                        fields.Append(",\"duration\":").Append(Num(s.ExtraBeats));
                        fields.Append(",\"countdownTicks\":").Append(s.CountdownTicks.ToString(CultureInfo.InvariantCulture));
                        AppendAngleCorrection(fields, s.AngleCorrectionType);
                        Add(s.SeqID, "Pause", fields.ToString());
                    }
                }

                if (tapsF != null && s.TapsNeeded != 1)
                {
                    Add(s.SeqID, "Multitap", ",\"taps\":" + s.TapsNeeded.ToString(CultureInfo.InvariantCulture));
                }

                if (planetsF != null && s.NumPlanets != planetsState)
                {
                    Add(s.SeqID, "MultiPlanet", ",\"planets\":" + s.NumPlanets.ToString(CultureInfo.InvariantCulture));
                    planetsState = s.NumPlanets;
                }

                if (holdLenF != null && s.HoldLength >= 0)
                {
                    var fields = new StringBuilder();
                    fields.Append(",\"duration\":").Append(s.HoldLength.ToString(CultureInfo.InvariantCulture));
                    if (s.HoldDistance > 0.001f && s.HoldLength > 0)
                    {
                        int mult = Mathf.RoundToInt(s.HoldDistance / (float)(s.HoldLength * 2 + 1) * 100f);
                        if (mult > 0 && mult != 100)
                        {
                            fields.Append(",\"distanceMultiplier\":").Append(mult.ToString(CultureInfo.InvariantCulture));
                        }
                    }
                    if (s.ShowHoldTiming)
                    {
                        fields.Append(",\"landingAnimation\":true");
                    }
                    Add(s.SeqID, "Hold", fields.ToString());
                }

                if (marginF != null && Mathf.Abs(s.MarginScale - marginState) > 1e-4f)
                {
                    Add(s.SeqID, "ScaleMargin", ",\"scale\":" + Num(s.MarginScale * 100f));
                    marginState = s.MarginScale;
                }

                if (radiusF != null && Mathf.Abs(s.RadiusScale - radiusState) > 1e-4f)
                {
                    Add(s.SeqID, "ScaleRadius", ",\"scale\":" + Num(s.RadiusScale * 100f));
                    radiusState = s.RadiusScale;
                }

                if (hideJudgF != null && hideIconF != null && (s.HideJudgment != hideJudgState || s.HideIcon != hideIconState))
                {
                    var fields = new StringBuilder();
                    if (s.HideJudgment != hideJudgState)
                    {
                        fields.Append(",\"hideJudgment\":").Append(s.HideJudgment ? "true" : "false");
                        hideJudgState = s.HideJudgment;
                    }
                    if (s.HideIcon != hideIconState)
                    {
                        fields.Append(",\"hideTileIcon\":").Append(s.HideIcon ? "true" : "false");
                        hideIconState = s.HideIcon;
                    }
                    Add(s.SeqID, "Hide", fields.ToString());
                }

                if (lengthMultF != null && widthMultF != null
                    && (Mathf.Abs(s.LengthMult - lengthState) > 1e-4f || Mathf.Abs(s.WidthMult - widthState) > 1e-4f))
                {
                    var fields = new StringBuilder();
                    if (Mathf.Abs(s.LengthMult - lengthState) > 1e-4f)
                    {
                        fields.Append(",\"length\":").Append(Num(s.LengthMult * 100f));
                        lengthState = s.LengthMult;
                    }
                    if (Mathf.Abs(s.WidthMult - widthState) > 1e-4f)
                    {
                        fields.Append(",\"width\":").Append(Num(s.WidthMult * 100f));
                        widthState = s.WidthMult;
                    }
                    Add(s.SeqID, "TileDimensions", fields.ToString());
                }

                // 位置轨道（v2.50.62 收窄）。v2.50.61 的教训：transform−walk 的差里混着两类「不是静态
                // 位置轨道」的位移 ——
                //   ① ffxMoveFloorPlus（MoveTrack）的累计演出效果：XT-X 教程的轨道移动全是 MoveTrack
                //      演示（129/136/139… 逐格 +1/+2/+3，duration 1.5 拍），transform 上的阶梯位移全是
                //      它们累计的结果 ⇒ 写成静态 PositionTrack 后编辑器里轨道先被钉到终态、MoveTrack
                //      又移一次 = 双倍位移（用户报「视角有问题」的根因）。
                //   ② 提取瞬间仍在进行的其他动画的中间态：XT-X 401-479 段 ±10.67 格（=32/3 格）上下
                //      交替 —— 非整齐偏移是动画相位的指纹，作者手摆几乎不会用 1/3 格。
                // ⇒ 只保留「MoveTrack 覆盖之外 + 偏移是 1/4 格整齐值」的位移；伴随字段
                //    （scale/opacity/rotation/stickToFloors）不再触发事件 —— 场景关里它们的提取值是
                //    运行时状态，不可信（floor0 曾被 stickToFloors:true 触发出没有位置的事件）。
                // walk 递推不读 floorAngles（midspin / 相对角字符都不用解析）：
                //   InstantiateFloatFloors 31091：entry(j) = exit(j−1) + π ⇒ exit(j−1) = entry(j) − π；
                //   步进向量 = getVectorFromAngle(exit) × tileSize，且 getVectorFromAngle(θ) = (sinθ, cosθ)
                //   （XT-X 角度 0 → 实测向右 (1.5,0) 反推实锤；31067 的 exit = (−angle + 90)° 与此自洽）。
                //   合并后 step(j−1) = (−sin(entry_j), −cos(entry_j)) × tileSize。
                if (tileSize > 0f)
                {
                    Vector2 here = new Vector2(s.FloorPos.x, s.FloorPos.y);
                    Vector2 walkHere;
                    if (walkPrevSeq == int.MinValue)
                    {
                        walkHere = Vector2.zero;   // 首格的 walk 位置是原点（InstantiateFloatFloors 31053 ResetFloor(floor0, Vector3.zero)）
                    }
                    else if (s.SeqID == walkPrevSeq + 1)
                    {
                        Vector2 step = new Vector2(-Mathf.Sin(s.EntryAngle), -Mathf.Cos(s.EntryAngle)) * tileSize;
                        walkHere = walkPrev + step;
                    }
                    else
                    {
                        walkHere = here;   // seq 跳号，walk 链断：以实测位置重开基准（该格起 delta 归零）
                    }
                    Vector2 delta = here - walkHere;

                    // v2.50.71（根因修复）：walk 递推基准重锚。
                    //   walkHere 只用「角度理论步进」算，完全不看 transform（v2.50.62 起）。一旦某格 k
                    //   被 MoveTrack 搬走（transform(k) 变了），游戏里这个位移是**持久**的（改的是
                    //   transform），而 walkHere(k+1..) 仍按理论递推 ⇒ 从 k+1 起 delta 全部永久带上
                    //   「k 的位移」这个常数偏移。
                    //   XT-X 实测铁证：v2.50.69 写出的 16 条伪影 floor（131/138/142/…）的值
                    //   （1,1,3,2,3,3,3,5,2,2,3,1,2,3,5,2）**逐条精确等于**「自上个写入点起 MoveTrack
                    //   位移的前缀和」（离线 _xtx_proof2.py 16/16 全中）。用户原话：「位置轨道就一个不变，
                    //   后面变了」——「一个不变」正是被 covered 跳掉的被搬格，「后面变了」就是这串残留。
                    //   更早的 _xtx_replay4.py 用「transform = walk + 累计 MoveTrack 位移」忠实复刻，
                    //   精确重现了这 16 条（值也全同）。
                    //   对策：在被 MoveTrack 搬动的格上，把**下一格的递推基准**重锚到该格的**真实
                    //   transform**（here），让污染不再往下传。与「seq 跳号重开基准」是同一手法。
                    //   为什么条件要「covered ∨ timingDisplaced」而不是一律重锚（方案A）：一律重锚会把
                    //   作者**真写的静态 PositionTrack** 也当成基准吃掉（静态偏移同样进 transform）⇒ 作者的
                    //   位置轨道会从成品里消失。只在动画格重锚，则非动画格仍走理论 walk，作者的静态偏移
                    //   照旧被检出（_xtx_fix_verify2.py 对拍：不重锚 18 条 → 仅覆盖格重锚 0 条 → 全部重锚 0 条，
                    //   三者中只有「仅覆盖格重锚」既清干净伪影又不动作者静态偏移）。
                    Vector2 timingStepsPre = new Vector2(
                        (s.FloorPos.x - s.StartPos.x) / tileSize,
                        (s.FloorPos.y - s.StartPos.y) / tileSize);
                    bool timingDisplacedPre = timingStepsPre.sqrMagnitude > 0.0625f;   // 1/4 格
                    if (moveTrackCovered.Contains(s.SeqID) || timingDisplacedPre)
                    {
                        walkPrev = here;      // 被搬动的格：以真实 transform 作下一格的递推基准
                        positionTrackSkippedTiming++;
                    }
                    else
                    {
                        walkPrev = walkHere;  // 普通格：照旧理论递推（保住作者真写的静态偏移）
                    }
                    walkPrevSeq = s.SeqID;

                    // v2.50.69：把「触发格 ≤ 本格」的 MoveTrack 波并入累计器 —— 第 ⑥ 项判据要用它
                    // 把「自上个 PositionTrack 起的若干 MoveTrack 位移之和」与 PositionTrack 增量相比。
                    for (int w = 0; w < moveTrackWaves.Count; w++)
                    {
                        MoveTrackWave wave = moveTrackWaves[w];
                        if (!wave.Consumed && wave.TriggerSeq <= s.SeqID)
                        {
                            wave.Consumed = true;
                            moveTrackAccum.Add(wave);
                        }
                    }

                    Vector2 diffSteps = (delta - posState) / tileSize;
                    if (diffSteps.sqrMagnitude > PositionEpsilon * PositionEpsilon)
                    {
                        if (moveTrackCovered.Contains(s.SeqID))
                        {
                            positionTrackSkippedByMoveTrack++;
                        }
                        else
                        {
                            // 1/4 格整齐度：×4 后偏离整数 > 0.02 视为动画中间态（walk 递推浮点误差 ~1e-4 格量级，阈值安全）
                            float qx = diffSteps.x * 4f;
                            float qy = diffSteps.y * 4f;
                            bool tidy = Mathf.Abs(qx - Mathf.Round(qx)) <= 0.02f && Mathf.Abs(qy - Mathf.Round(qy)) <= 0.02f;
                            if (!tidy)
                            {
                                positionTrackSkippedUntidy++;
                            }
                            else
                            {
                                // v2.50.69：MoveTrack 覆盖格 或「本格增量 == 自上个 PositionTrack 起累计的
                                // MoveTrack 位移之和、且落在它们的时间窗内」⇒ 这一格的静态偏移是动画效果，
                                // 不再烘成 PositionTrack（否则编辑器里轨道先被钉到终态、MoveTrack 再移一次 = 双倍）。
                                if (moveTrackCovered.Contains(s.SeqID) || moveTrackAccum.Matches(diffSteps, s.EntryBeats))
                                {
                                    positionTrackSkippedByMoveTrack++;
                                    moveTrackAccum.Reset();   // 被跳过的这条本身就是那段 MoveTrack 的复述：运动已由 MoveTrack 表达
                                }
                                else
                                {
                                    // 游戏解析 PositionTrack 是 vector2 += positionOffset（22548，增量不是绝对值），
                                    // 且运行时状态传给后续格子（22557）⇒ 只在变化处写「相对当前状态的增量」。
                                    var fields = new StringBuilder();
                                    fields.Append(",\"positionOffset\":[").Append(Num(diffSteps.x))
                                        .Append(',').Append(Num(diffSteps.y)).Append(']');
                                    posState = delta;
                                    moveTrackAccum.Reset();   // 新的增量基准
                                    Add(s.SeqID, "PositionTrack", fields.ToString());
                                }
                            }
                        }
                    }
                }
                else if (!positionTrackWarned)
                {
                    positionTrackWarned = true;
                    logger.Log("逐格事件补全：读不到 tileSize，位置轨道无法还原。");
                }
            }

            if (evts.Count == 0)
            {
                logger.Log("逐格事件补全完成：读 " + samples.Count + " 格，没有发现可还原的事件"
                    + (autoFloorCount > 0 ? "（auto 演示格 " + autoFloorCount + " 个，按设计不还原）" : "。"));
                return levelJson;
            }

            var summaryParts = new List<string>();
            foreach (KeyValuePair<string, int> pair in counts)
            {
                summaryParts.Add(pair.Key + " " + pair.Value.ToString(CultureInfo.InvariantCulture) + " 处");
            }
            summary = string.Join("、", summaryParts.ToArray());
            string skipNote = "";
            if (positionTrackSkippedByMoveTrack > 0 || positionTrackSkippedUntidy > 0 || positionTrackSkippedTiming > 0)
            {
                skipNote = "；位置轨道：MoveTrack 覆盖格 " + positionTrackSkippedByMoveTrack.ToString(CultureInfo.InvariantCulture)
                    + " 个、动画格重锚 walk 基准 " + positionTrackSkippedTiming.ToString(CultureInfo.InvariantCulture)
                    + " 格、非整齐偏移（动画中间态）" + positionTrackSkippedUntidy.ToString(CultureInfo.InvariantCulture) + " 个";
            }
            logger.Log("逐格事件补全完成：读 " + samples.Count + " 格，写入 " + evts.Count + " 个事件（"
                + summary + "）" + skipNote + (autoFloorCount > 0 ? "；auto 演示格 " + autoFloorCount + " 个未还原" : "") + "。");
            evts.Sort((a, b) => a.Key.CompareTo(b.Key));
            return LevelJsonArrayAppender.Append(levelJson, "actions", string.Join(",", evts.ConvertAll(e => e.Value).ToArray()));
        }

        // v2.50.48：轨道动画（AnimateTrack）还原。运行时载体是挂在每格上的
        //   ffxFloorAppearPlus   （animType: TrackAnimationType  + tilesAhead；startTime = entryTime − tilesAhead×拍长）
        //   ffxFloorDisappearPlus（animType: TrackAnimationType2 + tilesBehind；startTime = nextfloor.entryTime + tilesBehind×拍长）
        // JSON 语义（ApplyEventsToFloors 466-483）：AnimateTrack 是状态型事件，事件格上 num18=speed/num6=1
        // ⇒ 事件格上组件的 tilesAhead/tilesBehind 就是 beatsAhead/beatsBehind 原值；状态初值 = levelData 的
        // trackAnimation/trackDisappearAnimation（321-326）。
        // ffxFloorDisappear_ZeroBehind 只是持有 parent 引用的内部辅助（数据在 ffxFloorDisappearPlus 上），跳过防重复。
        internal static string AppendAnimateTrackEvents(string levelJson, UnityModManager.ModEntry.ModLogger logger, out string summary)
        {
            summary = null;
            Type floorType = AccessTools.TypeByName("scrFloor");
            FieldInfo seqField = floorType == null ? null : AccessTools.Field(floorType, "seqID");
            Type appearType = AccessTools.TypeByName("ffxFloorAppearPlus");
            Type disappearType = AccessTools.TypeByName("ffxFloorDisappearPlus");
            if (floorType == null || seqField == null || appearType == null || disappearType == null)
            {
                logger.Log("轨道动画扫描缺少 ffxFloorAppearPlus / ffxFloorDisappearPlus，跳过。");
                return levelJson;
            }
            MethodInfo parentMethod = typeof(Component).GetMethod("GetComponentInParent", new[] { typeof(Type) });
            if (parentMethod == null)
            {
                logger.Log("轨道动画扫描缺少 GetComponentInParent，跳过。");
                return levelJson;
            }

            string initAppear = "None";
            string initDisappear = "None";
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                PropertyInfo controllerProperty = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller");
                object controller = controllerProperty == null ? null : controllerProperty.GetValue(null, null);
                PropertyInfo levelDataProperty = controller == null ? null : AccessTools.Property(controller.GetType(), "levelData");
                object levelData = levelDataProperty == null ? null : levelDataProperty.GetValue(controller, null);
                if (levelData != null)
                {
                    initAppear = EnumName(AccessTools.Field(levelData.GetType(), "trackAnimation")?.GetValue(levelData), "None");
                    initDisappear = EnumName(AccessTools.Field(levelData.GetType(), "trackDisappearAnimation")?.GetValue(levelData), "None");
                }
            }
            catch (Exception)
            {
                // 读不到关卡默认值就按 None / None
            }

            Scene scene = SceneManager.GetActiveScene();
            var appearByFloor = new Dictionary<int, KeyValuePair<string, float>>();
            var disappearByFloor = new Dictionary<int, KeyValuePair<string, float>>();
            CollectAnimComponents(appearType, scene, floorType, seqField, parentMethod, "animType", "tilesAhead", appearByFloor, "出现");
            CollectAnimComponents(disappearType, scene, floorType, seqField, parentMethod, "animType", "tilesBehind", disappearByFloor, "消失");

            var floors = new SortedSet<int>(appearByFloor.Keys);
            floors.UnionWith(disappearByFloor.Keys);

            var evts = new List<KeyValuePair<int, string>>();
            string appearState = initAppear;
            string disappearState = initDisappear;
            int appearEvents = 0;
            int disappearEvents = 0;
            foreach (int floorIndex in floors)
            {
                bool appearChange = appearByFloor.TryGetValue(floorIndex, out KeyValuePair<string, float> appear)
                    && !string.Equals(appear.Key, appearState, StringComparison.Ordinal);
                bool disappearChange = disappearByFloor.TryGetValue(floorIndex, out KeyValuePair<string, float> disappear)
                    && !string.Equals(disappear.Key, disappearState, StringComparison.Ordinal);
                if (!appearChange && !disappearChange)
                {
                    continue;
                }
                var fields = new StringBuilder();
                if (appearChange)
                {
                    fields.Append(",\"trackAnimation\":\"").Append(appear.Key)
                        .Append("\",\"beatsAhead\":").Append(Num(appear.Value));
                    appearState = appear.Key;
                    appearEvents++;
                }
                if (disappearChange)
                {
                    fields.Append(",\"trackDisappearAnimation\":\"").Append(disappear.Key)
                        .Append("\",\"beatsBehind\":").Append(Num(disappear.Value));
                    disappearState = disappear.Key;
                    disappearEvents++;
                }
                evts.Add(new KeyValuePair<int, string>(floorIndex,
                    "{\"floor\":" + floorIndex.ToString(CultureInfo.InvariantCulture) + ",\"eventType\":\"AnimateTrack\"" + fields.ToString() + "}"));
            }

            if (evts.Count == 0)
            {
                logger.Log("轨道动画扫描完成：出现组件 " + appearByFloor.Count + " 格、消失组件 " + disappearByFloor.Count
                    + " 格，全部与状态一致，没有可写事件。");
                return levelJson;
            }

            summary = "轨道动画 " + evts.Count.ToString(CultureInfo.InvariantCulture) + " 处（出现 "
                + appearEvents.ToString(CultureInfo.InvariantCulture) + "、消失 "
                + disappearEvents.ToString(CultureInfo.InvariantCulture) + "）";
            logger.Log("轨道动画扫描完成：写入 " + evts.Count + " 个 AnimateTrack 事件——" + summary
                + "；初值 出现=" + initAppear + "、消失=" + initDisappear + "。");
            evts.Sort((a, b) => a.Key.CompareTo(b.Key));
            return LevelJsonArrayAppender.Append(levelJson, "actions", string.Join(",", evts.ConvertAll(e => e.Value).ToArray()));
        }

        private static void CollectAnimComponents(Type componentType, Scene scene, Type floorType, FieldInfo seqField,
            MethodInfo parentMethod, string animFieldName, string tilesFieldName, Dictionary<int, KeyValuePair<string, float>> target, string label)
        {
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(componentType, true))
            {
                Component component = item as Component;
                if (component == null || component.gameObject.scene != scene)
                {
                    continue;
                }
                Component floor = parentMethod.Invoke(component, new object[] { floorType }) as Component;
                if (floor == null)
                {
                    continue;
                }
                int floorIndex;
                try
                {
                    floorIndex = Convert.ToInt32(seqField.GetValue(floor), CultureInfo.InvariantCulture);
                }
                catch (Exception)
                {
                    continue;
                }
                if (floorIndex < 0 || target.ContainsKey(floorIndex))
                {
                    continue;   // 同格重复只认第一条
                }
                string anim = EnumName(AccessTools.Field(componentType, animFieldName)?.GetValue(component), null);
                if (string.IsNullOrEmpty(anim))
                {
                    continue;
                }
                float tiles = ReadFloatField(AccessTools.Field(componentType, tilesFieldName), component, 0f);
                target[floorIndex] = new KeyValuePair<string, float>(anim, tiles);
            }
        }

        private static float ReadFloatField(FieldInfo field, Component floor, float fallback)
        {
            if (field == null)
            {
                return fallback;
            }
            try
            {
                object raw = field.GetValue(floor);
                return raw == null ? fallback : Convert.ToSingle(raw, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static double ReadDoubleField(FieldInfo field, Component floor, double fallback)
        {
            if (field == null)
            {
                return fallback;
            }
            try
            {
                object raw = field.GetValue(floor);
                return raw == null ? fallback : Convert.ToDouble(raw, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static int ReadIntField(FieldInfo field, Component floor, int fallback)
        {
            if (field == null)
            {
                return fallback;
            }
            try
            {
                object raw = field.GetValue(floor);
                return raw == null ? fallback : Convert.ToInt32(raw, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static bool ReadBoolField(FieldInfo field, Component floor, bool fallback)
        {
            if (field == null)
            {
                return fallback;
            }
            try
            {
                object raw = field.GetValue(floor);
                return raw == null ? fallback : Convert.ToBoolean(raw, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static float ReadTileSizeSafe()
        {
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                PropertyInfo controllerProperty = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller");
                object controller = controllerProperty == null ? null : controllerProperty.GetValue(null, null);
                PropertyInfo tileSizeProperty = controller == null ? null : AccessTools.Property(controller.GetType(), "tileSize");
                if (tileSizeProperty == null)
                {
                    return 0f;
                }
                float tileSize = Convert.ToSingle(tileSizeProperty.GetValue(controller, null), CultureInfo.InvariantCulture);
                return tileSize > 0f ? tileSize : 0f;
            }
            catch (Exception)
            {
                return 0f;
            }
        }

        private sealed class FloorPerSample
        {
            public int SeqID;
            public float ExtraBeats;
            public int CountdownTicks;
            public float AngleCorrectionType;
            public string FreeroamOn;
            public string FreeroamOff;
            public int TapsNeeded;
            public int NumPlanets;
            public int HoldLength;
            public float HoldDistance;
            public bool ShowHoldTiming;
            public float MarginScale;
            public float RadiusScale;
            public bool HideJudgment;
            public bool HideIcon;
            public float LengthMult;
            public float WidthMult;
            public Vector3 FloorPos;    // v2.50.61：提取时刻的 transform.position（位置轨道的真载体）
            public Vector3 StartPos;    // v2.50.71：PrepVfx 重捕的静态参考位（含 offsetPos、不含 MoveTrack 补间）
            public float StartScale;
            public float OpacityVal;
            public float RotationOffset;
            public bool StickToFloor;
            public float EntryAngle;
            public float AngleLength;
            public bool Auto;
            // v2.50.69：MoveTrack 时间窗判据用（位置轨道第 ⑥ 项）——格起始时刻（拍）与该格速度。
            public float EntryBeats;
            public float Speed;
        }

        private sealed class FloorSample
        {
            public int SeqID;
            public string Rotation;
            public bool HasCcw;
            public bool Ccw;
        }

        private static void ReadLevelDefaults(out string ease, out int parts, out string behavior)
        {
            ease = "Linear";
            parts = 1;
            behavior = "Mirror";
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                PropertyInfo controllerProperty = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller");
                object controller = controllerProperty == null ? null : controllerProperty.GetValue(null, null);
                PropertyInfo levelDataProperty = controller == null ? null : AccessTools.Property(controller.GetType(), "levelData");
                object levelData = levelDataProperty == null ? null : levelDataProperty.GetValue(controller, null);
                if (levelData == null)
                {
                    return;
                }
                PropertyInfo easeProperty = AccessTools.Property(levelData.GetType(), "planetEase");
                PropertyInfo partsProperty = AccessTools.Property(levelData.GetType(), "planetEaseParts");
                PropertyInfo behaviorProperty = AccessTools.Property(levelData.GetType(), "planetEasePartBehavior");
                object rawEase = easeProperty?.GetValue(levelData, null);
                object rawParts = partsProperty?.GetValue(levelData, null);
                object rawBehavior = behaviorProperty?.GetValue(levelData, null);
                string parsedEase = rawEase?.ToString();
                if (!string.IsNullOrEmpty(parsedEase))
                {
                    ease = parsedEase;
                }
                if (rawParts != null)
                {
                    parts = Convert.ToInt32(rawParts, CultureInfo.InvariantCulture);
                }
                string parsedBehavior = rawBehavior?.ToString();
                if (!string.IsNullOrEmpty(parsedBehavior))
                {
                    behavior = parsedBehavior;
                }
            }
            catch (Exception)
            {
                // 读不到关卡默认值就按游戏字段默认 Linear / 1 / Mirror
            }
        }

        private static string EnumName(object value)
        {
            return value == null ? "Linear" : value.ToString();
        }

        private static string EnumName(object value, string fallback)
        {
            return value == null ? fallback : value.ToString();
        }

        private static string Num(float value)
        {
            return value.ToString("0.######", CultureInfo.InvariantCulture);
        }

        // v2.50.69：一个 MoveTrack 事件的「位移波」—— 用于判定某格的静态位移是不是它的动画效果。
        // 关键点（反编译坐实）：
        //   · ffxMoveFloorPlus.Decode（71006-71028）：start/end = IDFromTile(startTile/endTile)，
        //     targetPos = tileSize × positionOffset（71016）⇒ MoveTrack 的 positionOffset 是**绝对位移、单位格**；
        //     duration = GetFloat("duration") × crotchet（71008）⇒ 拍。
        //   · PositionTrack 的 positionOffset 是**相对当前 posState 的增量**（22548 `vector2 += ... × tileSize`）。
        // 判据不是逐波比较（只能挡 1:1 的 9/17），而是把「自上个 PositionTrack 起」的若干波**累加**再比
        // —— 见 MoveTrackAccumulator（XT-X 现场有 2~3 个 MoveTrack 对应 1 个 PositionTrack 的链式写法）。
        private sealed class MoveTrackWave
        {
            internal int TriggerSeq;          // 事件所在格（floor）
            internal Vector2 PositionOffset;  // 位移（格）—— 组件 targetPos / tileSize
            internal float DurationBeats;     // 动画时长（拍）—— 组件 duration / crotchet
            internal float EntryBeats;        // 触发格 entry 拍（由逐格样本回填）
            internal bool Consumed;           // 主循环是否已把它并入累计器（避免重复计入）
        }

        // v2.50.69：从场景里的 ffxMoveFloorPlus 组件收集位移波。
        // 为什么读组件而不是解析 levelJson：MoveTrack 的位移/时长在组件上是**已换算的运行时值**
        // （targetPos 已 ×tileSize、duration 已 ×crotchet），且同一批数据正是 SceneFfxEventExporter
        // 写出 MoveTrack 事件的来源 ⇒ 两者天然一致，不必再实现一个 JSON 解析器。
        // 组件扫不到的字段（duration 在基类、start/end 在子类）用反射沿继承链找。
        private static List<MoveTrackWave> CollectMoveTrackWaves(float tileSize,
            List<FloorPerSample> samples, out int waveCount)
        {
            var waves = new List<MoveTrackWave>();
            waveCount = 0;
            if (tileSize <= 0f)
            {
                return waves;
            }
            var entryBeatsByFloor = new Dictionary<int, float>();
            foreach (FloorPerSample sample in samples)
            {
                if (!entryBeatsByFloor.ContainsKey(sample.SeqID))
                {
                    entryBeatsByFloor[sample.SeqID] = sample.EntryBeats;
                }
            }
            try
            {
                Type moveFloorType = AccessTools.TypeByName("ffxMoveFloorPlus");
                if (moveFloorType == null || tileSize <= 0f)
                {
                    return waves;
                }
                FieldInfo startF = FindFieldInHierarchy(moveFloorType, "start");
                FieldInfo targetPosF = FindFieldInHierarchy(moveFloorType, "targetPos");
                FieldInfo durationF = FindFieldInHierarchy(moveFloorType, "duration");
                FieldInfo crotchetF = FindFieldInHierarchy(moveFloorType, "crotchet");
                FieldInfo positionUsedF = FindFieldInHierarchy(moveFloorType, "positionUsed");
                if (startF == null || targetPosF == null)
                {
                    return waves;
                }
                foreach (UnityEngine.Object found in UnityEngine.Object.FindObjectsOfType(moveFloorType, true))
                {
                    Component component = found as Component;
                    if (component == null)
                    {
                        continue;
                    }
                    if (positionUsedF != null && !ReadBoolField(positionUsedF, component, true))
                    {
                        continue;   // 只改透明度 / 旋转的 MoveTrack 不产生位移
                    }
                    Vector2 targetPos;
                    try
                    {
                        object rawPos = targetPosF.GetValue(component);
                        targetPos = rawPos is Vector2 vector ? vector : Vector2.zero;
                    }
                    catch (Exception)
                    {
                        continue;
                    }
                    if (float.IsNaN(targetPos.x) || float.IsNaN(targetPos.y))
                    {
                        continue;
                    }
                    int trigger;
                    try
                    {
                        trigger = Convert.ToInt32(startF.GetValue(component), CultureInfo.InvariantCulture);
                    }
                    catch (Exception)
                    {
                        continue;
                    }
                    Vector2 offset = new Vector2(targetPos.x / tileSize, targetPos.y / tileSize);
                    if (Mathf.Abs(offset.x) < 1e-4f && Mathf.Abs(offset.y) < 1e-4f)
                    {
                        continue;   // 没有位移的 MoveTrack 不参与判据
                    }
                    // duration 是运行时秒（Decode 里已 ×crotchet）；除回 crotchet 得拍。
                    float beats = 0f;
                    if (durationF != null && crotchetF != null)
                    {
                        float seconds = ReadFloatField(durationF, component, 0f);
                        float crotchet = ReadFloatField(crotchetF, component, 0f);
                        if (crotchet > 1e-4f)
                        {
                            beats = seconds / crotchet;
                        }
                    }
                    float entryBeats;
                    entryBeatsByFloor.TryGetValue(trigger, out entryBeats);
                    waves.Add(new MoveTrackWave
                    {
                        TriggerSeq = trigger,
                        PositionOffset = offset,
                        DurationBeats = Mathf.Abs(beats),
                        EntryBeats = entryBeats
                    });
                }
            }
            catch (Exception)
            {
                waves.Clear();
            }
            waveCount = waves.Count;
            return waves;
        }

        // 沿继承链找字段（duration / crotchet 等挂在 ffxPlusBase 上，start / targetPos 在 ffxMoveFloorPlus）。
        private static FieldInfo FindFieldInHierarchy(Type type, string name)
        {
            for (Type current = type; current != null; current = current.BaseType)
            {
                FieldInfo field = AccessTools.Field(current, name);
                if (field != null)
                {
                    return field;
                }
            }
            return null;
        }

        // v2.50.69 第 ⑥ 项判据（v2.50.69 二次修正：单波 → 累计链）：
        // 本格的静态位移是不是「自上一个 PositionTrack 以来、若干 MoveTrack 动画」的总效果？
        //
        // 为什么不是「单波相等」：XT-X 实测现场是**链式**的 —— 作者对连续几格各挂一个 MoveTrack
        // （如 floor 170 +2 / 171 +1 / 172 +2），然后只写**一个** PositionTrack（floor 173 off=5）
        // 把这三格的累计位移一次性补上；同理 158+159→160(3)、216+217→218(2)、228+229+230→231(5)。
        // 逐波比较（相对单波的 BaseDelta）只能命中「一格 MoveTrack ↔ 一个 PositionTrack」的 9/17，
        // 剩下 8 个都是链式（2~3 个 MoveTrack 之和）。⇒ 判据改为「**自上个 PositionTrack 起累计的
        // MoveTrack 位移之和** == 本格相对上个 PositionTrack 的增量」。离线对拍 17/17 全中。
        //
        // 命中条件（两条同时）：
        //   ① 累计 MoveTrack 位移 == 本格 PositionTrack 增量（容差 1e-2 格）；
        //   ② 每个被计入的 MoveTrack 都非零位移、且本格落在它的时间窗内（[触发 −2, 触发+duration +2] 拍）。
        // 语义依据：PositionTrack 的 positionOffset 是「相对当前 posState 的增量」（22548），
        // MoveTrack 的是「绝对位移、单位格」（71016 targetPos = tileSize × 值）；作者的写法就是
        // 「用一条 PositionTrack 把前面几条 MoveTrack 的位移补齐」，所以两者在增量口径上可直接相等。
        //
        // 累计器在写出一条**合法** PositionTrack 时清零（那一格起是新的增量基准）；命中跳过时也清零
        // ——被跳过的 PositionTrack 本身就是那段 MoveTrack 的复述，运动已经由 MoveTrack 事件表达。
        private sealed class MoveTrackAccumulator
        {
            internal Vector2 Sum;          // 自上个 PositionTrack 起累计的 MoveTrack 位移（格）
            internal float WindowEnd;      // 已计入波中「触发拍 + 时长 + 2」的最大值
            internal float WindowStart;    // 已计入波中「触发拍 − 2」的最小值
            internal bool HasAny;          // 是否至少计入过一个非零波

            internal void Reset()
            {
                Sum = Vector2.zero;
                WindowStart = float.MaxValue;
                WindowEnd = float.MinValue;
                HasAny = false;
            }

            // 把一个触发格 ≤ 当前格的 MoveTrack 波并入累计（时间窗同步扩张）。
            internal void Add(MoveTrackWave wave)
            {
                if (wave == null || Mathf.Abs(wave.PositionOffset.x) < 1e-4f && Mathf.Abs(wave.PositionOffset.y) < 1e-4f)
                {
                    return;
                }
                Sum += wave.PositionOffset;
                float start = wave.EntryBeats - 2f;
                float end = wave.EntryBeats + wave.DurationBeats + 2f;
                if (start < WindowStart)
                {
                    WindowStart = start;
                }
                if (end > WindowEnd)
                {
                    WindowEnd = end;
                }
                HasAny = true;
            }

            // 本格（增量 = incSteps 格、entry 拍 = sampleEntryBeats）是否整体复述了累计的 MoveTrack 位移？
            internal bool Matches(Vector2 incSteps, float sampleEntryBeats)
            {
                if (!HasAny)
                {
                    return false;
                }
                if (Mathf.Abs(Sum.x - incSteps.x) > 1e-2f || Mathf.Abs(Sum.y - incSteps.y) > 1e-2f)
                {
                    return false;
                }
                // 时间窗宽一点无害：位移完全相等本身就是极强的判据（作者真有意摆等量静态位移的概率极低）。
                return sampleEntryBeats >= WindowStart && sampleEntryBeats <= WindowEnd;
            }
        }

        // v2.50.50：轨道颜色（ColorTrack）—— 每格 ffxChangeTrack 组件序列化的就是 ApplyEventsToFloors 的颜色状态
        // （scnGame 656-663：color1/color2/colorType/colorAnimDuration/pulseType/pulseLength/startOfColorChange(锚点 int)、texture；
        // floor.styleNum = trackStyle）。反编译语义（389-463）：事件带 trackColorType 键时锚点更新为事件所在格（num17 → tempStartOfColorChange = floor4.seqID），
        // 锚点随状态逐格继承 ⇒ 序列化锚点在格 f 变化 ⟺ f 上有带 trackColorType 的事件 ⇒ 写回 trackColorType 必须搭 "startOfColorChange":true。
        // ChangeTrack（606-622）是同状态机的「立即变体」（还带 trackAnimation/beats），逐格状态分不出来，统一还原成 ColorTrack。
        // 初值 = levelData.trackColor*/trackStyle（JSON 关加载时首个事件前用的就是它，327-346）；levelData 读不到时在首格强制写全量事件兜底。
        internal static string AppendTrackColorEvents(string levelJson, UnityModManager.ModEntry.ModLogger logger, out string summary)
        {
            summary = null;
            Type floorType = AccessTools.TypeByName("scrFloor");
            Type changeType = AccessTools.TypeByName("ffxChangeTrack");
            FieldInfo seqField = floorType == null ? null : AccessTools.Field(floorType, "seqID");
            FieldInfo styleNumField = floorType == null ? null : AccessTools.Field(floorType, "styleNum");
            if (floorType == null || changeType == null || seqField == null || styleNumField == null)
            {
                logger.Log("轨道颜色扫描缺少 scrFloor/ffxChangeTrack 类型，跳过。");
                return levelJson;
            }
            FieldInfo color1F = AccessTools.Field(changeType, "color1");
            FieldInfo color2F = AccessTools.Field(changeType, "color2");
            FieldInfo typeF = AccessTools.Field(changeType, "colorType");
            FieldInfo animDurF = AccessTools.Field(changeType, "colorAnimDuration");
            FieldInfo pulseF = AccessTools.Field(changeType, "pulseType");
            FieldInfo pulseLenF = AccessTools.Field(changeType, "pulseLength");
            FieldInfo anchorF = AccessTools.Field(changeType, "startOfColorChange");
            FieldInfo textureF = AccessTools.Field(changeType, "texture");
            if (color1F == null || color2F == null || typeF == null || animDurF == null
                || pulseF == null || pulseLenF == null || anchorF == null)
            {
                logger.Log("轨道颜色扫描缺少 ffxChangeTrack 字段，跳过。");
                return levelJson;
            }
            // v2.50.70：ffxChangeTrack.color1/color2 的字段初值是 UnityEngine.Color.clear（= 00000000 全透明黑），
            // 它只是「未显式设色」的哨兵值、不是真的轨道颜色 —— 游戏自己在 SetFxPlusFromComponents（反编译 24197-24198）里
            // 就是这么判的：`colorX == Color.clear ? floor.floorRenderer.color : colorX`。
            // 不镜像这条 ⇒ 所有「颜色来自 settings 而非事件」的格子会被原样写成 trackColor:"00000000"
            // （12-X 实测：settings.trackColor=debb7b，却烘出 floor0 trackColor=00000000 ⇒ 编辑器轨道变黑/怪色）。
            // FloorRenderer.color 是 abstract 属性（74992，`public abstract Color color { get; set; }`）
            // ⇒ 用 Property 反射取；载体 = scrFloor.floorRenderer（public 字段，55823）。
            FieldInfo floorRendererF = AccessTools.Field(floorType, "floorRenderer");
            PropertyInfo rendererColorProp = null;
            if (floorRendererF != null)
            {
                rendererColorProp = AccessTools.Property(floorRendererF.FieldType, "color");
            }

            // 初值 = levelData 默认设置（反射读取；读不到时 defaultsOk=false，首格强制全量事件兜底）
            bool defaultsOk = true;
            Color defColor1 = Color.white;
            Color defColor2 = Color.white;
            string defType = "Single";
            float defAnimDur = 2f;
            string defPulse = "None";
            int defPulseLen = 10;
            int defStyle = 0;
            Type styleEnumType = null;
            // v2.50.70：逐个健壮读取 —— 旧版任何一个属性返回 null/抛异常都会把 defaultsOk 整体打成 false
            // ⇒ 首格被迫写「全量事件」把 settings 顶掉（12-X 实测就是这条：floor0 写出 trackColor=00000000）。
            // 现在每个属性单独 try/catch，只有「颜色」这两项读不到才算 defaultsOk=false（颜色是真关键项）。
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                object controller = AccessTools.Property(adoBaseType, "controller")?.GetValue(null, null);
                object levelData = controller == null ? null : AccessTools.Property(controller.GetType(), "levelData")?.GetValue(controller, null);
                if (levelData == null)
                {
                    defaultsOk = false;
                }
                else
                {
                    Type ldType = levelData.GetType();
                    bool gotColor1 = TryReadProperty(ldType, levelData, "trackColor", out object rawColor1);
                    bool gotColor2 = TryReadProperty(ldType, levelData, "secondaryTrackColor", out object rawColor2);
                    if (gotColor1 && rawColor1 is Color color1)
                    {
                        defColor1 = color1;
                    }
                    else
                    {
                        defaultsOk = false;
                    }
                    if (gotColor2 && rawColor2 is Color color2)
                    {
                        defColor2 = color2;
                    }
                    else
                    {
                        defaultsOk = false;
                    }
                    if (TryReadProperty(ldType, levelData, "trackColorType", out object rawType))
                    {
                        defType = EnumName(rawType, "Single");
                    }
                    if (TryReadProperty(ldType, levelData, "trackColorAnimDuration", out object rawDur) && rawDur != null)
                    {
                        defAnimDur = Convert.ToSingle(rawDur, CultureInfo.InvariantCulture);
                    }
                    if (TryReadProperty(ldType, levelData, "trackColorPulse", out object rawPulse))
                    {
                        defPulse = EnumName(rawPulse, "None");
                    }
                    if (TryReadProperty(ldType, levelData, "trackPulseLength", out object rawPulseLen) && rawPulseLen != null)
                    {
                        defPulseLen = Convert.ToInt32(rawPulseLen, CultureInfo.InvariantCulture);
                    }
                    if (TryReadProperty(ldType, levelData, "trackStyle", out object rawStyle) && rawStyle != null)
                    {
                        defStyle = Convert.ToInt32(rawStyle, CultureInfo.InvariantCulture);
                        styleEnumType = rawStyle.GetType();
                    }
                }
            }
            catch (Exception)
            {
                defaultsOk = false;
            }

            // v2.50.59：levelData 读不到时（defaultsOk=false）也要能写出事件级 trackStyle ——
            // 首条全量事件会带 trackStyle，Enum.GetName 需要枚举类型；从全局类型补上。
            if (styleEnumType == null)
            {
                styleEnumType = AccessTools.TypeByName("TrackStyle");
            }

            Scene scene = SceneManager.GetActiveScene();
            var samples = new List<ColorSample>();
            int missingComponent = 0;
            int texturedFloors = 0;
            int clearColorFallbacks = 0;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType, true))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != scene)
                {
                    continue;
                }
                int seq;
                try
                {
                    seq = Convert.ToInt32(seqField.GetValue(floor), CultureInfo.InvariantCulture);
                }
                catch (Exception)
                {
                    continue;
                }
                if (seq < 0)
                {
                    continue;
                }
                Component change = floor.GetComponent(changeType);
                if (change == null)
                {
                    missingComponent++;
                    continue;
                }
                Color c1 = (Color)color1F.GetValue(change);
                Color c2 = (Color)color2F.GetValue(change);
                // v2.50.70：镜像 SetFxPlusFromComponents（24197-24198）—— Color.clear 是「未显式设色」哨兵，
                // 真值取该格 floorRenderer.color（= 游戏解析后的实际轨道颜色）。
                if (IsColorClear(c1) || IsColorClear(c2))
                {
                    Color resolved = ReadFloorRendererColor(floor, floorRendererF, rendererColorProp);
                    if (IsColorClear(c1))
                    {
                        c1 = resolved;
                    }
                    if (IsColorClear(c2))
                    {
                        c2 = resolved;
                    }
                    clearColorFallbacks++;
                }
                string type = EnumName(typeF.GetValue(change), "Single");
                float dur = Convert.ToSingle(animDurF.GetValue(change), CultureInfo.InvariantCulture);
                string pulse = EnumName(pulseF.GetValue(change), "None");
                int pulseLen = Convert.ToInt32(pulseLenF.GetValue(change), CultureInfo.InvariantCulture);
                int anchor = Convert.ToInt32(anchorF.GetValue(change), CultureInfo.InvariantCulture);
                int style = Convert.ToInt32(styleNumField.GetValue(floor), CultureInfo.InvariantCulture);
                if (textureF != null && textureF.GetValue(change) is UnityEngine.Object tex && tex != null)
                {
                    texturedFloors++;
                }
                samples.Add(new ColorSample(seq, c1, c2, type, dur, pulse, pulseLen, anchor, style));
            }

            if (samples.Count == 0)
            {
                logger.Log("轨道颜色扫描完成：没有带 ffxChangeTrack 的格子（missing " + missingComponent + "），跳过。");
                return levelJson;
            }
            samples.Sort((left, right) => left.Seq.CompareTo(right.Seq));

            Color stateC1 = defColor1;
            Color stateC2 = defColor2;
            string stateType = defType;
            float stateDur = defAnimDur;
            string statePulse = defPulse;
            int statePulseLen = defPulseLen;
            int stateAnchor = 0;   // scnGame 318：startOfColorChange = floors[0].seqID
            int stateStyle = defStyle;
            bool knownState = defaultsOk;

            var events = new StringBuilder();
            int eventCount = 0;
            int lastSeq = int.MinValue;
            foreach (ColorSample s in samples)
            {
                if (s.Seq == lastSeq)
                {
                    continue;   // 同一格重复只认第一条
                }
                lastSeq = s.Seq;
                bool c1Changed = knownState && ColorDiffers(s.Color1, stateC1);
                bool c2Changed = knownState && ColorDiffers(s.Color2, stateC2);
                bool typeChanged = knownState && !string.Equals(s.Type, stateType, StringComparison.Ordinal);
                bool anchorChanged = knownState && s.Anchor != stateAnchor;
                bool durChanged = knownState && Mathf.Abs(s.AnimDur - stateDur) > 1e-4f;
                bool pulseChanged = knownState && !string.Equals(s.Pulse, statePulse, StringComparison.Ordinal);
                bool pulseLenChanged = knownState && s.PulseLen != statePulseLen;
                bool styleChanged = knownState && s.Style != stateStyle;
                bool anyChange = c1Changed || c2Changed || typeChanged || anchorChanged || durChanged
                    || pulseChanged || pulseLenChanged || styleChanged || !knownState;
                if (!anyChange)
                {
                    continue;
                }

                var item = new StringBuilder();
                item.Append("{\"floor\":").Append(s.Seq.ToString(CultureInfo.InvariantCulture))
                    .Append(",\"eventType\":\"ColorTrack\"");
                if (!knownState || typeChanged || anchorChanged)
                {
                    // 锚点随 trackColorType 键更新（408-415）⇒ 写类型必须搭 startOfColorChange:true
                    item.Append(",\"trackColorType\":\"").Append(s.Type).Append("\",\"startOfColorChange\":true");
                }
                if (!knownState || c1Changed)
                {
                    item.Append(",\"trackColor\":\"").Append(Hex(s.Color1)).Append("\"");
                }
                if (!knownState || c2Changed)
                {
                    item.Append(",\"secondaryTrackColor\":\"").Append(Hex(s.Color2)).Append("\"");
                }
                if (!knownState || durChanged)
                {
                    item.Append(",\"trackColorAnimDuration\":").Append(Num(s.AnimDur));
                }
                if (!knownState || pulseChanged)
                {
                    item.Append(",\"trackColorPulse\":\"").Append(s.Pulse).Append("\"");
                }
                if (!knownState || pulseLenChanged)
                {
                    item.Append(",\"trackPulseLength\":").Append(s.PulseLen.ToString(CultureInfo.InvariantCulture));
                }
                if ((!knownState || styleChanged) && styleEnumType != null)
                {
                    string styleName = Enum.GetName(styleEnumType, s.Style);
                    if (!string.IsNullOrEmpty(styleName))
                    {
                        item.Append(",\"trackStyle\":\"").Append(styleName).Append("\"");
                    }
                }
                item.Append("}");
                if (eventCount > 0)
                {
                    events.Append(',');
                }
                events.Append(item);
                eventCount++;

                stateC1 = s.Color1;
                stateC2 = s.Color2;
                stateType = s.Type;
                stateDur = s.AnimDur;
                statePulse = s.Pulse;
                statePulseLen = s.PulseLen;
                stateAnchor = s.Anchor;
                stateStyle = s.Style;
                knownState = true;
            }

            logger.Log("轨道颜色扫描完成：读 " + samples.Count + " 格（missing " + missingComponent + "），写入 "
                + eventCount + " 个 ColorTrack 事件"
                + (clearColorFallbacks > 0 ? "；" + clearColorFallbacks + " 格颜色来自 floorRenderer（组件值为 Color.clear 哨兵）" : "")
                + (texturedFloors > 0 ? "；" + texturedFloors + " 格带轨道贴图（trackTexture 需要图片文件，本版不还原）" : ""));
            if (eventCount == 0)
            {
                return levelJson;
            }
            summary = "轨道颜色 " + eventCount + " 处";
            return LevelJsonArrayAppender.Append(levelJson, "actions", events.ToString());
        }

        // v2.50.70：健壮读一个属性（找不到 / 抛异常都返回 false，绝不连带把别的读也毁掉）。
        private static bool TryReadProperty(Type type, object instance, string name, out object value)
        {
            value = null;
            try
            {
                PropertyInfo property = AccessTools.Property(type, name);
                if (property == null)
                {
                    return false;
                }
                value = property.GetValue(instance, null);
                return true;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static bool ColorDiffers(Color a, Color b)
        {
            return Mathf.Abs(a.r - b.r) > 1e-4f || Mathf.Abs(a.g - b.g) > 1e-4f
                || Mathf.Abs(a.b - b.b) > 1e-4f || Mathf.Abs(a.a - b.a) > 1e-4f;
        }

        // v2.50.70：UnityEngine.Color.clear = (0,0,0,0)。ffxChangeTrack.color1/color2 的字段初值就是它，
        // 语义 = 「本格没有显式设色」（游戏 24197-24198 用它判 fallback）。用逐分量容差判，防浮点噪声。
        private static bool IsColorClear(Color c)
        {
            return Mathf.Abs(c.r) < 1e-4f && Mathf.Abs(c.g) < 1e-4f
                && Mathf.Abs(c.b) < 1e-4f && Mathf.Abs(c.a) < 1e-4f;
        }

        // v2.50.70：读该格解析后的实际轨道颜色 —— scrFloor.floorRenderer（public 字段）→ FloorRenderer.color
        // （abstract 属性）。等价于游戏 SetFxPlusFromComponents 里 Color.clear 分支用的 listFloor.floorRenderer.color。
        private static Color ReadFloorRendererColor(Component floor, FieldInfo floorRendererF, PropertyInfo rendererColorProp)
        {
            if (floor == null || floorRendererF == null || rendererColorProp == null)
            {
                return Color.white;
            }
            try
            {
                object renderer = floorRendererF.GetValue(floor);
                if (renderer == null)
                {
                    return Color.white;
                }
                object raw = rendererColorProp.GetValue(renderer, null);
                return raw is Color color ? color : Color.white;
            }
            catch (Exception)
            {
                return Color.white;
            }
        }

        // v2.50.52：TryReadSongOffsetBeats 已删除 —— 反编译坐实 CalculateFloorEntryTimes() 硬编码
        // listFloors[0].entryTime = 0.0，floor0.entryTime 路线恒为 0；偏移改由 GameBindings 直接读
        // scrLevelMaker.addoffset（秒）×1000 写 settings.offset（毫秒），见 GameBindings maker 路径。

        private static string Hex(Color c)
        {
            return c.a >= 0.999f ? ColorUtility.ToHtmlStringRGB(c) : ColorUtility.ToHtmlStringRGBA(c);
        }

        private sealed class ColorSample
        {
            public ColorSample(int seq, Color c1, Color c2, string type, float dur, string pulse, int pulseLen, int anchor, int style)
            {
                Seq = seq;
                Color1 = c1;
                Color2 = c2;
                Type = type;
                AnimDur = dur;
                Pulse = pulse;
                PulseLen = pulseLen;
                Anchor = anchor;
                Style = style;
            }

            public int Seq;
            public Color Color1;
            public Color Color2;
            public string Type;
            public float AnimDur;
            public string Pulse;
            public int PulseLen;
            public int Anchor;
            public int Style;
        }

        internal static string AddLoadedFloorEvents(string levelJson, UnityModManager.ModEntry.ModLogger logger, out int eventCount)
        {
            eventCount = 0;
            Type floorType = AccessTools.TypeByName("scrFloor");
            Type speedType = AccessTools.TypeByName("ffxSpeed");
            if (floorType == null)
            {
                logger.Log("未找到 scrFloor，跳过全格事件扫描。");
                return levelJson;
            }

            FieldInfo sequenceField = AccessTools.Field(floorType, "seqID");
            if (sequenceField == null)
            {
                logger.Log("全格事件扫描缺少 scrFloor.seqID 字段。");
                return levelJson;
            }

            // scrFloor.speed 是「到本格为止的**累计**速度」，不是本格事件的倍率。
            // 游戏侧依据（反编译 ApplyEventsToFloors）：speedType=Bpm 时取 beatsPerMinute、
            // 否则 num = (首个 ? 基准BPM * 累计 : 累计 * bpmMultiplier)，最后 floor.speed = num / 基准BPM；
            // 轨道图标逻辑同样是 (floor.speed - 上一格.speed) / 上一格.speed。
            // ⚠ 因此**绝不能**把 floor.speed 当 bpmMultiplier 直接写回去：Multiplier 是相对倍率，
            // 累计值写进去等于又乘了一遍，整条速度线会连乘错乱（旧行为就是这个 bug）。
            // 正确做法：按格号排序，逐格与「上一格的累计速度」比，只在**变化处**写一条相对倍率 = 新/旧。
            FieldInfo floorSpeedField = AccessTools.Field(floorType, "speed");
            FieldInfo componentSpeedField = speedType == null ? null : AccessTools.Field(speedType, "speed");

            Scene scene = SceneManager.GetActiveScene();
            var report = new StringBuilder();
            var events = new StringBuilder();
            var measured = new List<KeyValuePair<int, float>>();
            int floorCount = 0;
            int skippedFloors = 0;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != scene)
                    continue;

                int floorIndex;
                try
                {
                    floorIndex = Convert.ToInt32(sequenceField.GetValue(floor), CultureInfo.InvariantCulture);
                }
                catch (Exception)
                {
                    continue;
                }
                if (floorIndex < 0)
                    continue;

                floorCount++;
                report.Append("floor=").Append(floorIndex).Append(" name=").Append(floor.gameObject.name)
                    .Append(" position=").Append(floor.transform.position.ToString("F3", CultureInfo.InvariantCulture))
                    .Append(" rotation=").Append(floor.transform.eulerAngles.ToString("F1", CultureInfo.InvariantCulture)).AppendLine();

                foreach (Component component in floor.GetComponentsInChildren<Component>(true))
                {
                    if (component != null)
                        report.Append("  component=").Append(component.GetType().FullName ?? component.GetType().Name).AppendLine();
                }

                float speed;
                if (!TryReadFloorSpeed(floor, floorSpeedField, speedType, componentSpeedField, out speed))
                {
                    skippedFloors++;
                    continue;
                }
                measured.Add(new KeyValuePair<int, float>(floorIndex, speed));
            }

            if (measured.Count == 0)
            {
                logger.Log("全格扫描完成：发现 " + floorCount + " 个方块；未读到任何格速度（缺 scrFloor.speed 字段与 ffxSpeed 组件）。已写入组件报告。");
                WriteReport(report, scene.name, floorCount, 0, logger);
                return levelJson;
            }

            measured.Sort((left, right) => left.Key.CompareTo(right.Key));

            // v2.50.102：基准不再硬写 1f。
            // 旧写法 `float previous = 1f` 的前提是「第 0 格速度 = 1」，实测不成立：CI-X 基准 BPM 90、
            // 谱面事件里写的是 100，于是 scrFloor.speed 第 0 格读到 1.1111（= 100/90）、第 1 格又回到 1.0
            // ⇒ 凭空写出「×1.1111 @floor 0」和「×0.9 @floor 1」两条假变速。前两格之外才可信，
            // 所以基准取「第一个 floor ≥ 2 的格」的读数，且 baseline 之前的格一律不出事件。
            int baseline = 0;
            while (baseline < measured.Count - 1 && measured[baseline].Key < 2)
                baseline++;
            float previous = measured[baseline].Value;
            int lastFloor = int.MinValue;
            for (int i = baseline + 1; i < measured.Count; i++)
            {
                KeyValuePair<int, float> entry = measured[i];
                if (entry.Key == lastFloor)
                    continue;         // 同一格重复出现（多份组件）只认第一条
                lastFloor = entry.Key;

                float value = entry.Value;
                if (float.IsNaN(value) || float.IsInfinity(value) || value <= 0f)
                    continue;
                if (Math.Abs(value - previous) <= 0.001f)
                {
                    previous = value;
                    continue;         // 这一格没有变速
                }

                float relative = value / previous;
                if (eventCount > 0)
                    events.Append(',');
                events.Append("{\"floor\":").Append(entry.Key.ToString(CultureInfo.InvariantCulture))
                    .Append(",\"eventType\":\"SetSpeed\",\"speedType\":\"Multiplier\",\"bpmMultiplier\":")
                    .Append(relative.ToString("0.######", CultureInfo.InvariantCulture)).Append('}');
                eventCount++;
                previous = value;
            }

            if (baseline > 0)
            {
                logger.Log("速度扫描基准：前 " + measured[baseline].Key + " 格读数不可靠（起始格 speed 受基准 BPM 影响），已跳过，基准取第 "
                    + measured[baseline].Key + " 格的 " + measured[baseline].Value.ToString("0.####", CultureInfo.InvariantCulture) + "。");
            }

            // v2.50.91 诊断（只报数，不改变输出行为）：
            // 官谱原场景（烘焙型）里 scrFloor.speed 往往**不反映**挂在上面的 ffxSpeed 脚本事件。
            // 实测 1-X：168 格里只有第 161 格读出变化（0.25），而场景里有 18 个 ffxSpeed 组件，
            // 9-06 那版提取拿到过 10 个速度变化点 ⇒ 两边的数字差得很远。
            // 在没搞清 ffxSpeed.speed 到底是「相对倍率」还是「绝对累计速度」之前，
            // 贸然用它写 bpmMultiplier 会重演「整条速度线连乘错乱」的老 bug（见本方法开头注释）。
            // 所以先把两边并排报出来，下一步按实测再定。
            int speedComponentCount = 0;
            var speedComponentSamples = new List<string>();
            if (speedType != null)
            {
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(speedType))
                {
                    Component component = item as Component;
                    if (component == null || component.gameObject.scene != scene)
                        continue;
                    speedComponentCount++;
                    if (speedComponentSamples.Count >= 12)
                        continue;
                    FieldInfo sampleField = AccessTools.Field(component.GetType(), "speed") ?? componentSpeedField;
                    if (sampleField == null)
                        continue;
                    try
                    {
                        float raw = Convert.ToSingle(sampleField.GetValue(component), CultureInfo.InvariantCulture);
                        speedComponentSamples.Add(raw.ToString("0.####", CultureInfo.InvariantCulture));
                    }
                    catch (Exception)
                    {
                        // 读不到就跳过，诊断不能影响主流程
                    }
                }
            }
            if (speedComponentCount > 0)
            {
                logger.Log("速度扫描对照：scrFloor.speed 变化点 " + eventCount + " 个；场景内 ffxSpeed 组件 "
                    + speedComponentCount + " 个"
                    + (speedComponentSamples.Count > 0
                        ? "（前 " + speedComponentSamples.Count + " 个 speed 值："
                            + string.Join(", ", speedComponentSamples.ToArray()) + "）"
                        : string.Empty)
                    + "。两个数差得远就说明这一版速度事件没扫全。");
            }

            report.AppendLine("measuredFloors=" + measured.Count + " skippedFloors=" + skippedFloors
                + " speedChangeEvents=" + eventCount);
            WriteReport(report, scene.name, floorCount, eventCount, logger);
            if (eventCount == 0)
            {
                logger.Log("全格扫描完成：发现 " + floorCount + " 个方块；未发现可安全转换的速度事件。已写入组件报告。");
                return levelJson;
            }

            string joined = events.ToString();
            int firstComma = joined.IndexOf(',');
            logger.Log("扫描事件首条示例: " + (firstComma < 0 ? joined : joined.Substring(0, firstComma)));
            logger.Log("全格扫描完成：发现 " + floorCount + " 个方块，写入 " + eventCount + " 个 SetSpeed 事件，并保存组件报告。");
            return LevelJsonArrayAppender.Append(levelJson, "actions", events.ToString());
        }

        // 优先读 scrFloor.speed（每格都有、语义就是累计速度）；字段缺失时才退回扫 ffxSpeed 组件。
        private static bool TryReadFloorSpeed(Component floor, FieldInfo floorSpeedField, Type speedType, FieldInfo componentSpeedField, out float speed)
        {
            speed = 1f;
            if (floorSpeedField != null)
            {
                try
                {
                    object raw = floorSpeedField.GetValue(floor);
                    if (raw != null)
                    {
                        speed = Convert.ToSingle(raw, CultureInfo.InvariantCulture);
                        return true;
                    }
                }
                catch (Exception)
                {
                    // 字段读不到就退回组件扫描
                }
            }

            if (speedType == null)
                return false;
            foreach (Component component in ((Component)floor).GetComponentsInChildren<Component>(true))
            {
                if (component == null || !speedType.IsAssignableFrom(component.GetType()))
                    continue;
                FieldInfo field = AccessTools.Field(component.GetType(), "speed") ?? componentSpeedField;
                if (field == null)
                    continue;
                try
                {
                    speed = Convert.ToSingle(field.GetValue(component), CultureInfo.InvariantCulture);
                    return true;
                }
                catch (Exception)
                {
                    continue;
                }
            }
            return false;
        }

        private static void WriteReport(StringBuilder report, string sceneName, int floorCount, int eventCount, UnityModManager.ModEntry.ModLogger logger)
        {
            try
            {
                string directory = Path.Combine(Application.persistentDataPath, "devmode", "OfficialEditorCopies");
                Directory.CreateDirectory(directory);
                string safeName = string.IsNullOrEmpty(sceneName) ? "scene" : sceneName;
                foreach (char invalid in Path.GetInvalidFileNameChars())
                    safeName = safeName.Replace(invalid, '_');
                string path = Path.Combine(directory, safeName + "_component_scan.txt");
                File.WriteAllText(path, "floors=" + floorCount + " events=" + eventCount + Environment.NewLine + report.ToString(), new UTF8Encoding(false));
                logger.Log("方块组件扫描报告：" + path);
            }
            catch (Exception exception)
            {
                logger.Log("方块组件扫描报告写入失败：" + exception.Message);
            }
        }
    }
}