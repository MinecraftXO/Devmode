using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using HarmonyLib;

namespace ADOFAIMemorySwitches
{
    [HarmonyPatch]
    internal static class IsDevPatch
    {
        private static MethodBase TargetMethod() => GameBindings.IsDevGetter;

        private static void Postfix(ref bool __result)
        {
            if (Main.Enabled && Main.Settings.EnableIsDev)
            {
                __result = true;
            }
        }
    }

    [HarmonyPatch]
    internal static class AllowDebugPatch
    {
        private static MethodBase TargetMethod() => GameBindings.AllowDebugGetter;

        private static void Postfix(ref bool __result)
        {

            if (Main.ForceAllowDebug || (Main.Enabled && Main.Settings.EnableDebug))
            {
                __result = true;
            }
        }
    }

    [HarmonyPatch]
    [HarmonyPatch]
    internal static class MinAngleMarginPatch
    {
        private static MethodBase TargetMethod() => GameplayOverrides.MinAngleMarginGetter();

        private static void Postfix(ref double __result)
        {
            GameplayOverrides.AdjustMargin(ref __result);
        }
    }

    [HarmonyPatch]
    internal static class HoldMarginPatch
    {
        private static MethodBase TargetMethod() => GameplayOverrides.HoldMarginGetter();

        private static void Postfix(ref double __result)
        {
            GameplayOverrides.AdjustMargin(ref __result);
        }
    }

    [HarmonyPatch]
    internal static class HitTextPatch
    {
        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("scrHitTextMesh");
            return AccessTools.Method(type, "Show");
        }

        private static void Postfix(object __instance)
        {
            GameplayOverrides.AdjustHitText(__instance);
        }
    }

    [HarmonyPatch]
    internal static class OfficialLevelEditorPatch
    {
        private static MethodBase TargetMethod() => GameBindings.RefreshPauseLayout;

        private static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
        {
            MethodInfo officialReplacement = AccessTools.Method(
                typeof(OfficialLevelEditorPatch),
                nameof(GetIsOfficialLevelForEditorButton));
            MethodInfo scnGameReplacement = AccessTools.Method(
                typeof(OfficialLevelEditorPatch),
                nameof(GetIsScnGameForEditorButton));

            List<CodeInstruction> code = new List<CodeInstruction>(instructions);

            // 不再按「第 2 次出现」硬数：3.3.1（r148）与 3.4.0（r150）里这段判定的位置/次数不同，
            // 硬数会把整个补丁判为「结构不一致」而拒绝应用 ⇒ 游戏内没有编辑器按钮。
            // 改为按锚点定位：读取 openInEditorButton 字段之前、最后一次出现的「是否官谱 / 是否在关卡内」。
            int lastOfficial = -1;
            int lastScnGame = -1;
            int anchor = -1;
            for (int i = 0; i < code.Count; i++)
            {
                CodeInstruction instruction = code[i];
                if (Equals(instruction.operand, GameBindings.IsOfficialLevelGetter))
                {
                    lastOfficial = i;
                }
                else if (Equals(instruction.operand, GameBindings.IsScnGameGetter))
                {
                    lastScnGame = i;
                }
                else if (instruction.operand is FieldInfo field && field.Name == "openInEditorButton")
                {
                    anchor = i;
                }
            }

            int officialAt = PickLastBefore(code, GameBindings.IsOfficialLevelGetter, anchor, lastOfficial);
            int scnGameAt = PickLastBefore(code, GameBindings.IsScnGameGetter, anchor, lastScnGame);

            if (officialAt < 0 || scnGameAt < 0)
            {
                throw new InvalidOperationException(
                    "PauseMenu.RefreshLayout 里找不到「是否官谱 / 是否在关卡内」的判定，已拒绝应用官谱编辑补丁。");
            }

            code[officialAt].opcode = OpCodes.Call;
            code[officialAt].operand = officialReplacement;
            code[scnGameAt].opcode = OpCodes.Call;
            code[scnGameAt].operand = scnGameReplacement;

            return code;
        }

        // 锚点（openInEditorButton）之前最后一次出现的位置；没有锚点就退回全方法里最后一次。
        private static int PickLastBefore(List<CodeInstruction> code, MemberInfo member, int anchor, int fallback)
        {
            if (anchor >= 0)
            {
                for (int i = anchor - 1; i >= 0; i--)
                {
                    if (Equals(code[i].operand, member))
                    {
                        return i;
                    }
                }
            }

            return fallback;
        }

        private static bool GetIsOfficialLevelForEditorButton()
        {
            bool isOfficialLevel = (bool)GameBindings.IsOfficialLevelGetter.Invoke(null, null);
            if (Main.ShouldOverrideSceneOfficialEditorButton())
            {
                return false;
            }

            if (Main.Enabled && isOfficialLevel)
            {
                return false;
            }

            return isOfficialLevel;
        }

        private static bool GetIsScnGameForEditorButton()
        {
            bool isScnGame = (bool)GameBindings.IsScnGameGetter.Invoke(null, null);
            return isScnGame || Main.ShouldOverrideSceneOfficialEditorButton();
        }
    }

    [HarmonyPatch]
    internal static class SceneOfficialEditorClickPatch
    {
        private static MethodBase TargetMethod() => GameBindings.ChoosePauseButtonCallback;

        private static bool Prefix(object __instance)
        {
            // v2.50.97：全部前置补丁改成「出错就放行」。以前这里只要抛一次异常，
            // Harmony 会把宿主方法整个跳过 —— 表现就是游戏 UI 少一块、而且和模组看不出关系
            //（用户报「进入关卡按 ESC，下面那么一条没了」正是这类症状的典型外观）。
            try
            {
                if (!Main.ShouldOverrideSceneOfficialEditorButton()
                    || GameBindings.GetChooseButtonTypeValue(__instance) != 1)
                {
                    return true;
                }

                object pauseMenu = GameBindings.PreparePauseMenuAfterInterceptedClick(__instance);
                bool opened = Main.OpenCurrentSceneOfficialLevel();
                if (opened)
                {
                    GameBindings.HidePauseMenu(pauseMenu);
                }

                return false;
            }
            catch (Exception exception)
            {
                Main.LogDev("官谱编辑按钮点击处理失败（已放行原逻辑）：" + exception);
                return true;
            }
        }
    }
    [HarmonyPatch]
    internal static class IslandGridInputEarlyPatch
    {
        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("scnLevelSelect");
            return AccessTools.Method(type, "Update");
        }

        private static void Prefix(object __instance)
        {
            try
            {
                Main.ProcessIslandGridInput(__instance);
            }
            catch (Exception exception)
            {
                Main.LogPatchFailure("IslandGridInputEarly", exception);
            }
        }
    }

    [HarmonyPatch]
    internal static class IslandGridHorizontalMovePatch
    {
        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("scnLevelSelect");
            return AccessTools.Method(type, "JumpHorizontal", new[] { typeof(int) });
        }

        private static bool Prefix(object __instance, int direction)
        {
            try
            {
                return !Main.TryMoveOnEditedIslandGrid(__instance, true, direction);
            }
            catch (Exception exception)
            {
                Main.LogPatchFailure("IslandGridHorizontalMove", exception);
                return true;
            }
        }
    }

    [HarmonyPatch]
    internal static class IslandGridVerticalMovePatch
    {
        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("scnLevelSelect");
            return AccessTools.Method(type, "JumpVertical", new[] { typeof(int) });
        }

        private static bool Prefix(object __instance, int direction)
        {
            try
            {
                return !Main.TryMoveOnEditedIslandGrid(__instance, false, direction);
            }
            catch (Exception exception)
            {
                Main.LogPatchFailure("IslandGridVerticalMove", exception);
                return true;
            }
        }
    }
    [HarmonyPatch]
    internal static class IslandFloorLandingPatch
    {
        private static MethodBase TargetMethod()
        {
            Type levelSelect = AccessTools.TypeByName("scnLevelSelect");
            Type planet = AccessTools.TypeByName("scrPlanet");
            Type floor = AccessTools.TypeByName("scrFloor");
            return AccessTools.Method(levelSelect, "PlanetLandedOnFloor", new[] { planet, floor });
        }

        // 2.9.8 没有 scnLevelSelect.PlanetLandedOnFloor（3.x 才引入）⇒ 目标缺失时跳过本补丁，
        // 否则 PatchAll 会因 null 目标抛异常，连带整个模组加载失败。
        private static bool Prepare() => TargetMethod() != null;

        private static bool Prefix(object planet, object floor)
        {
            try
            {
                return !Main.TryHandleIslandFloorLanding(planet, floor);
            }
            catch (Exception exception)
            {
                Main.LogPatchFailure("IslandFloorLanding", exception);
                return true;
            }
        }
    }
    [HarmonyPatch]
    internal static class IslandPortalPatch
    {
        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("WorldSelectorTile");
            return AccessTools.Method(type, "StartEffect");
        }

        private static bool Prefix(object __instance)
        {
            // 这里的 Prefix 返回 false 会吞掉「球落到这一格 → 选中这个世界」的原逻辑。
            // 只在「这一格确实是模组自己放的传送门」时才吞，其余一律放行；出异常也放行。
            try
            {
                return !Main.TryHandleIslandPortal(__instance);
            }
            catch (Exception exception)
            {
                Main.LogPatchFailure("IslandPortal", exception);
                return true;
            }
        }
    }

    // v2.50.97：暂停菜单诊断（只写日志，不改行为）。
    // 起因：用户报「进入关卡按 ESC，下面那一条（暂停按钮条）没了」。
    // 游戏 PauseMenu.Show() 的第一步就是 RefreshLayout()，紧接着把**所有**按钮 SetActive(false)、
    // 再按 pauseButtons 逐个点亮 —— 只要 Show() 中途抛异常，那条按钮就永远亮不回来。
    // 这里把异常原文 + 「按钮应有几个 / 实际亮了几个」记进日志，一次复现即可定位。
    [HarmonyPatch]
    internal static class PauseMenuDiagnosticPatch
    {
        private static Type pauseMenuType;
        private static FieldInfo pauseButtonsField;
        private static FieldInfo currentButtonsField;

        private static bool Prepare()
        {
            pauseMenuType = AccessTools.TypeByName("PauseMenu");
            if (pauseMenuType == null)
            {
                return false;
            }

            return AccessTools.Method(pauseMenuType, "Show") != null;
        }

        private static MethodBase TargetMethod()
        {
            if (pauseMenuType == null)
            {
                pauseMenuType = AccessTools.TypeByName("PauseMenu");
            }

            return pauseMenuType == null ? null : AccessTools.Method(pauseMenuType, "Show");
        }

        private static Exception Finalizer(Exception __exception)
        {
            if (__exception != null)
            {
                Main.LogDev("[诊断] PauseMenu.Show 抛异常，暂停菜单这一帧没画完：" + __exception);
            }

            return __exception;
        }

        private static void Postfix(object __instance)
        {
            try
            {
                if (pauseButtonsField == null)
                {
                    pauseButtonsField = AccessTools.Field(pauseMenuType, "pauseButtons");
                }
                if (currentButtonsField == null)
                {
                    currentButtonsField = AccessTools.Field(pauseMenuType, "currentButtons");
                }

                Main.LogPauseMenuCensus(
                    CountActive(pauseButtonsField == null ? null : pauseButtonsField.GetValue(__instance)),
                    CountActive(currentButtonsField == null ? null : currentButtonsField.GetValue(__instance)));
            }
            catch (Exception)
            {
                // 诊断代码绝不允许影响游戏本身。
            }
        }

        private static string CountActive(object collection)
        {
            IEnumerable items = collection as IEnumerable;
            if (items == null)
            {
                return "?";
            }

            int total = 0;
            int active = 0;
            foreach (object item in items)
            {
                total++;
                UnityEngine.Component component = item as UnityEngine.Component;
                if (component != null && component.gameObject.activeSelf)
                {
                    active++;
                }
            }

            return active + "/" + total;
        }
    }

    // 打开设置面板（UMM 面板 / F9 场景管理器窗口 / 校准窗口等）时拦掉玩法输入，但游戏本身继续运行。
    // 中央入口是 RDInput.GetState（所有按键属性都走它）与 RDInput.WentDown（单键）。
    // 面板用 IMGUI，不经过 RDInput，所以不受影响。
    [HarmonyPatch]
    internal static class RdInputStateBlockPatch
    {
        private static MethodBase TargetMethod() => AccessTools.Method(AccessTools.TypeByName("RDInput"), "GetState");

        private static bool Prefix(ref bool __result)
        {
            if (GameInputBlocker.IsBlocked)
            {
                __result = false;
                return false;
            }
            return true;
        }
    }

    [HarmonyPatch]
    internal static class RdInputWentDownBlockPatch
    {
        private static MethodBase TargetMethod() => AccessTools.Method(AccessTools.TypeByName("RDInput"), "WentDown");

        private static bool Prefix(ref bool __result)
        {
            if (GameInputBlocker.IsBlocked)
            {
                __result = false;
                return false;
            }
            return true;
        }
    }

    // 「球跑出画面就把镜头拉回球」：每帧在游戏算完镜头之后检测一次。
    // 用 Prepare 做存在性判断 —— 万一游戏版本里没有 scrCamera.Update，直接不挂这个补丁，
    // 不能让一个找不到目标的补丁把整个模组的加载搞崩。
    [HarmonyPatch]
    internal static class CameraKeepInViewPatch
    {
        private static bool Prepare()
        {
            return AccessTools.TypeByName("scrCamera") != null;
        }

        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("scrCamera");
            return AccessTools.Method(type, "Update");
        }

        private static void Postfix()
        {
            CameraKeepInView.Tick();
        }
    }

    // 「方块移动的时候视角连着一起走」（v2.50.0，用户要求，例子 CI-X）。
    // 挂在 LateUpdate 而不是 Update —— scrCamera.LateUpdate 每帧最后一句就是
    //   SetPosition(base.transform.position);
    // 也就是「把 camobj 摆到 scrCamera 自己的位置上」。挂它后面做 Postfix，我们的平移才是**最后一手**，
    // 而且游戏每帧都会先把 camobj 覆盖一次，所以每帧重新加一次不会累积。
    // 同样用 Prepare 做存在性判断：找不到 scrCamera.LateUpdate 就干脆不挂，别把模组加载搞崩。
    [HarmonyPatch]
    internal static class CameraTrackMoveFollowPatch
    {
        private static bool Prepare()
        {
            return AccessTools.TypeByName("scrCamera") != null;
        }

        private static MethodBase TargetMethod()
        {
            Type type = AccessTools.TypeByName("scrCamera");
            return AccessTools.Method(type, "LateUpdate");
        }

        private static void Postfix(object __instance)
        {
            CameraTrackMoveFollow.Tick(__instance);
            // 贴边缓和必须排在方块平移之后：它读到的 camobj 位置已含平移，推球用的才是最终画面。
            CameraEdgeGuard.Tick(__instance);
        }
    }
}