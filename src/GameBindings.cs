using System;
using System.Globalization;
using System.Reflection;
using System.Collections.Generic;
using System.Text.RegularExpressions;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    internal static class GameBindings
    {
        private static PropertyInfo rdcAuto;
        private static PropertyInfo rdcDebug;
        private static PropertyInfo rdcUseOldAuto;
        private static PropertyInfo controllerInstance;
        private static FieldInfo controllerNoFail;
        private static FieldInfo controllerAllowDevCached;
        private static FieldInfo controllerAllowDebug;

        private static PropertyInfo levelMakerInstance;
        private static FieldInfo levelMakerPathData;
        private static FieldInfo levelMakerFloorAngles;
        private static FieldInfo levelMakerBpm;
        private static FieldInfo levelMakerPitch;
        private static FieldInfo levelMakerVolume;
        private static FieldInfo levelMakerAddOffset;
        private static ConstructorInfo levelDataConstructor;
        // 2.9.x 的 LevelData 只有无参构造（内部不建集合），Setup() 才初始化各 Settings 事件；
        // 3.x 把它折叠成 LevelData(bool setup = true)。两者都留绑定，按存在性选路。
        private static Type levelDataTypeForNew;
        private static MethodInfo levelDataSetUp;
        private static FieldInfo levelDataPathData;
        private static FieldInfo levelDataAngleData;
        private static FieldInfo levelDataIsOldLevel;
        private static FieldInfo levelDataSongSettings;
        private static FieldInfo levelDataLevelSettings;
        // v2.50.61：背景设置（settings.backgroundColor 反读的写入目标）。可空绑定 —— 读不到只跳过背景还原。
        private static FieldInfo levelDataBackgroundSettings;
        // v2.50.67：背景「教程图案」与自定义背景的运行时状态反读目标。
        //   scrLevelMaker.editorBG       —— 教程背景根 GameObject；activeSelf = 教程图案是否显示
        //   scrLevelMaker.customEditorBG —— 自定义背景预制体实例（customBGPrefab 用），非空时代替 editorBG
        //   scrLevelMaker.custBG         —— scrCustomBackgroundSprite，bgImage 自定义背景的运行载体
        //   scrLevelMaker.tutorialBackground —— TutorialBackground，其 tile/elements 控制默认图案
        // 全部弱绑定：类型/字段缺失只降级对应一条，不影响其余提取。
        private static FieldInfo levelMakerEditorBG;
        private static FieldInfo levelMakerCustomEditorBG;
        private static FieldInfo levelMakerCustBG;
        private static FieldInfo levelMakerTutorialBackground;
        private static Type tutorialBackgroundType;
        private static FieldInfo tutorialBackgroundTile;
        private static FieldInfo custBGBaseSprite;
        // LevelEvent.disabled（Dictionary<string,bool>）：键为 true 表示该属性在编辑器里被显式关闭，
        // 它既决定 Encode 是否写这个键（169652），也决定 GetIfEnabled 是否返回 null（169287）。
        private static FieldInfo levelEventDisabledField;
        private static MethodInfo levelEventIndexerSetter;
        private static MethodInfo levelDataEncode;
        private static FieldInfo editorLevelToOpenOnLoad;
        private static MethodInfo goToLevelEditor;
        private static PropertyInfo loaderProperty;
        private static MethodInfo loaderLoadScene;
        // 2.9.8：没有 ADOBase.loader / scrLoader.LoadScene，切场景走 ADOBase.LoadScene(String) 静态方法。
        private static MethodInfo adoBaseLoadScene;
        private static FieldInfo neoCosmosManagerInstance;
        private static MethodInfo isDlcScene;
        private static FieldInfo chooseCallbackPauseMenu;
        private static FieldInfo chooseCallbackButtonType;
        private static FieldInfo pauseMenuDelayedAction;
        private static MethodInfo pauseMenuHide;
        private static PropertyInfo conductorProperty;
        private static FieldInfo[] conductorSongSources;
        // v2.50.54：官谱场景的「真」歌曲偏移。scrConductor 是每场景序列化组件，
        // addoffset（double，秒）就是播放时实际使用的值；scrLevelMaker.addoffset 是死字段（见提取处注释）。
        private static FieldInfo conductorAddOffsetField;
        // v2.50.92：scrConductor.bpm（public float，26301 行）—— 场景实际播放用的 BPM。
        // 官谱里 scrLevelMaker.m_Bpm 只是编辑器里的值，可能没被设置（1-X 实测 m_Bpm=100 而
        // conductor.bpm=150，按 100 算 185 格要 111 秒，而音频只有 81.6 秒 ⇒ 时间轴超出去卡死）。
        private static FieldInfo conductorBpmField;

        private static Type scnGameType;
        private static FieldInfo scnGameInstanceField;
        private static FieldInfo levelDataField;
        private static FieldInfo scnGameLevelPathField;

        // 3.x 的动作事件存放在 LevelData.levelEvents（EventsArray<LevelEvent>），
        // 而不是 levelSettings 上的 actions 字段（旧代码在这里读空，导致 Twirl 从未被收集）。
        private static FieldInfo levelDataEventsField;
        private static Type levelEventTypeClass;
        private static FieldInfo levelEventFloorField;
        private static FieldInfo levelEventTypeOfEventField;
        private static PropertyInfo levelEventItemProperty;
        private static ConstructorInfo levelEventDictionaryCtor;
        // 事件参数原始字典（data）：改写事件时要按游戏内部形态写值，否则游戏解码/应用事件时崩。
        private static FieldInfo levelEventDataField;

        // 关卡编辑器（scnEditor 场景）的入口：编辑器内重载谱面必须走它自己的 OpenLevel(path)，
        // 而不是 ADOBase.GoToLevelEditor()（那是「切场景」，玩家在编辑器里按按钮时会重载整个场景）。
        private static FieldInfo scnEditorInstanceField;
        private static FieldInfo scnEditorCustomLevelField;
        private static MethodInfo scnEditorOpenLevelMethod;
        private static PropertyInfo adoBaseIsLevelEditorProperty;
        private static MethodInfo adoBaseRestartSceneMethod;
        // v2.50.94/95：「提取后在编辑器里再开一遍」的判据来源。
        //   scnEditor.isLoading —— `public bool isLoading`（38738），由 scnEditor.OpenLevelCo 自己置位：
        //                        `isLoading = true`（43341）→ LoadLevel → 结尾 `isLoading = false`（43382）。
        //                        这是「编辑器还在读盘」的权威标志。
        //   ⚠ 不要用 scnGame.isLoading（22235）当这个判据：它在 LoadLevel 里被置 true（22310/22356），
        //     却只在**开始游戏**的协程里被清回 false（`ADOBase.customLevel.isLoading = false`，29041）。
        //     编辑器里那局游戏根本没开始 ⇒ 它一直是 true ⇒ 「等读盘结束」永远等不到（v2.50.94 实测
        //     120 秒超时、一次都没补开，就是这个坑）。
        //   scnEditor.unsavedChanges —— 私有属性（`private bool unsavedChanges` 38904），
        //                        有未保存改动时不能重开（会把人的编辑扔掉）。
        private static FieldInfo scnEditorIsLoadingField;
        private static PropertyInfo scnEditorUnsavedChangesProperty;

        internal static MethodInfo IsDevGetter { get; private set; }
        internal static MethodInfo AllowDebugGetter { get; private set; }
        internal static MethodInfo IsOfficialLevelGetter { get; private set; }
        internal static MethodInfo IsInternalLevelGetter { get; private set; }
        internal static MethodInfo IsScnGameGetter { get; private set; }
        internal static MethodInfo ChoosePauseButtonCallback { get; private set; }
        internal static MethodInfo RefreshPauseLayout { get; private set; }

        internal static void Initialize()
        {
            Type gcsType = RequireType("GCS");
            Type rdcType = RequireType("RDC");
            Type controllerType = RequireType("scrController");
            Type adoBaseType = RequireType("ADOBase");
            Type pauseMenuType = RequireType("PauseMenu");
            Type levelMakerType = RequireType("scrLevelMaker");
            Type levelDataType = RequireType("ADOFAI.LevelData");
            Type levelEventType = RequireType("ADOFAI.LevelEvent");
            Type editorType = RequireType("scnEditor");
            Type loaderType = RequireType("scrLoader");
            Type neoCosmosManagerType = RequireType("NeoCosmosManager");
            Type chooseCallbackType = FindChooseCallbackType(pauseMenuType);
            Type conductorType = RequireType("scrConductor");

            IsDevGetter = RequireProperty(gcsType, "isDev").GetGetMethod(true);
            AllowDebugGetter = RequireProperty(gcsType, "allowDebug").GetGetMethod(true);
            IsOfficialLevelGetter = RequireProperty(adoBaseType, "isOfficialLevel").GetGetMethod(true);
            IsInternalLevelGetter = RequireProperty(adoBaseType, "isInternalLevel").GetGetMethod(true);
            IsScnGameGetter = RequireProperty(adoBaseType, "isScnGame").GetGetMethod(true);
            RefreshPauseLayout = RequireMethod(pauseMenuType, "RefreshLayout");
            rdcAuto = RequireProperty(rdcType, "auto");
            rdcDebug = RequireProperty(rdcType, "debug");
            rdcUseOldAuto = RequireProperty(rdcType, "useOldAuto");
            controllerInstance = RequireProperty(controllerType, "instance");
            controllerNoFail = RequireField(controllerType, "noFail");
            controllerAllowDevCached = RequireField(controllerType, "_allowDevCached");
            controllerAllowDebug = RequireField(controllerType, "_allowDebug");

            levelMakerInstance = RequireProperty(levelMakerType, "instance");
            levelMakerPathData = RequireField(levelMakerType, "leveldata");
            levelMakerFloorAngles = RequireField(levelMakerType, "floorAngles");
            levelMakerBpm = RequireField(levelMakerType, "bpm_forUnityUseOnly");
            levelMakerPitch = RequireField(levelMakerType, "pitch_forUnityUseOnly");
            levelMakerVolume = RequireField(levelMakerType, "volume_forUnityUseOnly");
            levelMakerAddOffset = RequireField(levelMakerType, "addoffset");
            // v2.50.67：背景「教程图案 / 自定义背景」运行时状态（弱绑定 —— 缺失只降级背景识别）。
            levelMakerEditorBG = AccessTools.Field(levelMakerType, "editorBG");
            levelMakerCustomEditorBG = AccessTools.Field(levelMakerType, "customEditorBG");
            levelMakerCustBG = AccessTools.Field(levelMakerType, "custBG");
            levelMakerTutorialBackground = AccessTools.Field(levelMakerType, "tutorialBackground");
            tutorialBackgroundType = AccessTools.TypeByName("TutorialBackground");
            tutorialBackgroundTile = (tutorialBackgroundType == null) ? null : AccessTools.Field(tutorialBackgroundType, "tile");
            Type custBGType = AccessTools.TypeByName("scrCustomBackgroundSprite");
            custBGBaseSprite = (custBGType == null) ? null : AccessTools.Field(custBGType, "baseSprite");
            levelDataTypeForNew = levelDataType;
            levelDataConstructor = levelDataType.GetConstructor(
                BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic,
                null,
                new[] { typeof(bool) },
                null);
            levelDataSetUp = AccessTools.Method(levelDataType, "Setup", Type.EmptyTypes);
            if (levelDataConstructor == null && levelDataSetUp == null)
            {
                throw new MissingMethodException(levelDataType.FullName, ".ctor(Boolean) / Setup()");
            }
            levelDataPathData = RequireField(levelDataType, "pathData");
            levelDataAngleData = RequireField(levelDataType, "angleData");
            levelDataIsOldLevel = RequireField(levelDataType, "isOldLevel");
            levelDataSongSettings = RequireField(levelDataType, "songSettings");
            levelDataLevelSettings = RequireField(levelDataType, "levelSettings");
            // v2.50.61：public LevelEvent backgroundSettings（反编译 167193）。弱绑定：缺失只降级背景还原。
            levelDataBackgroundSettings = AccessTools.Field(levelDataType, "backgroundSettings");
            levelEventIndexerSetter = RequireMethod(levelEventType, "set_Item");
            levelDataEncode = RequireMethod(levelDataType, "Encode");
            editorLevelToOpenOnLoad = RequireField(editorType, "levelToOpenOnLoad");
            goToLevelEditor = RequireMethod(adoBaseType, "GoToLevelEditor");
            // 3.x：ADOBase.loader（静态属性）+ scrLoader.LoadScene(String)
            // 2.9.8：两者都没有，切场景是 ADOBase.LoadScene(String) 静态方法 —— 两侧都探测。
            loaderProperty = AccessTools.Property(adoBaseType, "loader");
            loaderLoadScene = AccessTools.Method(loaderType, "LoadScene", new[] { typeof(string) });
            adoBaseLoadScene = AccessTools.Method(adoBaseType, "LoadScene", new[] { typeof(string) });
            if ((loaderProperty == null || loaderLoadScene == null) && adoBaseLoadScene == null)
            {
                throw new MissingMemberException(adoBaseType.FullName, "loader / LoadScene");
            }
            neoCosmosManagerInstance = RequireField(neoCosmosManagerType, "instance");
            isDlcScene = RequireMethod(neoCosmosManagerType, "IsDLCScene", typeof(string));
            ChoosePauseButtonCallback = RequireMethod(chooseCallbackType, "<Choose>b__0");
            chooseCallbackPauseMenu = RequireField(chooseCallbackType, "<>4__this");
            chooseCallbackButtonType = RequireField(chooseCallbackType, "buttonType");
            pauseMenuDelayedAction = RequireField(pauseMenuType, "delayedAction");
            pauseMenuHide = RequireMethod(pauseMenuType, "Hide");
            conductorProperty = RequireProperty(adoBaseType, "conductor");
            // song3 是 3.x 才有的第三音轨，2.9.8 只有 song / song2 —— 缺的跳过，不让整块绑定抛异常。
            var songSources = new List<FieldInfo>();
            foreach (string songFieldName in new[] { "song", "song2", "song3" })
            {
                FieldInfo songField = AccessTools.Field(conductorType, songFieldName);
                if (songField != null)
                {
                    songSources.Add(songField);
                }
            }
            if (songSources.Count == 0)
            {
                throw new MissingFieldException(conductorType.FullName, "song");
            }
            conductorSongSources = songSources.ToArray();
            conductorAddOffsetField = RequireField(conductorType, "addoffset");
            // v2.50.92：bpm 是 public float 字段，不是属性；拿不到不算致命（退回 m_Bpm 的旧口径）。
            conductorBpmField = AccessTools.Field(conductorType, "bpm");
            if (conductorBpmField == null)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：scrConductor.bpm 绑定失败，BPM 只用 scrLevelMaker.m_Bpm。");
            }

            scnGameType = RequireType("scnGame");
            scnGameInstanceField = RequireField(scnGameType, "instance");
            // 防御式绑定：字段名若与游戏版本不符，只会导致导出不可用，不会让整个模组加载失败。
            levelDataField = AccessTools.Field(scnGameType, "levelData");
            // 当前自定义关卡的 .adofai 路径（官方谱为 null）；用于把音乐/图片资源复制到导出目录。
            scnGameLevelPathField = AccessTools.Field(scnGameType, "levelPath");

            // 动作事件容器（3.x：LevelData.levelEvents，序列化时写入 JSON 的 actions 数组）。
            levelDataEventsField = AccessTools.Field(levelDataType, "levelEvents");
            // 装饰容器（3.x：LevelData.decorations，DecorationsArray<LevelEvent> 继承 List<LevelEvent>，
            // 序列化时写入 JSON **顶层的 decorations 数组**，不在 actions 里）。
            levelDataDecorationsField = AccessTools.Field(levelDataType, "decorations");
            levelEventTypeClass = AccessTools.TypeByName("ADOFAI.LevelEvent");
            if (levelEventTypeClass != null)
            {
                levelEventFloorField = AccessTools.Field(levelEventTypeClass, "floor");
                levelEventTypeOfEventField = AccessTools.Field(levelEventTypeClass, "eventType");
                // 装饰的「隐藏」开关。这是 LevelEvent 上的**类型化 bool 字段**（不是 data 里的键）：
                // 游戏自己的 LevelEvent.Encode() 只在 !visible 时才写 "visible": false，
                // 而且 Encode 之后还会再遍历 data 逐个 Add 一遍 —— 所以**只能改字段、绝不能同时写 data**，
                // 否则同一个 key 会被 Add 两次直接抛异常。
                levelEventVisibleField = AccessTools.Field(levelEventTypeClass, "visible");
                levelEventItemProperty = levelEventTypeClass.GetProperty(
                    "Item",
                    BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                levelEventDictionaryCtor = levelEventTypeClass.GetConstructor(
                    new[] { typeof(Dictionary<string, object>) });
                levelEventDataField = AccessTools.Field(levelEventTypeClass, "data");
                // v2.50.67：LevelEvent.disabled —— 显式关闭的属性表（键 true = 被关掉）。
                levelEventDisabledField = AccessTools.Field(levelEventTypeClass, "disabled");
            }

            // 关卡编辑器场景入口。防御式绑定：拿不到只影响「编辑器内重载」，不影响模组加载。
            scnEditorInstanceField = AccessTools.Field(editorType, "instance");
            scnEditorCustomLevelField = AccessTools.Field(editorType, "customLevel");
            scnEditorOpenLevelMethod = AccessTools.Method(editorType, "OpenLevel", new[] { typeof(string) });
            adoBaseIsLevelEditorProperty = AccessTools.Property(adoBaseType, "isLevelEditor");
            adoBaseRestartSceneMethod = AccessTools.Method(adoBaseType, "RestartScene");
            // v2.50.94/95：读盘 / 未保存标记（拿不到只影响「再开一遍」的时机判断，不影响功能本身）。
            // 读盘标志必须取 scnEditor 自己的 isLoading —— scnGame.isLoading 在编辑器里恒为 true（见字段注释）。
            scnEditorIsLoadingField = AccessTools.Field(editorType, "isLoading");
            scnEditorUnsavedChangesProperty = AccessTools.Property(editorType, "unsavedChanges");
        }

        internal static bool GetAuto() => (bool)rdcAuto.GetValue(null, null);
        internal static void SetAuto(bool value) => rdcAuto.SetValue(null, value, null);
        internal static bool GetDebug() => (bool)rdcDebug.GetValue(null, null);
        internal static void SetDebug(bool value) => rdcDebug.SetValue(null, value, null);
        internal static bool GetUseOldAuto() => (bool)rdcUseOldAuto.GetValue(null, null);
        internal static void SetUseOldAuto(bool value) => rdcUseOldAuto.SetValue(null, value, null);

        internal static object GetController()
        {
            object value = controllerInstance.GetValue(null, null);
            if (value is UnityEngine.Object unityObject && unityObject == null)
            {
                return null;
            }

            return value;
        }

        internal static bool GetNoFail(object controller) => (bool)controllerNoFail.GetValue(controller);
        internal static void SetNoFail(object controller, bool value) => controllerNoFail.SetValue(controller, value);
        internal static bool GetAllowDevCached(object controller) => (bool)controllerAllowDevCached.GetValue(controller);
        internal static void SetAllowDevCached(object controller, bool value) => controllerAllowDevCached.SetValue(controller, value);
        internal static bool GetAllowDebug(object controller) => (bool)controllerAllowDebug.GetValue(controller);
        internal static void SetAllowDebug(object controller, bool value) => controllerAllowDebug.SetValue(controller, value);

        internal static bool IsOfficialLevel()
        {
            return (bool)IsOfficialLevelGetter.Invoke(null, null);
        }

        // v2.50.113：从官方入口直接进入的「原始内建官谱」。
        // isOfficialLevel = 游玩态 && 非自制关 && 非编辑器；isInternalLevel = GCS.internalLevelName != null。
        // 两者同时成立才是「作者运镜自洽、模组不该插手」的原始官谱。
        // 换算副本（关卡库自定义关）、工坊谱、编辑器里打开的官谱都不满足，补丁照常工作。
        internal static bool IsOriginalOfficialLevel()
        {
            try
            {
                return IsOfficialLevelGetter != null && IsInternalLevelGetter != null
                    && (bool)IsOfficialLevelGetter.Invoke(null, null)
                    && (bool)IsInternalLevelGetter.Invoke(null, null);
            }
            catch (Exception)
            {
                // 判据拿不到时按「不是原始官谱」处理，保持旧行为，fail open。
                return false;
            }
        }

        internal static bool IsNeoCosmosScene(string sceneName)
        {
            if (string.IsNullOrEmpty(sceneName))
            {
                return false;
            }

            object manager = neoCosmosManagerInstance.GetValue(null);
            return manager != null && (bool)isDlcScene.Invoke(manager, new object[] { sceneName });
        }

        internal static string CreateOfficialEditorJson(string sceneName, string songFilename)
        {
            // v2.50.37 优先用 scnGame.instance.levelData 的**活实例**（用户口径「事件怎么没有提取出来」）：
            // 内部关卡（RJ-X / XO-X 等）的谱面 JSON 只存在于内存，旧「空壳重建」只搬轨道 + BPM/音量，
            // 把活 LevelData 里的事件（actions）与装饰（decorations）全丢了。现在编码活实例原文，
            // 再把导出的 songFilename 补进 settings —— 不解析不重建，事件/装饰/真实歌名一次全带上。
            // 只改编码结果字符串、不动活实例（避免影响当前对局重开时找音乐）。任何异常退回旧空壳路径。
            try
            {
                object scnGame = scnGameInstanceField != null ? scnGameInstanceField.GetValue(null) : null;
                if (scnGame is UnityEngine.Object scnGameObject && scnGameObject == null)
                {
                    scnGame = null;
                }

                object live = scnGame != null && levelDataField != null ? levelDataField.GetValue(scnGame) : null;
                if (live is UnityEngine.Object liveObject && liveObject == null)
                {
                    live = null;
                }

                if (live != null)
                {
                    string full = (string)levelDataEncode.Invoke(live, null);
                    // songFilename == null = 不改 songFilename（v2.50.38）：保留官谱原引用，
                    // 裸文件官谱的音乐能按原引用从「素材目录」解析；要指定导出名时调用方传非 null。
                    if (songFilename != null)
                    {
                        full = ApplySongFilename(full, songFilename);
                    }

                    // v2.50.104：Encode 输出的是运行时展平后的事件 —— 「相对球」的 MoveCamera 被写成
                    // 「相对格 + 绝对世界位移」（CI-X floor 1: Player [0,0] zoom 100 → Tile [10,0] 无 zoom）。
                    // 内存里用没问题，写成 JSON 再让编辑器 Decode 就被当成「镜头右挪 10 格」⇒ 球贴边/出屏。
                    // 有官谱原文就按原文还原运镜；找不到原文一律原样放行，绝不猜着改。
                    try
                    {
                        OfficialCameraRestorer.Result camera = OfficialCameraRestorer.Restore(
                            full, sceneName, AppDomain.CurrentDomain.BaseDirectory);
                        if (camera.Applied)
                        {
                            full = camera.Json;
                            UnityEngine.Debug.Log("[devmode] 官谱提取：" + camera.Note);
                        }
                        // v2.50.105：不论有没有真的改写，都把「读到的移动视角配置」打进日志。
                        if (!string.IsNullOrEmpty(camera.FieldNote))
                        {
                            UnityEngine.Debug.Log("[devmode] 官谱提取：" + camera.FieldNote);
                        }
                    }
                    catch (Exception cameraException)
                    {
                        UnityEngine.Debug.Log("[devmode] 官谱提取：运镜还原跳过（不影响提取）："
                            + cameraException.Message);
                    }

                    return full;
                }

                UnityEngine.Debug.Log("[devmode] 官谱提取：scnGame.levelData 活实例不可用（scene=" + sceneName + "），尝试内置 TextAsset。");
            }
            catch (Exception liveException)
            {
                // v2.50.39：不再静默 —— 活实例编码失败时留一行日志，排查「事件没导出」不再抓瞎。
                UnityEngine.Debug.Log("[devmode] 官谱提取：levelData.Encode 失败（scene=" + sceneName + "）：" + liveException.Message);
            }

            // v2.50.39：内置 TextAsset 兜底。资源容器里有 "InternalLevels/<世界>/main" 的官谱
            // （JSON 型），就算活实例拿不到也能拿原文 —— 事件/装饰/真实歌名都在里面，不解析直接用。
            if (TryLoadInternalLevelJson(sceneName, out string internalJson))
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：已用内置 TextAsset 原文（scene=" + sceneName + "）。");
                return songFilename != null ? ApplySongFilename(internalJson, songFilename) : internalJson;
            }

            object maker = levelMakerInstance.GetValue(null, null);
            if (maker is UnityEngine.Object unityObject && unityObject == null)
            {
                maker = null;
            }

            if (maker == null)
            {
                throw new InvalidOperationException("当前场景没有 scrLevelMaker，无法提取官谱轨道。");
            }

            string pathData = levelMakerPathData.GetValue(maker) as string;
            float[] floorAngles = levelMakerFloorAngles.GetValue(maker) as float[];
            bool hasPathData = !string.IsNullOrWhiteSpace(pathData);
            bool hasFloorAngles = floorAngles != null && floorAngles.Length > 0;
            if (!hasPathData && !hasFloorAngles)
            {
                throw new InvalidOperationException("当前官谱场景没有可导出的 leveldata 或 floorAngles。");
            }

            object levelData = NewLevelData();
            if (hasPathData)
            {
                levelDataPathData.SetValue(levelData, pathData);
                levelDataIsOldLevel.SetValue(levelData, true);
            }
            else
            {
                levelDataAngleData.SetValue(levelData, new List<float>(floorAngles));
                levelDataIsOldLevel.SetValue(levelData, false);
            }

            // v2.50.92：BPM 改成「双候选 + 音频时长当裁判」。
            // 起因（用户报「开始就卡在这」）：1-X 提取出来 settings.bpm=100，185 格要 111 秒，
            // 而导出的 WAV 只有 81.60 秒 ⇒ 谱面比音乐长一大截，从第 159 格（97.2s）试玩时
            // song.time 越界 ⇒ Unity「An invalid seek position」⇒ 永远卡在 Checkpoint。
            // 而同一场景的体征快照写得很清楚：`场景=1-X bpm=150.00`（scrConductor.bpm）。
            // scrLevelMaker.m_Bpm 在官谱场景里只是编辑器残留值，不是播放真值。
            int floorCount = hasPathData ? (pathData.Length + 1) : floorAngles.Length;
            float bpm = ChooseBaseBpm(maker, floorCount);

            object songSettings = levelDataSongSettings.GetValue(levelData);
            int pitch = ToPercentage(levelMakerPitch.GetValue(maker), 100);
            int volume = ToPercentage(levelMakerVolume.GetValue(maker), 100);
            SetLevelEventValue(songSettings, "bpm", bpm);
            SetLevelEventValue(songSettings, "pitch", pitch);
            SetLevelEventValue(songSettings, "volume", volume);

            // v2.50.54：场景烘焙官谱的歌曲偏移改从 scrConductor.addoffset（double，秒）读，换算成毫秒写 settings.offset。
            // 反编译坐实（Assembly-CSharp.decompiled.cs）：
            //   · CalculateFloorEntryTimes() 硬编码 listFloors[0].entryTime = 0.0 —— 前奏偏移只能活在 addoffset 里；
            //   · scrLevelMaker.CopyProperties()（30674）是**全程序集无调用者的死代码**，且 grep 全表 lm.addoffset 零读取者
            //     ⇒ v2.50.52 读的 scrLevelMaker.addoffset 在官谱场景里序列化值恒 0（实测 T1/T3/T4EX/T5/9/XC/XF/XH/XN/XO/XR/XT/ML-X 全 0，
            //        而 CI-X 走活 levelData 路径自带 2520ms，两路差异实锤）；
            //   · scrConductor 是每场景 MonoBehaviour，[Header("Song Parameters")] public double addoffset 直接序列化，
            //     Awake/Start 不重置、SetupConductorWithLevelData 只在自定义关跑 ⇒ 官谱播放用的就是场景序列化的 conductor.addoffset
            //     （song.time = floor.entryTime + addoffset，27138 行），它才是「游戏实际生效」的偏移真值。
            // conductor 拿不到时退回 lm.addoffset（旧路径兜底，行为同 v2.50.52）。
            double addoffsetSeconds;
            string offsetSource;
            object conductorInstance = conductorProperty.GetValue(null, null);
            if (conductorInstance is UnityEngine.Object conductorUnityObject && conductorUnityObject == null)
            {
                conductorInstance = null;
            }
            if (conductorInstance != null)
            {
                addoffsetSeconds = Convert.ToDouble(conductorAddOffsetField.GetValue(conductorInstance), CultureInfo.InvariantCulture);
                offsetSource = "conductor";
            }
            else
            {
                addoffsetSeconds = Convert.ToDouble(levelMakerAddOffset.GetValue(maker), CultureInfo.InvariantCulture);
                offsetSource = "lm";
            }
            double offsetMs = Math.Round(addoffsetSeconds * 1000.0);
            SetLevelEventValue(songSettings, "offset", offsetMs);
            UnityEngine.Debug.Log("[devmode] 官谱提取：歌曲偏移 " + offsetSource + ".addoffset=" + addoffsetSeconds.ToString("0.####", CultureInfo.InvariantCulture)
                + "s → settings.offset=" + offsetMs.ToString("0.#", CultureInfo.InvariantCulture) + " ms");

            SetLevelEventValue(songSettings, "songFilename", songFilename ?? string.Empty);
            SetLevelEventValue(levelDataLevelSettings.GetValue(levelData), "artist", "7th Beat Games");
            SetLevelEventValue(levelDataLevelSettings.GetValue(levelData), "song", "Official Level " + sceneName);
            SetLevelEventValue(levelDataLevelSettings.GetValue(levelData), "author", "可可味的面条 / devmode 官谱编辑副本");

            // v2.50.61 / v2.50.67：背景设置识别。
            // v2.50.61 只还原纯色（scrCamera.Bgcamstatic.backgroundColor）。
            // v2.50.67 补齐「教程图案是否打开」与「自定义背景」——用户口径：
            //   「添加对背景是否打开教程图案的识别，还有对象是跟着玩家、方块还是啥的」。
            ExtractBackgroundSettings(levelData, maker);

            return (string)levelDataEncode.Invoke(levelData, null);
        }

        // ===== v2.50.92：BPM 双候选 + 音频时长当裁判 =====
        //
        // 为什么不能直接用 scrLevelMaker.m_Bpm：
        //   1-X 的 m_Bpm 是 100（编辑器残留），而同一场景的 scrConductor.bpm 是 150。
        //   185 格 × 60/100 = 111 秒 > 音频 81.60 秒 ⇒ 时间轴溢出音频长度，
        //   游戏在 song.time 越界时抛「An invalid seek position」并永久停在 Checkpoint。
        //
        // 判定口径（数据驱动，不猜）：
        //   · 两个候选相差 <10% ⇒ 用 m_Bpm（保持原行为，避免被运行时状态干扰）；
        //   · 拿到音频时长 ⇒ 谁算出的「格数 × 60 / bpm」更接近音频长度就用谁；
        //   · 拿不到音频 ⇒ 用 m_Bpm（保守，行为同 v2.50.91 之前）。
        // 曲子里有变速时两边都会有误差，但相对比较仍然有效：真正的播放 BPM 一定更接近于
        // 「音频时长 ≈ 格数 × 60 / BPM」这个量级。
        private static float ChooseBaseBpm(object maker, int floorCount)
        {
            float makerBpm = 0f;
            try
            {
                makerBpm = Convert.ToSingle(levelMakerBpm.GetValue(maker), CultureInfo.InvariantCulture);
            }
            catch (Exception)
            {
                makerBpm = 0f;
            }
            if (float.IsNaN(makerBpm) || float.IsInfinity(makerBpm) || makerBpm <= 0f)
            {
                makerBpm = 0f;
            }

            float conductorBpm = 0f;
            try
            {
                object conductor = conductorProperty != null ? conductorProperty.GetValue(null, null) : null;
                if (conductor is UnityEngine.Object unityConductor && unityConductor == null)
                {
                    conductor = null;
                }
                if (conductor != null && conductorBpmField != null)
                {
                    conductorBpm = Convert.ToSingle(conductorBpmField.GetValue(conductor), CultureInfo.InvariantCulture);
                }
            }
            catch (Exception)
            {
                conductorBpm = 0f;
            }
            if (float.IsNaN(conductorBpm) || float.IsInfinity(conductorBpm) || conductorBpm <= 0f)
            {
                conductorBpm = 0f;
            }

            float clipLength = GetCurrentClipLength();

            if (makerBpm <= 0f && conductorBpm <= 0f)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：BPM 两个候选都读不到，退回默认 100。");
                return 100f;
            }
            if (makerBpm <= 0f)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：BPM 用 scrConductor.bpm="
                    + conductorBpm.ToString("0.####", CultureInfo.InvariantCulture)
                    + "（scrLevelMaker.m_Bpm 读不到）。");
                return conductorBpm;
            }
            if (conductorBpm <= 0f)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：BPM 用 scrLevelMaker.m_Bpm="
                    + makerBpm.ToString("0.####", CultureInfo.InvariantCulture)
                    + "（scrConductor.bpm 读不到，行为同旧版）。");
                return makerBpm;
            }

            if (Math.Abs(makerBpm - conductorBpm) <= makerBpm * 0.1f)
            {
                // 两个来源口径一致 —— 用 m_Bpm，避免被播放中途的运行时状态带偏。
                return makerBpm;
            }

            if (clipLength <= 0f || floorCount <= 0)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：BPM 两个候选不一致（m_Bpm="
                    + makerBpm.ToString("0.####", CultureInfo.InvariantCulture) + "，conductor="
                    + conductorBpm.ToString("0.####", CultureInfo.InvariantCulture)
                    + "）但没有音频时长可当裁判，沿用 m_Bpm（行为同旧版）。");
                return makerBpm;
            }

            double makerSeconds = floorCount * 60.0 / makerBpm;
            double conductorSeconds = floorCount * 60.0 / conductorBpm;
            double makerError = Math.Abs(makerSeconds - clipLength) / clipLength;
            double conductorError = Math.Abs(conductorSeconds - clipLength) / clipLength;
            bool useConductor = conductorError < makerError;
            float chosen = useConductor ? conductorBpm : makerBpm;
            UnityEngine.Debug.Log("[devmode] 官谱提取：BPM 双候选判定 —— m_Bpm="
                + makerBpm.ToString("0.####", CultureInfo.InvariantCulture) + "（" + floorCount + " 格 ≈ "
                + makerSeconds.ToString("0.#", CultureInfo.InvariantCulture) + " s，偏差 "
                + (makerError * 100.0).ToString("0.#", CultureInfo.InvariantCulture) + "%"
                + "），conductor.bpm=" + conductorBpm.ToString("0.####", CultureInfo.InvariantCulture)
                + "（≈ " + conductorSeconds.ToString("0.#", CultureInfo.InvariantCulture) + " s，偏差 "
                + (conductorError * 100.0).ToString("0.#", CultureInfo.InvariantCulture) + "%"
                + "），音频 " + clipLength.ToString("0.##", CultureInfo.InvariantCulture) + " s ⇒ 采用 "
                + chosen.ToString("0.####", CultureInfo.InvariantCulture)
                + "（" + (useConductor ? "conductor" : "m_Bpm") + "）。");
            return chosen;
        }

        // 当前场景歌曲音频长度（秒）。拿不到返回 0。
        private static float GetCurrentClipLength()
        {
            try
            {
                object conductor = conductorProperty != null ? conductorProperty.GetValue(null, null) : null;
                if (conductor is UnityEngine.Object unityConductor && unityConductor == null)
                {
                    conductor = null;
                }
                if (conductor == null || conductorSongSources == null)
                {
                    return 0f;
                }
                foreach (FieldInfo field in conductorSongSources)
                {
                    AudioSource source = field != null ? field.GetValue(conductor) as AudioSource : null;
                    if (source is UnityEngine.Object unitySource && unitySource == null)
                    {
                        continue;
                    }
                    if (source != null && source.clip != null && source.clip.length > 0.01f)
                    {
                        return source.clip.length;
                    }
                }
            }
            catch (Exception)
            {
            }
            return 0f;
        }

        // ===== v2.50.67：背景设置（教程图案 / 自定义背景）识别 =====
        //
        // 反编译依据（Assembly-CSharp.decompiled.cs）：
        //   · SetBackground()（24072-24132）是「背景到底显示什么」的唯一权威：
        //       24075  Bgcamstatic.backgroundColor = levelData.backgroundColor
        //       24078  bgImage 非空 → ShowTutorialBackground(false) + custBG.SetCustomBG(...)（自定义图，教程图案关掉）
        //       24097  customBGPrefab 启用 → 实例化预制体当背景（usingCustomTutorialBackground = true）
        //       24120  visible = bgShowDefaultBGIfNoImage && (bgShowDefaultBGTile || showBGShape)
        //       24121  ShowTutorialBackground(visible)
        //       24124  tutorialBackground.tile.SetActive(levelData.bgShowDefaultBGTile)
        //       24126  tutorialBackground.SetShapeType(levelData.bgShapeType)
        //   · ShowTutorialBackground(24159-24170)：customEditorBG 非空 → setActive(visible) + editorBG.SetActive(false)；
        //       否则 editorBG.SetActive(visible)。**editorBG.activeSelf 就是「教程图案是否显示」的运行真值**。
        //   · LevelData 的那批背景属性（167971-168001）全部是 backgroundSettings 事件的键，不是独立字段：
        //       backgroundColor / bgImage / bgImageColor / parallax / bgDisplayMode / loopBG / lockRot /
        //       imageSmoothing / showDefaultBGIfNoImage / showDefaultBGTile / defaultBGTileColor /
        //       defaultBGShapeType / defaultBGShapeColor / scalingRatio
        //   · 「是否打开」的准确语义 = LevelEvent.disabled[key]（169126）：
        //       Encode（169652）对「disabled[key]==true 且 info.propertiesInfo[key].canBeDisabled」的键**直接跳过不写**；
        //       GetIfEnabled（169285-169292）同样以 disabled 为判据 —— 这就是编辑器里每个属性前面的启用勾选框。
        //
        // 因此本函数做**双路取证**：
        //   ① 运行时反读（真值）：editorBG / customEditorBG 的 activeSelf、custBG.baseSprite 是否非空、
        //      tutorialBackground.tile 的 activeSelf —— 直接反映「游戏里实际显示了什么」；
        //   ② 写进 backgroundSettings 事件的 JSON 键：让副本在编辑器里能看出同样的设置。
        // 拿不到运行时组件时不猜（跳过 ①），只写 ② 能确定的部分 —— 宁可少写也不写错。
        private static void ExtractBackgroundSettings(object levelData, object maker)
        {
            if (levelDataBackgroundSettings == null)
            {
                return;
            }

            object backgroundSettings = levelDataBackgroundSettings.GetValue(levelData);
            if (backgroundSettings == null)
            {
                return;
            }

            List<string> notes = new List<string>();

            // ---------- ① 背景色（沿用 v2.50.61 的相机反读）----------
            // 官方加载把 settings.backgroundColor 赋给背景相机（23921/24187），场景关里那个相机
            // 就是作者调好的背景色 —— 反读写回 settings。
            string backgroundColor = TryReadBackgroundCameraColor();
            if (backgroundColor != null)
            {
                SetLevelEventValue(backgroundSettings, "backgroundColor", backgroundColor);
                notes.Add("色=#" + backgroundColor);
            }

            // ---------- ② 教程图案（默认背景）是否打开 ----------
            // 真值来自 editorBG / customEditorBG 的 activeSelf。同时读 tutorialBackground.tile 判断默认格。
            try
            {
                object editorBG = TryReadMakerField(levelMakerEditorBG, maker);
                object customEditorBG = TryReadMakerField(levelMakerCustomEditorBG, maker);
                bool customBGActive = IsUnityObjectAlive(customEditorBG) && GetActiveSelf(customEditorBG);
                bool editorBGActive = IsUnityObjectAlive(editorBG) && GetActiveSelf(editorBG);

                // 教程图案是否显示：自定义预制体在用时以它为准（ShowTutorialBackground 两条分支），
                // 否则看 editorBG。
                bool tutorialVisible = customBGActive || (!IsUnityObjectAlive(customEditorBG) && editorBGActive);
                SetBoolKey(backgroundSettings, "showDefaultBGIfNoImage", tutorialVisible);

                // 默认背景「格」是否打开：tutorialBackground.tile.gameObject.activeSelf。
                bool? tileActive = TryReadTutorialTileActive(maker);
                if (tileActive.HasValue)
                {
                    SetBoolKey(backgroundSettings, "showDefaultBGTile", tileActive.Value);
                }

                notes.Add("教程图案=" + OnOffText(tutorialVisible)
                    + (tileActive.HasValue ? ("/默认格=" + OnOffText(tileActive.Value)) : ""));
            }
            catch (Exception ex)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：教程图案运行时反读失败（只跳过这一条）：" + ex.Message);
            }

            // ---------- ③ 自定义背景图（bgImage）是否在用 ----------
            // custBG.baseSprite 非空 = 该场景正在用自定义背景图（SetBackground 24076 分支）。
            // **不把它写成 bgImage 文件名**：场景关的自定义图往往来自富化装饰 / 预制体，
            // 硬写一个文件名会让副本去找不存在的文件（v2.50.61 的判断仍成立）。
            // 这里只记录「有没有」，并在日志里说明，避免用户以为漏识别。
            bool customImageInUse = TryReadCustBGHasSprite(maker);
            if (customImageInUse)
            {
                notes.Add("自定义背景图=在用（未写 bgImage，避免指向不存在的文件）");
            }

            if (notes.Count > 0)
            {
                UnityEngine.Debug.Log("[devmode] 官谱提取：背景设置 → " + string.Join("、", notes.ToArray()));
            }
        }

        // 读 scrLevelMaker 上的引用型字段并剥掉 Unity 伪 null。
        private static object TryReadMakerField(FieldInfo field, object maker)
        {
            if (field == null || maker == null)
            {
                return null;
            }
            try
            {
                object value = field.GetValue(maker);
                return IsUnityObjectAlive(value) ? value : null;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // Unity 的「已销毁对象」在 C# 里 != null，但作为 UnityEngine.Object 时 == null。
        private static bool IsUnityObjectAlive(object value)
        {
            if (value == null)
            {
                return false;
            }
            if (value is UnityEngine.Object unityObject)
            {
                return unityObject != null;
            }
            return true;
        }

        private static bool GetActiveSelf(object gameObject)
        {
            try
            {
                if (gameObject is GameObject go)
                {
                    return go.activeSelf;
                }
                if (gameObject is Component component)
                {
                    return component.gameObject.activeSelf;
                }
            }
            catch (Exception)
            {
                // 已销毁 / 不是 GameObject：当作不可见
            }
            return false;
        }

        // tutorialBackground.tile.gameObject.activeSelf —— 默认背景「格」是否打开。
        // 拿不到返回 null（调用方不写这一条，避免瞎猜）。
        private static bool? TryReadTutorialTileActive(object maker)
        {
            try
            {
                object tutorialBackground = TryReadMakerField(levelMakerTutorialBackground, maker);
                if (tutorialBackground == null || tutorialBackgroundTile == null)
                {
                    return null;
                }
                object tile = tutorialBackgroundTile.GetValue(tutorialBackground);
                if (tile is Transform transform && transform != null)
                {
                    return transform.gameObject.activeSelf;
                }
            }
            catch (Exception)
            {
                // 反射失败 = 拿不到，返回 null 让调用方跳过
            }
            return null;
        }

        // custBG.baseSprite != null = 场景正在使用自定义背景图。
        private static bool TryReadCustBGHasSprite(object maker)
        {
            try
            {
                object custBG = TryReadMakerField(levelMakerCustBG, maker);
                if (custBG == null || custBGBaseSprite == null)
                {
                    return false;
                }
                object sprite = custBGBaseSprite.GetValue(custBG);
                return sprite is UnityEngine.Sprite unitySprite && unitySprite != null;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static string OnOffText(bool value)
        {
            return value ? "开" : "关";
        }

        // 写一个 bool 键，并把它从 disabled 表里摘掉（标记为启用）。
        // 必要性（169652）：Encode 会跳过「disabled[key]==true 且 canBeDisabled」的键 —— 若事件模板里
        // 该键带着 disabled=true，我们写了值也不会进 JSON，编辑器里看起来「没识别到」。
        private static void SetBoolKey(object levelEvent, string key, bool value)
        {
            SetLevelEventValue(levelEvent, key, value);
            ClearDisabledKey(levelEvent, key);
        }

        // 把 disabled[key] 置 false（= 启用该属性）。拿不到 disabled 表就跳过 —— Encode 只在
        // 「disabled 里确实是 true」时才跳过，键不在表里本来就是写出去的。
        private static void ClearDisabledKey(object levelEvent, string key)
        {
            if (levelEventDisabledField == null || levelEvent == null)
            {
                return;
            }
            try
            {
                if (levelEventDisabledField.GetValue(levelEvent) is Dictionary<string, bool> disabled && disabled.ContainsKey(key))
                {
                    disabled[key] = false;
                }
            }
            catch (Exception)
            {
                // 非关键：写不进 disabled 也不影响键本身被序列化（只要它不在表里或值为 false）
            }
        }

        // v2.50.61：反读背景相机清屏色。scrCamera.instance（静态属性，25673）→ Bgcamstatic（public Camera，25520）。
        // 读不到（类型缺失 / 相机为空）返回 null，调用方跳过 —— 不影响谱面其余部分。
        private static string TryReadBackgroundCameraColor()
        {
            try
            {
                Type cameraType = AccessTools.TypeByName("scrCamera");
                object camera = GetStaticMemberValue(cameraType, "instance");
                if (camera is UnityEngine.Object unityObject && unityObject == null)
                {
                    camera = null;
                }
                if (camera == null)
                {
                    return null;
                }
                if (AccessTools.Field(cameraType, "Bgcamstatic")?.GetValue(camera) is Camera backgroundCamera && backgroundCamera != null)
                {
                    Color color = backgroundCamera.backgroundColor;
                    if (color.a <= 0.001f)
                    {
                        return null;   // 透明清屏 = 没有可还原的纯色背景
                    }
                    return ColorUtility.ToHtmlStringRGB(color);
                }
            }
            catch (Exception)
            {
                // 反射失败就当没有背景设置
            }
            return null;
        }

        // 把 songFilename 写进谱面 JSON：有键改键、没键插到 settings 开头（v2.50.39 起，原逻辑内联在活实例路径里）。
        private static string ApplySongFilename(string full, string songFilename)
        {
            string escaped = songFilename.Replace("\\", "\\\\").Replace("\"", "\\\"");
            if (Regex.IsMatch(full, "\"songFilename\"\\s*:"))
            {
                return Regex.Replace(
                    full,
                    "(\"songFilename\"\\s*:\\s*\")(?:[^\"\\\\]|\\\\.)*(\")",
                    "$1" + escaped + "$2");
            }

            return Regex.Replace(
                full,
                "(\"settings\"\\s*:\\s*\\{)",
                "$1\"songFilename\": \"" + escaped + "\", ",
                RegexOptions.None,
                TimeSpan.FromSeconds(2));
        }

        // v2.50.39：读内置官谱的 TextAsset 原文（"InternalLevels/<世界>/main"，与 LevelData.LoadLevel 同一路径）。
        // 只对 JSON 型官谱有值；场景烘焙型官谱（RJ-X / XO-X 这类 Mixed 世界的 X 关）资源容器里没有 main，
        // 返回 false —— 这正是「事件导不出来」的根因：游戏里根本不存在它们的谱面 JSON。
        internal static bool TryLoadInternalLevelJson(string sceneName, out string text)
        {
            text = null;
            try
            {
                if (string.IsNullOrEmpty(sceneName))
                {
                    return false;
                }

                string world = sceneName.Split('-')[0];
                TextAsset asset = Resources.Load<TextAsset>("InternalLevels/" + world + "/main");
                if (asset == null || string.IsNullOrEmpty(asset.text))
                {
                    return false;
                }

                text = asset.text;
                return text.Contains("\"angleData\"");
            }
            catch (Exception)
            {
                text = null;
                return false;
            }
        }

        internal static AudioClip GetCurrentSongClip()
        {
            object conductor = conductorProperty.GetValue(null, null);
            if (conductor is UnityEngine.Object conductorObject && conductorObject == null)
            {
                conductor = null;
            }
            if (conductor == null)
            {
                return null;
            }

            foreach (FieldInfo field in conductorSongSources)
            {
                AudioSource source = field.GetValue(conductor) as AudioSource;
                if (source != null && source.clip != null)
                {
                    return source.clip;
                }
            }

            return null;
        }
        internal static int GetChooseButtonTypeValue(object chooseCallback)
        {
            return Convert.ToInt32(chooseCallbackButtonType.GetValue(chooseCallback));
        }

        internal static object PreparePauseMenuAfterInterceptedClick(object chooseCallback)
        {
            object pauseMenu = chooseCallbackPauseMenu.GetValue(chooseCallback);
            if (pauseMenu == null)
            {
                throw new InvalidOperationException("暂停菜单点击上下文无效。");
            }

            pauseMenuDelayedAction.SetValue(pauseMenu, null);
            if (pauseMenu is Behaviour behaviour)
            {
                behaviour.enabled = true;
            }

            return pauseMenu;
        }

        internal static void HidePauseMenu(object pauseMenu)
        {
            pauseMenuHide.Invoke(pauseMenu, null);
        }
        internal static void OpenEditorFile(string levelPath)
        {
            object adoBase = UnityEngine.Object.FindFirstObjectByType(goToLevelEditor.DeclaringType);
            if (adoBase == null)
            {
                throw new InvalidOperationException("当前场景没有可用的 ADOBase 组件。");
            }

            // 从官谱 / 新宇宙场景切进编辑器时 GCS.internalLevelName 还挂着官谱名（v2.49.3 的坑）：
            // 不清掉的话 LoadLevel 会走「内建关卡」分支、把自定义路径按 '-' 截断去查 WorldData.dict
            // → KeyNotFoundException → 编辑器弹「加载失败」。这里与 OpenLevelInEditor 同样先清标记
            // （v2.50.38 补：以前只有编辑器内重载那条路清了）。
            MarkNextLevelAsCustom();
            editorLevelToOpenOnLoad.SetValue(null, levelPath);
            goToLevelEditor.Invoke(adoBase, null);
        }

        internal static void ClearPendingEditorFile()
        {
            editorLevelToOpenOnLoad.SetValue(null, null);
        }

        // ===== 关卡编辑器场景 =====
        // 编辑器是独立场景（scnEditor），和玩关卡时的 scnGame 不是一回事：
        //   - 「人已经在编辑器里」时，重载谱面要用编辑器自己的入口 scnEditor.OpenLevel(path)：
        //     它会 PauseIfUnpaused() 再开协程 OpenLevelCo(path) —— 读盘 → customLevel.LoadLevel →
        //     RemakePath / SelectFirstFloor / UpdateSongAndLevelSettings / ReloadAssets，就是「重载这张谱」本身。
        //   - 用 ADOBase.GoToLevelEditor() 则会走 scrLoader.LoadScene("scnEditor") 重载整个场景，
        //     玩家在编辑器里按按钮时不该这么干（也会白白丢掉编辑器状态）。
        internal static bool IsLevelEditor()
        {
            if (adoBaseIsLevelEditorProperty == null)
            {
                return false;
            }

            try
            {
                return (bool)adoBaseIsLevelEditorProperty.GetValue(null, null);
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static object GetEditorInstance()
        {
            if (scnEditorInstanceField == null)
            {
                return null;
            }

            try
            {
                object editor = scnEditorInstanceField.GetValue(null);
                if (editor == null || (editor is UnityEngine.Object unityObject && unityObject == null))
                {
                    return null;
                }

                return editor;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 在编辑器里重新打开指定谱面文件（读盘重建）。true = 已交给编辑器；false = 当前不在编辑器里。
        internal static bool OpenLevelInEditor(string levelPath)
        {
            if (string.IsNullOrEmpty(levelPath) || scnEditorOpenLevelMethod == null)
            {
                return false;
            }

            object editor = GetEditorInstance();
            if (editor == null)
            {
                return false;
            }

            MarkNextLevelAsCustom();
            scnEditorOpenLevelMethod.Invoke(editor, new object[] { levelPath });
            return true;
        }

        // 编辑器里是否已经有「正在编辑的关卡对象」（scnEditor.customLevel 非空）。
        // 切场景途中它会短暂为空 —— EditorReopenAfterExtract 用它当「编辑器准备好了」的第一道门。
        internal static bool HasEditorCustomLevel()
        {
            return GetEditorCustomLevel() != null;
        }

        // 编辑器是否正在读盘（scnEditor.isLoading，38738）。绑不到字段时返回 false（宁可早一点动手，
        // 由 EditorReopenAfterExtract 的「稳定 0.75 秒」兜住）。
        // ⚠ v2.50.95：以前读的是 scnGame.isLoading —— 那个字段在编辑器里恒为 true（只有「开始游戏」的
        // 协程会清回 false），结果「等读完盘」变成「永远等不到」，补开一次都没执行过。
        internal static bool IsEditorLoading()
        {
            object editor = GetEditorInstance();
            if (editor == null || scnEditorIsLoadingField == null)
            {
                return false;
            }

            try
            {
                object raw = scnEditorIsLoadingField.GetValue(editor);
                return raw is bool loading && loading;
            }
            catch (Exception)
            {
                return false;
            }
        }

        // 编辑器里是否有未保存的改动（scnEditor.unsavedChanges 是私有属性；OpenLevelCo 成功后置 false）。
        // 有改动时不能重开 —— 会把人刚做的东西扔掉。
        internal static bool IsEditorDirty()
        {
            object editor = GetEditorInstance();
            if (editor == null || scnEditorUnsavedChangesProperty == null)
            {
                return false;
            }

            try
            {
                object raw = scnEditorUnsavedChangesProperty.GetValue(editor, null);
                return raw is bool dirty && dirty;
            }
            catch (Exception)
            {
                return false;
            }
        }

        // 让游戏把接下来要打开的谱面当作「自定义关卡」解析（v2.49.3 修「转换重载时显示加载失败」）。
        //
        // 背景：ADOBase.isInternalLevel 是只读属性（=> GCS.internalLevelName != null），而
        // ADOFAI.LevelData.LoadLevel 在「内建关卡」分支里会把 levelPath 按 '-' 切开取第一段当世界名：
        //     string[] source = levelPath.Split('-');
        //     WorldData worldData = WorldData.dict[source.First()];
        // 玩家常常是「在编辑器里打开内建官谱（如 CI-X）→ 点换算」，此时 GCS.internalLevelName 仍是
        // 官谱名，isInternalLevel 为 true → 游戏拿我们的 "...\Worlds\CI-X_三球\main.adofai" 切出
        // "...\Worlds\CI" 去查表，抛 KeyNotFoundException，编辑器于是弹「加载失败」。日志里那条
        // "Error loading level file at ...: The given key '...\Worlds\CI' was not present in the dictionary."
        // 就是这个 —— 那个 key 恰好是「按 '-' 截断」的路径前缀，是判定这条分支的铁证。
        //
        // 清掉标记后走「自定义关卡」分支（RDFile.ReadAllText(levelPath)），正是换算产物该走的路径。
        // 玩家之后回主菜单再玩官谱时，游戏会在 scnGame 初始化里用 Persistence.savedCurrentLevel 重新填回这个标记，所以不影响其它关卡。
        //
        // ⚠ v2.49.4 更正：这里原本写着「音频 / 图片也改从关卡目录加载，正是换算产物该走的路径」——
        // 前半句是错的，而且害了玩家一轮。同一个 GCS.internalLevelName 不只用在这一个分支上，
        // TextureManager.LoadTexture 也读它（反编译 52426 行）：
        //     if (GCS.internalLevelName != null) texture2D = Resources.Load<Texture2D>("InternalLevels/" + world + "/" + name);
        // 也就是说清标记会一并关掉「装饰贴图从游戏资源里取」这条路。官谱的图片大多不在关卡文件夹里，
        // 于是清完标记再换算，产物里 300 多张图全「缺」→ 游戏给装饰退回 scrDecorationManager.defaultSprite
        // 占位贴图 → 而装饰尺寸 = 贴图原始像素 × scale/100，官谱的 scale 是按真实贴图（有的只有 69 字节）调的，
        // 套到尺寸不同的占位图上就变成巨大的白块 / 黑点阵（玩家报的「有些图片这个大小不对」）。
        //
        // 结论：不能把 internalLevelName 留着（会 KeyNotFoundException），也不能指望游戏自己找到官谱图片。
        // 正解是让换算产物自带素材 —— 用设置页的「素材目录」把谱面文件夹之外的图片 / 音乐找齐（LevelAssets），
        // 图片齐了，游戏就不必走占位图那条路，尺寸自然对。
        internal static void MarkNextLevelAsCustom()
        {
            try
            {
                if (gcsInternalLevelNameField == null)
                {
                    Type gcs = AccessTools.TypeByName("GCS");
                    if (gcs == null)
                    {
                        return;
                    }

                    gcsInternalLevelNameField = AccessTools.Field(gcs, "internalLevelName");
                    gcsLoadCustomFromBundleField = AccessTools.Field(gcs, "loadCustomFromBundle");
                }

                if (gcsInternalLevelNameField != null)
                {
                    gcsInternalLevelNameField.SetValue(null, null);
                }

                if (gcsLoadCustomFromBundleField != null)
                {
                    gcsLoadCustomFromBundleField.SetValue(null, false);
                }
            }
            catch (Exception)
            {
                // 拿不到标记只会退化成「内建关卡状态下重载失败」，不让重载流程本身再抛。
            }
        }

        // GCS.internalLevelName / GCS.loadCustomFromBundle：决定 ADOBase.isInternalLevel / isBundleLevel
        // 两个只读属性。字段布局在游戏 3.3.1 已验证；拿不到只影响上面那一步的修复。
        private static FieldInfo gcsInternalLevelNameField;
        private static FieldInfo gcsLoadCustomFromBundleField;

        // 编辑器当前正在编辑的关卡对象（scnEditor.customLevel，类型就是 scnGame）。
        internal static object GetEditorCustomLevel()
        {
            object editor = GetEditorInstance();
            if (editor == null || scnEditorCustomLevelField == null)
            {
                return null;
            }

            try
            {
                return scnEditorCustomLevelField.GetValue(editor);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 编辑器里正在编辑的关卡数据 / 谱面路径。编辑器场景下 scnGame.instance 一般也存在
        // （scnEditor.Awake 会把 scnGame 作为子场景载入），这里作为兜底来源。
        internal static object GetEditorLiveLevelData()
        {
            object customLevel = GetEditorCustomLevel();
            if (customLevel == null || levelDataField == null)
            {
                return null;
            }

            try
            {
                return levelDataField.GetValue(customLevel);
            }
            catch (Exception)
            {
                return null;
            }
        }

        internal static string GetEditorLiveLevelPath()
        {
            object customLevel = GetEditorCustomLevel();
            if (customLevel == null || scnGameLevelPathField == null)
            {
                return null;
            }

            try
            {
                return scnGameLevelPathField.GetValue(customLevel) as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // ADOBase.RestartScene()：游戏自己的「重开当前场景」。
        // 它的实现里对编辑器分支是：若 isLevelEditor 且 customLevel.levelPath 非空，
        // 先把它写进 scnEditor.levelToOpenOnLoad 再重载场景 —— 即「重开编辑器并重新打开当前谱」。
        internal static void RestartScene()
        {
            if (adoBaseRestartSceneMethod == null)
            {
                throw new InvalidOperationException("拿不到 ADOBase.RestartScene。");
            }

            adoBaseRestartSceneMethod.Invoke(null, null);
        }

        // 把异常连同 InnerException 链一起描述出来。
        // 反射调用（MethodInfo.Invoke）抛出的 TargetInvocationException 的 Message 只有
        // 「Exception has been thrown by the target of an invocation.」——真正的成因全在 InnerException，
        // 不展开就只能看到一句废话（实测为此多花了一轮排查）。
        internal static string DescribeException(Exception exception)
        {
            if (exception == null)
            {
                return "(null)";
            }

            string text = exception.GetType().Name + ": " + exception.Message;
            Exception inner = exception.InnerException;
            int depth = 0;
            while (inner != null && depth < 5)
            {
                text += "  ←  " + inner.GetType().Name + ": " + inner.Message;
                inner = inner.InnerException;
                depth++;
            }

            return text;
        }

        internal static void LoadScene(string sceneName)
        {
            if (loaderProperty != null && loaderLoadScene != null)
            {
                object loader = loaderProperty.GetValue(null, null);
                if (loader == null)
                {
                    throw new InvalidOperationException("游戏场景加载器尚未就绪。");
                }

                loaderLoadScene.Invoke(loader, new object[] { sceneName });
                return;
            }

            if (adoBaseLoadScene != null)
            {
                adoBaseLoadScene.Invoke(null, new object[] { sceneName });
                return;
            }

            throw new InvalidOperationException("当前游戏版本没有可用的场景加载入口。");
        }

        internal static string GetLiveLevelPath()
        {
            if (scnGameLevelPathField == null || scnGameInstanceField == null)
            {
                return null;
            }

            object scnGame = scnGameInstanceField.GetValue(null);
            if (scnGame == null || (scnGame is UnityEngine.Object unityObject && unityObject == null))
            {
                return null;
            }

            try
            {
                return scnGameLevelPathField.GetValue(scnGame) as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        internal static object GetSongSettings(object levelData)
        {
            if (levelData == null || levelDataSongSettings == null)
            {
                return null;
            }

            try
            {
                return levelDataSongSettings.GetValue(levelData);
            }
            catch (Exception)
            {
                return null;
            }
        }

        internal static float GetSongBpm(object levelData)
        {
            object songSettings = GetSongSettings(levelData);
            float bpm = (float)GetActionDouble(songSettings, "bpm", 0.0);
            if (float.IsNaN(bpm) || float.IsInfinity(bpm) || bpm <= 0f)
            {
                return 100f;
            }

            return bpm;
        }

        internal static object GetLiveLevelData()
        {
            if (levelDataField == null || scnGameInstanceField == null)
            {
                return null;
            }

            object scnGame = scnGameInstanceField.GetValue(null);
            if (scnGame == null || (scnGame is UnityEngine.Object unityObject && unityObject == null))
            {
                return null;
            }

            return levelDataField.GetValue(scnGame);
        }

        internal static void SetLiveLevelData(object levelData)
        {
            if (levelDataField == null || scnGameInstanceField == null || levelData == null)
            {
                return;
            }

            object scnGame = scnGameInstanceField.GetValue(null);
            if (scnGame == null || (scnGame is UnityEngine.Object unityObject && unityObject == null))
            {
                return;
            }

            levelDataField.SetValue(scnGame, levelData);
        }

        internal static string EncodeLevelData(object levelData)
        {
            if (levelData == null)
            {
                return null;
            }

            return (string)levelDataEncode.Invoke(levelData, null);
        }

        // ===== 动作事件（actions）读写 =====
        // 3.x 中动作事件保存在 LevelData.levelEvents，序列化后就是 .adofai 的 actions 数组。

        // 装饰走的是另一个容器（LevelData.decorations → JSON 顶层 decorations），
        // 以及 LevelEvent 上的类型化 visible 字段（装饰的「隐藏」开关）。
        private static FieldInfo levelDataDecorationsField;
        private static FieldInfo levelEventVisibleField;

        internal static System.Collections.IList GetLevelEvents(object levelData)
        {
            if (levelData == null || levelDataEventsField == null)
            {
                return null;
            }

            try
            {
                return levelDataEventsField.GetValue(levelData) as System.Collections.IList;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 顶层的 decorations 数组（官谱自带的那一批装饰就在这儿，换算时原样带过来）。
        internal static System.Collections.IList GetLevelDecorations(object levelData)
        {
            if (levelData == null || levelDataDecorationsField == null)
            {
                return null;
            }

            try
            {
                return levelDataDecorationsField.GetValue(levelData) as System.Collections.IList;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 装饰的「隐藏」= 把 LevelEvent.visible 设成 false（游戏 Encode 只在 !visible 时写这个键）。
        // 只改字段、不写 data：Encode() 先按字段 Add 一次 "visible"，之后还会把 data 的键再 Add 一遍，
        // 写 data 会让同一个 key 撞两次直接抛异常。
        internal static bool SetDecorationVisible(object decoration, bool visible)
        {
            if (decoration == null || levelEventVisibleField == null)
            {
                return false;
            }

            try
            {
                levelEventVisibleField.SetValue(decoration, visible);
                return true;
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static bool IsDecorationVisible(object decoration)
        {
            if (decoration == null || levelEventVisibleField == null)
            {
                return true;
            }

            try
            {
                object value = levelEventVisibleField.GetValue(decoration);
                return !(value is bool) || (bool)value;
            }
            catch (Exception)
            {
                return true;
            }
        }

        internal static string GetActionEventType(object action)
        {
            if (action == null || levelEventTypeOfEventField == null)
            {
                return null;
            }

            try
            {
                return levelEventTypeOfEventField.GetValue(action)?.ToString();
            }
            catch (Exception)
            {
                return null;
            }
        }

        internal static int GetActionFloor(object action)
        {
            if (action == null || levelEventFloorField == null)
            {
                return -1;
            }

            try
            {
                object val = levelEventFloorField.GetValue(action);
                return val == null ? -1 : Convert.ToInt32(val);
            }
            catch (Exception)
            {
                return -1;
            }
        }

        // v2.50.65：改事件所属格（拆格用）。floor 是 LevelEvent 的**类型化字段**、不在 data 字典里，
        // 所以不能走 SetActionValue（那会往 data 塞一个 "floor" 键，编码时与类型化字段撞键）。
        // LevelEvent 是 class（反编译 169109），直接改字段即可生效，列表本身不用动。
        internal static bool SetActionFloor(object action, int floor)
        {
            if (action == null || levelEventFloorField == null)
            {
                return false;
            }

            try
            {
                levelEventFloorField.SetValue(action, floor);
                return true;
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal static object GetActionValue(object action, string key)
        {
            if (action == null || levelEventItemProperty == null || string.IsNullOrEmpty(key))
            {
                return null;
            }

            try
            {
                return levelEventItemProperty.GetValue(action, new object[] { key });
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 取事件参数的「文本形式」。事件的枚举型参数（speedType / planets / ease 等）在 data 字典里
        // 存的可能是枚举值而不是字符串，此时 `GetActionValue(...) as string` 会拿到 null。
        // 必须先 ToString() 再比较，否则会出现「明明写着 Bpm 却被当成 Multiplier」这类静默错判
        // （曾导致跟球运镜的 BPM 时间轴把每个 SetSpeed 都当乘数连乘，BPM 涨到 10 倍以上）。
        internal static string GetActionText(object action, string key)
        {
            object value = GetActionValue(action, key);
            if (value == null)
            {
                return null;
            }

            try
            {
                return Convert.ToString(value);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 判断某个事件参数是否（不区分大小写地）包含给定片段，专治枚举文本形态不一致。
        internal static bool ActionTextContains(object action, string key, string fragment)
        {
            string text = GetActionText(action, key);
            return !string.IsNullOrEmpty(text)
                && text.IndexOf(fragment, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        internal static void SetActionValue(object action, string key, object value)
        {
            if (action == null || levelEventItemProperty == null || string.IsNullOrEmpty(key))
            {
                return;
            }

            try
            {
                levelEventItemProperty.SetValue(action, value, new object[] { key });
            }
            catch (Exception)
            {
            }
        }

        internal static bool ActionHasKey(object action, string key)
        {
            return GetActionValue(action, key) != null;
        }

        internal static double GetActionDouble(object action, string key, double fallback)
        {
            object value = GetActionValue(action, key);
            if (value == null)
            {
                return fallback;
            }

            try
            {
                return Convert.ToDouble(value);
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        // 事件的参数必须按「游戏内部形态」存放，这一点由 IL 证据钉死：
        //   - LevelEvent.set_Item(key, value) 的实现就是 data[key] = value —— 原样存，不做任何规范化；
        //   - ffxCameraPlus.Decode 读 position 是 (Vector2)evnt["position"]（unbox.any UnityEngine.Vector2），
        //     读 relativeTo / ease 是强转枚举；
        //   - 而 LevelEvent(Dictionary) 构造器 → Decode(dict, null, false) 会规范化：
        //     文本数组 → new Vector2(x,y) 并 box，字符串 → Enum.Parse。
        // 所以：新建事件一律走 Decode 那条路（CreateAction 的字典构造器分支）；
        // 「逐项 SetActionValue」这条兜底只会写坏值（实测症状：position 存成 List<object>，
        // 游戏一 Decode / ApplyEventsToFloors 就 InvalidCastException，播放直接崩、换算也中断）。
        internal static object CreateAction(int floor, string eventTypeName, IDictionary<string, object> data)
        {
            if (levelEventTypeClass == null)
            {
                return null;
            }

            if (levelEventDictionaryCtor != null)
            {
                try
                {
                    Dictionary<string, object> dict = new Dictionary<string, object>();
                    dict["floor"] = floor;
                    dict["eventType"] = eventTypeName;
                    if (data != null)
                    {
                        foreach (KeyValuePair<string, object> pair in data)
                        {
                            dict[pair.Key] = pair.Value;
                        }
                    }

                    return levelEventDictionaryCtor.Invoke(new object[] { dict });
                }
                catch (Exception ex)
                {
                    Main.LogDev("事件构造：字典构造器路径失败，改走兜底并只接受游戏内部形态的值（" + DescribeException(ex) + "）");
                }
            }

            if (levelEventTypeOfEventField == null)
            {
                return null;
            }

            // 兜底的硬约束：值里出现「列表 / 数组」就放弃 —— 那一定是 JSON 形态的向量（position 等），
            // 只有游戏的 Decode 才会把它变成 box 过的 Vector2；直接写进去就是上面那条崩溃路径。
            if (data != null)
            {
                foreach (KeyValuePair<string, object> pair in data)
                {
                    if (pair.Value is System.Collections.IList || (pair.Value is Array))
                    {
                        Main.LogDev("事件构造放弃：参数 " + pair.Key + " 是 JSON 形态的列表，兜底路径无法把它转成"
                            + "游戏内部形态（Vector2 等），宁可不建这个事件也不写坏值。");
                        return null;
                    }
                }
            }

            try
            {
                object enumValue = Enum.Parse(levelEventTypeOfEventField.FieldType, eventTypeName, true);
                object created = Activator.CreateInstance(levelEventTypeClass, new[] { (object)floor, enumValue });
                if (data != null)
                {
                    foreach (KeyValuePair<string, object> pair in data)
                    {
                        SetActionValue(created, pair.Key, pair.Value);
                    }
                }

                return created;
            }
            catch (Exception ex)
            {
                Main.LogDev("事件构造失败：" + DescribeException(ex));
                return null;
            }
        }

        // 事件参数键名列表（LevelEvent.data 的键）。
        internal static List<string> GetActionDataKeys(object action)
        {
            if (action == null || levelEventDataField == null)
            {
                return null;
            }

            try
            {
                IDictionary<string, object> dict =
                    levelEventDataField.GetValue(action) as IDictionary<string, object>;
                if (dict == null)
                {
                    return null;
                }

                return new List<string>(dict.Keys);
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 把事件参数值转成 JSON 形态（数字 / 布尔 / 字符串 / 列表），供 CreateAction 交给游戏的 Decode 重新规范化。
        // 事件里存的是游戏内部形态（float / box 过的枚举 / Vector2），直接塞回 Decode 不认，
        // 必须先摊平成它在 .adofai 里的写法。枚举取名字，Vector2 摊成 [x, y]。
        internal static object ToJsonLikeValue(object value)
        {
            if (value == null)
            {
                return null;
            }

            if (value is string || value is bool)
            {
                return value;
            }

            if (value is Vector2)
            {
                Vector2 vector = (Vector2)value;
                return new List<object> { vector.x, vector.y };
            }

            if (value is Enum)
            {
                return value.ToString();
            }

            if (value is System.Collections.IDictionary)
            {
                Dictionary<string, object> nested = new Dictionary<string, object>();
                System.Collections.IDictionary source = (System.Collections.IDictionary)value;
                foreach (object key in source.Keys)
                {
                    string text = key as string;
                    if (text == null)
                    {
                        continue;
                    }

                    nested[text] = ToJsonLikeValue(source[key]);
                }

                return nested;
            }

            if (value is System.Collections.IList)
            {
                List<object> list = new List<object>();
                foreach (object item in (System.Collections.IList)value)
                {
                    list.Add(ToJsonLikeValue(item));
                }

                return list;
            }

            if (value is float || value is double || value is int || value is long || value is short
                || value is byte || value is uint || value is sbyte || value is ushort || value is ulong)
            {
                return value;
            }

            if (value is IConvertible)
            {
                try
                {
                    return Convert.ToDouble(value);
                }
                catch (Exception)
                {
                    return null;
                }
            }

            // 认不出的类型（旧版遗留的复合结构等）：返回 null 表示「这一项不带走」，
            // 绝不 ToString() 成一段乱文本塞回游戏 —— 那会变成新的坏值来源。
            return null;
        }

        // 我们「新建」的跟随运镜事件是否真的被游戏规范化过：
        // position 必须是 box 过的 Vector2、relativeTo 不能还是字符串（字符串会在 Decode 时崩）。
        // 这一步是运行时自检：兜底路径一旦写出坏值，这里就会拦下来，不让它进谱面。
        internal static bool IsFollowEventWellTyped(object action)
        {
            if (action == null)
            {
                return false;
            }

            object position = GetActionValue(action, "position");
            if (!(position is Vector2))
            {
                return false;
            }

            object relativeTo = GetActionValue(action, "relativeTo");
            return !(relativeTo is string);
        }

        // angleOffset 位于 levelSettings 这个 LevelEvent 的数据字典里，不是普通字段。
        internal static float GetLevelAngleOffset(object levelData)
        {
            object levelSettings = GetLevelSettings(levelData);
            object value = GetActionValue(levelSettings, "angleOffset");
            if (value == null)
            {
                return 0f;
            }

            try
            {
                return Convert.ToSingle(value);
            }
            catch (Exception)
            {
                return 0f;
            }
        }

        internal static void SetLevelAngleOffset(object levelData, float value)
        {
            SetActionValue(GetLevelSettings(levelData), "angleOffset", value);
        }

        internal static object GetLevelSettings(object levelData)
        {
            if (levelData == null || levelDataLevelSettings == null)
            {
                return null;
            }

            try
            {
                return levelDataLevelSettings.GetValue(levelData);
            }
            catch (Exception)
            {
                return null;
            }
        }

        internal static System.Collections.Generic.List<float> GetAngleData(object levelData)
        {
            if (levelData == null || levelDataAngleData == null)
            {
                return null;
            }

            return levelDataAngleData.GetValue(levelData) as System.Collections.Generic.List<float>;
        }

        internal static void SetAngleData(object levelData, System.Collections.Generic.List<float> angles)
        {
            if (levelData == null || levelDataAngleData == null || angles == null)
            {
                return;
            }

            levelDataAngleData.SetValue(levelData, angles);
        }

        // 旧格式谱面（只有 pathData）也要能换算：按游戏自身规则补齐 angleData。
        // 判据与游戏 LevelData 一致（见 PathDataMigrator 的说明）：angleData 空、而 pathData 非空就是旧格式。
        // pathData 本身**不清掉**（万一要回退），落盘时由 Main 的 ForceNewFormatAngleData 统一转成新格式。
        internal static System.Collections.Generic.List<float> EnsureAngleData(object levelData, out string note)
        {
            note = string.Empty;
            System.Collections.Generic.List<float> angles = GetAngleData(levelData);
            if (angles != null && angles.Count >= 2)
            {
                return angles;
            }

            float[] migrated = PathDataMigrator.Migrate(GetPathData(levelData));
            if (migrated == null || migrated.Length < 2)
            {
                return angles;
            }

            System.Collections.Generic.List<float> list = new System.Collections.Generic.List<float>(migrated);
            SetAngleData(levelData, list);
            note = "旧格式谱面（只有 pathData）：已按游戏自身规则迁移出 " + list.Count
                + " 格角度再换算。注意成品会改用新版方块贴图 —— legacySpriteTiles 就是 isOldLevel 本身，保留它成品加载不出来。";
            return list;
        }

        internal static string GetPathData(object levelData)
        {
            if (levelData == null || levelDataPathData == null)
            {
                return null;
            }

            try
            {
                return levelDataPathData.GetValue(levelData) as string;
            }
            catch (Exception)
            {
                return null;
            }
        }

        // 读不到角度时把「为什么」一起说清楚，别只丢一句「无法读取 angleData」。
        internal static string DescribeAngleDataProblem(object levelData)
        {
            string pathData = GetPathData(levelData);
            if (string.IsNullOrEmpty(pathData))
            {
                return "（这张谱既没有 angleData，也没有 pathData —— 谱面可能还没加载完，或是空壳文件。）";
            }

            return "（pathData 只有 " + pathData.Length + " 个字符，不足 2 格。）";
        }

        // 源谱面是不是「旧格式」（磁盘上只有 pathData、tiles 走 legacySpriteTiles 那套旧贴图）。
        // 判据直接取游戏自己的 isOldLevel 字段（2.9.8 与 3.x 都有），不靠猜 version。
        internal static bool IsLegacyPathLevel(object levelData)
        {
            if (levelData == null || levelDataIsOldLevel == null)
            {
                return false;
            }

            try
            {
                if (!(bool)levelDataIsOldLevel.GetValue(levelData))
                {
                    return false;
                }
            }
            catch (Exception)
            {
                return false;
            }

            string pathData = GetPathData(levelData);
            return !string.IsNullOrEmpty(pathData) && pathData.Length >= 2;
        }

        // 清空 pathData 并标记为新型谱面，确保重载时引擎改用 angleData（而非用旧格式 pathData 反推角度，那样会覆盖掉 ÷2）。
        internal static void ForceNewFormatAngleData(object levelData)
        {
            if (levelData == null)
            {
                return;
            }

            try
            {
                if (levelDataPathData != null)
                {
                    levelDataPathData.SetValue(levelData, null);
                }
            }
            catch (Exception)
            {
            }

            try
            {
                if (levelDataIsOldLevel != null)
                {
                    levelDataIsOldLevel.SetValue(levelData, false);
                }
            }
            catch (Exception)
            {
            }
        }

        internal static string GetLiveLevelDataJson(out float angleOffset, out int actionCount)
        {
            angleOffset = 0f;
            actionCount = 0;
            if (levelDataField == null || scnGameInstanceField == null)
            {
                return null;
            }

            object scnGame = scnGameInstanceField.GetValue(null);
            if (scnGame == null || (scnGame is UnityEngine.Object unityObject && unityObject == null))
            {
                return null;
            }

            object levelData = levelDataField.GetValue(scnGame);
            if (levelData == null)
            {
                return null;
            }

            string json = (string)levelDataEncode.Invoke(levelData, null);
            angleOffset = GetLevelAngleOffset(levelData);
            object actions = GetLevelEvents(levelData);
            if (actions is System.Collections.ICollection collection)
            {
                actionCount = collection.Count;
            }

            return json;
        }

        private static int ToPercentage(object value, int fallback)
        {
            float number = Convert.ToSingle(value);
            if (float.IsNaN(number) || float.IsInfinity(number) || number < 0f)
            {
                return fallback;
            }

            return (int)Math.Round(number * 100f);
        }

        private static void SetLevelEventValue(object levelEvent, string key, object value)
        {
            if (levelEvent == null)
            {
                throw new InvalidOperationException("LevelData.Setup 未创建默认设置事件。");
            }

            levelEventIndexerSetter.Invoke(levelEvent, new[] { (object)key, value });
        }

        // 成员口径跨版本会变（3.x 把若干静态字段改成了属性）⇒ 字段/属性都认。
        internal static object GetMemberValue(MemberInfo member, object instance)
        {
            if (member is PropertyInfo property)
            {
                return property.GetValue(instance, null);
            }

            if (member is FieldInfo field)
            {
                return field.GetValue(instance);
            }

            return null;
        }

        internal static object GetStaticMemberValue(Type type, string name)
        {
            if (type == null)
            {
                return null;
            }

            PropertyInfo property = type.GetProperty(name, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
            if (property != null)
            {
                return property.GetValue(null, null);
            }

            FieldInfo field = type.GetField(name, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);
            return field?.GetValue(null);
        }

        internal static MemberInfo GetMember(Type type, string name)
        {
            if (type == null)
            {
                return null;
            }

            MemberInfo property = AccessTools.Property(type, name);
            if (property != null)
            {
                return property;
            }

            return AccessTools.Field(type, name);
        }

        // 编译器生成的闭包类名带序号，各版本不同（3.4.0 = <>c__DisplayClass111_0，2.9.8 = <>c__DisplayClass124_0）
        // ⇒ 按「有 <Choose>b__0 + buttonType + <>4__this」三个特征找，不认死名字。
        internal static Type FindChooseCallbackType(Type pauseMenuType)
        {
            const BindingFlags All = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
            foreach (Type nested in pauseMenuType.GetNestedTypes(BindingFlags.Public | BindingFlags.NonPublic))
            {
                if (nested.GetMethod("<Choose>b__0", All) == null)
                {
                    continue;
                }

                if (nested.GetField("buttonType", All) == null || nested.GetField("<>4__this", All) == null)
                {
                    continue;
                }

                return nested;
            }

            throw new MissingMemberException(pauseMenuType.FullName, "<>c__DisplayClass*_0 (Choose)");
        }

        private static Type RequireNestedType(Type declaringType, string name)
        {
            return declaringType.GetNestedType(name, BindingFlags.Public | BindingFlags.NonPublic)
                ?? throw new MissingMemberException(declaringType.FullName, name);
        }
        private static Type RequireType(string name)
        {
            return AccessTools.TypeByName(name)
                ?? throw new MissingMemberException("找不到游戏类型：" + name + "。请确认游戏版本为 3.3.1。");
        }

        private static PropertyInfo RequireProperty(Type type, string name)
        {
            return AccessTools.Property(type, name)
                ?? throw new MissingMemberException(type.FullName, name);
        }

        private static FieldInfo RequireField(Type type, string name)
        {
            return AccessTools.Field(type, name)
                ?? throw new MissingFieldException(type.FullName, name);
        }

        // 造一个「已 Setup」的 LevelData：
        //   3.x  → new LevelData(true)
        //   2.9.x → new LevelData() + Setup()（2.9.x 的无参构造什么都不建，不调 Setup 会一堆 null 集合）
        internal static object NewLevelData()
        {
            if (levelDataConstructor != null)
            {
                return levelDataConstructor.Invoke(new object[] { true });
            }
            object levelData = Activator.CreateInstance(levelDataTypeForNew, true);
            levelDataSetUp.Invoke(levelData, null);
            return levelData;
        }

        private static MethodInfo RequireMethod(Type type, string name, params Type[] parameters)
        {
            MethodInfo method = parameters == null || parameters.Length == 0
                ? AccessTools.Method(type, name)
                : AccessTools.Method(type, name, parameters);
            return method ?? throw new MissingMethodException(type.FullName, name);
        }
    }
}