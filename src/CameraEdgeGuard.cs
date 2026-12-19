using System;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 「球不要碰到画面边缘」（v2.50.3，用户要求）+ 顺手消掉「运镜乱跳」的主要来源。
    //
    // 之前只有两条路，都不合适：
    //   1. CameraKeepInView 兜底：作者运镜接管时**整段不动作**（CI-X 恰恰有作者运镜 ⇒ 球贴边没人管），
    //      而真动手时是 followMode=true 的全量跟球补间 —— 动作大，和「方块移动跟镜头」的平移量打架，
    //      日志实测兜底 41+ 次、平移爬到 74 单位，用户观感就是「运镜一直乱跳」；
    //   2. 视野夹紧（v2.50.2）：只管「方块移动平移」这一个来源，管不到作者运镜本身把球放边缘的情形。
    //
    // 本类补第三条路（**日常手段**）：球超出 CameraKeepInViewMargin 余量矩形（但还在画面里）时，
    // 每帧给 camobj 一个**平滑的小位移**，把球推回余量内 ——
    //   - 不开 followMode、不改游戏任何状态：scrCamera.LateUpdate 每帧先把 camobj 摆回权威位置，
    //     我们的偏移是最后一手、每帧重算，不会累积、不会和游戏抢方向盘；
    //   - **作者运镜接管时也生效**（这是与兜底的本质区别）：推的是「那一点点余量」，不碰作者的构图；
    //   - 平滑收敛（默认 0.2 秒时间常数），球几帧内回到余量内 ⇒ 兜底的 followMode 全量拉回
    //     根本不会被触发 ⇒ 「拉回 ↔ 平移」打架的回路从源头消失。
    //
    // v2.50.32（修「镜头左右乱动·某些时候」）：越界判定从**行星瞬时位置**改成**球所在格的格心**，
    // 并加 0.1 格死区。行星绕格心轨道摆动（每拍 ±1 格），球贴着余量边界时旧判据每半拍进出边界一次
    // ⇒ 贴边缓和每半拍来回推（Player.log 实测连续 2355 帧微推）、「视野夹紧」比例也跟着摆
    // ⇒ 用户看到的左右乱动。格心不摆动，判定稳定；球真的贴到画面边（而非余量边）由
    // hardExcess 大越界即时路径兜着。
    internal static class CameraEdgeGuard
    {
        private static bool resolved;
        private static FieldInfo camobjField;
        private static FieldInfo followModeField;
        private static FieldInfo furthestPlanetField;
        private static FieldInfo currFloorField;
        // v2.50.56：读「格的计时位移」用，区分「球被搬格带着跑」和「镜头被作者运镜移开」。
        // v2.50.63：基线改为 transform − startPos（startPos 由游戏 PrepVfx 在事件烘焙后重捕、
        // 已含 PositionTrack 静态偏移；再减 offsetPos 是双重相减，会把静态阶梯当位移）。
        private static FieldInfo startPosField;
        private static PropertyInfo controllerInstance;
        private static PropertyInfo chosenPlanetProperty;

        private static object lastCamera;
        private static Vector2 smoothed;
        private static Vector3 lastBallPosition;
        private static float ballStillSeconds = 1f;
        private static float lastNoteTime;
        private static int nudges;

        internal static int Nudges
        {
            get { return nudges; }
        }

        internal static void Reset()
        {
            lastCamera = null;
            smoothed = Vector2.zero;
            lastBallPosition = Vector3.zero;
            ballStillSeconds = 1f;
            lastNoteTime = 0f;
            nudges = 0;
        }

        private static bool Resolve()
        {
            if (resolved)
            {
                return camobjField != null;
            }

            resolved = true;
            try
            {
                Type cameraType = AccessTools.TypeByName("scrCamera");
                Type controllerType = AccessTools.TypeByName("scrController");
                if (cameraType == null || controllerType == null)
                {
                    Main.LogDev("贴边缓和：找不到 scrCamera / scrController，本功能停用。");
                    return false;
                }

                camobjField = cameraType.GetField("camobj");
                followModeField = cameraType.GetField("followMode");
                furthestPlanetField = cameraType.GetField("furthestPlanet");
                Type planetType = AccessTools.TypeByName("scrPlanet");
                if (planetType != null)
                {
                    currFloorField = planetType.GetField("currfloor");
                }
                Type floorType = AccessTools.TypeByName("scrFloor");
                if (floorType != null)
                {
                    startPosField = floorType.GetField("startPos");
                }
                controllerInstance = controllerType.GetProperty("instance", BindingFlags.Public | BindingFlags.Static);
                chosenPlanetProperty = controllerType.GetProperty("chosenPlanet");
            }
            catch (Exception ex)
            {
                Main.LogDev("贴边缓和：取游戏接口失败（" + ex.Message + "）");
            }

            // 2.9.8 的 scrCamera 没有 furthestPlanet（那是 3.x 才加的）⇒ 允许退回 controller.chosenPlanet。
            bool ok = camobjField != null
                && (furthestPlanetField != null || (controllerInstance != null && chosenPlanetProperty != null));
            if (!ok)
            {
                Main.LogDev("贴边缓和：游戏版本不匹配（缺 camobj，且 furthestPlanet / chosenPlanet 都拿不到），本功能停用。");
            }

            return ok;
        }

        // 由 scrCamera.LateUpdate 的 Postfix 调用，且**必须排在 CameraTrackMoveFollow.Tick 之后**
        //（同一 Postfix 里顺序调用）：这里读到的 camobj 位置已含方块平移，推球用的就是最终画面。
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
                nudges = 0;
                return;
            }

            Settings settings = Main.Settings;
            if (!Main.Enabled || settings == null || !settings.EnableCameraEdgeGuard || !Resolve())
            {
                return;
            }

            // v2.50.56：先把搬格表从活谱面按 tag 重建好（重启游戏后直接玩成品谱时表是空的，
            // 下面的搬格演出检查会失效）。
            OcclusionRelocator.EnsureRuntimeRelocTags();

            if (!ReferenceEquals(camera, lastCamera))
            {
                lastCamera = camera;
                smoothed = Vector2.zero;
                ballStillSeconds = 1f;
                nudges = 0;
            }

            Camera camobj = camobjField.GetValue(camera) as Camera;
            if (camobj == null || camobj.transform == null)
            {
                return;
            }

            // 镜头已被游戏钉在球上（followMode）⇒ 球天生居中，不需要也不应该再推。
            if (followModeField != null && followModeField.GetValue(camera) is bool && (bool)followModeField.GetValue(camera))
            {
                smoothed = Vector2.zero;
                return;
            }

            // v2.50.58：作者运镜正在驱动镜头（MoveCamera 补间 / 缩放）→ 整帧让位。
            // 镜头被移开后球-镜头可能分离到很远，此时放行的大越界一步推 = 单帧瞬移
            //（自制谱实测一步推 209.75 个世界单位，用户观感「视角有问题」）。
            if (CameraMotionGuard.IsAuthorDriving(camera, camobj.transform, camobj.orthographicSize, 1))
            {
                smoothed = Vector2.zero;
                return;
            }

            object planet = FindPlanet(camera);
            if (planet == null)
            {
                return;
            }

            Component planetComponent = planet as Component;
            if (planetComponent == null || (planetComponent is UnityEngine.Object destroyed && destroyed == null)
                || planetComponent.transform == null)
            {
                return;
            }

            Transform ball = planetComponent.transform;

            // v2.50.56：球在搬格上 = 遮挡搬格演出中，球实体正停在停点空地等格子滑回 ——
            // 这时格心（anchor）在画面外是**演出的一部分**，把镜头对准球（小推 / 一步推）都是
            // 对着演出甩镜头（实测单帧推 213.52 单位 + 拉回兜底跟着打架，用户观感「视角飞」）。
            // 演出自洽：格子滑回后球回到原路线，画面自然恢复。整段不碰。
            if (OcclusionRelocator.IsBallOnRelocatedFloor(ball))
            {
                smoothed = Vector2.zero;
                return;
            }

            // v2.50.32：越界判定改用「球所在格的格心」作锚点。行星沿轨道绕格心摆动（每拍 ±1 格），
            // 旧版用行星瞬时位置判越界 ⇒ 球贴着余量边界的段落里，轨道摆动让球每半拍进出边界一次，
            // 贴边缓和就每半拍来回推一下 —— 用户看到的「镜头左右乱动（某些时候）」就是它
            // （Player.log 实测：0.05~0.07 单位的小推连续 2355 帧、夹紧比例 30/50/75/80% 反复横跳）。
            // 格子不摆动（只有 MoveTrack 在平滑搬动时才动），用它判定稳定得多。
            Transform anchor = ball;
            Component anchorFloor = null;
            try
            {
                object floorObj = currFloorField != null ? currFloorField.GetValue(planet) : null;
                Component floorComponent = floorObj as Component;
                if (floorComponent != null && !(floorComponent is UnityEngine.Object deadFloor && deadFloor == null)
                    && floorComponent.transform != null)
                {
                    anchor = floorComponent.transform;
                    anchorFloor = floorComponent;
                }
            }
            catch (Exception)
            {
                // 读不到所在格就退回行星位置（旧口径，宁可靠了再推也不停摆）。
            }

            // 球静止（暂停 / 编辑器里静看谱面）不抢镜头 —— 与 CameraKeepInView 同一套判据。
            float dt = Time.unscaledDeltaTime;
            Vector3 ballPosition = ball.position;
            Vector2 moved = new Vector2(ballPosition.x - lastBallPosition.x, ballPosition.y - lastBallPosition.y);
            lastBallPosition = ballPosition;
            ballStillSeconds = moved.sqrMagnitude > 2.5e-7f ? 0f : ballStillSeconds + dt;
            if (ballStillSeconds > 0.5f)
            {
                smoothed = Vector2.zero;
                return;
            }

            float orthoSize = camobj.orthographicSize;
            if (orthoSize <= 0f)
            {
                return;
            }

            // 球超出余量矩形多少（带 roll 的镜头先转到镜头坐标系；与 CameraKeepInView 同一套数学）。
            float margin = Mathf.Clamp(settings.CameraKeepInViewMargin, 0.2f, 1f);
            float halfHeight = orthoSize;
            float aspect = (float)Mathf.Max(1, Screen.width) / Mathf.Max(1, Screen.height);
            float halfWidth = halfHeight * aspect;

            Transform view = camobj.transform;
            Vector3 delta = anchor.position - view.position;
            float angle = -view.eulerAngles.z * Mathf.Deg2Rad;
            float cos = Mathf.Cos(angle);
            float sin = Mathf.Sin(angle);
            float localX = delta.x * cos - delta.y * sin;
            float localY = delta.x * sin + delta.y * cos;

            float excessX = Mathf.Abs(localX) - halfWidth * margin;
            float excessY = Mathf.Abs(localY) - halfHeight * margin;

            // 死区（v2.50.32）：越界不足 0.1 格不推 —— 防止球停在边界上时做微小修正来回蹭。
            Vector2 target = Vector2.zero;
            bool hardExcess = false;
            float excess = Mathf.Max(excessX, excessY);
            if (excess > 0.1f)
            {
                // 把镜头朝球推「正好越界那么多」：镜头本地坐标 +excess 方向移动会让球的本地坐标 -excess。
                float fixX = excessX > 0f ? Mathf.Sign(localX) * excessX : 0f;
                float fixY = excessY > 0f ? Mathf.Sign(localY) * excessY : 0f;
                // 本地 → 世界（转回 +roll 方向）。
                float wcos = Mathf.Cos(-angle);
                float wsin = Mathf.Sin(-angle);
                target = new Vector2(fixX * wcos - fixY * wsin, fixX * wsin + fixY * wcos);
                // v2.50.7：越界超过约四分之一个视场 = 球正在被 MoveTrack 高速搬走（实测 12+ 格/秒），
                // 0.2 秒的平滑时间常数追不上（稳态滞后 ≈ 速度 × 0.2 秒 ≥ 2 格）⇒ 球整个出画面。
                // 大越界直接一步推到位（小越界照旧平滑，保持「自然一点」的手感）。
                hardExcess = excess > Mathf.Max(halfWidth, halfHeight) * 0.25f;
                // v2.50.56：大越界有两种来源，只有第一种该推——
                // ① 球正被 MoveTrack 搬着跑（格心位移大）：平滑追不上，一步推到位；
                // ② 作者运镜故意把镜头移开（远景 / 转场），球出画是**演出**：一步推 = 单帧猛甩
                //    213.52 单位（Felys 三球实测）+ 拉回兜底跟着打架 = 用户报的「视角飞」。
                // 判据 = 球所在格的计时位移（transform.position − startPos，v2.50.63 起不再减
                // offsetPos——startPos 已由 PrepVfx 重捕、含静态偏移）：
                // 格没怎么动 = 镜头自己在动 = 连平滑推都停，等作者运镜把球带回来。
                if (hardExcess && !IsFloorBeingMoved(anchorFloor))
                {
                    smoothed = Vector2.zero;
                    return;
                }
            }

            float smooth = Mathf.Max(0.02f, settings.CameraEdgeGuardSmoothSeconds);
            // v2.50.58：大越界的「一步推到位」改成快速补间（0.08s 时间常数）。作者 MoveTrack 搬球 +
            // MoveCamera 移镜头时球与镜头可能分离到 200+ 单位，一步推 = 单帧闪切（实测 209.75）。
            // 0.08s 下连续搬球（12 格/秒 ≈ 18 单位/秒）的稳态滞后 ≈ 1.4 单位 ≈ 1 格（仍在画面内），
            // 大分离则是几帧内快速滑过去 —— 追得上、看得见，不再闪切。
            float k = 1f - Mathf.Exp(-Mathf.Max(dt, 0f) / (hardExcess ? 0.08f : smooth));
            smoothed = Vector2.Lerp(smoothed, target, Mathf.Clamp01(k));
            if (smoothed.sqrMagnitude < 1e-8f)
            {
                if (smoothed.sqrMagnitude != 0f)
                {
                    smoothed = Vector2.zero;
                }

                return;
            }

            Vector3 position = view.position;
            view.position = new Vector3(position.x + smoothed.x, position.y + smoothed.y, position.z);
            nudges++;

            float magnitude = smoothed.magnitude;
            if (magnitude > 0.05f && Time.unscaledTime - lastNoteTime > 3f)
            {
                lastNoteTime = Time.unscaledTime;
                Main.LogDev("贴边缓和：球快碰到画面边缘了，把镜头平滑推了 " + magnitude.ToString("0.##")
                    + " 个世界单位（累计 " + nudges + " 帧）。");
            }
        }

        // 球所在格的「计时位移」（transform.position − startPos，v2.50.63 起与 CameraTrackMoveFollow
        // 同一套数学：startPos 由游戏 PrepVfx 在事件烘焙后重捕、已含静态偏移）是否明显非零 ——
        // 只用来区分「格正在被搬（球跟格走）」和「镜头自己在动（作者运镜移开）」
        // （v2.50.56，大越界判据）。anchor 不是格（读不到 scrFloor 时的行星兜底）→ 返回 false
        // = 不一步推，宁可保守也不猛甩。
        private static bool IsFloorBeingMoved(Component floor)
        {
            if (floor == null || (floor is UnityEngine.Object dead && dead == null) || startPosField == null)
            {
                return false;
            }

            try
            {
                Vector3 start = startPosField.GetValue(floor) is Vector3 v ? v : Vector3.zero;

                Vector3 current = floor.transform.position;
                Vector2 offset = new Vector2(current.x - start.x, current.y - start.y);
                return offset.sqrMagnitude > 0.25f;
            }
            catch (Exception)
            {
                return false;
            }
        }

        // 球：优先镜头的 furthestPlanet，退回 controller.chosenPlanet（与 CameraKeepInView 一致）。
        private static object FindPlanet(object camera)
        {
            object planet = furthestPlanetField != null ? furthestPlanetField.GetValue(camera) : null;
            if (planet == null && controllerInstance != null && chosenPlanetProperty != null)
            {
                object controller = controllerInstance.GetValue(null, null);
                if (controller != null)
                {
                    planet = chosenPlanetProperty.GetValue(controller, null);
                }
            }

            if (planet == null || (planet is UnityEngine.Object unityPlanet && unityPlanet == null))
            {
                return null;
            }

            return planet;
        }
    }
}
