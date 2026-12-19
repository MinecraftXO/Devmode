using System;
using System.Globalization;
using System.Text;
using UnityEngine;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;

namespace ADOFAIMemorySwitches
{
    // v2.50.96：帧率诊断（用户原话：「帧率还是低」）。
    //
    // 【为什么要有这个模块】帧率这件事前三版都在「改猜」：
    //   v2.50.88 每帧强写 targetFrameRate、v2.50.89 改成接管 + 让位（判断错了）、
    //   v2.50.92 取消让位。每次都没有「帧时间到底花在哪」的数据，只能靠推理。
    //   这次 Player.log 里终于有第三方探针（LevelLibrary）的实测，一眼就分得清：
    //     帧率：已接管 targetFrameRate=1000 / VSync=0（接管前 10000 / 1）   ← 锁早就解开了
    //     【首帧性能】帧间隔 27~43ms  Tick内: ·默认头像动效=13~19ms         ← 主线程被脚本吃掉
    //   即「帧率低」根本不是这里锁住，而是**每帧主线程已经用掉 17ms 上下**。
    //   所以本模块只做三件事，不改任何游戏行为：
    //     1) 帧时间分布（中位 / p95 / 最大 / 折算 fps），滑动窗口 240 帧，每 1 秒聚合一次；
    //     2) **本模组自己**每帧的耗时（Stopwatch 卡在 OnUpdate 首尾）—— 用来证明「不是我们拖的」；
    //     3) 手动快照：场景里各类渲染对象的数量（活跃 / 总数）、画质设置、分辨率。
    //   第 2 项是重点：没有它，「低帧率」永远会被怀疑到本模组头上。
    //
    // 【为什么用 Stopwatch 而不是 Time.deltaTime 分段】
    //   UMM 的 OnUpdate 只是主线程里的一小段，拿不到别人（其它模组 / 游戏本体 / 渲染）的耗时。
    //   能测准的只有「我们这一段」；剩下的用「帧时间 − 我们」表达，并明确写成「其余」。
    internal static class FrameBudget
    {
        private const int WindowFrames = 240;
        private const float AggregateSeconds = 1f;
        // 低帧率日志的限流：同一份诊断 30 秒最多一条，免得刷爆 Player.log 反而更卡。
        private const float SlowReportSeconds = 30f;
        private const float SlowFrameMs = 16.7f;   // ≈ 60 fps

        private static readonly float[] frameMs = new float[WindowFrames];
        private static readonly float[] sortBuffer = new float[WindowFrames];
        private static int writeIndex;
        private static int filled;

        private static long modTickStart;
        private static bool modTickActive;
        private static double modTickAccumMs;
        private static int modTickFrames;

        private static float nextAggregateRealtime;
        private static float nextSlowReportRealtime;

        internal static float MedianFrameMs { get; private set; }
        internal static float P95FrameMs { get; private set; }
        internal static float MaxFrameMs { get; private set; }
        internal static float Fps { get; private set; }
        internal static float ModTickAverageMs { get; private set; }
        internal static int SampleFrames { get; private set; }
        internal static bool HasData { get; private set; }
        // 面板直接显示这两行（聚合时生成一次，OnGUI 里零分配）。
        internal static string DisplayLine { get; private set; }
        internal static string VerdictLine { get; private set; }
        internal static string LastSnapshot { get; private set; }

        // v2.50.101：脚本段 / 收尾段 / 等待段。空字符串表示探针没装上。
        internal static string PhaseLine { get; private set; }

        // v2.50.100：按场景各记一份。「游玩几百帧、大厅三十帧」在同一台机器上完全正常，
        // 混成一个数字就永远说不清是哪一类场景慢 —— 用户口径「原本我帧率有几百的」，
        // 要回答它就必须先分清「哪个场景」。
        private static readonly System.Collections.Generic.List<string> sceneOrder =
            new System.Collections.Generic.List<string>(8);
        private static readonly System.Collections.Generic.Dictionary<string, float> sceneFps =
            new System.Collections.Generic.Dictionary<string, float>(8);
        private static string sceneTable;

        internal static string SceneTableLine
        {
            get { return sceneTable; }
        }

        // OnUpdate 的第一句。放在 Enabled 判断之前 —— TickUntangleJob 也是本模组的开销。
        internal static void BeginModTick()
        {
            modTickStart = System.Diagnostics.Stopwatch.GetTimestamp();
            modTickActive = true;
        }

        // OnUpdate 的最后一句：结算本帧本模组耗时，并把这一帧的帧时间推进滑窗。
        internal static void EndModTick()
        {
            if (modTickActive)
            {
                modTickActive = false;
                long now = System.Diagnostics.Stopwatch.GetTimestamp();
                modTickAccumMs += (now - modTickStart) * 1000.0 / System.Diagnostics.Stopwatch.Frequency;
                modTickFrames++;
            }

            // unscaledDeltaTime：暂停 / 倍速都不影响这一项的物理含义（就是墙钟每帧间隔）。
            float dt = Time.unscaledDeltaTime;
            frameMs[writeIndex] = dt * 1000f;
            writeIndex = (writeIndex + 1) % WindowFrames;
            if (filled < WindowFrames)
            {
                filled++;
            }
            SampleFrames = filled;

            float realtime = Time.realtimeSinceStartup;
            if (realtime < nextAggregateRealtime)
            {
                return;
            }
            nextAggregateRealtime = realtime + AggregateSeconds;
            Aggregate(realtime);
        }

        private static void Aggregate(float realtime)
        {
            if (filled <= 0)
            {
                return;
            }

            Array.Copy(frameMs, sortBuffer, filled);
            Array.Sort(sortBuffer, 0, filled);

            MedianFrameMs = sortBuffer[filled / 2];
            P95FrameMs = sortBuffer[Math.Min(filled - 1, (int)(filled * 0.95f))];
            MaxFrameMs = sortBuffer[filled - 1];
            Fps = MedianFrameMs > 0.0001f ? 1000f / MedianFrameMs : 0f;

            if (modTickFrames > 0)
            {
                ModTickAverageMs = (float)(modTickAccumMs / modTickFrames);
            }
            modTickAccumMs = 0.0;
            modTickFrames = 0;
            HasData = true;
            NoteScene(CurrentSceneName(), Fps);
            // v2.50.101：三段时间探针自己节流（1 秒），这里喊一声就够。
            FramePhaseProbe.Aggregate(realtime);
            PhaseLine = FramePhaseProbe.Available ? (FramePhaseProbe.PhaseLine ?? string.Empty) : string.Empty;

            float share = MedianFrameMs > 0.0001f ? ModTickAverageMs / MedianFrameMs * 100f : 0f;
            DisplayLine = "实测 " + Fps.ToString("0.0", CultureInfo.InvariantCulture) + " fps"
                + "（帧时间 中位 " + MedianFrameMs.ToString("0.0", CultureInfo.InvariantCulture)
                + " / p95 " + P95FrameMs.ToString("0.0", CultureInfo.InvariantCulture) + " ms）";

            if (ModTickAverageMs < 0.5f)
            {
                VerdictLine = "本模组每帧 " + ModTickAverageMs.ToString("0.00", CultureInfo.InvariantCulture)
                    + " ms（" + share.ToString("0.0", CultureInfo.InvariantCulture) + "%）⇒ 视帧瓶颈不在本模组";
            }
            else if (share < 10f)
            {
                VerdictLine = "本模组每帧 " + ModTickAverageMs.ToString("0.00", CultureInfo.InvariantCulture)
                    + " ms（" + share.ToString("0.0", CultureInfo.InvariantCulture) + "%）⇒ 本模组只占一小块";
            }
            else
            {
                VerdictLine = "本模组每帧 " + ModTickAverageMs.ToString("0.00", CultureInfo.InvariantCulture)
                    + " ms（" + share.ToString("0.0", CultureInfo.InvariantCulture) + "%）⇒ 本模组是主要开销，请把这个数字发我";
            }

            if (MedianFrameMs > SlowFrameMs && realtime >= nextSlowReportRealtime)
            {
                nextSlowReportRealtime = realtime + SlowReportSeconds;
                Main.LogDev("性能：帧率偏低 —— " + DisplayLine
                    + "，最大 " + MaxFrameMs.ToString("0.0", CultureInfo.InvariantCulture) + " ms；"
                    + VerdictLine
                    + "｜VSync=" + QualitySettings.vSyncCount.ToString(CultureInfo.InvariantCulture)
                    + " targetFrameRate=" + Application.targetFrameRate.ToString(CultureInfo.InvariantCulture)
                    + "｜场景=" + CurrentSceneName()
                    + "｜" + (sceneTable ?? "")
                    + (string.IsNullOrEmpty(PhaseLine) ? "" : "｜" + PhaseLine)
                    + "（想看「谁在吃帧」请到面板点「抓一份性能快照」）");
            }
        }

        // 每个场景只留最近一次读数的中位帧时间折算值。最多记 8 个场景，
        // 按「先到的排前面」稳定输出，免得面板上的顺序每秒跳一次。
        private static void NoteScene(string scene, float fps)
        {
            if (string.IsNullOrEmpty(scene))
            {
                scene = "?";
            }

            if (!sceneFps.ContainsKey(scene))
            {
                if (sceneOrder.Count >= 8)
                {
                    string drop = sceneOrder[0];
                    sceneOrder.RemoveAt(0);
                    sceneFps.Remove(drop);
                }
                sceneOrder.Add(scene);
            }
            sceneFps[scene] = fps;

            StringBuilder builder = new StringBuilder(192);
            builder.Append("按场景（本会话）：");
            for (int i = 0; i < sceneOrder.Count; i++)
            {
                if (i > 0)
                {
                    builder.Append("｜");
                }
                builder.Append(sceneOrder[i]).Append(' ')
                    .Append(sceneFps[sceneOrder[i]].ToString("0.0", CultureInfo.InvariantCulture)).Append(" fps");
            }
            sceneTable = builder.ToString();
        }

        // 只在面板按钮按下时调用：一次性的对象普查（FindObjectsOfType 会遍历整个场景，
        // 750 个装饰的谱面上约几十毫秒，所以绝不放进每帧路径）。
        internal static string CaptureSnapshot()
        {
            StringBuilder sb = new StringBuilder(768);
            sb.Append("性能快照｜").Append(DateTime.Now.ToString("HH:mm:ss", CultureInfo.InvariantCulture));
            sb.Append("｜场景=").Append(CurrentSceneName());
            if (!string.IsNullOrEmpty(sceneTable))
            {
                sb.Append("｜").Append(sceneTable);
            }
            sb.Append("｜").Append(DisplayLine ?? "（还没采样）");
            sb.Append("｜").Append(VerdictLine ?? string.Empty);
            if (!string.IsNullOrEmpty(PhaseLine))
            {
                sb.Append("｜").Append(PhaseLine);
            }
            else if (!FramePhaseProbe.Available)
            {
                sb.Append("｜分段探针=").Append(FramePhaseProbe.InstallNote ?? "未安装");
            }

            sb.Append("｜画面=").Append(Screen.width.ToString(CultureInfo.InvariantCulture))
                .Append("x").Append(Screen.height.ToString(CultureInfo.InvariantCulture))
                .Append(" ").Append(Screen.fullScreenMode.ToString())
                .Append("｜VSync=").Append(QualitySettings.vSyncCount.ToString(CultureInfo.InvariantCulture))
                .Append(" target=").Append(Application.targetFrameRate.ToString(CultureInfo.InvariantCulture))
                .Append(" AA=").Append(QualitySettings.antiAliasing.ToString(CultureInfo.InvariantCulture))
                .Append(" 各向异性=").Append(QualitySettings.anisotropicFiltering.ToString())
                .Append(" lodBias=").Append(QualitySettings.lodBias.ToString("0.00", CultureInfo.InvariantCulture))
                .Append(" 阴影距离=").Append(QualitySettings.shadowDistance.ToString("0", CultureInfo.InvariantCulture))
                .Append(" 实时反射=").Append(QualitySettings.realtimeReflectionProbes.ToString());

            // 只列本工程引用得到的类型：ParticleSystem 在 UnityEngine.ParticleSystemModule、
            // Animator 在 UnityEngine.AnimationModule，这两个程序集没被 csproj 引用（CS0246），
            // 所以这里数不到它们 —— 少了这几个类型不影响判断「是不是几千个 Sprite 在画」。
            sb.Append("｜渲染对象：").Append(Describe("SpriteRenderer", typeof(SpriteRenderer)));
            sb.Append("，").Append(Describe("MeshRenderer", typeof(MeshRenderer)));
            sb.Append("，").Append(Describe("Canvas", typeof(Canvas)));
            sb.Append("，").Append(Describe("Light", typeof(Light)));
            sb.Append("，").Append(Describe("Camera", typeof(Camera)));

            LastSnapshot = sb.ToString();
            Main.LogDev(LastSnapshot);
            return LastSnapshot;
        }

        // 「活跃 N / 总数 M」—— 活跃数才是真正参与绘制的量。
        private static string Describe(string label, Type type)
        {
            int total;
            int active;
            Count(type, out total, out active);
            return label + " " + active.ToString(CultureInfo.InvariantCulture)
                + "/" + total.ToString(CultureInfo.InvariantCulture);
        }

        private static void Count(Type type, out int total, out int active)
        {
            total = 0;
            active = 0;
            try
            {
                Object[] found = Object.FindObjectsOfType(type);
                if (found == null)
                {
                    return;
                }
                total = found.Length;
                for (int i = 0; i < found.Length; i++)
                {
                    Component component = found[i] as Component;
                    if (component == null || !component.gameObject.activeInHierarchy)
                    {
                        continue;
                    }
                    Renderer renderer = component as Renderer;
                    if (renderer != null)
                    {
                        if (renderer.enabled)
                        {
                            active++;
                        }
                        continue;
                    }
                    Behaviour behaviour = component as Behaviour;
                    if (behaviour != null)
                    {
                        if (behaviour.enabled)
                        {
                            active++;
                        }
                        continue;
                    }
                    active++;
                }
            }
            catch (Exception)
            {
                // 诊断永远不能影响游戏：数不出来就报 0。
            }
        }

        private static string CurrentSceneName()
        {
            try
            {
                return SceneManager.GetActiveScene().name ?? "?";
            }
            catch (Exception)
            {
                return "?";
            }
        }
    }
}
