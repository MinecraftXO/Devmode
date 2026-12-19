using System;
using System.Globalization;
using System.Reflection;
using HarmonyLib;

namespace ADOFAIMemorySwitches
{
    // v2.50.53：修「关卡编辑器里从中间格开始试玩 → 全黑屏」（ML-X 提取副本实测）。
    //
    // 根因（反编译坐实，行号为 Assembly-CSharp.decompiled.cs）：
    //   1. scnEditor.Play() → scnGame.Play(seqID)（编辑器分支 23634-23640）→
    //      FinishCustomLevelLoading → ApplyEventsToFloors 把每格上的 ffx 组件全部销毁重建
    //      （22217-22223 DestroyImmediate；重建的 startTime = floor.entryTime + angleOffset 换算，
    //      ffxPlusBase.SetStartTime 70840-70844），再由 PrepVfx 按 startTime 排进
    //      scrVfxPlus.effects（23856-23858）。
    //   2. PrepVfx 只在 seqID == 0 时 ScrubToTime(0f)（23840-23843）；**seqID > 0 完全不快进**。
    //      游戏自己「从中间开始」的正规路径是检查点重生（28846-28856）：
    //      scrVfxPlus.ScrubToTime(该格 entryTimeAfterExtraBeats) —— 对每个未触发事件调
    //      ffxPlusBase.ScrubToTime（70846-70888）：已过窗口的 Kill(complete:true) 落到终态、
    //      窗口内的 Goto 到正确中间态、还没到的保持未触发等自然触发。
    //      编辑器试玩恰恰缺这一步 ⇒ 第一帧 scrVfxPlus.Update（63118-63143）把所有
    //      startTime ≤ 起点的事件**同一帧全部 StartEffect**：ML-X 提取副本 81 个 MoveTrack 里
    //      51 个 opacity=0 的大区间（[53,71]/[80,120]/[340,390]/[370,427]…）整段隐藏 +
    //      134 个 MoveCamera 同时开补间 → 轨道整段消失 / 相机乱飞 → 全黑屏。
    //      从第 0 格开始有 ScrubToTime(0f) 兜底，所以开头一段（灰色地板）正常。
    //
    // 修法：给 scnGame.Play 加 Postfix —— 编辑器内且 seqID > 0 时，补做一次与检查点重生
    // 完全同口径的 ScrubToTime(entryTimeAfterExtraBeats)。只影响编辑器预览
    // （isLevelEditor 为 false 的正常游玩一概不碰）；被 ScrubToTime 记进 pausedTweens 的
    // 中间态补间会在 PlayerControl_Enter（27957-27964）统一恢复播放。
    [HarmonyPatch]
    internal static class EditorPlayScrubPatch
    {
        private static bool _logged;

        private static MethodBase TargetMethod()
        {
            Type gameType = AccessTools.TypeByName("scnGame");
            return AccessTools.Method(gameType, "Play", new[] { typeof(int), typeof(bool) });
        }

        private static void Postfix(int seqID)
        {
            try
            {
                if (!Main.Enabled || seqID <= 0)
                {
                    return;
                }
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                PropertyInfo isLevelEditor = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "isLevelEditor");
                if (isLevelEditor == null
                    || !Convert.ToBoolean(isLevelEditor.GetValue(null, null), CultureInfo.InvariantCulture))
                {
                    return;
                }
                Type vfxType = AccessTools.TypeByName("scrVfxPlus");
                PropertyInfo vfxInstance = vfxType == null ? null : AccessTools.Property(vfxType, "instance");
                object vfx = vfxInstance == null ? null : vfxInstance.GetValue(null, null);
                if (vfx == null)
                {
                    return;
                }
                PropertyInfo lmProperty = AccessTools.Property(adoBaseType, "lm");
                object lm = lmProperty == null ? null : lmProperty.GetValue(null, null);
                FieldInfo listFloorsField = lm == null ? null : AccessTools.Field(lm.GetType(), "listFloors");
                object floorsObject = listFloorsField == null ? null : listFloorsField.GetValue(lm);
                System.Collections.IList floors = floorsObject as System.Collections.IList;
                if (floors == null || seqID >= floors.Count)
                {
                    return;
                }
                object floor = floors[seqID];
                if (floor == null)
                {
                    return;
                }
                // 与检查点重生同口径：entryTimeAfterExtraBeats（含 Pause 的 extraBeats），
                // 属性缺失时退回 entryTime（CalculateFloorEntryTimes 在 ApplyEventsToFloors 内已算好）。
                double target;
                PropertyInfo afterExtra = AccessTools.Property(floor.GetType(), "entryTimeAfterExtraBeats");
                if (afterExtra != null)
                {
                    target = Convert.ToDouble(afterExtra.GetValue(floor, null), CultureInfo.InvariantCulture);
                }
                else
                {
                    FieldInfo entryTime = AccessTools.Field(floor.GetType(), "entryTime");
                    if (entryTime == null)
                    {
                        return;
                    }
                    target = Convert.ToDouble(entryTime.GetValue(floor), CultureInfo.InvariantCulture);
                }
                MethodInfo scrub = AccessTools.Method(vfx.GetType(), "ScrubToTime", new[] { typeof(float) });
                if (scrub == null)
                {
                    return;
                }
                scrub.Invoke(vfx, new object[] { (float)target });
                if (!_logged)
                {
                    _logged = true;
                    Main.LogDev("编辑器试玩快进：从第 " + seqID.ToString(CultureInfo.InvariantCulture)
                        + " 格开始，已把起点之前的事件 ScrubToTime("
                        + target.ToString("0.###", CultureInfo.InvariantCulture)
                        + "s)——与检查点重生同口径，避免隐藏/运镜事件第一帧齐爆。");
                }
            }
            catch (Exception error)
            {
                if (!_logged)
                {
                    _logged = true;
                    Main.LogDev("编辑器试玩快进跳过（不影响游戏）：" + error.Message);
                }
            }
        }
    }
}
