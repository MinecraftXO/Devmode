using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using UnityEngine;
using UnityEngine.LowLevel;

namespace ADOFAIMemorySwitches
{
    // v2.50.101：把「一帧 34 ms」拆成三段，让「谁在吃帧」变成可读的数字。
    //
    // 【为什么还要再拆】v2.50.100 的日志已经能给出两个数：帧时间中位 34 ms、本模组每帧 2.8 ms。
    // 但 34 − 2.8 = 31 ms 是一个黑箱：里面既有「别的模组的 Update/LateUpdate」，
    // 也有「渲染提交 + present 等待（含 GPU 阻塞、限帧等待）」。这两类东西的解法完全相反：
    //   · 前者要关掉/换掉那个模组；
    //   · 后者要动画质、分辨率、或者根本无解（显卡就是算不过来）。
    // 拿不出这个区分，就只能继续猜 —— 而帧率这件事已经猜了四版了。
    //
    // 【怎么拆】Unity 每帧的主循环（PlayerLoop）是公开结构，可以把自定义回调插进去：
    //   ① 插在 Update.ScriptRunBehaviourUpdate 之前   → 记 t1「所有脚本开始」
    //   ② 插在 PreLateUpdate.ScriptRunBehaviourLateUpdate 之后 → 记 t2「所有 LateUpdate 结束」
    //   ③ 插在 PostLateUpdate.PlayerSendFrameComplete 之后  → 记 t3「本帧 UI/音频/视频收尾结束」
    // 于是：
    //   脚本段 = t2 − t1      ← 所有模组与游戏本体的 Update/FixedUpdate/LateUpdate 合计
    //   收尾段 = t3 − t2      ← Canvas 重建、音频、视频解码这些每帧固定开销
    //   等待段 = 本帧 t1 − 上一帧 t3  ← present 阻塞 / 限帧等待（CPU 在等 GPU 或等下一帧）
    //   三段相加 ≈ 帧时间，剩下的是 OnGUI 之类不在这条链上的东西。
    //
    // 【判据】
    //   · 脚本段大 ⇒ 有人在脚本里干重活（本模组自己占多少上一行已经给了）；
    //   · 等待段大 ⇒ 不是 CPU 在算，是 CPU 在等 —— 上限由渲染决定；
    //   · 收尾段大 ⇒ UI Canvas 太肥（大厅那种上千个 Image 最典型）。
    //
    // 【风险控制】PlayerLoop 的子系统名随 Unity 版本变（本机 Unity 6000.3）。所以：
    // 找不到锚点就不注入、标记 Unavailable，面板照旧显示上一版那两行 —— 宁可少一个数字，
    // 也不能因为诊断把游戏弄崩。整个安装过程裹 try/catch，失败只写一行日志。
    internal static class FramePhaseProbe
    {
        // 自定义子系统类型。只为在 PlayerLoop 里有个身份，不会被 Unity 特殊对待。
        internal struct PhaseMarkScriptStart
        {
        }

        internal struct PhaseMarkLateEnd
        {
        }

        internal struct PhaseMarkFrameEnd
        {
        }

        private const float EmitSeconds = 1f;
        private const int MaxSamples = 240;

        private static bool installed;
        private static string installNote = "未安装";

        private static long tScriptStart;
        private static long tLateEnd;
        private static long tFrameEnd;
        private static bool hasScriptStart;
        private static bool hasLateEnd;
        private static bool hasFrameEnd;

        private static readonly double[] scriptSamples = new double[MaxSamples];
        private static readonly double[] tailSamples = new double[MaxSamples];
        private static readonly double[] waitSamples = new double[MaxSamples];
        private static int sampleIndex;
        private static int sampleCount;
        private static float nextEmitRealtime;

        internal static bool Available
        {
            get { return installed; }
        }

        internal static string InstallNote
        {
            get { return installNote; }
        }

        // 最近一次聚合出来的三段中位值（毫秒）。
        internal static float ScriptMs { get; private set; }
        internal static float TailMs { get; private set; }
        internal static float WaitMs { get; private set; }

        // 面板直接显示这一行（聚合时生成一次，OnGUI 里零分配）。
        internal static string PhaseLine { get; private set; }

        private static double MsPerTick
        {
            get { return 1000.0 / Stopwatch.Frequency; }
        }

        // 在 Main.Load 里调用一次。失败不影响任何既有功能。
        internal static void Install()
        {
            if (installed)
            {
                return;
            }

            try
            {
                PlayerLoopSystem loop = PlayerLoop.GetCurrentPlayerLoop();

                bool okScript = TryInsert(ref loop, "UnityEngine.PlayerLoop.Update+ScriptRunBehaviourUpdate",
                    typeof(PhaseMarkScriptStart), MarkScriptStart, InsertMode.Before);
                bool okLate = TryInsert(ref loop, "UnityEngine.PlayerLoop.PreLateUpdate+ScriptRunBehaviourLateUpdate",
                    typeof(PhaseMarkLateEnd), MarkLateEnd, InsertMode.After);
                bool okFrame = TryInsert(ref loop, "UnityEngine.PlayerLoop.PostLateUpdate+PlayerSendFrameComplete",
                    typeof(PhaseMarkFrameEnd), MarkFrameEnd, InsertMode.After);

                if (!okScript && !okLate && !okFrame)
                {
                    installNote = "三个锚点都没找到（Unity 版本差异）";
                    return;
                }

                PlayerLoop.SetPlayerLoop(loop);
                installed = true;
                installNote = "脚本段=" + (okScript ? "ok" : "缺")
                    + " 收尾段=" + (okLate ? "ok" : "缺")
                    + " 等待段=" + (okFrame ? "ok" : "缺");
                Main.LogDev("帧率分段：PlayerLoop 注入完成（" + installNote + "）");
            }
            catch (Exception exception)
            {
                installNote = "注入失败：" + exception.GetType().Name;
                Main.LogDev("帧率分段：PlayerLoop 注入失败（" + exception.GetType().Name + ": " + exception.Message
                    + "）—— 诊断退回上一版口径，游戏行为不变。");
            }
        }

        private enum InsertMode
        {
            Before,
            After
        }

        private static bool TryInsert(ref PlayerLoopSystem root, string anchorFullName, Type markType,
            PlayerLoopSystem.UpdateFunction callback, InsertMode mode)
        {
            PlayerLoopSystem system = new PlayerLoopSystem();
            system.type = markType;
            system.updateDelegate = callback;
            system.subSystemList = null;
            return InsertRecursive(ref root, anchorFullName, system, mode);
        }

        // PlayerLoopSystem 是结构体，但 subSystemList 是数组引用：用「构造新数组再赋回」
        // 的方式保证不踩到 Unity 自己那份原始数组。
        private static bool InsertRecursive(ref PlayerLoopSystem node, string anchorFullName,
            PlayerLoopSystem addition, InsertMode mode)
        {
            PlayerLoopSystem[] children = node.subSystemList;
            if (children == null || children.Length == 0)
            {
                return false;
            }

            for (int i = 0; i < children.Length; i++)
            {
                if (children[i].type != null && children[i].type.FullName == anchorFullName)
                {
                    List<PlayerLoopSystem> rebuilt = new List<PlayerLoopSystem>(children.Length + 1);
                    rebuilt.AddRange(children);
                    rebuilt.Insert(mode == InsertMode.Before ? i : i + 1, addition);
                    node.subSystemList = rebuilt.ToArray();
                    return true;
                }
            }

            for (int i = 0; i < children.Length; i++)
            {
                // 逐个子树替换：children 是本地副本，只把命中的那一支写回重建后的数组。
                PlayerLoopSystem child = children[i];
                if (InsertRecursive(ref child, anchorFullName, addition, mode))
                {
                    PlayerLoopSystem[] rebuilt = new PlayerLoopSystem[children.Length];
                    Array.Copy(children, rebuilt, children.Length);
                    rebuilt[i] = child;
                    node.subSystemList = rebuilt;
                    return true;
                }
            }

            return false;
        }

        // ---- 三个探针。必须是无参 void 方法：PlayerLoopSystem.UpdateFunction 的签名。----

        private static void MarkScriptStart()
        {
            long now = Stopwatch.GetTimestamp();
            if (hasFrameEnd)
            {
                // 上一帧收尾结束 → 这一帧脚本开始：CPU 在等 GPU / 等下一帧的时间。
                Push(waitSamples, (now - tFrameEnd) * MsPerTick);
            }
            tScriptStart = now;
            hasScriptStart = true;
        }

        private static void MarkLateEnd()
        {
            long now = Stopwatch.GetTimestamp();
            if (hasScriptStart)
            {
                Push(scriptSamples, (now - tScriptStart) * MsPerTick);
            }
            tLateEnd = now;
            hasLateEnd = true;
        }

        private static void MarkFrameEnd()
        {
            long now = Stopwatch.GetTimestamp();
            if (hasLateEnd)
            {
                Push(tailSamples, (now - tLateEnd) * MsPerTick);
            }
            tFrameEnd = now;
            hasFrameEnd = true;

            // 一帧三个样本都落在同一个槽位（wait 在帧首写、script 在中段、tail 在帧尾），
            // 到这里才算这一帧写完 —— 所以槽位推进放在帧尾。
            sampleIndex = (sampleIndex + 1) % MaxSamples;
            if (sampleCount < MaxSamples)
            {
                sampleCount++;
            }
        }

        private static void Push(double[] samples, double value)
        {
            if (value < 0.0 || value > 60000.0)
            {
                return;
            }
            samples[sampleIndex] = value;
        }

        // 由 FrameBudget 的 1 秒聚合调用：把这一秒的三个样本位定稿、算中位、生成面板那一行。
        internal static void Aggregate(float realtime)
        {
            if (!installed || realtime < nextEmitRealtime)
            {
                return;
            }
            nextEmitRealtime = realtime + EmitSeconds;

            // 样本不足时不发：槽位是复用的，没写过的槽位是 0，会把中位拉低成假象。
            if (sampleCount < 30)
            {
                return;
            }

            ScriptMs = Median(scriptSamples);
            TailMs = Median(tailSamples);
            WaitMs = Median(waitSamples);

            double total = ScriptMs + TailMs + WaitMs;
            PhaseLine = "分段：脚本 " + ScriptMs.ToString("0.0", CultureInfo.InvariantCulture)
                + " / 收尾 " + TailMs.ToString("0.0", CultureInfo.InvariantCulture)
                + " / 等待 " + WaitMs.ToString("0.0", CultureInfo.InvariantCulture)
                + " ms（三段合计 " + total.ToString("0.0", CultureInfo.InvariantCulture) + " ms）"
                + "｜" + Verdict();
        }

        private static string Verdict()
        {
            double total = ScriptMs + TailMs + WaitMs;
            if (total < 1.0)
            {
                return "样本不足";
            }
            if (WaitMs >= ScriptMs && WaitMs >= TailMs && WaitMs > total * 0.35)
            {
                return "CPU 在等 —— 上限由渲染/限帧决定";
            }
            if (ScriptMs >= total * 0.5)
            {
                return "脚本开销为主 —— 找那个模组";
            }
            if (TailMs >= total * 0.4)
            {
                return "UI 收尾为主 —— Canvas 太肥";
            }
            return "三段都不大 —— 分散开销";
        }

        private static float Median(double[] samples)
        {
            if (sampleCount <= 0)
            {
                return 0f;
            }
            double[] copy = new double[sampleCount];
            Array.Copy(samples, copy, sampleCount);
            // 样本很少时排序代价可忽略；OrderBy 不用（会分配委托）。
            Array.Sort(copy);
            return (float)copy[copy.Length / 2];
        }
    }
}
