using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal static class GameplayOverrides
    {
        private sealed class ConductorState
        {
            internal object Conductor;
            internal float OriginalBpm;
            internal float LastAppliedBpm = float.NaN;
            internal bool WasApplied;
            internal readonly Dictionary<FieldInfo, float> OriginalPitches = new Dictionary<FieldInfo, float>();
        }

        private sealed class PlanetState
        {
            internal object System;
            internal int OriginalCount;
            internal readonly Dictionary<object, Color> OriginalColors = new Dictionary<object, Color>();
            internal bool ColorsApplied;
            internal Color LastFirstColor;
            internal Color LastSecondColor;
            internal int LastRequestedCount;
        }

        private static readonly Dictionary<object, ConductorState> conductors = new Dictionary<object, ConductorState>();
        private static readonly Dictionary<object, PlanetState> planetSystems = new Dictionary<object, PlanetState>();
        private static PropertyInfo conductorProperty;
        private static FieldInfo conductorBpm;
        private static List<FieldInfo> conductorSongs;
        private static PropertyInfo controllerProperty;
        private static FieldInfo controllerSetupComplete;
        private static FieldInfo controllerCutscene;
        private static MemberInfo planetarySystemProperty;
        private static FieldInfo planetList;
        private static FieldInfo planetRenderer;
        private static MethodInfo setNumPlanets;
        private static MethodInfo setPlanetColor;
        private static FieldInfo hitMargin;
        private static FieldInfo systemChosenPlanet;
        private static FieldInfo hitText;
        private static PropertyInfo hitTextValue;
        private static FieldInfo foolJokerField;
        private static bool originalFoolJoker;
        private static FieldInfo foolSwirlField;
        private static bool originalFoolSwirl;
        private static bool initialized;

        internal static void Initialize()
        {
            if (initialized)
            {
                return;
            }

            Type adoBase = RequireType("ADOBase");
            Type conductor = RequireType("scrConductor");
            Type controller = RequireType("scrController");
            Type planetarySystem = RequireType("PlanetarySystem");
            Type planet = RequireType("scrPlanet");
            Type renderer = RequireType("PlanetRenderer");
            Type hitMesh = RequireType("scrHitTextMesh");

            conductorProperty = AccessTools.Property(adoBase, "conductor");
            conductorBpm = AccessTools.Field(conductor, "bpm");
            // song3 是 3.x 才有的第三音轨，2.9.8 只有 song / song2 —— 有几个收几个，缺的不让整块绑定抛异常。
            conductorSongs = new List<FieldInfo>();
            foreach (string songFieldName in new[] { "song", "song2", "song3" })
            {
                FieldInfo songField = AccessTools.Field(conductor, songFieldName);
                if (songField != null)
                {
                    conductorSongs.Add(songField);
                }
            }
            if (conductorSongs.Count == 0)
            {
                throw new MissingFieldException(conductor.FullName, "song");
            }
            controllerProperty = AccessTools.Property(controller, "instance");
            planetarySystemProperty = GameBindings.GetMember(controller, "planetarySystem");
            controllerSetupComplete = RequireField(controller, "setupComplete");
            controllerCutscene = RequireField(controller, "isCutscene");
            planetList = RequireField(planetarySystem, "planetList");
            planetRenderer = RequireField(planet, "planetRenderer");
            setNumPlanets = RequireMethod(planetarySystem, "SetNumPlanets");
            setPlanetColor = RequireMethod(renderer, "SetPlanetColor", typeof(Color));
            hitMargin = RequireField(hitMesh, "hitMargin");
            hitText = RequireField(hitMesh, "text");
            foolJokerField = RequireField(RequireType("GCS"), "FOOL_JOKER");
            foolSwirlField = RequireField(RequireType("GCS"), "FOOL_SWIRL");
            initialized = true;
            systemChosenPlanet = RequireField(planetarySystem, "chosenPlanet");
        }

        internal static MethodBase MinAngleMarginGetter()
        {
            return MarginGetter("_minAngleMargin");
        }

        internal static MethodBase HoldMarginGetter()
        {
            return MarginGetter("_holdMargin");
        }

        // 判定余量属性 3.x 在 scrPlayer 上，2.9.8 在 scrController 上（2.9.8 根本没有 scrPlayer 类型）。
        // 按候选类型依次找，找不到返回 null ⇒ 该补丁类跳过（不影响其余功能）。
        private static MethodBase MarginGetter(string propertyName)
        {
            foreach (string typeName in new[] { "scrPlayer", "scrController" })
            {
                Type type = AccessTools.TypeByName(typeName);
                if (type == null)
                {
                    continue;
                }

                PropertyInfo property = AccessTools.Property(type, propertyName);
                if (property != null)
                {
                    return property.GetGetMethod(true);
                }
            }

            return null;
        }

        internal static void Update(Settings settings, UnityModManager.ModEntry.ModLogger logger)
        {
            Initialize();
            ApplyConductor(settings);
            // PlanetarySystem.SetNumPlanets/SetPlanetColor are unsafe during live gameplay; keep the chain untouched.
            if (!settings.EnableGameplayOverrides)
            {
                RestoreAll();
            }
            ApplyAprilFoolJoker(settings);
        }

        internal static void RestoreAll()
        {
            foreach (ConductorState state in conductors.Values)
            {
                try
                {
                    conductorBpm.SetValue(state.Conductor, state.OriginalBpm);
                    foreach (KeyValuePair<FieldInfo, float> pair in state.OriginalPitches)
                    {
                        AudioSource source = pair.Key.GetValue(state.Conductor) as AudioSource;
                        if (source != null)
                        {
                            source.pitch = pair.Value;
                        }
                    }
                }
                catch (Exception)
                {
                    // Unity may destroy the conductor during a scene transition.
                }
            }

            foreach (PlanetState state in planetSystems.Values)
            {
                try
                {
                    setNumPlanets.Invoke(state.System, new object[] { state.OriginalCount, systemChosenPlanet.GetValue(state.System), -1 });
                    foreach (KeyValuePair<object, Color> pair in state.OriginalColors)
                    {
                        setPlanetColor.Invoke(pair.Key, new object[] { pair.Value });
                    }
                }
                catch (Exception)
                {
                    // Scene unload can destroy a planet before restoration.
                }
            }

            conductors.Clear();
            planetSystems.Clear();
        }

        internal static void AdjustMargin(ref double result)
        {
            if (Main.Enabled && Main.Settings.EnableGameplayOverrides && Main.Settings.EnableJudgmentWindow)
            {
                result *= Clamp(Main.Settings.JudgmentWindowScale, 0.1f, 5f);
            }
        }

        internal static void AdjustHitText(object instance)
        {
            if (!Main.Enabled || !Main.Settings.EnableGameplayOverrides || !Main.Settings.EnableJudgmentText)
            {
                return;
            }

            object margin = hitMargin.GetValue(instance);
            string key = margin == null ? string.Empty : margin.ToString();
            string replacement = GetHitText(key, Main.Settings);
            if (string.IsNullOrEmpty(replacement))
            {
                return;
            }

            object textObject = hitText.GetValue(instance);
            if (textObject == null)
            {
                return;
            }

            PropertyInfo valueProperty = hitTextValue;
            if (valueProperty == null || valueProperty.DeclaringType != textObject.GetType())
            {
                valueProperty = textObject.GetType().GetProperty("text", BindingFlags.Instance | BindingFlags.Public);
                hitTextValue = valueProperty;
            }
            if (valueProperty != null && valueProperty.CanWrite)
            {
                valueProperty.SetValue(textObject, replacement, null);
            }
        }

        private static void ApplyConductor(Settings settings)
        {
            object conductor = conductorProperty.GetValue(null, null);
            if (conductor is UnityEngine.Object unityObject && unityObject == null)
            {
                conductor = null;
            }
            if (conductor == null)
            {
                return;
            }

            ConductorState state;
            if (!conductors.TryGetValue(conductor, out state))
            {
                state = new ConductorState { Conductor = conductor, OriginalBpm = Convert.ToSingle(conductorBpm.GetValue(conductor)) };
                foreach (FieldInfo field in conductorSongs)
                {
                    AudioSource source = field.GetValue(conductor) as AudioSource;
                    if (source != null)
                    {
                        state.OriginalPitches[field] = source.pitch;
                    }
                }
                conductors[conductor] = state;
            }

            bool bpmDeltaActive = settings.EnableBpmDelta && Math.Abs(settings.BpmDelta) > 0.001f;
            bool overrideActive = (settings.EnableSpeedOverride && Math.Abs(settings.PlaybackSpeed - 1f) > 0.001f)
                || (settings.EnableBpmOverride && settings.BpmOverride > 0f)
                || bpmDeltaActive;
            if (!overrideActive)
            {
                // 仅在确有倍速/BPM 覆盖时才碰 conductor；无覆盖时还原一次即退出，
                // 避免每帧调用 bpm setter（setter 会重算内部计时，可能把行星卡在终点）。
                if (state.WasApplied)
                {
                    conductorBpm.SetValue(conductor, state.OriginalBpm);
                    foreach (KeyValuePair<FieldInfo, float> pair in state.OriginalPitches)
                    {
                        AudioSource source = pair.Key.GetValue(conductor) as AudioSource;
                        if (source != null)
                        {
                            source.pitch = pair.Value;
                        }
                    }
                    state.WasApplied = false;
                }
                return;
            }

            float speed = settings.EnableSpeedOverride ? Clamp(settings.PlaybackSpeed, 0.25f, 3f) : 1f;
            float bpm;
            if (settings.EnableBpmOverride && settings.BpmOverride > 0f)
            {
                bpm = Clamp(settings.BpmOverride, 20f, 1000f);
            }
            else if (bpmDeltaActive)
            {
                // 相对调整：以关卡原始 BPM 为基准增减（部分谱面需要把 BPM 减 50）。
                bpm = Clamp(state.OriginalBpm + settings.BpmDelta, 20f, 1000f);
            }
            else
            {
                bpm = state.OriginalBpm;
            }

            conductorBpm.SetValue(conductor, bpm * speed);
            state.LastAppliedBpm = bpm * speed;
            foreach (FieldInfo field in conductorSongs)
            {
                AudioSource source = field.GetValue(conductor) as AudioSource;
                float originalPitch;
                if (source != null && state.OriginalPitches.TryGetValue(field, out originalPitch))
                {
                    source.pitch = originalPitch * speed;
                }
            }
            state.WasApplied = true;
        }

        private static void ApplyPlanets(Settings settings)
        {
            object controller = controllerProperty.GetValue(null, null);
            if (controller == null || !Convert.ToBoolean(controllerSetupComplete.GetValue(controller)) || Convert.ToBoolean(controllerCutscene.GetValue(controller)))
            {
                return;
            }
            object system = controller == null ? null : GameBindings.GetMemberValue(planetarySystemProperty, controller);
            if (system is UnityEngine.Object unityObject && unityObject == null)
            {
                system = null;
            }
            if (system == null)
            {
                return;
            }

            IList planets = planetList.GetValue(system) as IList;
            if (planets == null)
            {
                return;
            }
            PlanetState state;
            if (!planetSystems.TryGetValue(system, out state))
            {
                state = new PlanetState { System = system, OriginalCount = planets.Count, LastRequestedCount = planets.Count };
                foreach (object planet in planets)
                {
                    object renderer = planetRenderer.GetValue(planet);
                    if (renderer != null)
                    {
                        MethodInfo getColor = renderer.GetType().GetMethod("GetPlanetColor", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                        if (getColor != null)
                        {
                            state.OriginalColors[renderer] = (Color)getColor.Invoke(renderer, null);
                        }
                    }
                }
                planetSystems[system] = state;
            }

            int count = Math.Max(2, Math.Min(8, settings.BallCount));
            if (settings.EnableBallCount && count != state.LastRequestedCount)
            {
                setNumPlanets.Invoke(system, new object[] { count, systemChosenPlanet.GetValue(system), -1 });
                state.LastRequestedCount = count;
            }
            if (!settings.EnableBallCount && state.LastRequestedCount != state.OriginalCount)
            {
                setNumPlanets.Invoke(system, new object[] { state.OriginalCount, systemChosenPlanet.GetValue(system), -1 });
                state.LastRequestedCount = state.OriginalCount;
            }
                state.ColorsApplied = false;
            if (!settings.EnableBallColors)
            {
                foreach (KeyValuePair<object, Color> pair in state.OriginalColors)
                {
                    setPlanetColor.Invoke(pair.Key, new object[] { pair.Value });
                }
                return;
            }

            Color first = new Color(settings.BallOneR, settings.BallOneG, settings.BallOneB, 1f);
            Color second = new Color(settings.BallTwoR, settings.BallTwoG, settings.BallTwoB, 1f);
            planets = planetList.GetValue(system) as IList;
            if (planets == null) return;
            if (state.ColorsApplied && state.LastFirstColor == first && state.LastSecondColor == second)
            {
                return;
            }
            for (int i = 0; i < planets.Count; i++)
            {
                object renderer = planetRenderer.GetValue(planets[i]);
                if (renderer != null)
                {
                    setPlanetColor.Invoke(renderer, new object[] { i % 2 == 0 ? first : second });
                }
            state.LastFirstColor = first;
            state.LastSecondColor = second;
            state.ColorsApplied = true;
            }
        }

        private static string GetHitText(string key, Settings settings)
        {
            if (key == "Perfect" || key == "EarlyPerfect" || key == "LatePerfect") return settings.PerfectText;
            if (key == "VeryEarly" || key == "TooEarly") return settings.EarlyText;
            if (key == "VeryLate" || key == "TooLate") return settings.LateText;
            if (key == "FailMiss" || key == "FailOverload" || key == "Multipress") return settings.MissText;
            return null;
        }

                internal static void ApplyAprilFoolJoker(Settings settings)
        {
            // 独立于玩法总开关，启用即生效。模仿 firestix / aprilfools 作弊码。
            // 关键：直接调 PortalTravelAction(Portal.FoolJoker) — Ctrl+Shift+J 走的最干净路径。
            if (foolJokerField == null || foolSwirlField == null) return;
            bool wantJoker = settings.EnableAprilFoolJoker;
            bool wantSwirl = settings.EnableAprilFoolSwirl;
            try
            {
                if (!capturedAprilFoolOriginals)
                {
                    originalFoolJoker = (bool)foolJokerField.GetValue(null);
                    originalFoolSwirl = (bool)foolSwirlField.GetValue(null);
                    capturedAprilFoolOriginals = true;
                }
                bool curJoker = (bool)foolJokerField.GetValue(null);
                bool curSwirl = (bool)foolSwirlField.GetValue(null);
                if (wantJoker != curJoker)
                {
                    // 调用 Ctrl+Shift+J 相同的路径：PortalTravelAction(Portal.FoolJoker) toggle GCS.FOOL_JOKER
                    // 然后重激活 ffxMenuFoolJoker 组件
                    if (wantJoker)
                        TriggerFoolJokerViaPortal();
                    else
                        TriggerFoolJokerViaPortal(); // 同样 toggle 一次关闭
                }
                if (wantSwirl != curSwirl)
                {
                    TriggerFoolSwirlDirect(wantSwirl);
                }
                // 确保状态最终一致
                foolJokerField.SetValue(null, wantJoker);
                foolSwirlField.SetValue(null, wantSwirl);
            }
            catch (Exception) { }
        }

        // 直接调 PortalTravelAction(Portal.FoolJoker) — 这就是游戏 Ctrl+Shift+J 走的路径。
        // Portal.FoolJoker case 仅 toggle GCS.FOOL_JOKER，然后设置 GCS.sceneToLoad = sceneLevelSelect。
        // 但我们会立即重设 sceneToLoad 避免场景被切换。
        private static void TriggerFoolJokerViaPortal()
        {
            try
            {
                PropertyInfo controllerProp = AccessTools.Property(AccessTools.TypeByName("ADOBase"), "controller");
                object controller = controllerProp?.GetValue(null, null);
                if (controller == null) return;
                Type portalType = AccessTools.TypeByName("Portal");
                if (portalType == null) return;
                object foolJoker = Enum.Parse(portalType, "FoolJoker");
                MethodInfo portalTravel = AccessTools.Method(controller.GetType(), "PortalTravelAction", new[] { portalType });
                if (portalTravel == null) return;
                // 保存并重设 sceneToLoad，避免游戏跳场景
                Type gcsType = AccessTools.TypeByName("GCS");
                FieldInfo sceneToLoadField = gcsType != null ? AccessTools.Field(gcsType, "sceneToLoad") : null;
                string savedScene = sceneToLoadField?.GetValue(null) as string;
                portalTravel.Invoke(controller, new object[] { foolJoker });
                if (savedScene != null && sceneToLoadField != null)
                    sceneToLoadField.SetValue(null, savedScene);
            }
            catch (Exception) { }
        }

        // aprilfools 作弊码路径
        private static void TriggerFoolSwirlDirect(bool on)
        {
            try
            {
                PropertyInfo controllerProp = AccessTools.Property(AccessTools.TypeByName("ADOBase"), "controller");
                object controller = controllerProp?.GetValue(null, null);
                if (controller == null) return;
                FieldInfo playerOneField = AccessTools.Field(controller.GetType(), "playerOne");
                object playerOne = playerOneField?.GetValue(controller);
                if (playerOne == null) return;
                MemberInfo planetarySystemMember = GameBindings.GetMember(playerOne.GetType(), "planetarySystem");
                object planetarySystem = planetarySystemMember == null ? null : GameBindings.GetMemberValue(planetarySystemMember, playerOne);
                if (planetarySystem == null) return;
                PropertyInfo chosenPlanetProp = AccessTools.Property(planetarySystem.GetType(), "chosenPlanet");
                object chosenPlanet = chosenPlanetProp?.GetValue(planetarySystem, null);

                Type swirlType = AccessTools.TypeByName("ffxMenuFoolSwirl");
                if (swirlType == null) return;

                // 用 enum FindObjectsInactive 找
                MethodInfo findAll = null;
                foreach (MethodInfo m in typeof(UnityEngine.Object).GetMethods())
                    if (m.Name == "FindObjectsByType" && !m.IsGenericMethodDefinition && m.GetParameters().Length == 2)
                    { findAll = m; break; }
                if (findAll == null) return;
                MethodInfo generic = findAll.MakeGenericMethod(swirlType);
                Array arr = (Array)generic.Invoke(null, new object[] { FindObjectsInactive.Include, FindObjectsSortMode.InstanceID });
                if (arr == null || arr.Length == 0) return;
                object obj = arr.GetValue(0);
                Component comp = obj as Component;
                if (comp == null) return;
                comp.gameObject.SetActive(true);
                if (on)
                {
                    AccessTools.Method(swirlType, "Start")?.Invoke(comp, null);
                    MethodInfo startEffect = AccessTools.Method(swirlType, "StartEffect", new[] { AccessTools.TypeByName("scrPlanet") });
                    if (chosenPlanet != null && startEffect != null)
                        startEffect.Invoke(comp, new object[] { chosenPlanet });
                }
            }
            catch (Exception) { }
        }

        
        private static bool capturedAprilFoolOriginals;

private static Type RequireType(string name) => AccessTools.TypeByName(name) ?? throw new MissingMemberException(name);
        private static FieldInfo RequireField(Type type, string name) => AccessTools.Field(type, name) ?? throw new MissingFieldException(type.FullName, name);
        private static MethodInfo RequireMethod(Type type, string name, params Type[] args)
        {
            MethodInfo method = args == null || args.Length == 0
                ? AccessTools.Method(type, name)
                : AccessTools.Method(type, name, args);
            return method ?? throw new MissingMethodException(type.FullName, name);
        }
        private static float Clamp(float value, float min, float max) => Math.Max(min, Math.Min(max, value));
    }
}
