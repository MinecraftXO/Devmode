using System;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 「方块移动的时候，视角要连着一块儿走」（v2.50.0，用户要求，例子：CI-X）。
    //
    // 问题：MoveTrack（游戏里是 ffxMoveFloorPlus）会把一段方块**连同球一起**搬走 ——
    // positionOffset 的单位是「格」（游戏里 `targetPos = tileSize * positionOffset`），
    // 目标是「该格自己的 startPos + 偏移」，duration 是拍。CI-X 实测有 101 个 MoveTrack、
    // 涉及 254 格（41.7% 的格子）。模组自己补插的运镜是 relativeTo=Player（跟着球走 ⇒ 天然跟着方块），
    // 但**作者的定点 / 带旋转运镜是绝对坐标**：方块一移，构图就废、球直接飞出画面。
    //
    // 做法（用户拍板「运行时整体平移镜头」）：不删作者的运镜，只在每帧算完镜头之后**整体平移**它 ——
    // 方块动多少，镜头就动多少，作者构图原样保留。
    //
    // 位移基线（v2.50.63 修正）= transform.position − startPos：
    //   游戏在 PrepVfx（反编译 23882）里对**每一格**重捕 `startPos = transform.position`，
    //   且它总在 ApplyEventsToFloors（把 PositionTrack 的静态偏移同时写进 transform 与
    //   offsetPos，22807-22808）**之后** ⇒ startPos 已经包含静态偏移，再减 offsetPos
    //   就是双重相减：静态阶梯（如官谱提取的 XT-X 130-237 段 +1..+41 格）被当成
    //   −阶梯 的「位移」反向补偿 ⇒ 跟镜头量级随球前进单调增长、与视野夹紧/贴边缓和
    //   打架 = 用户报的「还是会闪」（日志实测平移 0.54→8.18 单位、夹紧 75%→15% 反复）。
    //   旧公式（v2.50.0-62 的 − offsetPos）只在场景关无害——MakeLevel 30718 会把
    //   offsetPos 清零，减 0 等于没减。
    //   MoveTrack 补间以 startPos 为基（ffxMoveFloorPlus 70914 `target.startPos + targetPos`），
    //   **不回写 startPos** ⇒ transform − startPos 恰好 = 补间位移：静态不补、计时特效照补，意图不变。
    //
    // v2.50.2 视野夹紧（修「镜头往别的地方飘」）：
    //   实测 CI-X 三球（日志）平移量单调爬到 73 个世界单位，把球挤出画面，
    //   触发 CameraKeepInView 拉回（followMode=true ⇒ 平移量归零衰减），下一个作者运镜一来又从 0 爬升
    //   ⇒ 「飘走 → 拉回 → 再飘走」来回打架，用户观感就是镜头动不动往别的地方飘。
    //   另一种情形：作者按**移动后**的位置设运镜（游玩时设计的谱子），平移会双倍叠加。
    //   对策：每帧对平移量做「球视野 containment」比例选择 ——
    //     ① 全量平移后球在画面内 → 全用（核心场景：作者框原布局、方块搬走，平移把球带回取景位）；
    //     ② 全量会挤出画面、不平移反而在 → 平移归零（双倍叠加情形）；
    //     ③ 两者都不在 → 取越界量最小的比例（部分补偿，好过全错）。
    //   这样平移永远不主动把球弄出画面，兜底（CameraKeepInView）不再被平移误触发。
    //
    // 关键：**不能无条件加**。relativeTo=Player 的运镜（模组自己补的跟球事件、作者的跟球事件）里，
    // 镜头本来就已经钉在球上、跟着方块跑了 —— 游戏自己就是这么判的：ffxCameraPlus 里
    //   `flag = (movementType == CamMovementType.Player)` → 补间结束后 `cam.ViewObjectInstant(cam.furthestPlanet.transform)`。
    // 那种情况下再加一次位移就是**双倍**。所以这里照抄游戏的判据：
    //   lastUsedMovementType == Player 或 followMode → 镜头已经在跟球，跳过。
    //
    // 落点：scrCamera.LateUpdate 的 Postfix。该函数每帧最后一句是
    //   SetPosition(base.transform.position);   // 把 camobj 摆到 scrCamera 的位置（权威、无平移）
    // 挂在它后面平移 camobj：既不污染游戏自身状态，又保证我们最后一手生效；每帧都被游戏重新覆盖，不会累积。
    internal static class CameraTrackMoveFollow
    {
        private static Type cameraType;
        private static FieldInfo camobjField;
        private static FieldInfo followModeField;
        private static FieldInfo movementTypeField;
        private static FieldInfo furthestPlanetField;
        private static PropertyInfo controllerInstance;
        private static PropertyInfo chosenPlanetProperty;
        private static FieldInfo currFloorField;
        private static FieldInfo startPosField;
        private static FieldInfo floorIndexField;
        private static object playerMovementType;
        private static bool resolved;

        private static object lastCamera;
        private static Vector2 smoothed;
        private static int appliedFrames;
        private static float lastNoteTime;
        private static float lastNoteMagnitude;
        private static float lastClampNoteTime;

        // 当前施加的平移量（世界单位，直接加在镜头世界坐标上）。给外部/面板看。
        internal static Vector2 AppliedOffset
        {
            get { return smoothed; }
        }

        internal static int AppliedFrames
        {
            get { return appliedFrames; }
        }

        internal static void Reset()
        {
            lastCamera = null;
            smoothed = Vector2.zero;
            appliedFrames = 0;
            lastNoteTime = 0f;
            lastNoteMagnitude = 0f;
            lastClampNoteTime = 0f;
        }

        private static bool Resolve()
        {
            if (resolved)
            {
                return cameraType != null && camobjField != null;
            }

            resolved = true;
            try
            {
                cameraType = AccessTools.TypeByName("scrCamera");
                Type controllerType = AccessTools.TypeByName("scrController");
                Type floorType = AccessTools.TypeByName("scrFloor");
                if (cameraType == null || controllerType == null || floorType == null)
                {
                    Main.LogDev("方块移动跟镜头：找不到 scrCamera / scrController / scrFloor，本功能停用。");
                    return false;
                }

                camobjField = cameraType.GetField("camobj");
                followModeField = cameraType.GetField("followMode");
                movementTypeField = cameraType.GetField("lastUsedMovementType");
                furthestPlanetField = cameraType.GetField("furthestPlanet");
                controllerInstance = controllerType.GetProperty("instance", BindingFlags.Public | BindingFlags.Static);
                chosenPlanetProperty = controllerType.GetProperty("chosenPlanet");
                Type planetType = AccessTools.TypeByName("scrPlanet");
                if (planetType != null)
                {
                    currFloorField = planetType.GetField("currfloor");
                }

                startPosField = floorType.GetField("startPos");
                // scrFloor 继承 ADOBase，index 字段在基类——FlattenHierarchy 才搜得到。
                floorIndexField = floorType.GetField("index",
                    BindingFlags.Public | BindingFlags.Instance | BindingFlags.FlattenHierarchy);

                Type movementEnum = AccessTools.TypeByName("CamMovementType");
                if (movementEnum != null)
                {
                    playerMovementType = Enum.Parse(movementEnum, "Player");
                }
            }
            catch (Exception ex)
            {
                Main.LogDev("方块移动跟镜头：取游戏接口失败（" + ex.Message + "）");
            }

            bool ok = cameraType != null && camobjField != null && startPosField != null && currFloorField != null;
            if (!ok)
            {
                Main.LogDev("方块移动跟镜头：游戏版本不匹配（缺 camobj / startPos / currfloor），本功能停用。");
            }

            return ok;
        }

        // 由 scrCamera.LateUpdate 的 Postfix 调用（游戏刚把 camobj 摆好，这里再整体平移）。
        internal static void Tick(object camera)
        {
            if (camera == null)
            {
                return;
            }

            // v2.50.113：原始内建官谱让位，三个运行时补丁都用作者原生运镜。
            if (GameBindings.IsOriginalOfficialLevel())
            {
                smoothed = Vector2.zero;
                appliedFrames = 0;
                return;
            }

            Settings settings = Main.Settings;
            if (!Main.Enabled || settings == null || !settings.EnableCameraTrackMoveFollow || !Resolve())
            {
                return;
            }

            // v2.50.56：先把搬格表从活谱面按 tag 重建好（重启游戏后直接玩成品谱时，
            // 换算会话登记的表是空的，v2.50.30 的搬格排除会整块失效 → 镜头跟着搬格动画甩）。
            OcclusionRelocator.EnsureRuntimeRelocTags();

            if (!ReferenceEquals(camera, lastCamera))
            {
                lastCamera = camera;
                smoothed = Vector2.zero;
                appliedFrames = 0;
            }

            Camera camobj = camobjField.GetValue(camera) as Camera;
            if (camobj == null || camobj.transform == null)
            {
                return;
            }

            // v2.50.58：作者运镜正在驱动镜头（MoveCamera 补间 / 缩放）→ 整帧让位。
            // 平移叠上去只会和作者运镜打架：夹紧比例被迫每帧重算最优值（自制谱实测
            // 80%→35%→0%→45%→5%→30% 反复横跳），拉回兜底跟着进场（一次试玩 20 次）。
            if (CameraMotionGuard.IsAuthorDriving(camera, camobj.transform, camobj.orthographicSize, 1))
            {
                smoothed = Vector2.zero;
                return;
            }

            Vector2 target;
            Vector3 anchorPosition;
            float orthoSize;
            if (!TryGetTrackMoveOffset(camera, camobj, out target, out anchorPosition, out orthoSize))
            {
                // 退化到「没有方块位移」：平滑收回去，别把镜头永远留在偏移位置上。
                target = Vector2.zero;
            }

            float deadZone = Mathf.Max(0f, settings.CameraTrackMoveDeadZone);
            if (target.sqrMagnitude < deadZone * deadZone)
            {
                target = Vector2.zero;
            }

            // 视野夹紧（v2.50.2）：平移不许把球弄出画面。
            // v2.50.32：判定锚点用格心（不含行星轨道摆动），夹紧比例不再跟着轨道每半拍抖。
            if (target.sqrMagnitude > 1e-10f && orthoSize > 0f)
            {
                float scale = PickScaleForView(camobj.transform, orthoSize, anchorPosition, target,
                    settings.CameraKeepInViewMargin);
                if (scale < 1f && Time.unscaledTime - lastClampNoteTime > 3f)
                {
                    lastClampNoteTime = Time.unscaledTime;
                    Main.LogDev("方块移动跟镜头：为保球在画面内，把平移量缩到 " + (scale * 100f).ToString("0") + "%。");
                }

                target *= scale;
            }

            float dt = Time.unscaledDeltaTime;
            float smooth = Mathf.Max(0f, settings.CameraTrackMoveSmoothSeconds);
            if (smooth <= 0.0001f)
            {
                smoothed = target;
            }
            else
            {
                // 指数收敛：把 duration=0 的瞬移抹成一次快速滑动（用户要求「记得自然一点」）。
                float k = 1f - Mathf.Exp(-Mathf.Max(dt, 0f) / smooth);
                smoothed = Vector2.Lerp(smoothed, target, Mathf.Clamp01(k));
            }

            if (smoothed.sqrMagnitude <= 1e-8f)
            {
                // 没位移就一点都不碰镜头（绝大多数谱面、绝大多数时间都走这条路）。
                smoothed = Vector2.zero;
                return;
            }

            Vector3 position = camobj.transform.position;
            camobj.transform.position = new Vector3(position.x + smoothed.x, position.y + smoothed.y, position.z);

            appliedFrames++;
            float magnitude = smoothed.magnitude;
            if (magnitude > lastNoteMagnitude + 0.5f && Time.unscaledTime - lastNoteTime > 3f)
            {
                lastNoteTime = Time.unscaledTime;
                lastNoteMagnitude = magnitude;
                Main.LogDev("方块移动跟镜头：方块正在移动，镜头整体平移 " + magnitude.ToString("0.##") + " 个世界单位跟随（累计 "
                    + appliedFrames + " 帧）。");
            }
        }

        // 球所在格的「计时位移」= transform.position − startPos（v2.50.63：不再减 offsetPos ——
        // startPos 由游戏 PrepVfx 在事件烘焙之后重捕，已含静态偏移；见文件头说明）。
        // 已经跟球的镜头不再重复补（否则双倍）—— 判据与游戏自己一致。
        // 同时带回「格心锚点」（球所在格的位置）与正交半高，供视野夹紧用。
        // v2.50.32：夹紧判定改用格心而不是行星瞬时位置 —— 行星绕格心轨道摆动（每拍 ±1 格），
        // 用它判「球在不在画面内」会让夹紧比例跟着轨道摆动来回变，镜头目标左右摇摆。
        private static bool TryGetTrackMoveOffset(object camera, Camera camobj, out Vector2 offset,
            out Vector3 anchorPosition, out float orthoSize)
        {
            offset = Vector2.zero;
            anchorPosition = Vector3.zero;
            orthoSize = 0f;

            if (CameraFollowsBall(camera))
            {
                return false;
            }

            // 球：优先镜头的 furthestPlanet（游戏自己维护的「最靠前的那颗球」），退回 controller.chosenPlanet。
            object planet = furthestPlanetField != null ? furthestPlanetField.GetValue(camera) : null;
            if (planet == null && controllerInstance != null && chosenPlanetProperty != null)
            {
                object controller = controllerInstance.GetValue(null, null);
                if (controller != null)
                {
                    planet = chosenPlanetProperty.GetValue(controller, null);
                }
            }

            Component planetComponent = planet as Component;
            if (planetComponent == null || (planetComponent is UnityEngine.Object unityPlanet && unityPlanet == null))
            {
                return false;
            }

            // 先记下行星位置作兜底锚点（读不到所在格时用）。
            anchorPosition = planetComponent.transform.position;
            object floor = null;
            try
            {
                floor = currFloorField.GetValue(planet);
            }
            catch (Exception)
            {
                return false;
            }

            Component floorComponent = floor as Component;
            if (floorComponent == null || (floorComponent is UnityEngine.Object unityFloor && unityFloor == null))
            {
                return false;
            }

            // v2.50.30：遮挡搬格的目标格（devmode-reloc）不参与镜头平移——搬格动画是「把格子
            // 搬回原位落球」的视觉演出，不是作者编排的方块移动；球落格前补间已完成、球在格上时
            // 位移本应为 0，把它算进平移只会让镜头跟着搬格动画甩。
            if (floorIndexField != null && OcclusionRelocator.RelocatedFloors.Count > 0)
            {
                try
                {
                    object idxObj = floorIndexField.GetValue(floorComponent);
                    if (idxObj is int idx && OcclusionRelocator.RelocatedFloors.Contains(idx))
                    {
                        return false;
                    }
                }
                catch (Exception)
                {
                    // 读不到格号就照旧（宁可不排除也不因此停摆）。
                }
            }

            try
            {
                // v2.50.63：startPos 是游戏 PrepVfx（反编译 23882）在事件烘焙之后重捕的
                // 「静态参考位」，已包含 PositionTrack 的静态偏移 ——
                // transform − startPos 恰好只剩 MoveTrack 补间位移，静态阶梯不再被当成位移。
                object rawStart = startPosField.GetValue(floorComponent);
                Vector3 start = rawStart is Vector3 ? (Vector3)rawStart : Vector3.zero;

                Vector3 current = floorComponent.transform.position;
                offset = new Vector2(current.x - start.x, current.y - start.y);
                // v2.50.32：锚点 = 格心（包含 MoveTrack 计时位移，不含行星轨道摆动）。
                anchorPosition = current;
                orthoSize = camobj.orthographicSize;
                return true;
            }
            catch (Exception ex)
            {
                Main.LogDev("方块移动跟镜头：读轨道格位移失败（" + ex.Message + "）");
                return false;
            }
        }

        // 镜头是不是已经钉在球上（跟着球 = 跟着方块，不能再补位移）。
        // 判据取自游戏自己的 ffxCameraPlus：lastUsedMovementType == Player → 补间结束后镜头会
        // ViewObjectInstant(furthestPlanet)，也就是持续跟球；另外 followMode 开着也是跟球。
        private static bool CameraFollowsBall(object camera)
        {
            try
            {
                if (followModeField != null)
                {
                    object follow = followModeField.GetValue(camera);
                    if (follow is bool && (bool)follow)
                    {
                        return true;
                    }
                }

                if (movementTypeField != null && playerMovementType != null)
                {
                    object movement = movementTypeField.GetValue(camera);
                    if (movement != null && movement.Equals(playerMovementType))
                    {
                        return true;
                    }
                }
            }
            catch (Exception ex)
            {
                Main.LogDev("方块移动跟镜头：判定镜头是否跟球失败（" + ex.Message + "）");
            }

            return false;
        }

        // 在 1 → 0 之间选一个平移比例：优先「球仍在画面内」的最大比例；
        // 没有任何比例能让球入画时，取越界量最小的比例（部分补偿好过全错）。
        // v2.50.7 平局修复：球在被 MoveTrack 搬动的格上时，平移量 = 球所在格的位移 ⇒
        // 「球 − 镜头」的相对位置对任何比例都相同 ⇒ 所有比例的越界量相等 —— 旧代码 bestScale 初值 0、
        // 平局时循环全失败返回 0%（平移关死）⇒ 球出画面、兜底/贴边缓和跟着打架
        // （v2.50.5 日志实测：平移反复「缩到 0%」+ 兜底拉回 31 次）。现在平局取更大的比例：
        // 全量平移保持作者取景关系，残余越界交给贴边缓和。
        private static float PickScaleForView(Transform view, float orthoSize, Vector3 ballPosition, Vector2 pan,
            float margin)
        {
            float fullExcess = ViewExcess(view, view.position + new Vector3(pan.x, pan.y, 0f), orthoSize,
                ballPosition, margin);
            if (fullExcess <= 0f)
            {
                return 1f;
            }

            float bestScale = 1f;
            float bestExcess = fullExcess;
            for (int i = 1; i <= 20; i++)
            {
                float s = 1f - 0.05f * i;
                Vector2 part = pan * s;
                float excess = ViewExcess(view, view.position + new Vector3(part.x, part.y, 0f), orthoSize,
                    ballPosition, margin);
                if (excess < bestExcess)
                {
                    bestExcess = excess;
                    bestScale = s;
                }
            }

            float zeroExcess = ViewExcess(view, view.position, orthoSize, ballPosition, margin);
            if (zeroExcess < bestExcess)
            {
                bestScale = 0f;
            }

            return bestScale;
        }

        // 球超出「可视范围 × safe」矩形多少（0 = 在画面内）。带 roll 的镜头先把偏移转到镜头坐标系再比，
        // 与 CameraKeepInView.IsInView 同一套数学。
        private static float ViewExcess(Transform view, Vector3 camPos, float orthoSize, Vector3 ballPosition,
            float margin)
        {
            float halfHeight = orthoSize;
            float aspect = (float)Mathf.Max(1, Screen.width) / Mathf.Max(1, Screen.height);
            float halfWidth = halfHeight * aspect;
            float safe = Mathf.Clamp(margin, 0.2f, 1f);

            Vector3 delta = ballPosition - camPos;
            float angle = -view.eulerAngles.z * Mathf.Deg2Rad;
            float cos = Mathf.Cos(angle);
            float sin = Mathf.Sin(angle);
            float localX = delta.x * cos - delta.y * sin;
            float localY = delta.x * sin + delta.y * cos;

            float dx = Mathf.Max(Mathf.Abs(localX) - halfWidth * safe, 0f);
            float dy = Mathf.Max(Mathf.Abs(localY) - halfHeight * safe, 0f);
            return Mathf.Sqrt(dx * dx + dy * dy);
        }
    }
}
