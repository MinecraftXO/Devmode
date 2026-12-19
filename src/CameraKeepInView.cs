using System;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 「球跑出画面就把镜头拉回球」兜底（游玩时每帧检测；由 CameraKeepInViewPatch 调 Tick）。
    //
    // 背景：换算后的谱面里镜头归作者运镜 / 跟球运镜管。偶尔球会被留在画面外 —— 大跳段、
    // 带旋转的镜头、两个运镜事件之间隔了十几格。这里检测「球还在不在镜头可视范围里」，
    // 不在就借游戏自己的跟球逻辑把镜头平滑拉回球（和游戏原生自动镜头同一套）：
    //   scrCamera.followMode = true;  scrCamera.UpdateFollowCam(true);
    // 注意 UpdateFollowCam 内部第一句就是 `if (!followMode) return;`，所以必须先开 followMode。
    //
    // 不永久改运镜：下一个 MoveCamera 事件照常接管（Global/Tile 那几种会自己 SetToFreeMode）。
    // 球静止时（暂停、在编辑器里静看谱面）直接不动作，避免抢镜头。
    //
    // v2.50.106：原来在 Tick 开头有一句 `if (authorCameraInCharge) return;` —— 只要谱里
    // 「存在」任一作者演出运镜就整张谱永久不兜底。用户口径（v2.49.9 原话）是
    // 「用作者自己的运镜直到出了雪花」，让位必须有边界；「谱里有演出」≠「此刻在演出」。
    // 录屏 QQ20261107-205733.mp4：CI-X 20.5s 起球突然到画面右缘 x≈90%，全程无人拉回，
    // 日志仍打印「按保留作者演出不回拉镜头」，而贴边缓和只能每帧推 0.4 单位（累计 96 帧）。
    // 本版删掉整谱短路，让下面已有的逐帧判据决定要不要让位；演出谱只额外加长最小容忍时长。
    internal static class CameraKeepInView
    {
        private static Type cameraType;
        private static MemberInfo cameraInstance;
        private static FieldInfo camobjField;
        private static FieldInfo followModeField;
        private static FieldInfo furthestPlanetField;
        private static MethodInfo updateFollowCamMethod;
        // 2.9.8 没有 UpdateFollowCam（3.x 才有）⇒ 退回游戏的 Refocus(Transform)，
        // 它同样是「改 topos + 清零 timer、由 LateUpdate 补间过去」，语义等价。
        private static MethodInfo refocusMethod;
        private static PropertyInfo controllerInstance;
        private static PropertyInfo chosenPlanetProperty;
        private static bool resolved;

        private static object lastCamera;
        // 谱里是否存在「作者演出型」运镜。v2.50.106 起不再当总开关，只用来加长出屏容忍。
        private static bool authorCameraInCharge;
        private static bool authorCameraChecked;
        private static float outOfViewSeconds;
        private static float cooldownSeconds;
        private static Vector3 lastBallPosition;
        private static float ballStillSeconds = 1f;
        private static float lastNoteTime;
        private static int pulls;
        private static bool prevOriginalOfficial;

        // v2.50.106：演出谱的最小出屏容忍（秒）。默认 grace 0.3s 太短，作者「静态拍景」
        //（球故意留在画外、镜头不动）会被误拉；1 秒仍出屏且逐帧判据确认没人在管镜头，
        // 说明不是演出而是球真丢了。⚠ 这不是「总开关」，只是把容忍时长按语义抬一档。
        private const float AuthorialMinGraceSeconds = 1.0f;

        internal static int Pulls
        {
            get { return pulls; }
        }

        // 「作者在演出」= 谱面里存在拉远看全景 / 带镜头旋转 / 非跟球的运镜事件（判据与导入期体检同一份代码）。
        // 模组自己生成的跟球运镜永远是 relativeTo=Player + position=[0,0] + 无 rotation，不会被误判。
        // 用户明确要求：「如果是在由轨道组成的一个规律图形（雪花），那就得用作者自己的运镜直到出了雪花」——
        // 图形成形阶段球本来就可能被镜头留在画外，硬拉回镜头反而把演出毁掉。
        private static void RefreshAuthorCamera()
        {
            authorCameraChecked = true;
            authorCameraInCharge = false;
            try
            {
                authorCameraInCharge = CameraAudit.IsAuthorCameraInCharge(GameBindings.GetLiveLevelData());
            }
            catch (Exception ex)
            {
                Main.LogDev("球出画面兜底：判定作者运镜失败（" + ex.Message + "），按原来的方式继续兜底。");
                return;
            }

            if (authorCameraInCharge)
            {
                Main.LogDev("球出画面兜底：谱里存在作者演出运镜（拉远看全景 / 镜头旋转 / 非跟球），"
                    + "按逐帧判据让位：运镜补间中 / 搬格演出 / 球静止都不抢镜头；"
                    + "球持续出画面超过 " + AuthorialMinGraceSeconds.ToString("0.#")
                    + " 秒且没人在管镜头，才平滑拉回（不再整张谱一刀切）。");
            }
        }

        internal static void Reset()
        {
            lastCamera = null;
            authorCameraChecked = false;
            authorCameraInCharge = false;
            outOfViewSeconds = 0f;
            cooldownSeconds = 0f;
            ballStillSeconds = 1f;
            pulls = 0;
        }

        private static bool Resolve()
        {
            if (resolved)
            {
                return cameraInstance != null;
            }

            resolved = true;
            try
            {
                cameraType = AccessTools.TypeByName("scrCamera");
                Type controllerType = AccessTools.TypeByName("scrController");
                if (cameraType == null || controllerType == null)
                {
                    Main.LogDev("球出画面兜底：找不到 scrCamera / scrController，本功能停用。");
                    return false;
                }

                cameraInstance = GameBindings.GetMember(cameraType, "instance");
                camobjField = cameraType.GetField("camobj");
                followModeField = cameraType.GetField("followMode");
                furthestPlanetField = cameraType.GetField("furthestPlanet");
                updateFollowCamMethod = cameraType.GetMethod("UpdateFollowCam", new[] { typeof(bool) });
                refocusMethod = AccessTools.Method(cameraType, "Refocus", new[] { typeof(Transform) });
                controllerInstance = controllerType.GetProperty("instance", BindingFlags.Public | BindingFlags.Static);
                chosenPlanetProperty = controllerType.GetProperty("chosenPlanet");
            }
            catch (Exception ex)
            {
                Main.LogDev("球出画面兜底：取游戏接口失败（" + ex.Message + "）");
            }

            bool ok = cameraInstance != null && followModeField != null
                && (updateFollowCamMethod != null || refocusMethod != null);
            if (!ok)
            {
                Main.LogDev("球出画面兜底：游戏版本不匹配（缺 instance/followMode，且 UpdateFollowCam / Refocus 都没有），本功能停用。");
            }

            return ok;
        }

        internal static void Tick()
        {
            // v2.50.113：原始内建官谱的作者运镜自洽，三个运行时补丁都不插手（用游戏原生运镜）。
            // 换算副本 / 关卡库谱 / 编辑器不受影响。判据见 GameBindings.IsOriginalOfficialLevel。
            bool originalOfficial = GameBindings.IsOriginalOfficialLevel();
            if (originalOfficial != prevOriginalOfficial)
            {
                prevOriginalOfficial = originalOfficial;
                Main.LogDev("球出画面兜底：" + (originalOfficial
                    ? "进入原始官谱，三镜头补丁让位，用作者原生运镜。"
                    : "离开原始官谱，恢复镜头补丁。"));
            }
            if (originalOfficial)
            {
                outOfViewSeconds = 0f;
                cooldownSeconds = 0f;
                return;
            }

            Settings settings = Main.Settings;
            if (!Main.Enabled || settings == null || !settings.EnableCameraKeepInView || !Resolve())
            {
                return;
            }

            float dt = Time.unscaledDeltaTime;
            if (cooldownSeconds > 0f)
            {
                cooldownSeconds -= dt;
            }

            object camera = GameBindings.GetMemberValue(cameraInstance, null);
            if (camera == null || (camera is UnityEngine.Object unityCamera && unityCamera == null))
            {
                lastCamera = null;
                outOfViewSeconds = 0f;
                return;
            }

            // v2.50.56：先把搬格表从活谱面按 tag 重建好（重启游戏后直接玩成品谱时表是空的，
            // 下面的搬格演出检查会失效）。
            OcclusionRelocator.EnsureRuntimeRelocTags();

            if (!ReferenceEquals(camera, lastCamera))
            {
                // 换了镜头对象（打开新关卡 / 重开）→ 计时与计数归零，并重判「作者运镜是否接管」。
                lastCamera = camera;
                authorCameraChecked = false;
                outOfViewSeconds = 0f;
                cooldownSeconds = 0f;
                ballStillSeconds = 1f;
                pulls = 0;
            }

            if (!authorCameraChecked)
            {
                RefreshAuthorCamera();
            }

            // v2.50.106：原为 `if (authorCameraInCharge) return;`（整谱永久让位），已删除。
            // 现在由下面六道逐帧判据决定：作者运镜补间中 / 搬格演出 / 球静止 / 球在画面内 /
            // 出屏未超 grace / 冷却中 —— 任一成立都让位且清零出屏计时；全部不成立才拉回。
            // authorCameraInCharge 只在第 5 道里加长最小容忍，见下面的 grace。

            Transform ball = FindBall(camera);
            Transform view;
            float orthoSize;
            if (ball == null || !TryGetView(camera, out view, out orthoSize))
            {
                return;
            }

            // v2.50.58：作者运镜正在驱动镜头（MoveCamera 补间 / 缩放 / 跟球）→ 不拉回。
            // 镜头在被驱动 = 有人管 = 球出画是演出的一部分，拉回就是对着演出甩镜头
            //（自制谱实测一次试玩拉回 20 次，每次都打断作者的运镜补间）。等运镜补间结束、
            // 镜头静止后球还在画面外，才由下面的 grace/cooldown 兜底接管。
            if (CameraMotionGuard.IsAuthorDriving(camera, view, orthoSize, 0))
            {
                outOfViewSeconds = 0f;
                return;
            }

            // v2.50.56：球在搬格上 = 遮挡搬格演出中，球实体正停在停点空地等格子滑回 ——
            // 此时「球不在画面里」是演出的一部分，拉回镜头 = 对着演出把镜头甩向空地再甩回来
            //（Felys 三球实测拉回兜底 35 次，用户观感「视角飞」）。演出自洽：格子滑回后球回到
            // 原路线，画面自然恢复。不拉回、计时清零。
            if (OcclusionRelocator.IsBallOnRelocatedFloor(ball))
            {
                outOfViewSeconds = 0f;
                return;
            }

            Vector3 ballPosition = ball.position;
            Vector2 moved = new Vector2(ballPosition.x - lastBallPosition.x, ballPosition.y - lastBallPosition.y);
            lastBallPosition = ballPosition;
            // 球在移动 = 正在打谱；球静止 = 暂停 / 编辑器里静看谱面。
            ballStillSeconds = moved.sqrMagnitude > 2.5e-7f ? 0f : ballStillSeconds + dt;
            if (ballStillSeconds > 0.5f)
            {
                outOfViewSeconds = 0f;
                return;
            }

            if (IsInView(view, orthoSize, ballPosition, settings.CameraKeepInViewMargin))
            {
                outOfViewSeconds = 0f;
                return;
            }

            outOfViewSeconds += dt;
            float grace = Mathf.Max(0.05f, settings.CameraKeepInViewGraceSeconds);
            // v2.50.106：演出谱额外给一段最小容忍 —— 静态拍景不会被默认 0.3s 误拉；
            // 超过它仍出屏，说明不是演出而是球真丢了。用户调过的 grace 更大时以用户值为准。
            if (authorCameraInCharge)
            {
                grace = Mathf.Max(grace, AuthorialMinGraceSeconds);
            }
            if (outOfViewSeconds < grace || cooldownSeconds > 0f)
            {
                return;
            }

            if (!PullToBall(camera, ball))
            {
                return;
            }

            outOfViewSeconds = 0f;
            cooldownSeconds = Mathf.Max(0.1f, settings.CameraKeepInViewCooldownSeconds);
            pulls++;
            if (Time.unscaledTime - lastNoteTime > 2f)
            {
                lastNoteTime = Time.unscaledTime;
                Main.LogDev("球出画面兜底：球不在镜头里，已把镜头拉回球（累计 " + pulls + " 次"
                    + (authorCameraInCharge ? "；演出谱，已按逐帧判据确认无人在管镜头" : "") + "）。");
            }
        }

        // 球：优先镜头的 furthestPlanet（游戏自己维护的「最靠前的那颗球」），没有就退回 controller.chosenPlanet。
        private static Transform FindBall(object camera)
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

            Component component = planet as Component;
            return component == null ? null : component.transform;
        }

        // 真正在渲染的那台相机：scrCamera.camobj（UpdateSize 就是改它的 orthographicSize）。
        private static bool TryGetView(object camera, out Transform view, out float orthoSize)
        {
            view = null;
            orthoSize = 0f;

            Camera camobj = camobjField != null ? camobjField.GetValue(camera) as Camera : null;
            if (camobj == null)
            {
                camobj = Camera.main;
            }

            if (camobj == null)
            {
                return false;
            }

            view = camobj.transform;
            orthoSize = camobj.orthographicSize;
            return view != null && orthoSize > 0f;
        }

        // 正交相机的可视范围：半高 = orthographicSize，半宽 = 半高 × 画面宽高比；
        // 镜头带 roll（运镜的 rotation）时，先把「球相对镜头」的偏移转到镜头坐标系再比。
        private static bool IsInView(Transform view, float orthoSize, Vector3 ballPosition, float margin)
        {
            float halfHeight = orthoSize;
            float aspect = (float)Mathf.Max(1, Screen.width) / Mathf.Max(1, Screen.height);
            float halfWidth = halfHeight * aspect;
            float safe = Mathf.Clamp(margin, 0.2f, 1f);

            Vector3 delta = ballPosition - view.position;
            float angle = -view.eulerAngles.z * Mathf.Deg2Rad;
            float cos = Mathf.Cos(angle);
            float sin = Mathf.Sin(angle);
            float localX = delta.x * cos - delta.y * sin;
            float localY = delta.x * sin + delta.y * cos;

            return Mathf.Abs(localX) <= halfWidth * safe && Mathf.Abs(localY) <= halfHeight * safe;
        }

        // 借游戏自己的跟球逻辑把镜头拉回球（平滑补间，不是瞬移）。
        private static bool PullToBall(object camera, Transform ball)
        {
            try
            {
                followModeField.SetValue(camera, true);
                if (updateFollowCamMethod != null)
                {
                    // 3.x：重算 furthestPlanet 并把 topos 指向它，由 LateUpdate 补间。
                    updateFollowCamMethod.Invoke(camera, new object[] { true });
                    return true;
                }

                // 2.9.8：没有 UpdateFollowCam，Refocus(Transform) 是同一套语义（frompos=pos, topos=球, timer=0）。
                if (refocusMethod != null && ball != null)
                {
                    refocusMethod.Invoke(camera, new object[] { ball });
                    return true;
                }

                return false;
            }
            catch (Exception ex)
            {
                Main.LogDev("球出画面兜底：拉回镜头失败（" + ex.Message + "）");
                return false;
            }
        }
    }
}
