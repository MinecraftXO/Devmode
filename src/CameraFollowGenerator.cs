using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;

namespace ADOFAIMemorySwitches
{
    // 按轨道速度生成跟球运镜：
    //   - floor 0 放一个 duration=0 的 MoveCamera（relativeTo=Player, position=[0,0]），
    //     开局即接管镜头并锁定到球（该写法与社区谱面通用做法一致，MoveCamera 事件会停用自动镜头）；
    //     **开局不写 zoom**：开头这一段保持游戏自己的默认视角（用户要求「一开始不设置视角大小」）；
    //   - 之后按「时间间隔」沿途补 MoveCamera：每格固定占 1 拍，格/秒 = 当前 BPM/60，
    //     所以轨道越快（BPM 越高 / Multiplier 越大），两事件之间的格数越多但墙钟间隔恒定；
    //   - 每个跟随事件的 duration（拍）= 两事件的格距，让镜头始终处于向球移动的补间中，观感是连续跟随；
    //   - 视角随当前 BPM 自适应，而且**从第一个变速（SetSpeed）那一格才开始写**：
    //     开头到第一次变速之间不碰视角，音乐变速之后才交给自适应（用户要求「直到第一个变速」）。
    //     游戏内换算（ffxCameraPlus.Decode / scrCamera.UpdateSize 实测）：
    //       targetZoom = 事件 zoom / 100
    //       camera.orthographicSize = Lerp(fromsize, tosize, t) × userSizeMultiplier × zoomSize
    //     即 orthographicSize 正比于 zoom，zoom 越大可见范围越大 —— 所以「BPM 高 → 视角变大」= zoom 数值变大。
    internal static class CameraFollowGenerator
    {
        internal sealed class Options
        {
            // 参考 BPM 下的视角（写进 MoveCamera.zoom，单位 %；<= 0 表示完全不写 zoom，沿用当前视角）。
            internal float Zoom = 100f;
            // 跟随事件的墙钟间隔（秒）。
            internal float IntervalSeconds = 1f;
            // 生成前是否清空谱面原有 MoveCamera 事件。
            internal bool ClearExisting = true;
            // 谱面自带运镜时是否保留它、不生成跟球运镜。
            // 作者的手工运镜带 rotation（镜头旋转）与各自的 relativeTo，是演出的一部分；
            // 整段清掉会把这些观感一起抹掉，所以默认「有就不加」。
            internal bool PreserveOriginal = true;
            // 参考 BPM：当前 BPM 等于它时，视角正好是 Zoom。
            internal float BpmReference = 120f;
            // 视角随 BPM 的强度：0 = 视角恒定（关闭自适应）；1 = 视角与 BPM 成正比。
            internal float ZoomStrength = 1f;
            // 视角上下限（%），防止极端 BPM 下视角失控。慢速段的下限（用户要求慢速时最低 125）。
            internal float ZoomMin = 125f;
            internal float ZoomMax = 200f;
            // 视角是否等第一个变速（SetSpeed）之后再开始写；false = 从第一个跟随事件就开始写。
            internal bool ZoomWaitFirstSpeed = true;
            // 「出画面兜底」：两事件之间允许球落后多少（占可视半高的比例）。<= 0 = 关闭检测。
            internal float KeepInView = 0.8f;
            // zoom = 100 时的可视半高（单位 = 格，游戏基准 orthographicSize = 5）。
            internal float BaseOrthoSize = 5f;
            // 跟球事件沿「球接下来要走的方向」前瞻偏移多少格（0 = 退回 position=[0,0]，球永远钉在正中）。
            // 用户要求「有空就要自己根据轨道的朝向、方向自己决定运镜，要让球在镜头，记得自然一点」。
            internal float LeadOffset = 1.5f;
            // 取方向时看前方多少格。
            internal int LeadLookahead = 4;
            // 偏移上限 = 当前可视半高 × 这个比例（保证球一定还在画面里）。
            internal float LeadMaxRatio = 0.25f;
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal string Json;
        }

        // 视角换算（显式规则，不做运行期推断）：
        //   zoom = clamp(Zoom × (bpm / BpmReference) ^ ZoomStrength, ZoomMin, ZoomMax)
        // 强度取 1 时「屏幕内可见的轨道秒数」恒定：视角 ∝ BPM、球速 ∝ BPM，可见时间 = 视角/球速 不变。
        internal static float ZoomForBpm(Options options, double bpm)
        {
            float baseZoom = options.Zoom;
            if (baseZoom <= 0f)
            {
                return 0f;
            }

            float low = Math.Min(options.ZoomMin, options.ZoomMax);
            float high = Math.Max(options.ZoomMin, options.ZoomMax);

            if (options.ZoomStrength <= 0f || options.BpmReference <= 0f || bpm <= 0.0 || high <= 0f)
            {
                // 恒定视角也要守住下限：慢速段不能比 ZoomMin 还小。
                return Math.Max(low, Math.Min(high, baseZoom));
            }

            double scaled = baseZoom * Math.Pow(bpm / options.BpmReference, options.ZoomStrength);
            double clamped = Math.Max(low, Math.Min(high, scaled));
            return (float)Math.Round(clamped, 1);
        }

        internal static Result Generate(object levelData, Options options)
        {
            Result result = new Result();
            if (options == null)
            {
                options = new Options();
            }

            if (levelData == null)
            {
                result.Message = "当前没有可读取的关卡数据（需在 scnGame 中）。";
                return result;
            }

            // 旧格式谱面（只有 pathData）先按游戏自身规则迁移出 angleData 再继续。
            // 这里**不能**用 ForceNewFormatAngleData 顶替 —— 那个只是把 pathData 清掉，救不回角度。
            string legacyNote;
            List<float> angleData = GameBindings.EnsureAngleData(levelData, out legacyNote);
            if (angleData == null || angleData.Count < 2)
            {
                // 仍然读不到就退回老办法（清 pathData 后重读），至少不会把原来的路径弄丢。
                GameBindings.ForceNewFormatAngleData(levelData);
                angleData = GameBindings.GetAngleData(levelData);
            }

            if (angleData == null || angleData.Count < 2)
            {
                result.Message = "无法读取 angleData，无法生成运镜。";
                return result;
            }

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                result.Message = "无法读取关卡事件列表（游戏版本可能不兼容）。";
                return result;
            }

            int length = angleData.Count;

            // 轨道几何（世界坐标，与 angleData 一一对应）：生成跟随事件时按「球接下来要走的方向」做前瞻偏移。
            // 坐标系依据：游戏 scrPlanet.ClockwiseAngleToVector(a) = (sin a, cos a)，与 LevelUntangler.Walk 一致。
            double[] tileXs;
            double[] tileYs;
            LevelUntangler.ComputeTiles(angleData.ToArray(), out tileXs, out tileYs);
            int leadCount = 0;         // 做了前瞻偏移的跟随事件数

            // 在副本上操作，全部成功后才一次性写回，避免中途失败把事件列表改坏。
            List<object> working = new List<object>();
            foreach (object action in events)
            {
                working.Add(action);
            }

            int removedCameras = 0;
            // 谱面自带运镜时默认整段保留（不加跟球运镜）。
            // 作者的手工运镜带 rotation（镜头旋转）与各自的 relativeTo，是演出的一部分；
            // 覆盖式替换会把这些观感一起抹掉（实测 CI-X 81 个 / XS-X 238 个带 rotation 的运镜被删成 0）。
            if (options.PreserveOriginal)
            {
                int existingCameras = 0;
                foreach (object action in working)
                {
                    if (GameBindings.GetActionEventType(action) == "MoveCamera")
                    {
                        existingCameras++;
                    }
                }

                if (existingCameras > 0)
                {
                    result.Ok = true;
                    result.Json = GameBindings.EncodeLevelData(levelData);
                    result.Message = "谱面自带运镜 " + existingCameras
                        + " 个，已整段保留（不生成跟球运镜；要强制替换就把 Settings.xml 的 CameraFollowPreserveOriginal 设为 false）";
                    return result;
                }
            }

            if (options.ClearExisting)
            {
                List<object> cameras = working.Where(a => GameBindings.GetActionEventType(a) == "MoveCamera").ToList();
                foreach (object camera in cameras)
                {
                    working.Remove(camera);
                    removedCameras++;
                }
            }

            // 每个 floor 的 SetSpeed（同一 floor 取最后一个）。
            Dictionary<int, object> speedAtFloor = new Dictionary<int, object>();
            foreach (object action in working)
            {
                if (GameBindings.GetActionEventType(action) == "SetSpeed")
                {
                    int floor = GameBindings.GetActionFloor(action);
                    if (floor >= 0)
                    {
                        speedAtFloor[floor] = action;
                    }
                }
            }

            float intervalSeconds = Math.Max(0.2f, options.IntervalSeconds);

            // 「出画面兜底」：可视半高（格）= BaseOrthoSize × zoom / 100。相邻格间距恒为 1 格，
            // 所以「上一事件到本格跨了多少格」就是镜头最多可能落后球的距离 —— 一旦这个距离逼近
            // 可视半高，球就会跑出画面，这时不管时间间隔到没到，都要提前补一个跟随事件。
            float keepInView = options.KeepInView;
            float baseOrthoSize = options.BaseOrthoSize > 0f ? options.BaseOrthoSize : 5f;

            // BPM 时间轴：每格 1 拍。事件在「球到达该格」时生效，所以 floor i 的 SetSpeed
            // 只影响 i 之后的路段，i-1 → i 那一段仍用旧 BPM。
            double bpm = GameBindings.GetSongBpm(levelData);
            if (bpm <= 0.0)
            {
                bpm = 120.0;
            }
            ApplySpeed(speedAtFloor, 0, ref bpm);

            // 第一个变速（floor > 0 里最小的那个 SetSpeed 楼层）：视角从这一格起才开始写。
            int firstSpeedFloor = int.MaxValue;
            foreach (KeyValuePair<int, object> pair in speedAtFloor)
            {
                if (pair.Key > 0 && pair.Key < firstSpeedFloor)
                {
                    firstSpeedFloor = pair.Key;
                }
            }

            // 整个谱面没有变速事件时，没有「第一个变速」可等 → 从第一个跟随事件起写视角。
            int zoomStartFloor = options.ZoomWaitFirstSpeed && firstSpeedFloor != int.MaxValue ? firstSpeedFloor : 0;

            double bpmMin = bpm;
            double bpmMax = bpm;
            float zoomMinSeen = 0f;
            float zoomMaxSeen = 0f;
            int zoomEvents = 0;
            bool hasZoom = false;
            float lastZoom = 0f;

            // 初始接管事件：floor 0，只接管镜头、不改视角（开头保持游戏默认视角）。
            Dictionary<string, object> initData = new Dictionary<string, object>
            {
                { "relativeTo", "Player" },
                { "position", new List<object> { 0f, 0f } },
                { "duration", 0 },
                { "ease", "Linear" },
            };

            List<object> created = new List<object> { GameBindings.CreateAction(0, "MoveCamera", initData) };

            double hitTime = 0.0;      // 球到达当前格的绝对时间（秒），第 0 格为 0
            double lastEventTime = 0.0;
            int lastEventFloor = 0;
            int followCount = 0;
            int safetyEvents = 0;      // 因「球要出画面」而提前补插的事件数
            int maxGapTiles = 0;       // 实际用掉的最大跨格数（= 镜头最大可能落后几格）

            for (int i = 1; i < length; i++)
            {
                hitTime += 60.0 / bpm;
                ApplySpeed(speedAtFloor, i, ref bpm);
                if (bpm < bpmMin)
                {
                    bpmMin = bpm;
                }
                if (bpm > bpmMax)
                {
                    bpmMax = bpm;
                }

                int tilesBetween = i - lastEventFloor;
                // 当前在用的视角：第一个变速之前是游戏默认（100），之后是上一次写下的 zoom。
                float viewZoom = i >= zoomStartFloor && lastZoom > 0f ? lastZoom : 100f;
                float viewHalfHeight = baseOrthoSize * viewZoom / 100f;
                bool outOfView = keepInView > 0f && tilesBetween >= viewHalfHeight * keepInView;

                // 变速那一格强制放一个跟随事件：视角要在变速发生的同一格开始接管，而不是等下一个间隔。
                // 「出画面兜底」：跨的格数已逼近可视半高（球快跑出画面）时，也提前补一个事件。
                bool forceEvent = zoomStartFloor > 0 && i == zoomStartFloor;
                if (!forceEvent && !outOfView && hitTime - lastEventTime < intervalSeconds)
                {
                    continue;
                }

                if (outOfView && !forceEvent)
                {
                    safetyEvents++;
                }

                if (tilesBetween > maxGapTiles)
                {
                    maxGapTiles = tilesBetween;
                }

                // 前瞻偏移：沿「球接下来要走的方向」把镜头往前推一点，球不必永远钉在画面正中，
                // 前方轨道多露一点（偏移量被可视半高 × LeadMaxRatio 压住，所以球一定还在画面里）。
                float leadX = 0f;
                float leadY = 0f;
                if (options.LeadOffset > 0f)
                {
                    float maxLead = viewHalfHeight * Math.Min(Math.Max(options.LeadMaxRatio, 0f), 0.5f);
                    bool ok = LevelUntangler.LeadOffset(tileXs, tileYs, i, options.LeadLookahead,
                        options.LeadOffset, maxLead, out leadX, out leadY);
                    if (!ok)
                    {
                        leadX = 0f;
                        leadY = 0f;
                    }
                    else if (leadX != 0f || leadY != 0f)
                    {
                        leadCount++;
                    }
                }

                Dictionary<string, object> data = new Dictionary<string, object>
                {
                    { "relativeTo", "Player" },
                    { "position", new List<object> { leadX, leadY } },
                    { "duration", tilesBetween },
                    // v2.50.16（用户口径「让运镜更自然一点」）：这个补间承载 zoom / 前瞻偏移的变化，
                    // Linear 在变化瞬间速度突变；InOutQuad 起步缓、到位缓。位置 [0,0]→[0,0] 零位移不受影响。
                    { "ease", "InOutQuad" },
                };

                if (i >= zoomStartFloor)
                {
                    // 只在视角真正变化时写 zoom，避免给每个跟随事件都塞一个无意义的补间。
                    float zoom = ZoomForBpm(options, bpm);
                    if (zoom > 0f && (!hasZoom || Math.Abs(zoom - lastZoom) >= 0.5f))
                    {
                        data["zoom"] = zoom;
                        lastZoom = zoom;
                        hasZoom = true;
                        zoomEvents++;
                        if (zoomMinSeen <= 0f || zoom < zoomMinSeen)
                        {
                            zoomMinSeen = zoom;
                        }
                        if (zoom > zoomMaxSeen)
                        {
                            zoomMaxSeen = zoom;
                        }
                    }
                }

                created.Add(GameBindings.CreateAction(i, "MoveCamera", data));
                followCount++;
                lastEventTime = hitTime;
                lastEventFloor = i;
            }

            created.RemoveAll(a => a == null);
            if (created.Count == 0)
            {
                result.Message = "运镜事件创建失败（LevelEvent 构造不可用）。";
                return result;
            }

            // 与原事件合并，按 floor 稳定排序后整体写回。
            List<object> merged = working.Concat(created)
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
                result.Message = "写回事件列表失败：" + ex.Message;
                return result;
            }

            double spanSeconds = hitTime;
            double averageGap = followCount > 1 ? spanSeconds / (followCount - 1) : spanSeconds;
            string leadNote = options.LeadOffset > 0f
                ? "；跟随事件沿球前方 " + options.LeadLookahead + " 格的轨道方向前瞻 "
                    + options.LeadOffset.ToString("0.##") + " 格（" + leadCount + " 个带偏移，偏移被可视半高压住，球始终在画面里）"
                : "；未做前瞻偏移（CameraFollowLeadOffset = 0，球钉在画面正中）";
            result.Ok = true;
            result.Json = GameBindings.EncodeLevelData(levelData);
            result.Message = "已生成跟球运镜：接管 1 个 + 跟随 " + followCount + " 个（平均 " + averageGap.ToString("0.0")
                + " 秒一个），清空原运镜 " + removedCameras + " 个，共 " + length + " 格；"
                + ZoomStartNote(zoomStartFloor) + ZoomNote(options, zoomMinSeen, zoomMaxSeen, zoomEvents, bpmMin, bpmMax, hasZoom)
                + KeepInViewNote(keepInView, safetyEvents, maxGapTiles) + leadNote;
            return result;
        }

        // 「出画面兜底」说明：这一版跟随事件最多跨几格（= 镜头最多落后球几格）、为此补插了几处。
        private static string KeepInViewNote(float keepInView, int safetyEvents, int maxGapTiles)
        {
            if (keepInView <= 0f)
            {
                return "；出画面兜底已关闭（只按时间间隔补事件）";
            }

            return "；出画面兜底：两事件最多跨 " + maxGapTiles + " 格（镜头最多落后球 " + maxGapTiles
                + " 格，上限 = 可视半高 × " + keepInView.ToString("0.##") + "），为此提前补插 " + safetyEvents + " 处";
        }

        private static string ZoomStartNote(int zoomStartFloor)
        {
            return zoomStartFloor > 0
                ? "开局不设视角、从第 " + zoomStartFloor + " 格（第一个变速）起接管视角；"
                : "从第一个跟随事件起接管视角；";
        }

        private static void ApplySpeed(Dictionary<int, object> speedAtFloor, int floor, ref double bpm)
        {
            object speedAction;
            if (!speedAtFloor.TryGetValue(floor, out speedAction))
            {
                return;
            }

            // 注意：speedType 在游戏里是枚举（不是字符串），早期用 `as string` 读会得到 null，
            // 于是每一个 SetSpeed 都掉进 Multiplier 分支被连乘 —— 多段变速的谱面 BPM 会翻好几倍
            // （实测 XS-X 被算成 86.67 → 1386.67 = 86.67 × 2^4），跟球运镜的间隔与视角随之全错。
            // 这里改用 ActionTextContains 做不区分大小写的包含判断：Bpm 命中，Multiplier 不命中。
            if (GameBindings.ActionTextContains(speedAction, "speedType", "bpm"))
            {
                double beatsPerMinute = GameBindings.GetActionDouble(speedAction, "beatsPerMinute", bpm);
                if (beatsPerMinute > 0)
                {
                    bpm = beatsPerMinute;
                }
            }
            else // Multiplier（缺省按 Multiplier 处理）
            {
                bpm *= GameBindings.GetActionDouble(speedAction, "bpmMultiplier", 1.0);
            }
        }

        private static string ZoomNote(Options options, float zoomMin, float zoomMax, int zoomEvents,
            double bpmMin, double bpmMax, bool hasZoom)
        {
            if (options.Zoom <= 0f)
            {
                return "视角未写入（CameraFollowZoom ≤ 0，沿用当前视角）";
            }

            if (!hasZoom)
            {
                return "全程未改视角（无变速事件 / ZoomStrength = 0）";
            }

            float low = Math.Min(options.ZoomMin, options.ZoomMax);
            float high = Math.Max(options.ZoomMin, options.ZoomMax);
            if (options.ZoomStrength <= 0f)
            {
                return "视角恒定 " + Math.Max(low, Math.Min(high, options.Zoom)).ToString("0.#");
            }

            string note = "视角随 BPM 自适应 " + zoomMin.ToString("0.#") + " → " + zoomMax.ToString("0.#")
                + "（下限 " + low.ToString("0.#") + "、上限 " + high.ToString("0.#")
                + "，BPM " + bpmMin.ToString("0.#") + " → " + bpmMax.ToString("0.#")
                + "，参考 BPM " + options.BpmReference.ToString("0.#") + "）";
            note += "，改视角 " + zoomEvents + " 次";
            return note;
        }
    }
}
