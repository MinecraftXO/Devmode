using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 「变速遮挡 → 搬格」—— 用户配方（v2.50.25，原话：「在遮挡的地方放一个位置轨道，设置在周围没方块的地方，
    // 然后再前几个加一个移动轨道，设置全部起点方块，然后两个数值都填位置轨道在的轨道数，
    // 最后位置偏移填位置轨道偏移的负数」）：
    //
    //   1) 遮挡格 j（重叠对里靠后的那格，后画的盖住先画的）放 **PositionTrack**：
    //      positionOffset = P（指向周围没方块的空地）、justThisTile = true（只动这一格，不传尾巴）。
    //      反编译坐实（ApplyEventsToFloors 22549-22560）：`if (!output6) vector = vector2` ——
    //      justThisTile=true 时偏移只落到当前格的 offsetPos，不并入 running vector。
    //   2) 前面第 lead 格放 **MoveTrack**：startTile / endTile 都指向 j（用户口径「两个数值都填
    //      位置轨道在的轨道数」），positionOffset = −P。反编译坐实 MoveTrack 目标 =
    //      startPos(含 PT 烘焙) + positionOffset ⇒ −P 正好把停到空地的格子**搬回原位**。
    //      球到 j−lead 触发、duration 内搬回 —— 球到之前格子已经回到原位，落格正常。
    //
    // 效果：缠绕 / 交叉处「碍事」的那几格平时停在旁边空地（看得到被盖住的轨道），
    // 球快到时逐格滑回原位（行星落点用 floor.transform.position，跟着已烘进的位移走，
    // 所以「搬回来再落球」是必要的）。纯外观：判定按逻辑格，不受位移影响。
    //
    // 与淡出编舞（TrackDensityAnimator）互不干扰：MoveTrack 的字段通道是独立的
    //（Decode 缺字段 = disabled = 不碰那一路，反编译 item5.disabled["positionOffset"] 坐实），
    // 预隐藏管 opacity、搬格管 positionOffset，同一格两个事件各管各的。
    internal static class OcclusionRelocator
    {
        private const string Tag = "devmode-reloc";

        // v2.50.30：本次换算搬过的格号集合——运行时给 CameraTrackMoveFollow 用（这些格的
        // 搬回动画不参与镜头平移）。每次换算开头清空重建（跨谱 / 重换算不残留）。
        internal static readonly HashSet<int> RelocatedFloors = new HashSet<int>();

        // ===== v2.50.56：运行时搬格表重建 =====
        // 上面这个集合只在**换算会话**里被填充 —— 重启游戏后直接玩已转换好的成品谱，集合是空的，
        // v2.50.30 的搬格排除整块失效：搬格的「滑回原位」动画被当成作者编排的方块移动算进镜头
        // 平移，和贴边缓和 / 拉回兜底打架（2026-10-01 用户报「现在连普通能打开玩的关卡视角都会飞」：
        // Felys 三球 43 组搬格，Player.log 实测平移爬到 13.2 单位、夹紧比例反复 0%~80%、
        // 贴边缓和一步推 213.52 单位、拉回兜底 35 次）。这里按 eventTag=devmode-reloc 从
        // **活谱面数据**重建搬格表；三个镜头功能（跟镜头平移 / 贴边缓和 / 拉回兜底）都先调
        // Ensure —— 换关（levelData 引用变化）自动重扫，转换会话里换算器登记的表也会被
        // 重扫按同样的事件填回来（幂等）。
        private static object lastScannedLevel;
        private static bool runtimeScanAttempted;
        private static Type planetTypeForRuntime;
        private static System.Reflection.FieldInfo planetCurrFloorField;
        private static System.Reflection.FieldInfo floorIndexForRuntime;

        internal static void EnsureRuntimeRelocTags()
        {
            try
            {
                object level = GameBindings.GetLiveLevelData();
                if (level == null)
                {
                    return;
                }

                if (runtimeScanAttempted && ReferenceEquals(level, lastScannedLevel))
                {
                    return;
                }

                runtimeScanAttempted = true;
                lastScannedLevel = level;
                RelocatedFloors.Clear();
                IList events = GameBindings.GetLevelEvents(level);
                if (events == null)
                {
                    return;
                }

                foreach (object action in events)
                {
                    string type = GameBindings.GetActionEventType(action);
                    if (type != "MoveTrack" && type != "PositionTrack")
                    {
                        continue;
                    }

                    object tag = GameBindings.GetActionValue(action, "eventTag");
                    if (tag == null || !string.Equals(Convert.ToString(tag), Tag, StringComparison.Ordinal))
                    {
                        continue;
                    }

                    int floor = GameBindings.GetActionFloor(action);
                    if (type == "PositionTrack")
                    {
                        // 被搬走、平时停在空地的格本身。
                        if (floor >= 0)
                        {
                            RelocatedFloors.Add(floor);
                        }

                        continue;
                    }

                    // MoveTrack：搬回事件挂在触发格 floor = j − lead，startTile 的相对偏移就是
                    // lead（BuildMoveBack：startTile/endTile = [lead, "ThisTile"]），
                    // 被搬的格 = floor + lead。
                    int lead = ReadTileOffsetLead(GameBindings.GetActionValue(action, "startTile"));
                    int target = lead > 0 ? floor + lead : floor;
                    if (target >= 0)
                    {
                        RelocatedFloors.Add(target);
                    }
                }
            }
            catch (Exception)
            {
                // 扫描失败退回「没有搬格表」——镜头功能按老逻辑走，不因此停摆。
            }
        }

        // 球（行星 transform）当前所在格是不是搬格。是的话搬格演出期间球实体正停在停点空地
        // 等格子滑回 —— 贴边缓和 / 拉回兜底任何「把镜头对准球」的动作都是对着演出甩镜头，一律不碰。
        internal static bool IsBallOnRelocatedFloor(Transform ball)
        {
            if (ball == null || RelocatedFloors.Count == 0)
            {
                return false;
            }

            try
            {
                if (planetTypeForRuntime == null)
                {
                    planetTypeForRuntime = AccessTools.TypeByName("scrPlanet");
                    if (planetTypeForRuntime != null)
                    {
                        planetCurrFloorField = AccessTools.Field(planetTypeForRuntime, "currfloor");
                    }
                }

                if (planetCurrFloorField == null)
                {
                    return false;
                }

                Component planet = ball.GetComponent(planetTypeForRuntime);
                if (planet == null)
                {
                    return false;
                }

                object floor = planetCurrFloorField.GetValue(planet);
                Component floorComponent = floor as Component;
                if (floorComponent == null || (floorComponent is UnityEngine.Object dead && dead == null))
                {
                    return false;
                }

                if (floorIndexForRuntime == null)
                {
                    // scrFloor 继承 ADOBase，index 在基类——FlattenHierarchy 才搜得到
                    //（与 CameraTrackMoveFollow 同一份绑定写法）。
                    Type floorType = AccessTools.TypeByName("scrFloor");
                    floorIndexForRuntime = floorType == null ? null : floorType.GetField("index",
                        System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance
                        | System.Reflection.BindingFlags.FlattenHierarchy);
                }

                if (floorIndexForRuntime == null)
                {
                    return false;
                }

                object idxObj = floorIndexForRuntime.GetValue(floorComponent);
                int idx = idxObj is int value ? value : -1;
                return idx >= 0 && RelocatedFloors.Contains(idx);
            }
            catch (Exception)
            {
                return false;
            }
        }

        // startTile = [lead, "ThisTile"]（BuildMoveBack 的写法）——取相对偏移 lead。
        private static int ReadTileOffsetLead(object raw)
        {
            IList list = raw as IList;
            if (list == null || list.Count == 0)
            {
                return -1;
            }

            try
            {
                return Convert.ToInt32(list[0], System.Globalization.CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return -1;
            }
        }

        internal sealed class Options
        {
            internal bool Enabled = true;
            // 真重合判定半径（格）：非相邻两格中心距 < 它 = 叠在一起。
            internal float OverlapRadius = 0.9f;
            // 索引差 ≥ MinSeparation 才算「跨过来的遮挡」；太近的属于拐弯 / 螺旋局部贴靠，交给淡出编舞。
            internal int MinSeparation = 6;
            // 触发格提前量：MT 放在 j − LeadTiles，球到那儿就开始把 j 搬回原位。
            internal int LeadTiles = 4;
            // 停点搜索起始半径（格），找不到空地就逐档加到 ParkDistance + 3。
            internal float ParkDistance = 3f;
            // 停点空地判定：与任何格中心距 ≥ ClearRadius 才算「周围没方块」。
            internal float ClearRadius = 1.8f;
            // 最多搬多少格（按重合严重程度取前 N，防止整张缠绕谱插出上千个事件）。
            internal int MaxTiles = 80;
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal string Json;
            internal bool Changed;
            internal int Relocated;   // 搬了多少格
            internal int PairsFound;  // 检出多少重叠对
            internal int SkippedAuthor;
            internal int SkippedSnowflake;
            internal int ParkFailed;  // 找不到空地
        }

        internal static Result Run(object levelData, Options options,
            List<SnowflakeDetector.Range> snowflakes = null)
        {
            Result result = new Result();
            RelocatedFloors.Clear();
            if (options == null)
            {
                options = new Options();
            }

            if (!options.Enabled)
            {
                result.Ok = true;
                result.Message = "遮挡搬格已关闭。";
                return result;
            }

            if (levelData == null)
            {
                result.Ok = true;
                result.Message = "当前没有可读取的关卡数据，跳过遮挡搬格。";
                return result;
            }

            string legacyNote;
            List<float> angleList = GameBindings.EnsureAngleData(levelData, out legacyNote);
            if (angleList == null || angleList.Count < 8)
            {
                result.Ok = false;
                result.Message = "读不到角度数据，无法判断轨道遮挡。";
                return result;
            }

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                result.Ok = false;
                result.Message = "无法读取关卡事件列表。";
                return result;
            }

            int n = angleList.Count;
            float[] angles = angleList.ToArray();
            double[] xs;
            double[] ys;
            LevelUntangler.ComputeTiles(angles, out xs, out ys);

            // ===== 作者 / 模组已占用格 =====
            // 作者的 PositionTrack / MoveTrack 事件格：作者自己就可能在用位移（过渡电梯、
            // 隐藏轨道、搬格演出），落在他碰过的格子上会把两套位移叠坏 —— 一律让位。
            // 模组自己带 devmode-reloc 标签的事件 = 之前已经搬过（幂等保护），发现即整体跳过。
            HashSet<int> authorTouched = new HashSet<int>();
            foreach (object action in events)
            {
                string type = GameBindings.GetActionEventType(action);
                if (type == "PositionTrack" || type == "MoveTrack")
                {
                    object tag = GameBindings.GetActionValue(action, "eventTag");
                    if (type == "MoveTrack" && tag != null && string.Equals(Convert.ToString(tag), Tag, StringComparison.Ordinal))
                    {
                        result.Ok = true;
                        result.Message = "遮挡搬格：本谱已带搬格事件（eventTag=" + Tag + "），不重复处理。";
                        return result;
                    }

                    int floor = GameBindings.GetActionFloor(action);
                    if (floor >= 0 && floor < n)
                    {
                        authorTouched.Add(floor);
                    }
                }
            }

            // ===== 重叠对扫描（与 TrackDensityAnimator 同一套几何口径）=====
            double or2 = (options.OverlapRadius > 0.05f ? options.OverlapRadius : 0.9f)
                * (options.OverlapRadius > 0.05f ? options.OverlapRadius : 0.9f);
            int minSep = Math.Max(3, options.MinSeparation);
            // 网格单元 = 判定半径：距离 < 半径 ⇒ 单元索引差 ≤ 1，扫 3×3 够。
            double cell = Math.Sqrt(or2);
            Dictionary<long, List<int>> grid = new Dictionary<long, List<int>>();
            for (int i = 0; i < n; i++)
            {
                long key = CellKey(xs[i], ys[i], cell);
                List<int> bucket;
                if (!grid.TryGetValue(key, out bucket))
                {
                    bucket = new List<int>();
                    grid[key] = bucket;
                }

                bucket.Add(i);
            }

            // 每个候选格 j（重叠对里靠后的）统计被它盖住的先到格数 = 严重程度。
            Dictionary<int, int> covered = new Dictionary<int, int>();
            int pairsFound = 0;
            for (int i = 0; i < n; i++)
            {
                int cx = (int)Math.Floor(xs[i] / cell);
                int cy = (int)Math.Floor(ys[i] / cell);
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
                            if (j <= i || j - i < minSep)
                            {
                                continue;
                            }

                            double dx = xs[i] - xs[j];
                            double dy = ys[i] - ys[j];
                            if (dx * dx + dy * dy < or2)
                            {
                                pairsFound++;
                                int count;
                                covered.TryGetValue(j, out count);
                                covered[j] = count + 1;
                            }
                        }
                    }
                }
            }

            if (covered.Count == 0)
            {
                result.Ok = true;
                result.Message = "遮挡搬格：没有检出「跨段叠在一起」的格子（索引差 ≥ " + minSep + "），无需搬动。";
                return result;
            }

            // ===== 过滤 + 排序（严重的优先）=====
            List<int> candidates = covered.Keys.ToList();
            List<int> filtered = new List<int>();
            foreach (int j in candidates)
            {
                if (j - Math.Max(1, options.LeadTiles) < 0)
                {
                    continue; // 触发格都放不下的谱头重叠，不动。
                }

                if (authorTouched.Contains(j) || authorTouched.Contains(j - Math.Max(1, options.LeadTiles)))
                {
                    result.SkippedAuthor++;
                    continue;
                }

                if (SnowflakeDetector.Overlaps(snowflakes, j, j))
                {
                    result.SkippedSnowflake++;
                    continue;
                }

                filtered.Add(j);
            }

            // 严重程度降序（盖住几格），平手取靠后的格（越靠后越可能是重铺新造成的叠盖）。
            filtered.Sort((a, b) =>
            {
                int cmp = covered[b].CompareTo(covered[a]);
                return cmp != 0 ? cmp : b.CompareTo(a);
            });
            int maxTiles = Math.Max(1, options.MaxTiles);
            if (filtered.Count > maxTiles)
            {
                filtered = filtered.GetRange(0, maxTiles);
            }

            // ===== 逐格找空地 + 生成 PT/MT 对 =====
            List<object> created = new List<object>();
            List<double> parkXs = new List<double>();
            List<double> parkYs = new List<double>();
            int lead = Math.Max(1, options.LeadTiles);
            float parkBase = options.ParkDistance > 0.5f ? options.ParkDistance : 3f;
            float clearR = options.ClearRadius > 0.5f ? options.ClearRadius : 1.8f;
            foreach (int j in filtered)
            {
                double px;
                double py;
                if (!FindParkSpot(xs, ys, j, xs[j], ys[j], parkBase, clearR, parkXs, parkYs, out px, out py))
                {
                    result.ParkFailed++;
                    continue;
                }

                parkXs.Add(px);
                parkYs.Add(py);

                // v2.50.30 关键修复：FindParkSpot 返回的是停点的**世界坐标**，而 PositionTrack 的
                // positionOffset（relativeTo=ThisTile）语义是**相对本格的偏移**。v2.50.25~29 把世界
                // 坐标直接当偏移写入 ⇒ 格子被搬到「本格位置 + 停点绝对坐标」（实测 386 号格偏到
                // 81 格外），搬回的 MoveTrack 也带着同样巨大的反向位移——并被「方块移动镜头跟随」
                // 当成演出把镜头甩出去（用户报的「视角乱甩」主因）。现在换算成相对偏移再写。
                double dx = px - xs[j];
                double dy = py - ys[j];
                object pt = BuildPositionTrack(j, dx, dy);
                object mt = BuildMoveBack(j - lead, j, lead, dx, dy);
                if (pt == null || mt == null)
                {
                    result.ParkFailed++;
                    continue;
                }

                created.Add(pt);
                created.Add(mt);
                result.Relocated++;
                RelocatedFloors.Add(j);
            }

            if (result.Relocated == 0)
            {
                result.Ok = true;
                result.Message = "遮挡搬格：检出 " + pairsFound + " 对重叠（" + covered.Count + " 个候选格），"
                    + "但都找不到合适的空地或事件构造失败，没有搬动。";
                return result;
            }

            // floor 升序稳定合并（created 排在同格已有事件之后），与 TrackDensityAnimator 同一套路。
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
            result.PairsFound = pairsFound;
            result.Json = GameBindings.EncodeLevelData(levelData);
            result.Message = "遮挡搬格：检出 " + pairsFound + " 对跨段重叠，搬走 " + result.Relocated
                + " 个遮挡格 —— 每格一组「PositionTrack(justThisTile, 停到周围空地) + 前第 " + lead
                + " 格 MoveTrack(范围=该格, 反向偏移)」：平时停空地让出视野，球到前 " + lead
                + " 格开始滑回原位落球（纯外观，判定不受影响）"
                + (result.ParkFailed > 0 ? "；⚠ " + result.ParkFailed + " 格找不到空地没搬" : "")
                + (result.SkippedAuthor > 0 ? "；作者已有位移事件的 " + result.SkippedAuthor + " 格让位" : "")
                + (result.SkippedSnowflake > 0 ? "；雪花段 " + result.SkippedSnowflake + " 格不插手" : "")
                + "。";
            return result;
        }

        // 在 (x,y) 周围找「周围没方块」的停点：从「被盖格 → 本格」方向开始，每 30° 一档、
        // 半径 parkBase 起每档 +1（最多 +3），第一个满足「与所有格中心距 ≥ clearR、
        // 与已用停点距 ≥ 2.5」的点位胜出。找不到返回 false。
        private static bool FindParkSpot(double[] xs, double[] ys, int self, double x, double y,
            float parkBase, float clearR, List<double> parkXs, List<double> parkYs,
            out double outX, out double outY)
        {
            int n = xs.Length;
            // 起始方向 = 从「盖住来源」指出去：取本格附近轨道走向的垂直向也行，
            // 简化成从正右方开始扫（确定性即可，方向偏好影响不大）。
            for (int step = 0; step < 12; step++)
            {
                double ang = step * Math.PI / 6.0;
                double dirX = Math.Cos(ang);
                double dirY = Math.Sin(ang);
                for (int ring = 0; ring < 4; ring++)
                {
                    double r = parkBase + ring;
                    double cx = x + dirX * r;
                    double cy = y + dirY * r;
                    if (!SpotClear(xs, ys, n, cx, cy, clearR, self))
                    {
                        continue;
                    }

                    bool usedNear = false;
                    for (int p = 0; p < parkXs.Count; p++)
                    {
                        double ddx = parkXs[p] - cx;
                        double ddy = parkYs[p] - cy;
                        if (ddx * ddx + ddy * ddy < 6.25) // ≥ 2.5 格：停点之间别叠在一起。
                        {
                            usedNear = true;
                            break;
                        }
                    }

                    if (usedNear)
                    {
                        continue;
                    }

                    outX = cx;
                    outY = cy;
                    return true;
                }
            }

            outX = 0;
            outY = 0;
            return false;
        }

        private static bool SpotClear(double[] xs, double[] ys, int n, double cx, double cy, float clearR, int self)
        {
            double r2 = clearR * clearR;
            for (int i = 0; i < n; i++)
            {
                if (i == self)
                {
                    continue; // 自己原位不算。
                }

                double dx = xs[i] - cx;
                double dy = ys[i] - cy;
                if (dx * dx + dy * dy < r2)
                {
                    return false;
                }
            }

            return true;
        }

        // PositionTrack：justThisTile=true，偏移 = 停点向量。relativeTo 缺省 = ThisTile。
        private static object BuildPositionTrack(int floor, double px, double py)
        {
            if (floor < 0)
            {
                return null;
            }

            try
            {
                Dictionary<string, object> data = new Dictionary<string, object>
                {
                    { "positionOffset", new List<object> { (float)px, (float)py } },
                    { "relativeTo", new List<object> { 0, "ThisTile" } },
                    { "justThisTile", true },
                    { "eventTag", Tag },
                };
                return GameBindings.CreateAction(floor, "PositionTrack", data);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // MoveTrack：放在 floor = j - lead，范围两个字段都指向 j（用户口径「两个数值都填位置轨道
        // 在的轨道数」= startTile/endTile 相对偏移都是 lead），positionOffset = −P 搬回原位。
        // duration / ease 取作者同款（1.33 拍 OutCirc）；angleOffset 0 = 球到触发格就开始搬。
        private static object BuildMoveBack(int floor, int targetFloor, int lead, double px, double py)
        {
            if (floor < 0)
            {
                return null;
            }

            try
            {
                Dictionary<string, object> data = new Dictionary<string, object>
                {
                    { "startTile", new List<object> { lead, "ThisTile" } },
                    { "endTile", new List<object> { lead, "ThisTile" } },
                    { "positionOffset", new List<object> { (float)(-px), (float)(-py) } },
                    { "duration", 4.0 / 3.0 },
                    { "ease", "OutCirc" },
                    { "eventTag", Tag },
                };
                return GameBindings.CreateAction(floor, "MoveTrack", data);
            }
            catch (Exception)
            {
                return null;
            }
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
