using System;
using System.Collections.Generic;
using System.Globalization;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.112：事件识别覆盖率面板的数据源。
    // SceneFfxEventExporter 导出时已经按 ffxPlusBase 扫过场景并统计「未映射」直方图，
    // 但只写进日志。这里把同一套映射集合抽成共享常量，面板按钮现场扫一遍当前场景，
    // 固定 6 行显示：未映射优先、无对应事件次之、已映射垫底。只读，不改谱面、不动场景。
    internal static class FfxCoverage
    {
        internal static readonly HashSet<string> MappedNames = new HashSet<string>
        {
            "ffxCheckpoint", "ffxSetHitsound", "ffxSetFilterPlus", "ffxFlashPlus",
            "ffxCameraPlus", "ffxMoveFloorPlus", "ffxRecolorFloorPlus", "ffxShakeScreenPlus",
            "ffxMoveDecorationsPlus", "ffxSpeed", "ffxPlusBase",
            "ffxCustomBackgroundPlus", "ffxScreenTilePlus", "ffxScreenScrollPlus", "ffxKillPlayer",
            "ffxScalePlanetsPlus", "ffxPlaySound", "ffxSetHoldsound", "ffxSetTextPlus",
            "ffxSetDefaultText", "ffxCallMethod", "ffxAddComponent", "ffxSetObjectPlus",
            "ffxSpriteMove", "ffxSpriteScale", "ffxFadeInPlus",
            "ffxFlash", "ffxJerkCam", "ffxCamRestore",
            "ffxHueSpriteTween", "ffxFadeIn", "ffxSpriteRotate",
        };

        // 不是漏映射：官方事件确实没有对应字段。
        // ffxSpeed 改 controller.d_speed（背景滚动/纹理动画时间），写成 SetSpeed 会把整谱时长算错；
        // ffxPulseMag 改 cam.pulsemagnitude（命中时相机脉冲），MoveCamera 没有这个字段。
        internal static readonly HashSet<string> NoEventNames = new HashSet<string> { "ffxSpeed", "ffxPulseMag" };

        private static readonly Dictionary<string, string> Targets = new Dictionary<string, string>
        {
            { "ffxCheckpoint", "Checkpoint" },
            { "ffxSetHitsound", "SetHitsound" },
            { "ffxSetFilterPlus", "SetFilter" },
            { "ffxFlashPlus", "Flash" },
            { "ffxCameraPlus", "MoveCamera" },
            { "ffxMoveFloorPlus", "MoveTrack" },
            { "ffxRecolorFloorPlus", "RecolorTrack" },
            { "ffxShakeScreenPlus", "ShakeScreen" },
            { "ffxMoveDecorationsPlus", "MoveDecorations" },
            { "ffxSpriteMove", "MoveDecorations" },
            { "ffxSpriteScale", "MoveDecorations" },
            { "ffxFadeInPlus", "MoveDecorations" },
            { "ffxCustomBackgroundPlus", "CustomBackground" },
            { "ffxScreenTilePlus", "ScreenTile" },
            { "ffxScreenScrollPlus", "ScreenScroll" },
            { "ffxKillPlayer", "KillPlayer" },
            { "ffxScalePlanetsPlus", "ScalePlanets" },
            { "ffxPlaySound", "PlaySound" },
            { "ffxSetHoldsound", "SetHoldSound" },
            { "ffxSetTextPlus", "SetText" },
            { "ffxSetDefaultText", "SetDefaultText" },
            { "ffxCallMethod", "CallMethod" },
            { "ffxAddComponent", "AddComponent" },
            { "ffxSetObjectPlus", "SetObject" },
            { "ffxFlash", "Flash" },
            { "ffxJerkCam", "MoveCamera" },
            { "ffxCamRestore", "MoveCamera" },
            { "ffxHueSpriteTween", "MoveDecorations" },
            { "ffxFadeIn", "MoveDecorations" },
            { "ffxSpriteRotate", "MoveDecorations" },
        };

        internal static string LastStatus { get; set; } = "未扫描；点「扫描当前场景」。";
        internal static string[] LastRows { get; set; } = new string[] { "", "", "", "", "", "" };

        private sealed class Row
        {
            internal int Rank;
            internal string Text;
        }

        internal static void Scan()
        {
            try
            {
                Type baseType = AccessTools.TypeByName("ffxPlusBase");
                if (baseType == null)
                {
                    LastStatus = "扫描失败：找不到 ffxPlusBase 类型。";
                    return;
                }
                Dictionary<string, int> mapped = new Dictionary<string, int>(StringComparer.Ordinal);
                Dictionary<string, int> noEvent = new Dictionary<string, int>(StringComparer.Ordinal);
                Dictionary<string, int> unmapped = new Dictionary<string, int>(StringComparer.Ordinal);
                foreach (UnityEngine.Object found in UnityEngine.Object.FindObjectsOfType(baseType, true))
                {
                    Component comp = found as Component;
                    if (comp == null || comp.GetType() == baseType)
                    {
                        continue;
                    }
                    string name = comp.GetType().Name;
                    if (MappedNames.Contains(name))
                    {
                        mapped[name] = mapped.TryGetValue(name, out int m) ? m + 1 : 1;
                    }
                    else if (NoEventNames.Contains(name))
                    {
                        noEvent[name] = noEvent.TryGetValue(name, out int n) ? n + 1 : 1;
                    }
                    else
                    {
                        unmapped[name] = unmapped.TryGetValue(name, out int u) ? u + 1 : 1;
                    }
                }

                List<Row> rows = new List<Row>();
                foreach (KeyValuePair<string, int> kv in unmapped)
                {
                    rows.Add(new Row
                    {
                        Rank = 0,
                        Text = "未映射 " + kv.Key + " ×" + Count(kv.Value) + "（原因：尚无映射规则）",
                    });
                }
                foreach (KeyValuePair<string, int> kv in noEvent)
                {
                    rows.Add(new Row
                    {
                        Rank = 1,
                        Text = "无对应事件 " + kv.Key + " ×" + Count(kv.Value) + "（官方事件无此字段）",
                    });
                }
                foreach (KeyValuePair<string, int> kv in mapped)
                {
                    string target = Targets.TryGetValue(kv.Key, out string t) ? t : "已映射";
                    rows.Add(new Row
                    {
                        Rank = 2,
                        Text = "已映射 " + kv.Key + " ×" + Count(kv.Value) + " → " + target,
                    });
                }
                rows.Sort((a, b) => a.Rank != b.Rank ? a.Rank.CompareTo(b.Rank) : string.CompareOrdinal(a.Text, b.Text));

                int total = Sum(mapped) + Sum(noEvent) + Sum(unmapped);
                LastStatus = "已扫描：" + Count(total) + " 个 ffx 组件；已映射 " + Count(Sum(mapped))
                    + " / 无对应事件 " + Count(Sum(noEvent)) + " / 未映射 " + Count(Sum(unmapped)) + "。";
                string[] lines = new string[LastRows.Length];
                for (int i = 0; i < lines.Length; i++)
                {
                    lines[i] = i < rows.Count ? rows[i].Text : "";
                }
                LastRows = lines;
            }
            catch (Exception e)
            {
                LastStatus = "扫描失败：" + e.GetType().Name + " " + e.Message;
            }
        }

        internal static void LogSummary()
        {
            Main.LogDev("[事件覆盖] " + LastStatus);
            foreach (string row in LastRows)
            {
                if (!string.IsNullOrEmpty(row))
                {
                    Main.LogDev("[事件覆盖] " + row);
                }
            }
        }

        private static int Sum(Dictionary<string, int> dict)
        {
            int total = 0;
            foreach (int v in dict.Values)
            {
                total += v;
            }
            return total;
        }

        private static string Count(int value)
        {
            return value.ToString(CultureInfo.InvariantCulture);
        }
    }
}
