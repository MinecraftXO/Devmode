using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 3.4.0 未接入项中「可安全联机」的部分，统一在这里做运行时实现：
    //   1) 逐判定键独立 hitsound —— 给每个楼层挂一个 ffxSetHitsound（按 isCCW 分左右手音色）
    //   2) 延迟校准 —— 写入 Persistence.inputOffset / visualOffset 与 scrConductor.currentPreset.inputOffset
    //   3) 色弱形状双编码 —— 用运行时生成的形状 Sprite 覆盖普通瓦片图标（按 isCCW 正方形/圆形）
    //   4) 按键重映射 —— 委托给 KeyRemap（见 KeyRemap.cs）
    // 全部由 UMM 面板「可访问性 & 练习」内的开关控制，关闭即还原。
    internal static class UnconnectedFeatures
    {
        private static bool bound;
        private static bool offBound;

        // scrFloor / scrLevelMaker / ffxSetHitsound
        private static Type scrFloorType;
        private static FieldInfo floorSetHitsound;
        private static FieldInfo floorIsCCW;
        private static FieldInfo floorIcon;
        private static MethodInfo floorSetIconSprite;
        private static MethodInfo floorUpdateIconSprite;

        private static Type ffxSetHitsoundType;
        private static FieldInfo fshGameSound;
        private static FieldInfo fshHitSound;
        private static FieldInfo fshVolume;

        private static PropertyInfo lmInstance;
        private static FieldInfo lmListFloors;

        // Persistence / scrConductor（offset）
        private static PropertyInfo persInputOffset;
        private static PropertyInfo persVisualOffset;
        private static FieldInfo conductorCurrentPreset;
        private static FieldInfo presetInputOffset;

        private static readonly Dictionary<object, Component> injected = new Dictionary<object, Component>();
        private static readonly List<Component> injectedList = new List<Component>();
        private static int lastFloorCount = -1;

        private static bool offsetsApplied;
        private static int appliedInput = int.MinValue;
        private static int appliedVisual = int.MinValue;
        private static bool origCaptured;
        private static float origPersInput;
        private static float origPersVisual;
        private static int origPresetInput;

        private static Sprite squareSprite;
        private static Sprite circleSprite;
        private static int lastShapeFloorCount = -1;
        private static bool shapeAppliedOnce;

        internal static void Initialize()
        {
            if (!bound)
            {
                bound = true;
                scrFloorType = AccessTools.TypeByName("scrFloor");
                ffxSetHitsoundType = AccessTools.TypeByName("ffxSetHitsound");
                Type lmType = AccessTools.TypeByName("scrLevelMaker");
                if (scrFloorType != null)
                {
                    floorSetHitsound = AccessTools.Field(scrFloorType, "setHitsound");
                    floorIsCCW = AccessTools.Field(scrFloorType, "isCCW");
                    floorIcon = AccessTools.Field(scrFloorType, "floorIcon");
                    floorSetIconSprite = AccessTools.Method(scrFloorType, "SetIconSprite", new[] { typeof(Sprite) });
                    floorUpdateIconSprite = AccessTools.Method(scrFloorType, "UpdateIconSprite", new[] { typeof(bool) });
                }
                if (ffxSetHitsoundType != null)
                {
                    fshGameSound = AccessTools.Field(ffxSetHitsoundType, "gameSound");
                    fshHitSound = AccessTools.Field(ffxSetHitsoundType, "hitSound");
                    fshVolume = AccessTools.Field(ffxSetHitsoundType, "volume");
                }
                if (lmType != null)
                {
                    lmInstance = AccessTools.Property(lmType, "instance");
                    lmListFloors = AccessTools.Field(lmType, "listFloors");
                }
            }

            if (!offBound)
            {
                offBound = true;
                Type persType = AccessTools.TypeByName("Persistence");
                if (persType != null)
                {
                    persInputOffset = AccessTools.Property(persType, "inputOffset");
                    persVisualOffset = AccessTools.Property(persType, "visualOffset");
                }
                Type condType = AccessTools.TypeByName("scrConductor");
                if (condType != null)
                {
                    conductorCurrentPreset = AccessTools.Field(condType, "currentPreset");
                    if (conductorCurrentPreset != null)
                        presetInputOffset = conductorCurrentPreset.FieldType.GetField("inputOffset");
                }
            }
        }

        internal static void ApplyAll(Settings s)
        {
            Initialize();
            KeyRemap.Apply(s);
            ApplyPerKeyHitsound(s);
            ApplyOffsets(s);
            ApplyColorblindShapes(s);
        }

        internal static void RestoreAll()
        {
            KeyRemap.Restore();
            RemovePerKeyHitsound();
            RestoreOffsets();
            RestoreIcons();
        }

        // ---------------- 逐判定键 hitsound ----------------

        private static bool HitsoundBound =>
            bound && scrFloorType != null && ffxSetHitsoundType != null && floorSetHitsound != null &&
            floorIsCCW != null && fshGameSound != null && fshHitSound != null && fshVolume != null &&
            lmInstance != null && lmListFloors != null;

        private static void ApplyPerKeyHitsound(Settings s)
        {
            if (!s.EnableAccessibility || !s.EnablePerKeyHitsound)
            {
                RemovePerKeyHitsound();
                return;
            }
            if (!HitsoundBound)
                return;

            object lm = lmInstance.GetValue(null);
            if (lm == null || (lm is UnityEngine.Object o && o == null))
                return;
            IList floors = lmListFloors.GetValue(lm) as IList;
            if (floors == null)
                return;

            if (floors.Count != lastFloorCount)
            {
                injected.Clear();
                injectedList.Clear();
                lastFloorCount = floors.Count;
            }
            else if (Time.frameCount % 60 == 0)
            {
                PruneInjected();
            }

            for (int i = 1; i < floors.Count - 1; i++)
            {
                object floor = floors[i];
                if (floor == null || (floor is UnityEngine.Object fo && fo == null))
                    continue;
                if (injected.ContainsKey(floor))
                    continue;
                object existing = floorSetHitsound.GetValue(floor);
                if (existing != null && !(existing is UnityEngine.Object eo && eo == null))
                    continue; // 尊重谱面自带 SetHitsound 事件

                bool ccw = Convert.ToBoolean(floorIsCCW.GetValue(floor));
                int sound = ccw ? s.RightHandHitsound : s.LeftHandHitsound;
                Component comp = AddHitsound(floor, sound);
                if (comp != null)
                {
                    injected[floor] = comp;
                    injectedList.Add(comp);
                }
            }
        }

        private static void PruneInjected()
        {
            if (injected.Count == 0)
                return;
            List<object> dead = null;
            foreach (object key in injected.Keys)
            {
                UnityEngine.Object u = key as UnityEngine.Object;
                if (u == null)
                {
                    if (dead == null)
                        dead = new List<object>();
                    dead.Add(key);
                }
            }
            if (dead == null)
                return;
            foreach (object key in dead)
            {
                injected.Remove(key);
            }
            injectedList.RemoveAll(c => c == null);
        }

        private static Component AddHitsound(object floor, int sound)
        {
            try
            {
                Component f = floor as Component;
                if (f == null)
                    return null;
                Component comp = f.gameObject.AddComponent(ffxSetHitsoundType) as Component;
                if (comp == null)
                    return null;
                fshGameSound.SetValue(comp, Enum.ToObject(fshGameSound.FieldType, 0)); // GameSound.Hitsound
                fshHitSound.SetValue(comp, Enum.ToObject(fshHitSound.FieldType, sound));
                fshVolume.SetValue(comp, 1f);
                floorSetHitsound.SetValue(floor, comp);
                return comp;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static void RemovePerKeyHitsound()
        {
            if (injectedList.Count == 0)
                return;
            foreach (Component comp in injectedList)
            {
                try
                {
                    if (comp != null)
                        UnityEngine.Object.Destroy(comp);
                }
                catch (Exception)
                {
                }
            }
            injected.Clear();
            injectedList.Clear();
            lastFloorCount = -1;
        }

        // ---------------- 延迟校准 offset ----------------

        private static void ApplyOffsets(Settings s)
        {
            if (!s.EnableAccessibility || !s.EnableLatencyCalibration)
            {
                RestoreOffsets();
                return;
            }

            if (offsetsApplied && appliedInput == s.CalibrationInputOffsetMs && appliedVisual == s.CalibrationVisualOffsetMs)
                return;

            if (!origCaptured)
                CaptureOffsets();

            WriteOffsets(s.CalibrationInputOffsetMs, s.CalibrationVisualOffsetMs);
            offsetsApplied = true;
            appliedInput = s.CalibrationInputOffsetMs;
            appliedVisual = s.CalibrationVisualOffsetMs;
        }

        private static void CaptureOffsets()
        {
            origCaptured = true;
            try
            {
                if (persInputOffset != null)
                    origPersInput = Convert.ToSingle(persInputOffset.GetValue(null, null));
                if (persVisualOffset != null)
                    origPersVisual = Convert.ToSingle(persVisualOffset.GetValue(null, null));
                if (conductorCurrentPreset != null && presetInputOffset != null)
                {
                    object boxed = conductorCurrentPreset.GetValue(null);
                    origPresetInput = boxed == null ? 0 : Convert.ToInt32(presetInputOffset.GetValue(boxed));
                }
            }
            catch (Exception)
            {
            }
        }

        private static void WriteOffsets(int inputMs, int visualMs)
        {
            try
            {
                if (persInputOffset != null)
                    persInputOffset.SetValue(null, inputMs / 1000f, null);
                if (persVisualOffset != null)
                    persVisualOffset.SetValue(null, visualMs / 1000f, null);
                if (conductorCurrentPreset != null && presetInputOffset != null)
                {
                    object boxed = conductorCurrentPreset.GetValue(null);
                    if (boxed != null)
                    {
                        presetInputOffset.SetValue(boxed, inputMs);
                        conductorCurrentPreset.SetValue(null, boxed);
                    }
                }
            }
            catch (Exception)
            {
            }
        }

        private static void RestoreOffsets()
        {
            if (!offsetsApplied)
                return;
            try
            {
                if (origCaptured)
                {
                    if (persInputOffset != null)
                        persInputOffset.SetValue(null, origPersInput, null);
                    if (persVisualOffset != null)
                        persVisualOffset.SetValue(null, origPersVisual, null);
                    if (conductorCurrentPreset != null && presetInputOffset != null)
                    {
                        object boxed = conductorCurrentPreset.GetValue(null);
                        if (boxed != null)
                        {
                            presetInputOffset.SetValue(boxed, origPresetInput);
                            conductorCurrentPreset.SetValue(null, boxed);
                        }
                    }
                }
            }
            catch (Exception)
            {
            }
            offsetsApplied = false;
            appliedInput = int.MinValue;
            appliedVisual = int.MinValue;
        }

        // ---------------- 色弱形状双编码（瓦片图标） ----------------

        private static void ApplyColorblindShapes(Settings s)
        {
            if (!s.EnableAccessibility || !s.EnableColorblindShapes)
                return;
            if (!bound || floorSetIconSprite == null || floorIcon == null || floorIsCCW == null || lmInstance == null || lmListFloors == null)
                return;

            object lm = lmInstance.GetValue(null);
            if (lm == null || (lm is UnityEngine.Object o && o == null))
                return;
            IList floors = lmListFloors.GetValue(lm) as IList;
            if (floors == null)
                return;

            EnsureShapes();
            if (squareSprite == null || circleSprite == null)
                return;

            if (floors.Count == lastShapeFloorCount)
            {
                if (shapeAppliedOnce && Time.frameCount % 30 != 0)
                    return;
            }
            lastShapeFloorCount = floors.Count;
            shapeAppliedOnce = true;

            for (int i = 0; i < floors.Count; i++)
            {
                object floor = floors[i];
                if (floor == null || (floor is UnityEngine.Object fo && fo == null))
                    continue;
                // 只覆盖无特殊图标的普通瓦片，避免抹掉涡旋/检查点等提示
                int icon = Convert.ToInt32(floorIcon.GetValue(floor));
                if (icon != 0)
                    continue;
                bool ccw = Convert.ToBoolean(floorIsCCW.GetValue(floor));
                try
                {
                    floorSetIconSprite.Invoke(floor, new object[] { ccw ? circleSprite : squareSprite });
                }
                catch (Exception)
                {
                }
            }
        }

        private static void RestoreIcons()
        {
            if (!bound || floorUpdateIconSprite == null || lmInstance == null || lmListFloors == null)
                return;
            try
            {
                object lm = lmInstance.GetValue(null);
                if (lm == null || (lm is UnityEngine.Object o && o == null))
                    return;
                IList floors = lmListFloors.GetValue(lm) as IList;
                if (floors == null)
                    return;
                for (int i = 0; i < floors.Count; i++)
                {
                    object floor = floors[i];
                    if (floor == null || (floor is UnityEngine.Object fo && fo == null))
                        continue;
                    try
                    {
                        floorUpdateIconSprite.Invoke(floor, new object[] { true });
                    }
                    catch (Exception)
                    {
                    }
                }
            }
            catch (Exception)
            {
            }
        }

        private static void EnsureShapes()
        {
            if (squareSprite == null)
                squareSprite = BuildShape(false);
            if (circleSprite == null)
                circleSprite = BuildShape(true);
        }

        private static Sprite BuildShape(bool circle)
        {
            const int size = 32;
            Texture2D tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            Color32[] px = new Color32[size * size];
            float c = (size - 1) / 2f;
            float r = size * 0.44f;
            float boxMin = size * 0.16f;
            float boxMax = size * 0.84f;
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    bool on;
                    if (circle)
                    {
                        float dx = x - c;
                        float dy = y - c;
                        on = dx * dx + dy * dy <= r * r;
                    }
                    else
                    {
                        on = x >= boxMin && x <= boxMax && y >= boxMin && y <= boxMax;
                    }
                    px[y * size + x] = on ? new Color32(255, 255, 255, 255) : new Color32(0, 0, 0, 0);
                }
            }
            tex.SetPixels32(px);
            tex.Apply();
            return Sprite.Create(tex, new Rect(0f, 0f, size, size), new Vector2(0.5f, 0.5f), size);
        }
    }
}
