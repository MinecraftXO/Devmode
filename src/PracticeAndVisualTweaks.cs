using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    // 实测可安全联机的练习/视觉类选项：
    //  - 减弱动态/屏幕震动：拦截 Screenshake.Shake
    //  - 行星拖尾长度/粗细：PlanetRenderer.tailParticles（ParticleSystem.startLifetime / startSize，反射操作避免裁剪的 UnityEngine）
    //  - 隐藏 HUD：RDC.noHud
    //  - 段落循环练习：scrController.currentFloorID 到达终点后 Scrub 回起点
    internal static class PracticeAndVisualTweaks
    {
        internal static bool ReducedMotionEnabled;

        private static PropertyInfo rdcNoHud;
        private static Type scrControllerType;
        private static PropertyInfo scInstance;
        private static FieldInfo curFloorId;
        private static MethodInfo scrubMethod;
        private static MemberInfo planetarySystemProperty;
        private static FieldInfo planetListField;
        private static FieldInfo planetRendererField;
        private static FieldInfo tailParticlesField;
        private static FieldInfo dummyPlanetsField;
        private static bool playBound;

        // 反射缓存（ParticleSystem 不在编译期引用里）
        private static PropertyInfo psMainProp;
        private static PropertyInfo mainLifeProp;
        private static PropertyInfo mainSizeProp;
        private static Type mmcType;
        private static PropertyInfo mmcConstantProp;
        private static ConstructorInfo mmcCtor;
        private static bool particleReflectionBound;

        private static readonly Dictionary<object, float> trailOrigLifetime = new Dictionary<object, float>();
        private static readonly Dictionary<object, float> trailOrigSize = new Dictionary<object, float>();
        private static float lastTrailScale = -1f;
        private static bool lastTrailOn;

        internal static void Initialize()
        {
            if (!playBound)
            {
                Type rdcType = AccessTools.TypeByName("RDC");
                if (rdcType != null)
                {
                    rdcNoHud = AccessTools.Property(rdcType, "noHud");
                }

                scrControllerType = AccessTools.TypeByName("scrController");
                Type planetRendererType = AccessTools.TypeByName("PlanetRenderer");
                Type planetarySystemType = AccessTools.TypeByName("PlanetarySystem");
                Type scrPlanetType = AccessTools.TypeByName("scrPlanet");
                if (scrControllerType != null && planetRendererType != null && planetarySystemType != null && scrPlanetType != null)
                {
                    scInstance = AccessTools.Property(scrControllerType, "instance");
                    curFloorId = AccessTools.Field(scrControllerType, "currentFloorID");
                    scrubMethod = AccessTools.Method(scrControllerType, "Scrub", new[] { typeof(int), typeof(bool) });
                    planetarySystemProperty = GameBindings.GetMember(scrControllerType, "planetarySystem");
                    planetListField = AccessTools.Field(planetarySystemType, "planetList");
                    planetRendererField = AccessTools.Field(scrPlanetType, "planetRenderer");
                    tailParticlesField = AccessTools.Field(planetRendererType, "tailParticles");
                    dummyPlanetsField = AccessTools.Field(scrControllerType, "dummyPlanets");
                }

                playBound = rdcNoHud != null && scInstance != null && curFloorId != null && scrubMethod != null
                    && planetarySystemProperty != null && planetListField != null && planetRendererField != null
                    && tailParticlesField != null;
            }

            if (!particleReflectionBound)
            {
                particleReflectionBound = true;
                Type psType = AccessTools.TypeByName("UnityEngine.ParticleSystem");
                if (psType != null)
                {
                    psMainProp = psType.GetProperty("main");
                    if (psMainProp != null)
                    {
                        Type mainType = psMainProp.PropertyType;
                        mainLifeProp = mainType.GetProperty("startLifetime");
                        mainSizeProp = mainType.GetProperty("startSize");
                    }

                    mmcType = AccessTools.TypeByName("UnityEngine.ParticleSystem+MinMaxCurve");
                    if (mmcType != null)
                    {
                        mmcConstantProp = mmcType.GetProperty("constant");
                        mmcCtor = mmcType.GetConstructor(new[] { typeof(float) });
                    }
                }
            }
        }

        internal static void ApplyAll(Settings settings)
        {
            Initialize();
            ReducedMotionEnabled = settings.EnableReducedMotion;

            if (playBound && rdcNoHud != null)
            {
                rdcNoHud.SetValue(null, settings.EnableHudHide);
            }

            ApplyTrail(settings);
            ApplySegmentLoop(settings);
        }

        private static List<object> CollectPlanetRenderers(object controller)
        {
            List<object> result = new List<object>();
            object system = GameBindings.GetMemberValue(planetarySystemProperty, controller);
            if (system != null && !(system is UnityEngine.Object uo && uo == null))
            {
                IList planets = planetListField.GetValue(system) as IList;
                if (planets != null)
                {
                    foreach (object planet in planets)
                    {
                        if (planet == null)
                        {
                            continue;
                        }

                        object renderer = planetRendererField.GetValue(planet);
                        if (renderer != null && !(renderer is UnityEngine.Object ru && ru == null))
                        {
                            result.Add(renderer);
                        }
                    }
                }
            }

            if (dummyPlanetsField != null)
            {
                IList dummies = dummyPlanetsField.GetValue(controller) as IList;
                if (dummies != null)
                {
                    foreach (object dummy in dummies)
                    {
                        if (dummy != null && !(dummy is UnityEngine.Object ru && ru == null))
                        {
                            result.Add(dummy);
                        }
                    }
                }
            }

            return result;
        }

        private static void ApplyTrail(Settings settings)
        {
            if (!playBound || psMainProp == null || mainLifeProp == null || mmcType == null || mmcConstantProp == null || mmcCtor == null)
            {
                lastTrailScale = -1f;
                return;
            }

            object controller = scInstance.GetValue(null);
            if (controller == null || (controller is UnityEngine.Object uo && uo == null))
            {
                lastTrailScale = -1f;
                return;
            }

            List<object> renderers = CollectPlanetRenderers(controller);
            if (renderers.Count == 0)
            {
                lastTrailScale = -1f;
                return;
            }

            if (settings.EnableTrailAdjust == lastTrailOn && Math.Abs(settings.TrailScale - lastTrailScale) < 0.001f)
            {
                return;
            }

            lastTrailOn = settings.EnableTrailAdjust;
            lastTrailScale = settings.TrailScale;

            foreach (object pr in renderers)
            {
                object tp = tailParticlesField.GetValue(pr);
                if (tp == null)
                {
                    continue;
                }

                object main = psMainProp.GetValue(tp, null);
                if (main == null)
                {
                    continue;
                }

                if (!trailOrigLifetime.ContainsKey(pr))
                {
                    object mmc = mainLifeProp.GetValue(main, null);
                    trailOrigLifetime[pr] = Convert.ToSingle(mmcConstantProp.GetValue(mmc, null));
                }

                if (!trailOrigSize.ContainsKey(pr))
                {
                    object mmc = mainSizeProp.GetValue(main, null);
                    trailOrigSize[pr] = Convert.ToSingle(mmcConstantProp.GetValue(mmc, null));
                }

                float life = settings.EnableTrailAdjust
                    ? Math.Max(0f, trailOrigLifetime[pr] * settings.TrailScale)
                    : trailOrigLifetime[pr];
                float size = settings.EnableTrailAdjust
                    ? Math.Max(0f, trailOrigSize[pr] * settings.TrailScale)
                    : trailOrigSize[pr];

                mainLifeProp.SetValue(main, Activator.CreateInstance(mmcType, life), null);
                mainSizeProp.SetValue(main, Activator.CreateInstance(mmcType, size), null);
            }
        }

        private static void ApplySegmentLoop(Settings settings)
        {
            if (!settings.EnableSegmentLoop || !playBound)
            {
                return;
            }

            if (settings.LoopEndFloor <= settings.LoopStartFloor)
            {
                return;
            }

            object controller = scInstance.GetValue(null);
            if (controller == null || (controller is UnityEngine.Object uo && uo == null))
            {
                return;
            }

            int cur = Convert.ToInt32(curFloorId.GetValue(controller));
            if (cur >= settings.LoopEndFloor)
            {
                scrubMethod.Invoke(controller, new object[] { settings.LoopStartFloor, false });
            }
        }

        internal static void RestoreAll()
        {
            ReducedMotionEnabled = false;
            Initialize();
            if (playBound && rdcNoHud != null)
            {
                rdcNoHud.SetValue(null, false);
            }

            lastTrailScale = -1f;
            lastTrailOn = false;
            trailOrigLifetime.Clear();
            trailOrigSize.Clear();
        }
    }

    [HarmonyPatch]
    internal static class PracticeAndVisualPatches
    {
        [HarmonyTargetMethod]
        private static MethodBase Target_ScreenshakeShake()
        {
            Type t = AccessTools.TypeByName("Screenshake");
            return t == null ? null : AccessTools.Method(t, "Shake", new[] { typeof(float) });
        }

        [HarmonyPrefix]
        private static bool Prefix_ScreenshakeShake(float multi)
        {
            return !PracticeAndVisualTweaks.ReducedMotionEnabled;
        }
    }
}
