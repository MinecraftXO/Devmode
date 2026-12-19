using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    // 可访问性 & 练习类选项：背景变暗、Hitsound 音量、色弱调色板已接运行时；
    // 其余选项在 Settings / UMM 面板「可访问性 & 练习」里可见，待接游戏运行时 API 后再联机生效。
    internal static class QualityOfLifeOverrides
    {
        private sealed class LevelSettingsState
        {
            internal string BackgroundColor;
            internal bool ShowDefaultBG;
            internal string BgImage;
            internal int HitsoundVolume;
            internal string TrackColor;
            internal string SecondaryTrackColor;
        }

        private static FieldInfo scnGameInstanceField;
        private static FieldInfo levelDataField;
        private static FieldInfo levelSettingsField;
        private static FieldInfo lsBackgroundColor;
        private static FieldInfo lsShowDefaultBG;
        private static FieldInfo lsBgImage;
        private static FieldInfo lsHitsoundVolume;
        private static FieldInfo lsTrackColor;
        private static FieldInfo lsSecondaryTrackColor;
        private static bool initialized;

        private static readonly Dictionary<object, LevelSettingsState> captured = new Dictionary<object, LevelSettingsState>();

        internal static void Initialize()
        {
            if (initialized)
            {
                return;
            }

            Type scnGameType = AccessTools.TypeByName("scnGame");
            Type levelDataType = AccessTools.TypeByName("ADOFAI.LevelData");
            if (scnGameType == null || levelDataType == null)
            {
                return;
            }

            scnGameInstanceField = AccessTools.Field(scnGameType, "instance");
            levelDataField = AccessTools.Field(scnGameType, "levelData");
            levelSettingsField = AccessTools.Field(levelDataType, "levelSettings");
            if (levelSettingsField == null)
            {
                return;
            }

            Type levelSettingsType = levelSettingsField.FieldType;
            lsBackgroundColor = AccessTools.Field(levelSettingsType, "backgroundColor");
            lsShowDefaultBG = AccessTools.Field(levelSettingsType, "showDefaultBGIfNoImage");
            lsBgImage = AccessTools.Field(levelSettingsType, "bgImage");
            lsHitsoundVolume = AccessTools.Field(levelSettingsType, "hitsoundVolume");
            lsTrackColor = AccessTools.Field(levelSettingsType, "trackColor");
            lsSecondaryTrackColor = AccessTools.Field(levelSettingsType, "secondaryTrackColor");
            initialized = scnGameInstanceField != null && levelDataField != null
                && lsBackgroundColor != null && lsShowDefaultBG != null && lsBgImage != null
                && lsHitsoundVolume != null && lsTrackColor != null && lsSecondaryTrackColor != null;
        }

        internal static void ApplyAll(Settings settings)
        {
            Initialize();
            if (!initialized)
            {
                return;
            }

            if (!settings.EnableAccessibility)
            {
                RestoreAll();
                return;
            }

            object scnGame = scnGameInstanceField.GetValue(null);
            if (scnGame == null || (scnGame is UnityEngine.Object unityObject && unityObject == null))
            {
                return;
            }

            object levelData = levelDataField.GetValue(scnGame);
            if (levelData == null)
            {
                return;
            }

            object levelSettings = levelSettingsField.GetValue(levelData);
            if (levelSettings == null)
            {
                return;
            }

            if (!captured.TryGetValue(levelSettings, out LevelSettingsState state))
            {
                state = new LevelSettingsState
                {
                    BackgroundColor = AsString(lsBackgroundColor.GetValue(levelSettings)),
                    ShowDefaultBG = Convert.ToBoolean(lsShowDefaultBG.GetValue(levelSettings)),
                    BgImage = AsString(lsBgImage.GetValue(levelSettings)),
                    HitsoundVolume = Convert.ToInt32(lsHitsoundVolume.GetValue(levelSettings)),
                    TrackColor = AsString(lsTrackColor.GetValue(levelSettings)),
                    SecondaryTrackColor = AsString(lsSecondaryTrackColor.GetValue(levelSettings)),
                };
                captured[levelSettings] = state;
            }

            // 背景变暗 / 隐藏：压黑背景、关默认背景块、清背景图。
            if (settings.EnableBackgroundDim)
            {
                lsBackgroundColor.SetValue(levelSettings, "000000");
                lsShowDefaultBG.SetValue(levelSettings, false);
                lsBgImage.SetValue(levelSettings, string.Empty);
            }
            else
            {
                lsBackgroundColor.SetValue(levelSettings, state.BackgroundColor);
                lsShowDefaultBG.SetValue(levelSettings, state.ShowDefaultBG);
                lsBgImage.SetValue(levelSettings, state.BgImage);
            }

            // Hitsound 音量（全局）。
            lsHitsoundVolume.SetValue(levelSettings, Clamp(settings.HitsoundVolume, 0, 150));

            // 色弱友好球轨配色覆盖。
            if (settings.EnableColorblindPalette)
            {
                lsTrackColor.SetValue(levelSettings, ToHex(settings.ColorblindTrackR, settings.ColorblindTrackG, settings.ColorblindTrackB));
                lsSecondaryTrackColor.SetValue(levelSettings, ToHex(settings.ColorblindSecondaryR, settings.ColorblindSecondaryG, settings.ColorblindSecondaryB));
            }
            else
            {
                lsTrackColor.SetValue(levelSettings, state.TrackColor);
                lsSecondaryTrackColor.SetValue(levelSettings, state.SecondaryTrackColor);
            }

            // 待接游戏运行时 API：EnableColorblindShapes / EnableReducedMotion / EnableHudHide /
            // EnablePerKeyHitsound / EnableKeyRemap / EnableSegmentLoop / EnableLatencyCalibration /
            // EnableTrailAdjust / EnableLevelNotes。
        }

        internal static void RestoreAll()
        {
            captured.Clear();
        }

        private static string AsString(object value) => value == null ? string.Empty : value.ToString();

        private static int Clamp(int value, int min, int max) => Math.Max(min, Math.Min(max, value));

        private static string ToHex(float r, float g, float b)
        {
            int ri = Math.Max(0, Math.Min(255, (int)Math.Round(r * 255f, MidpointRounding.AwayFromZero)));
            int gi = Math.Max(0, Math.Min(255, (int)Math.Round(g * 255f, MidpointRounding.AwayFromZero)));
            int bi = Math.Max(0, Math.Min(255, (int)Math.Round(b * 255f, MidpointRounding.AwayFromZero)));
            return ri.ToString("x2", CultureInfo.InvariantCulture)
                + gi.ToString("x2", CultureInfo.InvariantCulture)
                + bi.ToString("x2", CultureInfo.InvariantCulture);
        }
    }
}
