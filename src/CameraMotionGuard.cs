using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.58：「作者运镜正在驱动镜头」的每帧判据。
    // 游戏运镜（MoveCamera 补间 / 缩放 / 跟球）动的是 **scrCamera 自身的 transform**（权威运镜位置，
    // LateUpdate 最后一句 SetPosition 把 camobj 摆过去），而模组三个镜头功能动的只是 camobj ——
    // 所以「scrCamera 的 base transform 或正交尺寸在帧间变化」= 游戏/作者正在驱动镜头，干净可分。
    //
    // 驱动期三个镜头功能一律让位：镜头被作者事件接管时，我们的任何叠加动作（平移/推/拉回）
    // 都是和作者运镜打架。自制谱实测（2026-10-01 视频 + Player.log）：编辑器试玩一次拉回兜底 20 次、
    // 视野夹紧比例 80%→35%→0%→45%→5%→30% 反复横跳、贴边缓和一步推 209.75 个世界单位 ——
    // 用户观感「视角有问题」。语义收口：镜头在被驱动（有人管）= 演出，不插手；
    // 镜头静止且球出画 = 没人管，兜底才动手（grace/cooldown 照旧）。
    internal static class CameraMotionGuard
    {
        // slot：0 = CameraKeepInView（scrCamera.Update Postfix）；1 = LateUpdate 组（跟镜头平移 / 贴边缓和）。
        // 两个 slot 的采样时刻不同（Update vs LateUpdate 之后），「上一帧位置」不能混用；
        // 同一 slot 每帧只采样一次（首个调用做比较，其余复用结果）。
        private static readonly object[] lastCamera = new object[2];
        private static readonly Vector3[] lastPos = new Vector3[2];
        private static readonly float[] lastOrtho = new float[2];
        private static readonly bool[] hasLast = new bool[2];
        private static readonly int[] lastFrame = { -1, -1 };
        private static readonly bool[] frameResult = new bool[2];

        internal static void Reset()
        {
            for (int i = 0; i < 2; i++)
            {
                lastCamera[i] = null;
                hasLast[i] = false;
                lastFrame[i] = -1;
                frameResult[i] = false;
            }
        }

        internal static bool IsAuthorDriving(object camera, Transform camobjTransform, float orthoSize, int slot)
        {
            if (camera == null || camobjTransform == null)
            {
                return false;
            }

            if (lastFrame[slot] == Time.frameCount)
            {
                return frameResult[slot];
            }

            lastFrame[slot] = Time.frameCount;
            bool driving = false;
            Component cameraComponent = camera as Component;
            Transform baseTransform = cameraComponent != null ? cameraComponent.transform : null;
            if (baseTransform != null)
            {
                if (hasLast[slot] && ReferenceEquals(camera, lastCamera[slot]))
                {
                    Vector3 pos = baseTransform.position;
                    driving = (pos - lastPos[slot]).sqrMagnitude > 0.0004f      // 每帧 > 0.02 单位（60fps ≈ 1.2 单位/秒）
                        || Mathf.Abs(orthoSize - lastOrtho[slot]) > 0.05f;      // 缩放补间中（MoveCamera 的 zoom）
                }

                lastPos[slot] = baseTransform.position;
                lastOrtho[slot] = orthoSize;
                lastCamera[slot] = camera;
                hasLast[slot] = true;
            }

            frameResult[slot] = driving;
            return driving;
        }
    }
}
