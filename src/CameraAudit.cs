using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 「导入三球时」对整张谱的所有运镜事件做一次静态体检，把「球会被留在画面外」的地方
    // 用跟随玩家的事件补上（relativeTo = Player）。
    //
    // 为什么用「格距」而不是坐标：
    //   可视半高（格）= BaseOrthoSize × 当前 zoom / 100（zoom = 100 时即 5 格）。
    //   相邻格间距恒为 1 格，所以「上一个运镜锚点到当前事件跨了几格」就是镜头最多可能落后球几格；
    //   一旦逼近可视半高，球必然跑出画面。这条判据只用 floor 差（可靠），不依赖运镜的绝对坐标系
    //   （作者运镜的 relativeTo 实测有 Tile / Player / LastPosition / 缺省 四种，坐标系无法静态还原）。
    //
    // v2.49.9 起的取舍（用户拍板）——「保留作者演出 + 补满空档」：
    //   ① 作者的运镜事件**一个都不删、不替换**（含「把镜头拉远看轨道构成的图形」「带镜头旋转」这类演出）；
    //   ② 但作者事件之间的空档照旧补插跟随事件，整谱不留空档（用户原话「一段一段连，但是有空就要
    //      自己根据轨道的朝向、方向自己决定运镜，要让球在镜头，记得自然一点」）；
    //   ③ 补插的跟随事件沿「球接下来要走的方向」前瞻偏移（LevelUntangler.LeadOffset），
    //      球不必永远压在画面正中、前方轨道多露一点；偏移量被可视半高压住，所以球一定还在画面里；
    //   ④ 作者演出那一格之后的空档用更宽的一档阈值（AuthorHoldFactor），免得把演出剪短；
    //   ⑤ 游玩时的「球出画面就拉回」兜底（CameraKeepInView）在作者演出期间整段让路 ——
    //      否则就是用户抱怨的「一下作者一下修改的，很乱」。
    // v2.49.8 的「RespectAuthorCamera = 整段只看不改」是**错的**：那会把空档留在那儿，
    // 运行时兜底再介入，反而更乱。现在这个开关的含义改成「不替换作者事件」，空档照补。
    //
    // 关键实现约束（IL 证据，别绕开）：LevelEvent.set_Item 就是 data[key] = value（原样存，不规范化），
    // 而游戏读 position 是 (Vector2)evnt["position"]、读 relativeTo / ease 是强转枚举。
    // 所以「就地改 position / relativeTo」会写出 List<object> / 字符串这种坏值，游戏一
    // Decode / ApplyEventsToFloors 就 InvalidCastException（v2.48.0 的实测崩溃）。
    // 正确做法：按 JSON 形态新建事件、交给 LevelEvent(Dictionary) → Decode 规范化后再整体替换。
    //
    // 只在「换算成 3 球」时随导出谱面一起跑；谱面本来没有运镜时由
    // CameraFollowGenerator 生成跟球运镜，这里对生成结果同样做一遍体检（通常补 0 处）。
    internal static class CameraAudit
    {
        private const string CameraEvent = "MoveCamera";
        private const string FollowPlayer = "Player";

        // 「运镜修复事件提前多少拍就位」（v2.49.0：3 拍）。
        // v2.50.14 提前到 6 拍（用户口径「强制的视角要提前做的自然一点，不然疑惑闪左闪右」）：
        // 提前越多、开始跟球时球的偏移越小，配合 TransitionBeats 缓动，修正全程是小幅慢滑
        // 而不是「等球漂出去 5、6 格再一把拽回」。
        // 起因：v2.48.x 的补插点落在「球已经跑到画面边缘」的那一刻，运行时兜底（CameraKeepInView）
        // 仍要频繁拉回镜头；提前后跟随事件在球接近边缘前就接管。
        internal const int LeadBeats = 6;

        internal sealed class Options
        {
            // 球最多允许离上一个运镜锚点多远（占可视半高的比例）。<= 0 = 关闭体检。
            internal float Margin = 0.8f;
            // zoom = 100 时的可视半高（格，游戏基准 orthographicSize = 5）。
            internal float BaseOrthoSize = 5f;
            // 是否处理「目标过远」的运镜（判据 2）。注意：RespectAuthorCamera = true 时这一条自动失效。
            internal bool FixFarCamera = true;
            // 体检产出 / 替换出来的跟随事件统一提前这么多拍就位（默认 3 = 需求「提前 3 拍」）。
            internal int LeadBeats = CameraAudit.LeadBeats;
            // 保留作者演出（v2.49.9 语义）：true = 作者的事件一个都不删不替换（含「拉远看全景 / 带旋转」），
            // 但**仍然补插空档**；false = 连「支开过远的运镜」也一起换成跟随玩家。
            // 用户先要求「保留作者的运镜直到出图形」，随后反馈「一下作者一下修改的，很乱」，
            // 最终定的是「保留作者演出 + 补满空档」——所以这里不再等于「整段让路」。
            internal bool RespectAuthorCamera = true;
            // 作者演出那一格之后允许的额外空档倍率（作者拉远看图形时镜头本来就该停住，别把演出剪短）。
            internal float AuthorHoldFactor = 2.5f;
            // 补插的跟随事件沿「球接下来要走的方向」前瞻偏移多少格（0 = 退回 position=[0,0]）。
            internal float LeadOffset = 1.5f;
            // 取方向时看前方多少格。
            internal int LeadLookahead = 4;
            // 偏移上限 = 当前可视半高 × 这个比例（保证球一定还在画面里）。
            internal float LeadMaxRatio = 0.25f;
            // ===== v2.50.14 过渡自然化（用户口径「强制的视角要提前做的自然一点，不然疑惑闪左闪右」）=====
            // 实测 Nightingale 成品 floor 1368→1369：作者 26.7 拍长推把镜头送上 24 格高空，补插的跟球
            // 在下一格用 3 拍拽回 —— 24 格急拽就是「疑惑闪一下」。补插跟球的补间时长取
            // max(到下一点格数, TransitionBeats)：补间被下一个同目标事件重定向时从当前位置继续滑，
            // 视觉上就是一次连续的缓动过渡。v2.50.16 ease 从 OutQuad 改 InOutQuad（用户口径
            // 「让运镜更自然一点」）：OutQuad 起步瞬间速度最大——镜头从作者构图的静止状态突然全速，
            // 就是「一顿」；InOutQuad 起步缓、到位缓（S 曲线）。链内后续事件的补间都是
            // [0,0]→[0,0] 零位移，不会被「每段先慢后快再慢」抖出波浪。
            internal float TransitionBeats = 6f;
            internal string TransitionEase = "InOutQuad";
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal string Json;
            internal bool Changed;      // 是否真的改动了谱面
            internal int Audited;       // 体检过的运镜事件数
            internal int Authorial;     // 其中「作者在演出」的事件数（拉远 / 旋转 / 非跟球）
            internal int GapSpans;      // 空档过大、补插了的段数
            internal int AuthorHoldSpans; // 其中落在「作者演出」之后的段数（用了放宽阈值）
            internal int Inserted;      // 补插的跟随事件数
            internal int LeadApplied;   // 其中沿轨道方向做了前瞻偏移的事件数
            internal int FarFixed;      // 因「目标过远」换成跟随玩家的事件数
            internal int FarFailed;     // 「目标过远」但新建跟随事件失败、只好保留作者运镜的事件数
            internal int MaxGap;        // 最大空档（格）
        }

        internal static Result Run(object levelData, Options options)
        {
            Result result = new Result();
            if (options == null)
            {
                options = new Options();
            }

            if (levelData == null)
            {
                result.Message = "当前没有可读取的关卡数据。";
                return result;
            }

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                result.Message = "无法读取关卡事件列表。";
                return result;
            }

            List<KeyValuePair<int, object>> cameras = CollectCameras(events);
            result.Audited = cameras.Count;
            if (cameras.Count == 0)
            {
                result.Ok = true;
                result.Message = "谱面没有运镜事件，无需体检。";
                return result;
            }

            float baseOrtho = options.BaseOrthoSize > 0f ? options.BaseOrthoSize : 5f;
            float margin = options.Margin;

            // 旧格式谱面（只有 pathData）也要能算几何 —— 走游戏自己的迁移规则，别直接读 angleData。
            string legacyNote;
            List<float> angles = GameBindings.EnsureAngleData(levelData, out legacyNote);
            if (angles == null)
            {
                angles = GameBindings.GetAngleData(levelData);
            }

            int length = angles == null ? 0 : angles.Count;

            // 轨道几何（世界坐标，与 angleData 一一对应）：补空档时用来「按球接下来要走的方向」前瞻。
            // 坐标系依据：游戏 scrPlanet.ClockwiseAngleToVector(a) = (sin a, cos a)，与 LevelUntangler.Walk 一致。
            double[] tileXs = null;
            double[] tileYs = null;
            if (angles != null && angles.Count >= 2)
            {
                LevelUntangler.ComputeTiles(angles.ToArray(), out tileXs, out tileYs);
            }

            // 作者事件的判定基线（zoom = 100 时的阈值，与运行时 CameraKeepInView 用同一份判据）。
            float authorThreshold = Threshold(baseOrtho, 100f, margin);
            int authorial = 0;
            for (int i = 0; i < cameras.Count; i++)
            {
                if (IsFramingCamera(cameras[i].Value, authorThreshold))
                {
                    authorial++;
                }
            }

            result.Authorial = authorial;

            // 保留作者演出 = 一个作者事件都不删不替换；但空档照旧补满（用户要求「补满空档」）。
            bool fixFar = options.FixFarCamera && !options.RespectAuthorCamera;
            if (options.RespectAuthorCamera && options.FixFarCamera && authorial > 0)
            {
                Main.LogDev("运镜体检：谱面有 " + authorial + " 个作者演出运镜（拉远看全景 / 带镜头旋转 / 非跟球），"
                    + "按「保留作者演出」不替换它们；作者事件之间的空档照旧补插跟随事件。"
                    + "（要连这些演出一起替换，就把 Settings.xml 的 CameraRespectAuthor 设为 false）");
            }

            float holdFactor = options.RespectAuthorCamera && options.AuthorHoldFactor > 1f
                ? options.AuthorHoldFactor
                : 1f;

            List<object> created = new List<object>();
            // 旧事件 → 新事件（引用比较，避免依赖 LevelEvent 的 Equals 语义）。
            List<KeyValuePair<object, object>> replacements = new List<KeyValuePair<object, object>>();
            float currentZoom = 100f;
            int anchorFloor = cameras[0].Key;   // 第一个运镜之前是游戏默认跟球镜头，不用管
            bool anchorIsAuthorial = IsFramingCamera(cameras[0].Value, authorThreshold);
            // relativeTo = Player 的运镜（模组跟球 / 堆叠 / 作者跟球）每帧都贴着球，
            // 它「之后」不存在空档 —— 拿它当定点锚会判出假空档、在下一格补插 [0,0]
            // 把堆叠镜头打回中心（实测「进段 [0,±1] → 下一格 [0,0]」的 1 格寿命抽动
            // = 用户报的「作者的和自己的运镜混合，开始闪」）。
            bool anchorIsFollow = IsPlayerFollow(cameras[0].Value);
            float anchorZoom = ZoomOf(cameras[0].Value);
            if (anchorZoom > 0f)
            {
                currentZoom = anchorZoom;
            }

            for (int k = 0; k < cameras.Count; k++)
            {
                int floor = cameras[k].Key;

                if (k > 0 && !anchorIsFollow)
                {
                    int gap = floor - anchorFloor;
                    if (gap > result.MaxGap)
                    {
                        result.MaxGap = gap;
                    }

                    // 作者演出那一格之后放宽阈值：镜头本来就该停在那儿看图形，别把演出剪短。
                    float limit = Threshold(baseOrtho, currentZoom, margin);
                    // 事件只能落在整数格上 —— 间隔小于 1 格时相邻格之间没有位置可插。
                    // 不兜这一步就会出现「空档过大 N 处 → 补插跟球 0 个」这种自相矛盾的计数
                    // （实测 3656028222_三球：有运镜把 zoom 压到 10 → 阈值 0.4 格，26 段 1 格空档全被判「过大」）。
                    if (limit > 0f && limit < 1f)
                    {
                        limit = 1f;
                    }

                    if (anchorIsAuthorial)
                    {
                        limit *= holdFactor;
                        if (limit > 0f && gap > limit)
                        {
                            result.AuthorHoldSpans++;
                        }
                    }

                    // 严格大于：gap 恰好等于阈值时球仍在允许范围内（一段正好 = 阈值，不需要再切分）。
                    if (limit > 0f && gap > limit)
                    {
                        result.GapSpans++;
                        result.Inserted += PlanFollowEvents(anchorFloor, floor, limit, created, options,
                            tileXs, tileYs, baseOrtho * currentZoom / 100f, result);
                    }
                }

                if (fixFar && margin > 0f)
                {
                    float limit = Threshold(baseOrtho, currentZoom, margin);
                    if (limit > 0f && IsFarOffset(cameras[k].Value, limit))
                    {
                        // 替换出来的跟随事件提前 leadBeats 拍就位：不能早于 0，也不能越过上一个运镜
                        // （否则会打乱运镜顺序、和上一个事件撞在同一格）。
                        int minFloor = k > 0 ? cameras[k - 1].Key + 1 : 0;
                        int leadFloor = Math.Max(minFloor, Math.Max(0, floor - options.LeadBeats));
                        object replacement = BuildFollowReplacement(cameras[k].Value, leadFloor);
                        if (replacement != null)
                        {
                            replacements.Add(new KeyValuePair<object, object>(cameras[k].Value, replacement));
                            result.FarFixed++;
                        }
                        else
                        {
                            result.FarFailed++;
                        }
                    }
                }

                anchorFloor = floor;
                anchorIsAuthorial = IsFramingCamera(cameras[k].Value, authorThreshold);
                anchorIsFollow = IsPlayerFollow(cameras[k].Value);
                float zoom = ZoomOf(cameras[k].Value);
                if (zoom > 0f)
                {
                    currentZoom = zoom;
                }
            }

            // 末尾：最后一个运镜之后到谱尾同样可能是长空档（BJ-X 实测 106 格）。
            if (length > 1 && cameras.Count > 0)
            {
                int tailGap = (length - 1) - anchorFloor;
                if (tailGap > result.MaxGap)
                {
                    result.MaxGap = tailGap;
                }

                float limit = Threshold(baseOrtho, currentZoom, margin);
                // 同主循环：间隔不足 1 格时相邻格之间没有位置可插，别把它算成「空档过大」。
                if (limit > 0f && limit < 1f)
                {
                    limit = 1f;
                }

                if (anchorIsAuthorial)
                {
                    limit *= holdFactor;
                }

                // 末尾锚是跟球运镜时同样没有「空档」可言。
                if (!anchorIsFollow && limit > 0f && tailGap > limit)
                {
                    result.GapSpans++;
                    result.Inserted += PlanFollowEvents(anchorFloor, length - 1, limit, created, options,
                        tileXs, tileYs, baseOrtho * currentZoom / 100f, result);
                }
            }

            created.RemoveAll(a => a == null);
            replacements.RemoveAll(pair => pair.Key == null || pair.Value == null);
            result.Changed = created.Count > 0 || replacements.Count > 0;
            if (!result.Changed)
            {
                result.Ok = true;
                result.Message = "运镜体检：检查 " + result.Audited + " 个运镜（作者演出 " + result.Authorial
                    + " 个已原样保留），球不会跑出画面（最大空档 " + result.MaxGap + " 格），未做改动。"
                    + FailNote(result);
                return result;
            }

            // 先把「被换成跟随玩家」的旧事件替换掉，再与补插事件按 floor 稳定排序写回。
            List<object> working = new List<object>();
            foreach (object action in events)
            {
                object replacement = FindReplacement(replacements, action);
                working.Add(replacement ?? action);
            }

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

            result.Ok = true;
            result.Json = GameBindings.EncodeLevelData(levelData);
            result.Message = "运镜体检：检查 " + result.Audited + " 个运镜（作者演出 " + result.Authorial
                + " 个已原样保留），最大空档 " + result.MaxGap
                + " 格；空档过大 " + result.GapSpans + " 处 → 补插跟球 " + result.Inserted
                + " 个" + LeadNote(result)
                + "；镜头被支开过远 " + result.FarFixed + " 个 → 已改成跟随玩家。" + FailNote(result);
            return result;
        }

        // 前瞻偏移的说明。没启用 / 没算出方向时不吹牛。
        private static string LeadNote(Result result)
        {
            return result.LeadApplied > 0
                ? "（其中 " + result.LeadApplied + " 个沿球前方的轨道方向做了前瞻偏移）"
                : string.Empty;
        }

        private static object FindReplacement(List<KeyValuePair<object, object>> replacements, object action)
        {
            for (int i = 0; i < replacements.Count; i++)
            {
                if (ReferenceEquals(replacements[i].Key, action))
                {
                    return replacements[i].Value;
                }
            }

            return null;
        }

        // 有事件换不掉时明确说出来，不悄悄跳过。
        private static string FailNote(Result result)
        {
            return result.FarFailed > 0
                ? "（另有 " + result.FarFailed + " 个「支开过远」的运镜没能安全换成跟随玩家，已保留作者原样，详见日志）"
                : string.Empty;
        }

        // 可视半高（格）= 基准半高 × zoom / 100；阈值 = 半高 × 比例。
        private static float Threshold(float baseOrtho, float zoom, float margin)
        {
            if (margin <= 0f)
            {
                return 0f;
            }

            float half = baseOrtho * (zoom > 0f ? zoom : 100f) / 100f;
            return half * Clamp(margin, 0.2f, 1f);
        }

        private static float Clamp(float value, float low, float high)
        {
            if (value < low)
            {
                return low;
            }

            return value > high ? high : value;
        }

        private static List<KeyValuePair<int, object>> CollectCameras(IList events)
        {
            // OrderBy 是稳定排序，所以同 floor 的多个运镜会保持原有先后顺序。
            return events.Cast<object>()
                .Select((action, index) => new
                {
                    Action = action,
                    Index = index,
                    Type = GameBindings.GetActionEventType(action),
                    Floor = GameBindings.GetActionFloor(action),
                })
                .Where(p => p.Type == CameraEvent && p.Floor >= 0)
                .OrderBy(p => p.Floor)
                .ThenBy(p => p.Index)
                .Select(p => new KeyValuePair<int, object>(p.Floor, p.Action))
                .ToList();
        }

        private static float ZoomOf(object action)
        {
            if (!GameBindings.ActionHasKey(action, "zoom"))
            {
                return 0f;
            }

            double zoom = GameBindings.GetActionDouble(action, "zoom", 0.0);
            return zoom > 0.0 ? (float)zoom : 0f;
        }

        // ===== 「作者运镜在演出吗」判据（只读；导入期体检与运行时兜底共用同一份代码）=====
        //
        // 判据（任何一条命中即认作作者演出）：
        //   (1) 镜头被支到远处：position 模长 ≥ 跟球阈值 —— 典型「拉远看全景」；
        //   (2) 带镜头旋转：rotation ≠ 0 —— 作者在对齐图形朝向；
        //   (3) 非跟球：relativeTo 存在且不是 Player（例如 Tile / LastPosition）—— 作者在定点看某处。
        // 模组自己补插的跟随事件（relativeTo=Player、偏移被可视半高压住、无 rotation）不会被误判，
        // 所以「体检自己的产物」不会把整张谱误判成作者演出。
        internal static bool LooksAuthorial(List<KeyValuePair<int, object>> cameras, float followThreshold)
        {
            if (cameras == null)
            {
                return false;
            }

            for (int i = 0; i < cameras.Count; i++)
            {
                if (IsFramingCamera(cameras[i].Value, followThreshold))
                {
                    return true;
                }
            }

            return false;
        }

        // 运行时用（CameraKeepInView）：当前关卡的运镜里有没有「作者在演出」的。判据与导入期同一份。
        internal static bool IsAuthorCameraInCharge(object levelData)
        {
            if (levelData == null)
            {
                return false;
            }

            IList events = GameBindings.GetLevelEvents(levelData);
            if (events == null)
            {
                return false;
            }

            List<KeyValuePair<int, object>> cameras = CollectCameras(events);
            if (cameras.Count == 0)
            {
                return false;
            }

            Options options = new Options();
            return LooksAuthorial(cameras, Threshold(options.BaseOrthoSize, 100f, options.Margin));
        }

        // relativeTo = Player ⇒ 每帧贴球的跟随运镜（模组跟球 / 堆叠 / 作者跟球都算）。
        private static bool IsPlayerFollow(object action)
        {
            if (action == null)
            {
                return false;
            }

            string relativeTo = GameBindings.GetActionText(action, "relativeTo");
            return !string.IsNullOrEmpty(relativeTo)
                && relativeTo.IndexOf(FollowPlayer, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        private static bool IsFramingCamera(object action, float followThreshold)
        {
            if (action == null)
            {
                return false;
            }

            // (1) 拉远看全景
            if (followThreshold > 0f && IsFarOffset(action, followThreshold))
            {
                return true;
            }

            // (2) 镜头旋转
            if (RotationOf(action) != 0f)
            {
                return true;
            }

            // (3) 非跟球
            string relativeTo = GameBindings.GetActionText(action, "relativeTo");
            if (!string.IsNullOrEmpty(relativeTo)
                && relativeTo.IndexOf(FollowPlayer, StringComparison.OrdinalIgnoreCase) < 0)
            {
                return true;
            }

            return false;
        }

        // rotation 缺失或为 0 都算「没在转」；只有明确非零才算作者的朝向演出。
        private static float RotationOf(object action)
        {
            if (!GameBindings.ActionHasKey(action, "rotation"))
            {
                return 0f;
            }

            double rotation = GameBindings.GetActionDouble(action, "rotation", 0.0);
            if (double.IsNaN(rotation) || double.IsInfinity(rotation))
            {
                return 0f;
            }

            return Math.Abs(rotation) > 0.01 ? (float)rotation : 0f;
        }

        // 判据 2：运镜自身的 position 偏移模长是否达到「看不全球」的程度。
        // position 的某个分量为 null 时该分量不参与判断（游戏里 null 表示该轴不指定）。
        private static bool IsFarOffset(object action, float limit)
        {
            object raw = GameBindings.GetActionValue(action, "position");
            if (raw == null)
            {
                return false;
            }

            float x = 0f;
            float y = 0f;
            bool hasX = false;
            bool hasY = false;

            float[] array = raw as float[];
            if (array != null && array.Length >= 2)
            {
                x = array[0];
                y = array[1];
                hasX = true;
                hasY = true;
            }
            else
            {
                IList list = raw as IList;
                if (list != null && list.Count >= 2)
                {
                    if (list[0] != null)
                    {
                        x = ToFloat(list[0]);
                        hasX = true;
                    }

                    if (list[1] != null)
                    {
                        y = ToFloat(list[1]);
                        hasY = true;
                    }
                }
                else if (raw is Vector2)
                {
                    Vector2 vector = (Vector2)raw;
                    x = vector.x;
                    y = vector.y;
                    hasX = true;
                    hasY = true;
                }
            }

            if (!hasX || !hasY)
            {
                // 只给了一轴（另一轴为 null / 缺失）→ 无法判定为「被支开」，保留作者意图。
                return false;
            }

            return Math.Sqrt((double)x * x + (double)y * y) >= limit;
        }

        private static float ToFloat(object value)
        {
            try
            {
                return Convert.ToSingle(value);
            }
            catch (Exception)
            {
                return 0f;
            }
        }

        // 判据 2 的处理：新建一个「跟随玩家」的事件（看球），带走作者原有的 duration / zoom /
        // rotation / ease / angleOffset / eventTag 等演出参数，只把「看哪里」换成看球。
        //
        // 为什么是「新建 + 替换」而不是「就地改两个字段」：见文件头的 IL 证据 —— 索引器写入不规范化，
        // 就地写 List / 字符串会让游戏在 Decode / ApplyEventsToFloors 时 InvalidCastException。
        // 新建走的是 CreateAction 的字典构造器分支（= 游戏的 Decode），出来的值天然是内部形态。
        // floor 由调用方给出（= 作者原 floor 提前 LeadBeats 拍，并夹在上一个运镜之后）。
        private static object BuildFollowReplacement(object action, int floor)
        {
            if (action == null)
            {
                return null;
            }

            if (floor < 0)
            {
                return null;
            }

            Dictionary<string, object> data = new Dictionary<string, object>
            {
                { "relativeTo", FollowPlayer },
                { "position", new List<object> { 0f, 0f } },
            };

            List<string> keys = GameBindings.GetActionDataKeys(action);
            if (keys != null)
            {
                foreach (string key in keys)
                {
                    if (key == "position" || key == "relativeTo" || key == "floor" || key == "eventType")
                    {
                        continue;
                    }

                    object value = GameBindings.ToJsonLikeValue(GameBindings.GetActionValue(action, key));
                    if (value != null)
                    {
                        data[key] = value;
                    }
                }
            }

            object replacement = GameBindings.CreateAction(floor, CameraEvent, data);
            if (replacement == null)
            {
                Main.LogDev("运镜体检：floor " + floor + " 的「支开过远」运镜新建跟随事件失败，保留作者原样。");
                return null;
            }

            // 运行时自检：新建出来的事件必须是游戏内部形态（position = Vector2、relativeTo = 枚举），
            // 否则宁可不换 —— 坏值会让整张谱在播放/换算时崩掉。
            if (!GameBindings.IsFollowEventWellTyped(replacement))
            {
                Main.LogDev("运镜体检：floor " + floor + " 新建的跟随事件没被游戏规范化，已放弃，保留作者原样。");
                return null;
            }

            return replacement;
        }

        // 判据 1 的处理：在 (fromFloor, toFloor) 之间均匀补插「跟随玩家」事件，
        // 使每一段的格距都不超过 limit；duration 取到下一锚点的格数，让镜头始终处于向球移动的补间中。
        // v2.49.0：插入点统一提前 leadBeats 拍；提前后仍要落在 (fromFloor, toFloor) 开区间内且严格递增
        // （撞到锚点就往后顶一格，越过终点就丢弃该点）—— 宁可少补一个，也不写出顺序错乱的谱面。
        // v2.49.9：每个补插事件沿「球接下来要走的方向」做前瞻偏移（LevelUntangler.LeadOffset），
        // 偏移量被「可视半高 × LeadMaxRatio」压住 —— 所以球一定还在画面里，只是不再死死钉在正中。
        private static int PlanFollowEvents(int fromFloor, int toFloor, float limit, List<object> sink,
            Options options, double[] tileXs, double[] tileYs, float viewHalfHeight, Result result)
        {
            double span = (double)toFloor - fromFloor;
            if (span <= 0.0 || limit <= 0f)
            {
                return 0;
            }

            int segments = (int)Math.Ceiling(span / limit);
            if (segments <= 1)
            {
                return 0;
            }

            List<int> points = new List<int>();
            int previous = fromFloor;
            for (int j = 1; j < segments; j++)
            {
                int floor = fromFloor + (int)Math.Round(span * j / segments) - options.LeadBeats;
                if (floor <= previous)
                {
                    floor = previous + 1;
                }

                if (floor >= toFloor)
                {
                    break;
                }

                points.Add(floor);
                previous = floor;
            }

            float maxLead = viewHalfHeight * Clamp(options.LeadMaxRatio, 0f, 0.5f);
            int before = sink.Count;
            for (int i = 0; i < points.Count; i++)
            {
                int floor = points[i];
                // v2.49.0：duration = 到下一个插入点（或终点）的格数 —— 跟随是状态型事件，补间结束后
                // 就停在球上持续跟随，短 duration 不会留空窗，只决定「过渡有多急」。
                // v2.50.14（用户口径「强制的视角要提前做的自然一点，不然疑惑闪左闪右」）：补间时长下限
                // TransitionBeats —— 镜头从作者构图位置**滑**向球（被下一个同目标事件重定向时从当前位置
                // 继续滑，整段是一次连续缓动），不再出现「作者 24 格长推刚起步就被 3 拍拽回」的急闪。
                int next = i + 1 < points.Count ? points[i + 1] : toFloor;
                int duration = Math.Max(1, next - floor);
                float tween = Math.Max(duration, options.TransitionBeats);

                float dx = 0f;
                float dy = 0f;
                bool leaded = false;
                if (options.LeadOffset > 0f)
                {
                    leaded = LevelUntangler.LeadOffset(tileXs, tileYs, floor, options.LeadLookahead,
                        options.LeadOffset, maxLead, out dx, out dy);
                    if (!leaded)
                    {
                        dx = 0f;
                        dy = 0f;
                    }
                    else if (dx != 0f || dy != 0f)
                    {
                        result.LeadApplied++;
                    }
                }

                Dictionary<string, object> data = new Dictionary<string, object>
                {
                    { "relativeTo", FollowPlayer },
                    { "position", new List<object> { dx, dy } },
                    { "duration", tween },
                    { "ease", string.IsNullOrEmpty(options.TransitionEase) ? "Linear" : options.TransitionEase },
                };

                object created = GameBindings.CreateAction(floor, CameraEvent, data);
                if (created != null)
                {
                    sink.Add(created);
                }
            }

            return sink.Count - before;
        }
    }
}
