using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.100：删了一版又请回来 —— 这次的理由有日志原文，不再是推理。
    //
    //   v2.50.99 删它的依据是「面板显示 targetFrameRate=1000 / VSync=0，而开关是关的 ⇒ 空操作」。
    //   错在把**本模组自己刚写进去的值**当成了游戏本体的默认值。v2.50.98 的日志里有一行铁证：
    //     帧率：已接管 targetFrameRate=1000 / VSync=0（接管前 10000 / 1）
    //   括号里才是本体原值：**VSync=1** —— 帧率被压在显示器刷新率上（60Hz 屏 = 60 封顶，
    //   掉一帧就 30）。删掉接管以后，日志里每一行都变回 `VSync=1 targetFrameRate=10000`。
    //   所以这一块不是空操作，它是「能不能跑出几百帧」的总闸，必须留着。
    //
    //   教训：诊断行里的数字，先问一句「这是别人给的值，还是我自己刚写的？」——
    //   自己写的值永远自证清白，拿它当外部事实必然得出反向结论。
    //
    // v2.50.92：从「接管 + 让位」改成「持续接管 + 外力诊断」。
    //
    // 演进史（三版，别再来回翻）：
    //   · v2.50.88 及之前：每帧无条件写 targetFrameRate / vSyncCount。
    //     用户报「锁帧失效了」—— 他用**游戏设置**锁 60，被我们每帧顶回 1000。
    //   · v2.50.89：改成「只在 dirty 时写 + 连续 3 帧被改回去就**永久让位**」。
    //     这一版的副作用是：只要有别的模组（铌 / Iridium / EditorTweaks）也在写，
    //     我们就让位、再也不接管 ⇒ 用户自己要的 1000 fps 反而失效。
    //     用户报「帧率还是很低，我明明都可以很高的」。
    //   · v2.50.92（本版）：**不再让位**。面板里的 EnableFrameRateOverride / TargetFrameRate /
    //     DisableVSync 就是权威意图，本模组负责让它真的生效；想锁低帧率就把目标值写低，
    //     不要靠「让位」来表达。同时补一条诊断，把「谁在抢」变成日志里看得见的事实。
    //
    // 为什么对撞不抖：
    //   · Application.targetFrameRate 是纯 int 赋值，每帧写回没有分配、没有重建，代价可忽略；
    //   · QualitySettings.vSyncCount 改变会触发 swapchain 重建 ⇒ 这一项加 0.5 秒冷却，
    //     避免和外部每帧对撞把帧节奏拖坏。
    internal sealed class FrameRateOverride
    {
        // vSyncCount 的写入冷却：外部每帧改写时也不至于每帧重建交换链。
        private const float VsyncWriteCooldownSeconds = 0.5f;

        private bool captured;
        private int originalVsync;
        private int originalTarget;

        // 我们写过什么、想要什么：用来判断「值变了」到底是自己写的、别人写的、还是用户改了设置。
        private int writtenTarget = int.MinValue;
        private int writtenVsync = int.MinValue;
        private int desiredTarget = int.MinValue;
        private int desiredVsync = int.MinValue;

        private int appliedTarget = int.MinValue;
        private int appliedVsync = int.MinValue;
        private float nextVsyncWriteRealtime;
        private bool contestedLogged;
        private bool announcedTakeover;

        // 「有其它写入者在抢」—— 面板用它来给用户一句解释（不再影响是否生效）。
        internal bool Contested
        {
            get { return contestedLogged; }
        }

        // 兼容旧调用点（v2.50.89 的面板文案用过 Yielded）。本版不再让位，恒为 false。
        internal bool Yielded
        {
            get { return false; }
        }

        internal void Update(Settings settings)
        {
            if (settings == null || !settings.EnableFrameRateOverride)
            {
                Restore();
                return;
            }

            if (!captured)
            {
                captured = true;
                originalVsync = QualitySettings.vSyncCount;
                originalTarget = Application.targetFrameRate;
            }

            int target = settings.TargetFrameRate <= 0 ? 1000 : settings.TargetFrameRate;
            int vsync = settings.DisableVSync ? 0 : originalVsync;
            if (target != desiredTarget || vsync != desiredVsync)
            {
                // 用户改了本面板的设置 ⇒ 重置诊断状态，重新按新目标接管。
                desiredTarget = target;
                desiredVsync = vsync;
                contestedLogged = false;
                announcedTakeover = false;
                nextVsyncWriteRealtime = 0f;
            }

            bool targetDirty = Application.targetFrameRate != desiredTarget;
            bool vsyncDirty = QualitySettings.vSyncCount != desiredVsync;

            if (!announcedTakeover && (targetDirty || vsyncDirty))
            {
                announcedTakeover = true;
                Main.LogDev("帧率：已接管 targetFrameRate=" + desiredTarget + " / VSync=" + desiredVsync
                    + "（接管前 " + originalTarget + " / " + originalVsync
                    + "）；实际帧率做不到时先看渲染耗时，不是这里锁住了。");
            }

            if (!targetDirty && !vsyncDirty)
            {
                // 值已经是我们想要的 —— 零开销返回。
                appliedTarget = Application.targetFrameRate;
                appliedVsync = QualitySettings.vSyncCount;
                return;
            }

            // 值不是我们想要的，但我们上一帧明明写过 ⇒ 有别的写入者在抢。记一次（只记一次）。
            if (!contestedLogged
                && writtenTarget != int.MinValue
                && (Application.targetFrameRate != writtenTarget || QualitySettings.vSyncCount != writtenVsync))
            {
                contestedLogged = true;
                Main.LogDev("帧率：检测到其它模组/游戏本体也在写帧率（当前 " + Application.targetFrameRate
                    + " fps / VSync " + QualitySettings.vSyncCount + "，本模组目标 " + desiredTarget + " / "
                    + desiredVsync + "）。本模组会持续保持目标值；若想让对方作数，请把「目标帧率」改成对方的值。");
            }

            // targetFrameRate 便宜，直接写。
            if (targetDirty)
            {
                Application.targetFrameRate = desiredTarget;
            }

            // vSyncCount 会重建交换链 ⇒ 带冷却，且只在真的需要时写。
            if (vsyncDirty && Time.realtimeSinceStartup >= nextVsyncWriteRealtime)
            {
                QualitySettings.vSyncCount = desiredVsync;
                nextVsyncWriteRealtime = Time.realtimeSinceStartup + VsyncWriteCooldownSeconds;
            }

            writtenTarget = desiredTarget;
            writtenVsync = desiredVsync;

            if (appliedTarget != Application.targetFrameRate
                || appliedVsync != QualitySettings.vSyncCount)
            {
                appliedTarget = Application.targetFrameRate;
                appliedVsync = QualitySettings.vSyncCount;
            }
        }

        internal void Restore()
        {
            if (!captured)
                return;

            // 只有「当前值仍是我们写的那一份」才还原：被别人接管过就交给别人，不要反手改坏。
            bool owned = Application.targetFrameRate == writtenTarget
                && QualitySettings.vSyncCount == writtenVsync;

            captured = false;
            desiredTarget = int.MinValue;
            desiredVsync = int.MinValue;
            writtenTarget = int.MinValue;
            writtenVsync = int.MinValue;
            appliedTarget = int.MinValue;
            appliedVsync = int.MinValue;
            contestedLogged = false;
            announcedTakeover = false;
            nextVsyncWriteRealtime = 0f;

            if (!owned)
                return;

            QualitySettings.vSyncCount = originalVsync;
            Application.targetFrameRate = originalTarget;
        }
    }
}
