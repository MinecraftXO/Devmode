using System;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.94：官谱提取后「再开一遍」（用户原话「打开官谱编辑时直接把谱子用关卡编辑器打开，再开一遍，
    // 开的方式跟转3球一样」）。
    //
    // 【为什么需要第二次打开】
    //   提取入口在**官谱场景**（`1-X` 这类独立场景）里，只能走 ADOBase.GoToLevelEditor()：
    //   它是「切场景」，把谱面路径塞进 `scnEditor.levelToOpenOnLoad` 再 LoadScene("scnEditor")。
    //   编辑器 Start() 里的顺序是（反编译 39819-39830）：
    //       if (!string.IsNullOrEmpty(levelToOpenOnLoad)) { StartCoroutine(OpenLevelCo(...)); levelToOpenOnLoad = null; }
    //       if (fromScnGame) { SwitchToEditMode(clsToEditor: true); SceneManager.SetActiveScene("scnEditor"); }
    //   `OpenLevelCo` 第一步就 `yield return null`（43278 起），而 `SwitchToEditMode` 紧随其后**同步执行**
    //   —— 于是它跑在「谱面还没读进来」的那一刻，用的是上一个场景留下的 floors / levelData / 选中格。
    //   结果是：首次进编辑器看着是进去了，可编辑态（选中格、镜头、面板状态、未保存标记）是按旧数据定的，
    //   这就是玩家看到的「得再手动开一遍才对」。
    //
    // 【转 3 球为什么没这问题】
    //   换算本来就在编辑器里发起，走 Main.OpenLevelViaEditor 的第一条分支：
    //   `scnEditor.OpenLevel(path)`（43264 起）→ PauseIfUnpaused → OpenLevelCo(path) →
    //   LoadLevel → RemakePath → SelectFirstFloor → UpdateSongAndLevelSettings → ReloadAssets。
    //   全程在已初始化的编辑器里做，`fromScnGame` 分支不会重跑，所以一次就干净。
    //
    // 【本版做法】不改变第一次打开（切场景那条路是唯一能从官谱场景出去的），只是**等它读完**，
    //   再用与换算完全相同的那一次调用（scnEditor.OpenLevel）把谱面开第二遍。判据全走运行时状态：
    //     · 场景已是 scnEditor（GameBindings.IsLevelEditor）
    //     · 编辑器当前谱面路径 == 我们刚写出去的那份（ScnEditor.customLevel.levelPath）
    //     · 不在读盘（**scnEditor.isLoading**，v2.50.95 修正：以前误读 scnGame.isLoading，
    //       那个字段在编辑器里恒为 true，导致这一步永远等不到、120 秒后超时放弃）
    //     · 稳定 SettleSeconds 之后再动手（避开「路径先赋、读盘还没开始」的那一小段）
    //     · 编辑器里已有未保存改动就不动手（那把人的编辑扔掉比少开一遍严重得多）
    //   超时（GiveUpSeconds）就放弃并写一行日志，绝不让这个补开卡在半路。
    internal static class EditorReopenAfterExtract
    {
        // 首次加载完成后再等这么久才重开：路径字段在读盘**之前**就被赋值，不能拿它当「读完了」。
        private const float SettleSeconds = 0.75f;
        // 等首次打开的总时限。真加载失败时 OpenLevelCo 会弹窗并 isLoading=false，
        // 那种情况下我们也照样重开一次（等于让人按一次「打开」），所以时限给得宽。
        private const float GiveUpSeconds = 120f;
        // 读盘标志一直挂着（协程被打断、卡在 isLoading=true 再也回不来）时的硬兜底：
        // 路径已经对上、人一直在编辑器里，却连续这么久仍报「在读盘」⇒ 不再等，直接重开一次。
        private const float StuckLoadingSeconds = 18f;
        private const float CheckIntervalSeconds = 0.25f;

        private static string pendingPath;
        private static float queuedRealtime;
        private static float matchedSince = -1f;
        private static float nextCheckRealtime;
        // v2.50.95：卡在哪一道判据上。只在「判据变了」时写一行日志 —— 一次提取最多三四行，
        // 但下次再出问题，日志自己就会说清是哪道门没过（v2.50.94 就是因为静默 return 而无从查起）。
        private static string lastGate;
        private static float loadingSince = -1f;

        internal static bool IsPending
        {
            get { return !string.IsNullOrEmpty(pendingPath); }
        }

        internal static void Queue(string levelPath)
        {
            if (string.IsNullOrEmpty(levelPath))
            {
                return;
            }

            pendingPath = levelPath;
            queuedRealtime = Time.unscaledTime;
            matchedSince = -1f;
            loadingSince = -1f;
            lastGate = null;
            nextCheckRealtime = 0f;
            Main.LogDev("官谱提取：已交给关卡编辑器打开。等它把谱面读完后再用 scnEditor.OpenLevel 开第二遍"
                + "（与换算成 3 球后打开走的是同一个调用）：" + levelPath);
        }

        internal static void Cancel()
        {
            pendingPath = null;
            matchedSince = -1f;
            loadingSince = -1f;
            lastGate = null;
        }

        // 判据卡住时只写「这一道门」一次：一次提取最多三四行，足够下次定位。
        private static void Gate(string reason, float now, bool resetMatch)
        {
            if (resetMatch)
            {
                matchedSince = -1f;
                loadingSince = -1f;
            }

            if (string.Equals(lastGate, reason, StringComparison.Ordinal))
            {
                return;
            }

            lastGate = reason;
            Main.LogDev("官谱提取：等「再开一遍」中 —— " + reason
                + "（已等 " + (now - queuedRealtime).ToString("0.0", CultureInfo.InvariantCulture) + " 秒）：" + pendingPath);
        }

        internal static void Tick()
        {
            if (string.IsNullOrEmpty(pendingPath))
            {
                return;
            }

            try
            {
                float now = Time.unscaledTime;
                if (now < nextCheckRealtime)
                {
                    return;
                }
                nextCheckRealtime = now + CheckIntervalSeconds;

                if (now - queuedRealtime > GiveUpSeconds)
                {
                    Main.LogDev("官谱提取：等了 "
                        + (now - queuedRealtime).ToString("0", CultureInfo.InvariantCulture)
                        + " 秒仍没等到编辑器把谱面读完，跳过「再开一遍」（谱面本身已提取完成）；"
                        + "最后卡在：" + (string.IsNullOrEmpty(lastGate) ? "（没有记录）" : lastGate)
                        + "：" + pendingPath);
                    Cancel();
                    return;
                }

                // 还在切场景 / 已经离开编辑器 —— 继续等。
                if (!GameBindings.IsLevelEditor())
                {
                    Gate("还没进到关卡编辑器场景", now, true);
                    return;
                }

                if (!GameBindings.HasEditorCustomLevel())
                {
                    Gate("编辑器里还没有当前关卡对象", now, true);
                    return;
                }

                string livePath = GameBindings.GetEditorLiveLevelPath();
                if (string.IsNullOrEmpty(livePath) || !SamePath(livePath, pendingPath))
                {
                    Gate("编辑器里当前谱面还不是刚导出的那份（现在是：" + (livePath ?? "空") + "）", now, true);
                    return;
                }

                if (GameBindings.GetEditorLiveLevelData() == null)
                {
                    Gate("编辑器还没建出关卡数据对象", now, true);
                    return;
                }

                bool loading = GameBindings.IsEditorLoading();
                if (loading)
                {
                    if (loadingSince < 0f)
                    {
                        loadingSince = now;
                    }

                    // 硬兜底：一直挂着「在读盘」超过 StuckLoadingSeconds ⇒ 当它卡死了，直接重开。
                    if (now - loadingSince < StuckLoadingSeconds)
                    {
                        Gate("编辑器报「正在读盘」", now, false);
                        return;
                    }

                    Main.LogDev("官谱提取：编辑器报「正在读盘」已超过 "
                        + StuckLoadingSeconds.ToString("0", CultureInfo.InvariantCulture)
                        + " 秒，不再等，直接重开一遍：" + pendingPath);
                }

                loadingSince = -1f;
                lastGate = null;

                if (matchedSince < 0f)
                {
                    matchedSince = now;
                    return;
                }

                if (now - matchedSince < SettleSeconds)
                {
                    return;
                }

                if (GameBindings.IsEditorDirty())
                {
                    Main.LogDev("官谱提取：编辑器里已经有未保存的改动，跳过「再开一遍」"
                        + "（重开会把改动丢掉）：" + pendingPath);
                    Cancel();
                    return;
                }

                string path = pendingPath;
                float waited = now - queuedRealtime;
                Cancel();
                if (GameBindings.OpenLevelInEditor(path))
                {
                    Main.LogDev("官谱提取：已在关卡编辑器里把这张谱再开了一遍（等了 "
                        + waited.ToString("0.0", CultureInfo.InvariantCulture)
                        + " 秒；scnEditor.OpenLevel，和换算成 3 球后打开是同一条路）：" + path);
                }
                else
                {
                    Main.LogDev("官谱提取：想再开一遍时编辑器入口不可用，已跳过（谱面已提取，可在编辑器里手动打开）：" + path);
                }
            }
            catch (Exception error)
            {
                Cancel();
                Main.LogDev("官谱提取：「再开一遍」跳过（不影响已提取的谱面）：" + error.Message);
            }
        }

        // 路径比较：两边都尽量转成绝对路径再按不区分大小写比（Windows 下大小写/短路径都可能不同）。
        private static bool SamePath(string a, string b)
        {
            if (string.Equals(a, b, StringComparison.OrdinalIgnoreCase))
            {
                return true;
            }

            try
            {
                return string.Equals(
                    Path.GetFullPath(a).TrimEnd('\\', '/'),
                    Path.GetFullPath(b).TrimEnd('\\', '/'),
                    StringComparison.OrdinalIgnoreCase);
            }
            catch (Exception)
            {
                return false;
            }
        }
    }
}
