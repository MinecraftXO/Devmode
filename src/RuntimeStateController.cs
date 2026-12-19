using System;
using System.Collections.Generic;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal sealed class RuntimeStateController
    {
        private readonly UnityModManager.ModEntry.ModLogger logger;

        private bool autoCaptured;
        private bool originalAuto;
        private bool oldAutoCaptured;
        private bool originalOldAuto;
        private bool debugCaptured;
        private bool originalDebug;

        // v2.50.107 / BUG-001：三个 controller 字段改成「外部意图基准 + 模组上次写入值」双记录。
        // 旧实现只存 originalNoFail 等一次性快照，且只在 controller 实例变化时采一次；
        // 关卡编辑器 ToggleNoFail 改的是同一个实例的同一个字段，不触发重采样，
        // 于是每帧被 SetNoFail(EnableImmortal || 快照) 写回 ⇒ 按钮显示开、字段却是关的。
        private sealed class ExternalFlag
        {
            /// <summary>模组未干预时游戏自己的值（外部意图基准）。</summary>
            internal bool Original;

            /// <summary>模组上一次写进去（或刚采样到）的值；用它区分「我们写的」和「别人改的」。</summary>
            internal bool LastWritten;

            internal void Capture(bool current)
            {
                Original = current;
                LastWritten = current;
            }

            /// <summary>
            /// 当前值与上次写入值不同 ⇒ 一定是外部（编辑器按钮 / 快捷键 / 游戏自身）改的，
            /// 采纳为新基准，不覆盖它。返回 true 表示基准真的变了（只决定要不要打日志）。
            /// ⚠ 顺序不能反：必须先用「上一帧的 LastWritten」比对，再写、再更新 LastWritten；
            /// 否则模组自己刚写进去的 true 下一帧就被吸收成新基准，模组开关会再也关不掉。
            /// </summary>
            internal bool AdoptIfExternal(bool current)
            {
                if (current == LastWritten)
                {
                    return false;
                }

                bool changed = current != Original;
                Original = current;
                return changed;
            }

            internal bool Desired(bool modEnable)
            {
                return modEnable || Original;
            }

            internal void MarkWritten(bool value)
            {
                LastWritten = value;
            }
        }

        private readonly ExternalFlag noFailFlag = new ExternalFlag();
        private readonly ExternalFlag allowDevFlag = new ExternalFlag();
        private readonly ExternalFlag allowDebugFlag = new ExternalFlag();

        // 按字段去重的诊断日志：只在状态真的变化时打一行，避免游戏每帧回写时刷爆 Player.log。
        private readonly Dictionary<string, string> lastFlagLogs = new Dictionary<string, string>();

        private object controller;
        private bool controllerCaptured;

        internal RuntimeStateController(UnityModManager.ModEntry.ModLogger logger)
        {
            this.logger = logger;
        }

        internal void Update(Settings settings)
        {
            try
            {
                ApplyGlobalSwitches(settings);
                ApplyControllerSwitches(settings);
            }
            catch (Exception exception)
            {
                logger.Error("应用内存开关失败：" + exception);
            }
        }

        internal void RestoreAll()
        {
            RestoreOldAuto();
            RestoreAuto();
            RestoreDebug();
            RestoreController();
        }

        private void ApplyGlobalSwitches(Settings settings)
        {
            bool shouldEnableAuto = settings.EnableAutoDemo || settings.EnableOldAuto;
            if (shouldEnableAuto)
            {
                if (!autoCaptured)
                {
                    originalAuto = GameBindings.GetAuto();
                    autoCaptured = true;
                }

                if (!GameBindings.GetAuto())
                {
                    GameBindings.SetAuto(true);
                }
            }
            else
            {
                RestoreAuto();
            }

            if (settings.EnableOldAuto)
            {
                if (!oldAutoCaptured)
                {
                    originalOldAuto = GameBindings.GetUseOldAuto();
                    oldAutoCaptured = true;
                }

                if (!GameBindings.GetUseOldAuto())
                {
                    GameBindings.SetUseOldAuto(true);
                }
            }
            else
            {
                RestoreOldAuto();
            }

            if (settings.EnableDebug)
            {
                if (!debugCaptured)
                {
                    originalDebug = GameBindings.GetDebug();
                    debugCaptured = true;
                }

                if (!GameBindings.GetDebug())
                {
                    GameBindings.SetDebug(true);
                }
            }
            else
            {
                RestoreDebug();
            }
        }

        private void ApplyControllerSwitches(Settings settings)
        {
            object currentController = GameBindings.GetController();
            if (!ReferenceEquals(currentController, controller))
            {
                RestoreController();
                controller = currentController;
                if (controller != null)
                {
                    noFailFlag.Capture(GameBindings.GetNoFail(controller));
                    allowDevFlag.Capture(GameBindings.GetAllowDevCached(controller));
                    allowDebugFlag.Capture(GameBindings.GetAllowDebug(controller));
                    lastFlagLogs.Clear();
                    controllerCaptured = true;
                    // v2.50.107：接管时的一行快照，便于实机对拍「刚接管时游戏自己是什么值」。
                    Main.LogDev("内存开关：接管 controller，基准 noFail=" + noFailFlag.Original
                        + " / _allowDevCached=" + allowDevFlag.Original
                        + " / _allowDebug=" + allowDebugFlag.Original
                        + "（模组开关 不死=" + settings.EnableImmortal
                        + " isDev=" + settings.EnableIsDev
                        + " debug=" + settings.EnableDebug + "）");
                }
            }

            if (!controllerCaptured)
            {
                return;
            }

            // v2.50.107 / BUG-001：不再每帧无条件 SetNoFail(EnableImmortal || 一次性快照)。
            // 三条链路统一走 ApplyFlag：
            //   1. 先读 current；与 LastWritten 不同 ⇒ 外部改过，采纳为新的 Original（不覆盖它）；
            //   2. desired = 模组开关 || 外部基准；
            //   3. 只在 current != desired 时写 —— 模组开关关掉时基本不碰游戏字段，
            //      编辑器按钮 / 快捷键 / 游戏自身设置的 noFail 得以原样保留。
            ApplyFlag(noFailFlag, settings.EnableImmortal, "noFail",
                c => GameBindings.GetNoFail(c), (c, v) => GameBindings.SetNoFail(c, v));
            ApplyFlag(allowDevFlag, settings.EnableIsDev, "_allowDevCached",
                c => GameBindings.GetAllowDevCached(c), (c, v) => GameBindings.SetAllowDevCached(c, v));
            ApplyFlag(allowDebugFlag, settings.EnableDebug, "_allowDebug",
                c => GameBindings.GetAllowDebug(c), (c, v) => GameBindings.SetAllowDebug(c, v));
        }

        /// <summary>单个字段：外部改动采纳 → 按需写入 → 去重诊断。三个 controller 字段共用。</summary>
        private void ApplyFlag(ExternalFlag flag, bool modEnable, string name,
            Func<object, bool> read, Action<object, bool> write)
        {
            bool current = read(controller);
            // AdoptIfExternal 返回「外部意图基准是否真的变了」，不是「这一帧有没有外部改动」：
            // 游戏若每帧把字段写回同一个值，基准没变 ⇒ 日志行恒定，去重后不会刷屏。
            bool baselineChanged = flag.AdoptIfExternal(current);
            bool desired = flag.Desired(modEnable);
            bool wrote = current != desired;
            if (wrote)
            {
                write(controller, desired);
            }
            flag.MarkWritten(desired);

            if (!baselineChanged && !wrote)
            {
                return;
            }

            // 一行里同时给出「外部基准 / 当前值 / 写入值 / 基准是否变化 / 模组开关」，
            // 供 BUG-001 那类「UI 说开了、字段却是关的」问题直接对拍。
            string line = "内存开关 " + name + "：基准=" + flag.Original
                + " 当前=" + current + " 写入=" + desired
                + (wrote ? "（实写）" : "（无需写）")
                + " 基准变化=" + (baselineChanged ? "是" : "否")
                + " 模组开关=" + (modEnable ? "开" : "关");
            string previous;
            if (lastFlagLogs.TryGetValue(name, out previous) && previous == line)
            {
                return;
            }
            lastFlagLogs[name] = line;
            Main.LogDev(line);
        }

        private void RestoreAuto()
        {
            if (!autoCaptured)
            {
                return;
            }

            GameBindings.SetAuto(originalAuto);
            autoCaptured = false;
        }

        private void RestoreOldAuto()
        {
            if (!oldAutoCaptured)
            {
                return;
            }

            GameBindings.SetUseOldAuto(originalOldAuto);
            oldAutoCaptured = false;
        }

        private void RestoreDebug()
        {
            if (!debugCaptured)
            {
                return;
            }

            Main.ForceAllowDebug = true;
            try
            {
                GameBindings.SetDebug(originalDebug);
            }
            finally
            {
                Main.ForceAllowDebug = false;
                debugCaptured = false;
            }
        }

        private void RestoreController()
        {
            if (!controllerCaptured)
            {
                controller = null;
                return;
            }

            try
            {
                // v2.50.107：还原成「最新的外部基准」，不是模组刚接管时的一次性快照 ——
                // 编辑器按钮后来改过的值也是外部状态，不该在场景切换时被抹回旧值。
                GameBindings.SetNoFail(controller, noFailFlag.Original);
                GameBindings.SetAllowDevCached(controller, allowDevFlag.Original);
                GameBindings.SetAllowDebug(controller, allowDebugFlag.Original);
                lastFlagLogs.Clear();
            }
            catch (Exception)
            {
                // Scene unload can destroy the Unity object between two update frames.
            }
            finally
            {
                controllerCaptured = false;
                controller = null;
            }
        }
    }
}