// 毫秒判定（手机版）—— 适配 ADOFAI 3.3.1
//
// 游戏 3.3.1 的判定窗口来自 scrMisc.GetMinimumTimes(difficulty)：
//   isMobile=true  -> 固定毫秒窗口 Counted=0.09 / Perfect=0.07 / Pure=0.05（手机版）
//   isMobile=false -> num/GCS.currentSpeedTrial 等（随速度缩放的时间窗口，PC 原版）
// 角度下限在 scrMisc.GetAdjustedAngleBoundaryInDeg 里（Perfect floor 45° / Pure 30° / XPerfect 12.5° / Counted=GCS.HITMARGIN_COUNTED）。
// 用 Harmony transpiler 把 isMobile 与各常量替换为按模式查询的值，使判定与手机版一致。
// BPM / 节奏完全不变，仅改判定松紧。
//
// 模式：0=关闭(电脑原版) 1=官方移动端 50/70/90ms 2=宽松 80/120/150ms
//       3=纯毫秒·任意BPM (50/70/90ms) 4=宽松纯毫秒·任意BPM (80/120/150ms) 5=超大纯毫秒·任意BPM (120/200/500ms)

using System;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using HarmonyLib;
using UnityEngine;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches;

internal static class MsJudgement
{
    private static readonly string[] ModeNames = new string[]
    {
        "0. 关闭 - 电脑原版（速度制）",
        "1. 官方移动端毫秒判定 (50/70/90ms)",
        "2. 宽松毫秒判定 (80/120/150ms)",
        "3. 纯毫秒判定·任意BPM (50/70/90ms)",
        "4. 宽松纯毫秒判定·任意BPM (80/120/150ms)",
        "5. 超大纯毫秒判定·任意BPM (120/200/500ms)"
    };

    internal static string[] ModeOptions => ModeNames;

    internal static int Mode => (Main.Settings != null) ? Main.Settings.MsJudgeMode : 0;

    private static bool IsPure => (Mode == 3 || Mode == 4 || Mode == 5);

    private static MethodInfo _isMobileGetter;

    internal static bool EffectiveIsMobile()
    {
        if (!Main.Enabled) return false;
        if (Mode != 0) return true;
        if (_isMobileGetter == null)
        {
            try { _isMobileGetter = AccessTools.Method("ADOBase:get_isMobile"); } catch { }
        }
        try
        {
            if (_isMobileGetter != null) return (bool)_isMobileGetter.Invoke(null, null);
        }
        catch { }
        return false;
    }

    // 时间窗口（秒）—— 对应 GetMinimumTimes 的 Counted/Perfect/Pure（原 0.09/0.07/0.05）
    internal static float GetTooSecondsF()
    {
        int m = Mode;
        if (m == 2 || m == 4) return 0.15f;
        if (m == 5) return 0.50f;
        return 0.09f;
    }

    internal static float GetELSecondsF()
    {
        int m = Mode;
        if (m == 2 || m == 4) return 0.12f;
        if (m == 5) return 0.20f;
        return 0.07f;
    }

    internal static float GetPerfectSecondsF()
    {
        int m = Mode;
        if (m == 2 || m == 4) return 0.08f;
        if (m == 5) return 0.12f;
        return 0.05f;
    }

    // 角度下限（度）—— 对应 GetAdjustedAngleBoundaryInDeg 的 floor（原 45/30/12.5 + HITMARGIN_COUNTED）
    internal static float GetELFloorF() => IsPure ? 0f : 45f;
    internal static float GetPerfectFloorF() => IsPure ? 0f : 30f;
    internal static float GetCountedFloorF() => IsPure ? 0f : 60f;
    internal static float GetXPerfectFloorF() => IsPure ? 0f : 12.5f;

    internal static void Apply(Harmony harmony)
    {
        try
        {
            MethodInfo[] targets = new MethodInfo[]
            {
                AccessTools.Method("scrMisc:GetMinimumTimes"),
                AccessTools.Method("scrMisc:GetAdjustedAngleBoundaryInDeg")
            };
            int patched = 0;
            foreach (MethodInfo target in targets)
            {
                if (target == null) continue;
                harmony.Patch(target, transpiler: new HarmonyMethod(typeof(MsJudgement), nameof(Transpiler)));
                patched++;
            }
            if (patched == 0)
                Main.LogDev("毫秒判定：未找到 scrMisc 判定方法，跳过（游戏版本不兼容）。");
            else
                Main.LogDev("毫秒判定：已挂接转译器（GetMinimumTimes + GetAdjustedAngleBoundaryInDeg），共 " + patched + " 个方法。当前模式=" + Mode);
        }
        catch (Exception ex)
        {
            Main.LogDev("毫秒判定补丁失败：" + ex.Message);
        }
    }

    internal static void UpdateHotkey(UnityModManagerNet.UnityModManager.ModEntry modEntry)
    {
        if (!Main.Enabled) return;
        bool ctrl = Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl);
        bool shift = Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
        if (ctrl && shift && Input.GetKeyDown(KeyCode.M))
        {
            int m = (Mode + 1) % 6;
            Main.Settings.MsJudgeMode = m;
            Main.SaveSettings();
            Main.LogDev("毫秒判定模式切换为 " + m + "（" + ModeNames[m] + "）");
        }
        // Ctrl+Shift+H：显示 / 隐藏左上角的毫秒判定状态文字。
        if (ctrl && shift && Input.GetKeyDown(KeyCode.H))
        {
            Main.Settings.ShowMsJudgeIndicator = !Main.Settings.ShowMsJudgeIndicator;
            Main.SaveSettings();
            Main.LogDev("毫秒判定状态文字：" + (Main.Settings.ShowMsJudgeIndicator ? "显示" : "隐藏"));
        }
    }

    private static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
    {
        List<CodeInstruction> codes = new List<CodeInstruction>(instructions);
        try
        {
            BindingFlags bf = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
            MethodInfo effMobile = typeof(MsJudgement).GetMethod("EffectiveIsMobile", bf);
            MethodInfo tooSec = typeof(MsJudgement).GetMethod("GetTooSecondsF", bf);
            MethodInfo elSec = typeof(MsJudgement).GetMethod("GetELSecondsF", bf);
            MethodInfo perfSec = typeof(MsJudgement).GetMethod("GetPerfectSecondsF", bf);
            MethodInfo elFloor = typeof(MsJudgement).GetMethod("GetELFloorF", bf);
            MethodInfo perfFloor = typeof(MsJudgement).GetMethod("GetPerfectFloorF", bf);
            MethodInfo countedFloor = typeof(MsJudgement).GetMethod("GetCountedFloorF", bf);
            MethodInfo xperfFloor = typeof(MsJudgement).GetMethod("GetXPerfectFloorF", bf);

            for (int i = 0; i < codes.Count; i++)
            {
                MethodInfo mi = codes[i].operand as MethodInfo;
                if (codes[i].opcode == OpCodes.Call && mi != null && mi.Name == "get_isMobile"
                    && mi.DeclaringType != null && mi.DeclaringType.Name == "ADOBase")
                {
                    ReplaceWith(codes, i, OpCodes.Call, effMobile);
                }
                else if (codes[i].opcode == OpCodes.Ldc_R4)
                {
                    float f = (float)codes[i].operand;
                    if (Math.Abs(f - 0.09f) < 1e-5f) ReplaceWith(codes, i, OpCodes.Call, tooSec);
                    else if (Math.Abs(f - 0.07f) < 1e-5f) ReplaceWith(codes, i, OpCodes.Call, elSec);
                    else if (Math.Abs(f - 0.05f) < 1e-5f) ReplaceWith(codes, i, OpCodes.Call, perfSec);
                    else if (Math.Abs(f - 45f) < 1e-4f) ReplaceWith(codes, i, OpCodes.Call, elFloor);
                    else if (Math.Abs(f - 30f) < 1e-4f) ReplaceWith(codes, i, OpCodes.Call, perfFloor);
                    else if (Math.Abs(f - 12.5f) < 1e-4f) ReplaceWith(codes, i, OpCodes.Call, xperfFloor);
                }
                else if (codes[i].opcode == OpCodes.Ldsfld)
                {
                    FieldInfo fi = codes[i].operand as FieldInfo;
                    if (fi != null && fi.Name == "HITMARGIN_COUNTED")
                    {
                        ReplaceWith(codes, i, OpCodes.Call, countedFloor);
                    }
                }
            }
        }
        catch (Exception e)
        {
            UnityEngine.Debug.Log("[devmode 毫秒判定] transpiler error: " + e);
        }
        return codes;
    }

    private static void ReplaceWith(List<CodeInstruction> codes, int i, OpCode op, MethodInfo target, int extraNops = 0)
    {
        List<Label> labs = codes[i].labels;
        List<ExceptionBlock> blocks = codes[i].blocks;
        CodeInstruction first = new CodeInstruction(op, target);
        first.labels = labs;
        first.blocks = blocks;
        codes[i] = first;
        for (int k = 1; k <= extraNops; k++)
        {
            codes.Insert(i + k, new CodeInstruction(OpCodes.Nop));
        }
    }
}
