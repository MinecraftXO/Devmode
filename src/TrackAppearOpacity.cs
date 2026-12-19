using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using HarmonyLib;

namespace ADOFAIMemorySwitches
{
    // ============================================================================
    // v2.50.77 建 / v2.50.79 重做 —— 「聚拢（Assemble）档的格子必须到点才可见」
    // ============================================================================
    //
    // 【v2.50.79 要修的问题】用户（Nightingale 工坊 3656028222 三球换算件，实拍截图）：
    //   「这些轨道太提前显示了」→ 追问距离 → **「离球很远，十几格外」**。
    //   放大截图确认：远处是一条**连续、完全不透明**的轨道（格子原位），球旁边另有几个
    //   **被甩开的旋转方块**。⇒ 不是「朝前几格」调得不够小，是「该隐藏的压根没进入未出现态」。
    //
    // 【根因】反编译坐实（.decompile_all/Assembly-CSharp.decompiled.cs，行号为该文件）：
    //   1. Assemble / Assemble_Far 的「未出现态」只有一个来源 ——
    //      ffxFloorAppearPlus.FloorSetup()（69502-69551）：Assemble = startPos + Random(±4 格)
    //      + Random(±75°)，**只改位置 / 旋转，不碰透明度**（只有 Fade 分支才 TweenOpacity(0,0)，
    //      69539-69541）⇒ 散开的格子全程可见。
    //   2. 而 FloorSetup() **只被 ffxFloorAppearPlus.ScrubToTime()（69496-69500）调用**，
    //      ScrubToTime 又只被 scrVfxPlus.ScrubToTime（63170-63190）调用；
    //      PrepVfx 里那次全局刮擦**只在 seqID == 0 时发生**：
    //          23840  if (seqID == 0) { scrVfxPlus2.ScrubToTime(0f); }
    //          23844  else { …只挑检查点特效，不刮擦… }
    //      ⇒ **seqID != 0 时，全谱的 FloorSetup 一次都不跑**：不散开、也不隐藏，
    //        聚拢格的 transform 与 opacity 都是「正常」⇒ 远处轨道全部可见。
    //   3. 自然播放路径（scrVfxPlus.Update 63120-63143）调的是 StartEffect()，
    //      **从不调 ScrubToTime** ⇒ 只有当 PrepVfx 那次 ScrubToTime(0) 先做过 FloorSetup，
    //      后面的 StartEffect 才有「未出现态」可恢复。断一环，整条隐藏链就没了。
    //   4. seqID != 0 是**编辑器里最常见的入口**：scnEditor.Play()（44785-44833）把
    //      `num = 选中格的 seqID`（选中格子 / 选中装饰 / 否则 0）当 seqID 传给
    //      `customLevel.Play(num)`；同理 ResetCustomLevel(bool remakeFloors = false)（28198）
    //      默认 remakeFloors = false，走 PrepFloor(false) 会在 67362 直接 return。
    //   5. 事件侧也指望不上：v2.50.27 起「Assemble 档**故意不插** MoveTrack(opacity:0) 预隐藏」
    //      （TrackDensityAnimator.cs 969-991 只在 segAppear == "Fade" 时插）——
    //      因为 Assemble 的 StartEffect 不补透明度，事件侧压 0 会让聚回来的格子永久隐形。
    //      ⇒ 聚拢档的可见性**完全押在运行时补丁上**，而 v2.50.77 的补丁恰好挂在 FloorSetup 上。
    //
    // 【v2.50.79 修法】不再依赖 ScrubToTime/FloorSetup 这一条路，改成三条互补链路：
    //   A. PrepVfx(List<scrFloor>, int, …) 的 Postfix —— 每次准备关卡都跑，
    //      把「起点之后、尚未到出现时刻」的聚拢格**当场压成透明**，并记进守护表。
    //      （判据 `startTime > floors[seqID].entryTime`，所以从检查点中途开始时，
    //        球后方 / 已到时刻的格子不受影响 —— 与游戏自己的语义一致。）
    //   B. 每帧守护 TrackAppearOpacity.Tick()（由 Main.OnUpdate 调用）——
    //      对守护表里**还没 triggered** 的格子，只要 opacity > 0 就压回 0。
    //      这一条是硬保证：不管是谁（作者的 MoveTrack(opacity:100)、旧的 opacitVal 回写、
    //      任何我们没预料到的入口）把它点亮，球没到就一律压回去。
    //      到点判定：`triggered == true` 或 `songpos >= startTime` ⇒ 移出守护表，交还游戏。
    //   C. FloorSetup 的 Postfix（v2.50.77 原有）—— 覆盖拖进度条 / seqID == 0 的刮擦路径。
    //      保留：它让散开与「压透明」同帧发生，拖时间轴时中间态也对。
    //   ⇒ 结果：**未到出现时刻的格子（含聚拢档）全谱不可见；球到前 tilesAhead 格那一瞬
    //      才一边散开聚回来一边淡入**。聚拢观感完全保留，只是不再提前露出来。
    //   ⚠ 注意：本补丁**不改任何格子数据、不改事件、不改时刻**，只压 opacity 与还原 opacity。
    //
    // 开关：Settings.TrackAppearHideAhead（默认开，面板「三球 → 换算编舞 → 聚拢前先藏起来」）。
    //   关掉 = 退回原版行为（Assemble 散开即可见 / 远处轨道提前露脸）。
    //
    // 诊断：每次 PrepVfx 打一行日志（守护了多少格、其中多少格此前是不透明的、起点 seqID），
    //   首次把已点亮的格子压回去时再打一行。看这两行就能判断根因是否命中。
    internal static class TrackAppearOpacity
    {
        private static bool _probed;
        private static Type _appearType;
        private static FieldInfo _animTypeField;
        private static FieldInfo _floorField;
        private static FieldInfo _durationField;
        private static FieldInfo _startTimeField;
        private static FieldInfo _triggeredField;
        private static FieldInfo _condField;
        private static FieldInfo _plusEffectsField;
        private static FieldInfo _entryTimeField;
        private static FieldInfo _opacityField;
        private static MethodInfo _tweenOpacityMethod;
        private static MethodInfo _posGetter;
        private static MethodInfo _condInstanceGetter;
        private static object _easeLinear;
        private static FieldInfo _moveTweensField;
        private static object _opacityKey;
        private static bool _missingLogged;

        // 守护表：还没有到出现时刻的 ffxFloorAppearPlus（每次 PrepVfx 重建）。
        private static readonly List<object> _guarded = new List<object>();
        private static object _condCache;
        private static int _prepLogCount;
        private static int _guardLogCount;

        private static void Probe()
        {
            if (_probed)
            {
                return;
            }

            _probed = true;
            try
            {
                _appearType = AccessTools.TypeByName("ffxFloorAppearPlus");
                if (_appearType == null)
                {
                    return;
                }

                _animTypeField = AccessTools.Field(_appearType, "animType");
                _floorField = AccessTools.Field(_appearType, "floor");
                _durationField = AccessTools.Field(_appearType, "duration");
                _startTimeField = AccessTools.Field(_appearType, "startTime");
                _triggeredField = AccessTools.Field(_appearType, "triggered");
                _condField = AccessTools.Field(_appearType, "cond");
                if (_floorField == null)
                {
                    return;
                }

                Type floorType = _floorField.FieldType;
                _plusEffectsField = AccessTools.Field(floorType, "plusEffects");
                _entryTimeField = AccessTools.Field(floorType, "entryTime");
                _opacityField = AccessTools.Field(floorType, "opacity");

                // TweenOpacity(float opacity, float duration, Ease ease = Ease.Linear) —— 第三参有默认值，
                // 反射 Invoke 必须显式给，所以按名字取方法再读出参数类型 / "Linear" 枚举值。
                _tweenOpacityMethod = AccessTools.Method(floorType, "TweenOpacity");
                if (_tweenOpacityMethod != null)
                {
                    ParameterInfo[] ps = _tweenOpacityMethod.GetParameters();
                    if (ps.Length < 2)
                    {
                        _tweenOpacityMethod = null;
                    }
                    else if (ps.Length >= 3)
                    {
                        try
                        {
                            _easeLinear = Enum.Parse(ps[2].ParameterType, "Linear", true);
                        }
                        catch (Exception)
                        {
                            _easeLinear = null;
                        }
                    }
                }

                _moveTweensField = AccessTools.Field(floorType, "moveTweens");
                if (_moveTweensField != null)
                {
                    Type[] generic = _moveTweensField.FieldType.GetGenericArguments();
                    if (generic.Length == 1)
                    {
                        try
                        {
                            _opacityKey = Enum.Parse(generic[0], "Opacity", true);
                        }
                        catch (Exception)
                        {
                            _opacityKey = null;
                        }
                    }
                }

                // 当前曲目位置：优先用 effect 自己的 cond（ffxPlusBase.cond），
                // 兜底 scrConductor.instance。取不到就「放弃守护」（宁可不修也不卡住关卡）。
                if (_condField != null)
                {
                    Type condType = _condField.FieldType;
                    _posGetter = AccessTools.PropertyGetter(condType, "songposition_minusi");
                    _condInstanceGetter = AccessTools.PropertyGetter(condType, "instance");
                    if (_posGetter == null || _condInstanceGetter == null)
                    {
                        _posGetter = null;
                        _condInstanceGetter = null;
                    }
                }
            }
            catch (Exception)
            {
                // 游戏版本对不上就当没有这个补丁，不影响游戏。
            }
        }

        private static bool IsTarget(object instance)
        {
            if (instance == null || _animTypeField == null)
            {
                return false;
            }

            try
            {
                object value = _animTypeField.GetValue(instance);
                if (value == null)
                {
                    return false;
                }

                string name = value.ToString();
                return name == "Assemble" || name == "Assemble_Far";
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static bool Active()
        {
            return Main.Enabled && Main.Settings != null && Main.Settings.TrackAppearHideAhead;
        }

        private static object FloorOf(object instance)
        {
            if (_floorField == null)
            {
                return null;
            }

            try
            {
                return _floorField.GetValue(instance);
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static double AsDouble(FieldInfo field, object instance, double fallback)
        {
            if (field == null || instance == null)
            {
                return fallback;
            }

            try
            {
                return Convert.ToDouble(field.GetValue(instance), CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static float AsFloat(FieldInfo field, object instance, float fallback)
        {
            if (field == null || instance == null)
            {
                return fallback;
            }

            try
            {
                return Convert.ToSingle(field.GetValue(instance), CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static bool AsBool(FieldInfo field, object instance, bool fallback)
        {
            if (field == null || instance == null)
            {
                return fallback;
            }

            try
            {
                object v = field.GetValue(instance);
                return v is bool b ? b : fallback;
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        private static object TweenOpacity(object floor, float target, float duration)
        {
            if (_tweenOpacityMethod == null || floor == null)
            {
                return null;
            }

            try
            {
                object[] args = _tweenOpacityMethod.GetParameters().Length >= 3
                    ? new object[] { target, duration, _easeLinear }
                    : new object[] { target, duration };
                return _tweenOpacityMethod.Invoke(floor, args);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 与游戏 Fade 分支（69451-69454 + 69486-69493）同口径：补一条 opacity→1 的补间并登记进
        // moveTweens[TweenType.Opacity]（旧的先 Kill(complete: true)，让终态落到 1 再接管）。
        private static void Reveal(object instance)
        {
            object floor = FloorOf(instance);
            if (floor == null)
            {
                return;
            }

            float duration = AsFloat(_durationField, instance, 0f);
            object tween = TweenOpacity(floor, 1f, duration);
            if (tween == null || _moveTweensField == null || _opacityKey == null)
            {
                return;
            }

            try
            {
                IDictionary moveTweens = _moveTweensField.GetValue(floor) as IDictionary;
                if (moveTweens == null)
                {
                    return;
                }

                if (moveTweens.Contains(_opacityKey))
                {
                    object old = moveTweens[_opacityKey];
                    if (old != null)
                    {
                        MethodInfo kill = AccessTools.Method(old.GetType(), "Kill", new[] { typeof(bool) });
                        if (kill != null)
                        {
                            kill.Invoke(old, new object[] { true });
                        }
                    }
                }

                moveTweens[_opacityKey] = tween;
            }
            catch (Exception)
            {
                // 登记失败不影响显现（补间已经在跑）。
            }
        }

        private static double Now()
        {
            if (_posGetter == null)
            {
                return double.PositiveInfinity;   // 取不到时间 ⇒ 放弃守护（fail open，绝不卡住关卡）
            }

            object cond = _condCache;
            if (cond == null && _condInstanceGetter != null)
            {
                try
                {
                    cond = _condInstanceGetter.Invoke(null, null);
                }
                catch (Exception)
                {
                    cond = null;
                }
            }

            if (cond == null)
            {
                return double.PositiveInfinity;
            }

            try
            {
                return Convert.ToDouble(_posGetter.Invoke(cond, null), CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                return double.PositiveInfinity;
            }
        }

        // ------------------------------------------------------------------
        // A. 准备关卡时收集 + 压透明（PrepVfx 静态方法的 Postfix）
        // ------------------------------------------------------------------
        internal static void CollectAndHide(object floorsObj, int seqID)
        {
            _guarded.Clear();
            _condCache = null;
            if (!Active())
            {
                return;
            }

            Probe();
            if (_startTimeField == null || _entryTimeField == null || _triggeredField == null)
            {
                return;
            }

            IList floors = floorsObj as IList;
            if (floors == null || floors.Count == 0)
            {
                return;
            }

            int startIdx = seqID < 0 ? 0 : (seqID >= floors.Count ? floors.Count - 1 : seqID);
            double t0 = AsDouble(_entryTimeField, floors[startIdx], 0.0);

            int guarded = 0;
            int wasLit = 0;
            int skippedTriggered = 0;
            for (int i = 0; i < floors.Count; i++)
            {
                object floor = floors[i];
                if (floor == null)
                {
                    continue;
                }

                IList pe = _plusEffectsField == null ? null : _plusEffectsField.GetValue(floor) as IList;
                if (pe == null)
                {
                    continue;
                }

                for (int j = 0; j < pe.Count; j++)
                {
                    object eff = pe[j];
                    if (eff == null || !IsTarget(eff))
                    {
                        continue;
                    }

                    if (_condCache == null && _condField != null)
                    {
                        try
                        {
                            _condCache = _condField.GetValue(eff);
                        }
                        catch (Exception)
                        {
                            _condCache = null;
                        }
                    }

                    if (AsBool(_triggeredField, eff, false))
                    {
                        skippedTriggered++;
                        continue;   // 已经显过了（起点之前的格）——不动它
                    }

                    double st = AsDouble(_startTimeField, eff, 0.0);
                    if (st <= t0)
                    {
                        continue;   // 起点这一格或更早 ⇒ 交给游戏自己
                    }

                    if (AsFloat(_opacityField, floor, 1f) > 0.001f)
                    {
                        wasLit++;
                    }

                    TweenOpacity(floor, 0f, 0f);
                    _guarded.Add(eff);
                    guarded++;
                }
            }

            LogPrep(seqID, t0, guarded, wasLit, skippedTriggered, floors.Count);
        }

        // ------------------------------------------------------------------
        // B. 每帧守护（Main.OnUpdate → Tick）—— 硬保证：球没到就一律不可见
        // ------------------------------------------------------------------
        internal static void Tick()
        {
            if (_guarded.Count == 0)
            {
                return;
            }

            if (!Active())
            {
                _guarded.Clear();
                return;
            }

            double now = Now();
            int pushedBack = 0;
            for (int i = _guarded.Count - 1; i >= 0; i--)
            {
                object eff = _guarded[i];
                if (eff == null)
                {
                    _guarded.RemoveAt(i);
                    continue;
                }

                object floor = FloorOf(eff);
                if (floor == null)
                {
                    _guarded.RemoveAt(i);
                    continue;
                }

                if (AsBool(_triggeredField, eff, true))
                {
                    _guarded.RemoveAt(i);   // 游戏已经放它出来了
                    continue;
                }

                if (now >= AsDouble(_startTimeField, eff, 0.0))
                {
                    _guarded.RemoveAt(i);   // 到点了，本帧交给游戏 reveal
                    continue;
                }

                if (AsFloat(_opacityField, floor, 0f) > 0.001f)
                {
                    TweenOpacity(floor, 0f, 0f);
                    pushedBack++;
                }
            }

            if (pushedBack > 0)
            {
                LogPushedBack(pushedBack);
            }
        }

        // ------------------------------------------------------------------
        // C. FloorSetup 之后：Assemble / Assemble_Far 也压成透明（拖时间轴 / seqID==0 的刮擦路径）
        // ------------------------------------------------------------------
        internal static void HideIfAssemble(object instance)
        {
            if (!Active() || !IsTarget(instance))
            {
                return;
            }

            try
            {
                object floor = FloorOf(instance);
                TweenOpacity(floor, 0f, 0f);
                LogOnce();
            }
            catch (Exception)
            {
                // 静默：外观补丁失败不该影响游戏。
            }
        }

        // StartEffect 之后：Assemble / Assemble_Far 补一条 opacity→1 的补间（聚拢 + 淡入同时发生）。
        internal static void RevealIfAssemble(object instance)
        {
            if (!Active() || !IsTarget(instance))
            {
                return;
            }

            try
            {
                Reveal(instance);
            }
            catch (Exception)
            {
                // 静默。
            }
        }

        internal static MethodBase FloorSetupTarget()
        {
            Probe();
            return _appearType == null ? null : AccessTools.Method(_appearType, "FloorSetup");
        }

        internal static MethodBase StartEffectTarget()
        {
            Probe();
            if (_appearType == null)
            {
                return null;
            }

            // 3.4.0：StartEffect(scrPlanet)（1 参）；2.9.8：StartEffect()（0 参）。
            // Postfix 用 __instance，不关心参数 ⇒ 两种都收，优先 1 参。
            List<MethodInfo> all = AccessTools.GetDeclaredMethods(_appearType);
            MethodInfo zeroParam = null;
            foreach (MethodInfo m in all)
            {
                if (m.Name != "StartEffect")
                {
                    continue;
                }

                int paramCount = m.GetParameters().Length;
                if (paramCount == 1)
                {
                    return m;
                }

                if (paramCount == 0)
                {
                    zeroParam = m;
                }
            }

            return zeroParam;
        }

        // 静态 PrepVfx(List<scrFloor> floors, int seqID, List<LevelEvent> events, bool remakeFloors)
        // —— 声明在 scnGame 上（反编译 22041 `public class scnGame : ADOBase`；换算是同一个工程里的
        //    不同游戏版本可能叫 scrCustomLevel，所以按候选名依次找）。同类上还有一个同名实例重载
        //    PrepVfx(int, bool)（22145），按参数个数 4 区分。
        internal static MethodBase PrepVfxTarget()
        {
            Probe();
            string[] candidates = { "scnGame", "scrCustomLevel" };
            foreach (string name in candidates)
            {
                Type t = AccessTools.TypeByName(name);
                if (t == null)
                {
                    continue;
                }

                List<MethodInfo> all = AccessTools.GetDeclaredMethods(t);
                foreach (MethodInfo m in all)
                {
                    if (m.Name == "PrepVfx" && m.GetParameters().Length == 4)
                    {
                        return m;
                    }
                }
            }

            return null;
        }

        private static void LogPrep(int seqID, double t0, int guarded, int wasLit, int skippedTriggered, int total)
        {
            if (_prepLogCount++ > 6)
            {
                return;
            }

            Main.LogDev("聚拢守护（准备）：起点 seqID=" + seqID + "（entryTime " + t0.ToString("0.###", CultureInfo.InvariantCulture)
                + " s，全谱 " + total + " 格）→ 把 " + guarded + " 格「还没到出现时刻」的聚拢格压成透明"
                + "（其中 " + wasLit + " 格此前是不透明的 ＝ 有人提前点亮了它们；已显过不动 " + skippedTriggered + " 格）。"
                + (seqID != 0 ? " ⚠ 起点不是第 0 格 —— 游戏只在 seqID==0 时才刮擦全谱做散开/预隐藏，这正是「远处轨道提前露脸」的入口。" : ""));
        }

        private static void LogPushedBack(int n)
        {
            if (_guardLogCount++ > 6)
            {
                return;
            }

            Main.LogDev("聚拢守护（运行）：本帧有 " + n + " 格被重新点亮（球还没到），已压回不可见 —— "
                + "说明有其它来源在提前改透明度（作者自己的 MoveTrack(opacity) / 旧的轨道不透明度回写等）。");
        }

        private static void LogOnce()
        {
            if (_missingLogged)
            {
                return;
            }

            _missingLogged = true;
            Main.LogDev("出现动画「先藏后聚」已启用：Assemble / Assemble_Far 的格子开局不可见，"
                + "球到前 tilesAhead 格才一边聚回来一边淡入（面板「三球 → 换算编舞 → 聚拢前先藏起来」可关）。");
        }
    }

    // 散开那一刻（FloorSetup，开局 / 拖进度条 / 重生都会走）→ 顺手把透明度压 0。
    [HarmonyPatch]
    internal static class TrackAppearHideAheadPatch
    {
        private static MethodBase TargetMethod()
        {
            return TrackAppearOpacity.FloorSetupTarget();
        }

        private static void Postfix(object __instance)
        {
            TrackAppearOpacity.HideIfAssemble(__instance);
        }
    }

    // 聚拢那一刻（StartEffect）→ 补一条 opacity→1 的补间。
    [HarmonyPatch]
    internal static class TrackAppearRevealPatch
    {
        private static MethodBase TargetMethod()
        {
            return TrackAppearOpacity.StartEffectTarget();
        }

        private static void Postfix(object __instance)
        {
            TrackAppearOpacity.RevealIfAssemble(__instance);
        }
    }

    // v2.50.79：准备关卡那一刻（PrepVfx）→ 收集「还没到出现时刻」的聚拢格并当场压透明。
    // 这条链路**不依赖 seqID == 0**，所以编辑器里「选中了某一格再按播放」（seqID != 0）、
    // 或 remakeFloors == false 的入口，也不会再漏出远处的轨道。
    [HarmonyPatch]
    internal static class TrackAppearHideAheadPrepPatch
    {
        private static MethodBase TargetMethod()
        {
            return TrackAppearOpacity.PrepVfxTarget();
        }

        private static void Postfix(object __0, int __1)
        {
            TrackAppearOpacity.CollectAndHide(__0, __1);
        }
    }
}
