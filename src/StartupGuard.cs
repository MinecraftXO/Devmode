using System;
using System.Globalization;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.91：修「官谱开局停在『预备』不动」（用户原话「开始直接卡折」）。
    //
    // 【现场】Player.log 抓到的硬证据（1-X 官谱原场景）：
    //   ChangeState: Start
    //   [devmode] 聚拢守护（准备）：起点 seqID=0（entryTime 0 s，全谱 168 格）
    //   屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start      ← 连打两次
    //   屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start
    // 帧号 1041 → 1497（那一帧 146 ms，约 66 秒）一直停在 Start，从没进 Countdown。
    //
    // 【机制】反编译坐实（Assembly-CSharp.decompiled.cs）：
    //   · States.Start → Countdown 的**唯一**入口是 OnMusicScheduled()（29038-29051，
    //     `States states = (gameworld && !forceNoCountdown) ? States.Countdown : States.PlayerControl`）。
    //   · 而 OnMusicScheduled 只由 StartMusicCo 末尾的 `onSongScheduled?.Invoke()`（26938）回调。
    //   · StartMusicCo 开头有一段协程等待（26872）：
    //         for (float timer = 0.1f; timer >= 0f; timer -= Time.deltaTime) { yield return 0; }
    //     **Time.timeScale == 0 时 Time.deltaTime 恒为 0 ⇒ 这个循环永不结束**
    //     ⇒ onSongScheduled 永不回调 ⇒ 状态机永远停在 Start，画面就是「预备」。
    //   · timeScale 全程序集只有三处写：paused 的 setter（30018 `paused ? 0f : 1f`）、
    //     Restart()（28526 `= 1f`）、Hitstop 的抖屏曲线（87826-87842）。Hitstop 的协程
    //     一旦被打断（对象销毁 / Enable=false / 场景切换），timeScale 会**永久停在 0**。
    //
    // 【修法】两层，都只在「非暂停状态下卡在 Start」时生效，正常流程零影响：
    //   1. timeScale == 0 且 paused == false ⇒ 判定为残留，恢复 1（Hitstop 正常时长 ≤0.3s，
    //      阈值取 6 秒，绝不会误伤真在抖屏的那一瞬）；
    //   2. 仍卡在 Start ⇒ 重调一次 scrConductor.StartMusic()。它的第一句就是
    //      `if (startMusicCoroutine != null) StopCoroutine(startMusicCoroutine)`（26856-26860），
    //      正好把死在死循环里的旧协程换掉 —— 幂等，且是这条卡死的对症解法。
    //
    // 每关只重试一次；重试后仍无效就打一行诊断，把那几个关键值（timeScale / paused /
    // song.isPlaying / clip.length）一次报全，便于下次直接定位。
    internal static class StartupGuard
    {
        // 判定为「卡住」的门槛：Hitstop 最长也就零点几秒，6 秒足够区分。
        private const float StartupStuckSeconds = 6f;
        // 检查间隔：state 内部是 stateMachine.GetState()，不必每帧问。
        private const float CheckIntervalSeconds = 0.25f;
        // public enum States { None, Start, Countdown, Checkpoint, PlayerControl, Fail, Fail2, Won }
        //   ⇒ Start == 1、Checkpoint == 3（27442 行）。
        private const int StatesStart = 1;
        // v2.50.92：Checkpoint 也是「等音乐排程」的同一类停摆 —— 用户报「转换 1-x 后开始就卡在这」
        // 的现场其实是 `ChangeState: Checkpoint`（音频 seek 越界导致），不是 Start。
        private const int StatesCheckpoint = 3;

        private static PropertyInfo controllerProperty;
        private static PropertyInfo stateProperty;
        private static PropertyInfo pausedProperty;
        private static PropertyInfo conductorProperty;
        private static FieldInfo songField;
        private static MethodInfo startMusicMethod;
        private static bool bindTried;
        private static bool bound;

        private static float nextCheckRealtime;
        private static float startEnteredRealtime;
        private static bool trackingStart;
        private static bool retriedThisLevel;
        private static bool loggedThisLevel;
        private static int stuckState = StatesStart;
        private static string lastSceneName;

        internal static void Tick()
        {
            try
            {
                if (!Main.Enabled)
                {
                    trackingStart = false;
                    return;
                }

                float now = Time.unscaledTime;
                if (now < nextCheckRealtime)
                {
                    return;
                }
                nextCheckRealtime = now + CheckIntervalSeconds;

                if (!EnsureBound())
                {
                    return;
                }

                // 换场景就把「本关额度」清掉 —— 否则上一局没走完就退出会把重试额度带走，
                // 下一局再卡住时就不重试了。
                string sceneName = SafeSceneName();
                if (!string.Equals(sceneName, lastSceneName, StringComparison.Ordinal))
                {
                    lastSceneName = sceneName;
                    ResetLevelState();
                }

                object controller = GetController();
                if (controller == null)
                {
                    // 切场景途中 controller 会短暂为空 —— 只停计时，不动本关额度。
                    trackingStart = false;
                    return;
                }

                int state = GetState(controller);
                if (state != StatesStart && state != StatesCheckpoint)
                {
                    // 进了 Countdown / PlayerControl / Won 任意一档就算「已经开了」：
                    // 计时与本关的重试/日志额度一起复位。
                    trackingStart = false;
                    retriedThisLevel = false;
                    loggedThisLevel = false;
                    return;
                }
                stuckState = state;

                if (GetPaused(controller))
                {
                    // 玩家自己按了暂停（timeScale 本来就是 0）—— 不归我们管；
                    // 也不能让计时跨过暂停期，否则一解除暂停就被判「卡住」。
                    trackingStart = false;
                    return;
                }

                if (!trackingStart)
                {
                    trackingStart = true;
                    startEnteredRealtime = now;
                    return;
                }

                float stuck = now - startEnteredRealtime;
                if (stuck < StartupStuckSeconds)
                {
                    return;
                }

                // —— 确实卡住了 ——
                bool timeScaleRecovered = false;
                if (Math.Abs(Time.timeScale) < 0.0001f)
                {
                    Time.timeScale = 1f;
                    timeScaleRecovered = true;
                }

                if (!loggedThisLevel)
                {
                    loggedThisLevel = true;
                    Main.LogDev("开局卡在「" + StateName(stuckState) + "」：已停留 "
                        + stuck.ToString("0.#", CultureInfo.InvariantCulture) + " 秒"
                        + "（scene=" + SafeSceneName()
                        + "，timeScale=" + Time.timeScale.ToString("0.###", CultureInfo.InvariantCulture)
                        + (timeScaleRecovered ? "，检测到残留的 0 已恢复为 1" : "，正常")
                        + "，paused=" + GetPaused(controller)
                        + "，" + DescribeSong() + "）。"
                        + (stuckState == StatesCheckpoint
                            ? " 依据：Checkpoint 同样在等 StartMusic 的排程回调；"
                              + "song.time 超过 clip 长度时会抛 An invalid seek position ⇒ 谱面比音频长。"
                            : " 依据：Start→Countdown 只由音乐排程回调 OnMusicScheduled 驱动。"));
                }

                if (!retriedThisLevel)
                {
                    retriedThisLevel = true;
                    if (RetryStartMusic())
                    {
                        Main.LogDev("开局卡住（" + StateName(stuckState) + "）：已重调一次 scrConductor.StartMusic()"
                            + "（它会先停掉卡死的旧协程再重新排程）。若这一帧之后进入倒计时，"
                            + "说明就是协程死在 Time.deltaTime == 0 的等待里。");
                    }
                }
            }
            catch (Exception error)
            {
                // 绝对不能让守卫本身把游戏搞崩 —— 出问题就静默停手。
                trackingStart = false;
                Main.LogDev("开局守卫跳过（不影响游戏）：" + error.Message);
            }
        }

        // 换关 / 重开时清掉「本关额度」。由 Main 在检测到场景变化时调用。
        internal static void ResetLevelState()
        {
            retriedThisLevel = false;
            loggedThisLevel = false;
            trackingStart = false;
        }

        private static bool EnsureBound()
        {
            if (bound)
            {
                return true;
            }
            if (bindTried)
            {
                return false;
            }
            bindTried = true;
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                Type controllerType = AccessTools.TypeByName("scrController");
                Type conductorType = AccessTools.TypeByName("scrConductor");
                if (adoBaseType == null || controllerType == null || conductorType == null)
                {
                    Main.LogDev("开局守卫未启用：找不到 ADOBase / scrController / scrConductor。");
                    return false;
                }

                controllerProperty = AccessTools.Property(adoBaseType, "controller");
                stateProperty = AccessTools.Property(controllerType, "state");
                pausedProperty = AccessTools.Property(controllerType, "paused");
                conductorProperty = AccessTools.Property(adoBaseType, "conductor");
                songField = AccessTools.Field(conductorType, "song");
                startMusicMethod = AccessTools.Method(conductorType, "StartMusic",
                    new[] { typeof(Action), typeof(Action) });
                if (controllerProperty == null || stateProperty == null || pausedProperty == null
                    || conductorProperty == null || songField == null || startMusicMethod == null)
                {
                    Main.LogDev("开局守卫未启用：反射绑定不全"
                        + "（controller/state/paused/conductor/song/StartMusic 有缺失）。");
                    return false;
                }

                bound = true;
                return true;
            }
            catch (Exception error)
            {
                Main.LogDev("开局守卫未启用：" + error.Message);
                return false;
            }
        }

        private static object GetController()
        {
            object value = controllerProperty.GetValue(null, null);
            if (value is UnityEngine.Object unityObject && unityObject == null)
            {
                return null;
            }
            return value;
        }

        private static int GetState(object controller)
        {
            try
            {
                object raw = stateProperty.GetValue(controller, null);
                return raw == null ? -1 : Convert.ToInt32(raw, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return -1;
            }
        }

        private static bool GetPaused(object controller)
        {
            try
            {
                object raw = pausedProperty.GetValue(controller, null);
                return raw != null && Convert.ToBoolean(raw, CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static object GetConductor()
        {
            object value = conductorProperty.GetValue(null, null);
            if (value is UnityEngine.Object unityObject && unityObject == null)
            {
                return null;
            }
            return value;
        }

        private static AudioSource GetSong()
        {
            object conductor = GetConductor();
            if (conductor == null)
            {
                return null;
            }
            try
            {
                return songField.GetValue(conductor) as AudioSource;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static string DescribeSong()
        {
            AudioSource song = GetSong();
            if (song == null)
            {
                return "song=取不到";
            }
            string clip = song.clip == null
                ? "null"
                : (song.clip.name + " / "
                    + song.clip.length.ToString("0.##", CultureInfo.InvariantCulture) + "s");
            return "song.isPlaying=" + song.isPlaying
                + "，clip=" + clip
                + "，song.time=" + song.time.ToString("0.###", CultureInfo.InvariantCulture) + "s";
        }

        private static bool RetryStartMusic()
        {
            try
            {
                object conductor = GetConductor();
                if (conductor == null)
                {
                    return false;
                }
                startMusicMethod.Invoke(conductor, new object[] { null, null });
                return true;
            }
            catch (Exception error)
            {
                Main.LogDev("开局守卫重调 StartMusic 失败：" + error.Message);
                return false;
            }
        }

        private static string StateName(int state)
        {
            switch (state)
            {
                case StatesStart: return "预备（Start）";
                case StatesCheckpoint: return "检查点（Checkpoint）";
                case 2: return "倒计时（Countdown）";
                default: return state.ToString(CultureInfo.InvariantCulture);
            }
        }

        private static string SafeSceneName()
        {
            try
            {
                return UnityEngine.SceneManagement.SceneManager.GetActiveScene().name ?? string.Empty;
            }
            catch (Exception)
            {
                return "?";
            }
        }
    }
}
