using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal sealed class IslandManager
    {
        private sealed class OverlayBehaviour : MonoBehaviour
        {
            internal IslandManager Owner;

            private void LateUpdate()
            {
                if (Owner != null) Owner.EnforceEditorCameraZoom();
            }

            private void OnGUI()
            {
                if (Owner != null)
                    Owner.DrawEditorOverlay();
            }
        }
        private sealed class SpinBehaviour : MonoBehaviour
        {
            internal float DegreesPerSecond = 120f;

            private void Update()
            {
                transform.Rotate(0f, 0f, DegreesPerSecond * Time.unscaledDeltaTime, Space.Self);
            }
        }
        private sealed class PortalTarget
        {
            internal int Type;
            internal string Target;
            // v2.50.97：登记时把它绑在对象本身上。Unity 的实例 ID 会在对象销毁后被**重用**，
            // 只按 ID 查表的话，换场景后新建的方块可能撞上旧传送门的 ID ⇒ 它的 StartEffect 被吞掉
            //（球落上去也不选世界），表现就是「世界地图上的方块整条不见了」。
            internal UnityEngine.Object Owner;
        }
        private sealed class LocalEndpoint
        {
            internal GameObject Object;
            internal Component Floor;
            internal string Variable;
            internal bool Gem;
        }

        private sealed class ModGridNode
        {
            internal GameObject Object;
            internal Component Floor;
            internal Vector2Int Grid;
        }

        private sealed class RendererState
        {
            internal SpriteRenderer Renderer;
            internal Color Color;
            internal Sprite Sprite;
        }

        private sealed class IslandState
        {
            internal Component Island;
            internal int Type;
            internal bool Active;
            internal Vector3 Position;
            internal readonly List<RendererState> Renderers = new List<RendererState>();
            internal readonly Dictionary<Behaviour, bool> Behaviours = new Dictionary<Behaviour, bool>();
        }

        private readonly UnityModManager.ModEntry.ModLogger logger;
        private readonly string modDirectory;
        private readonly List<IslandState> originals = new List<IslandState>();
        private readonly List<UnityEngine.Object> createdAssets = new List<UnityEngine.Object>();
        private readonly List<GameObject> createdPortals = new List<GameObject>();
        private readonly Dictionary<int, PortalTarget> portalTargets = new Dictionary<int, PortalTarget>();
        private readonly Dictionary<int, LocalEndpoint> localEndpoints = new Dictionary<int, LocalEndpoint>();
        private readonly Dictionary<Vector2Int, ModGridNode> modGridNodes = new Dictionary<Vector2Int, ModGridNode>();
        private readonly Dictionary<int, ModGridNode> modNodesByFloor = new Dictionary<int, ModGridNode>();
        private Type islandComponentType;
        private Type selectorType;
        private FieldInfo islandTypeField;
        private FieldInfo islandWorldTilesField;
        private FieldInfo islandSpeedTrialTilesField;
        private FieldInfo selectorWorldField;
        private FieldInfo selectorIslandField;
        private FieldInfo selectorSpeedTrialField;
        private FieldInfo selectorIconField;
        private MethodInfo selectorSetIconMethod;
        private PropertyInfo worldDataProperty;
        private PropertyInfo levelSelectProperty;
        private PropertyInfo rdInputLeftPressProperty;
        private PropertyInfo rdInputRightPressProperty;
        private PropertyInfo rdInputUpPressProperty;
        private PropertyInfo rdInputDownPressProperty;
        private PropertyInfo rdInputHoldingControlProperty;
        private PropertyInfo rdInputHoldingShiftProperty;
        private PropertyInfo rdInputHoldingAltProperty;
        private MethodInfo rdInputWentDownMethod;
        private Type scrControllerType;
        private PropertyInfo controllerProperty;
        private FieldInfo camyField;
        private MethodInfo jumpToWorldPortal;
        private MethodInfo jumpToIslandFloor;
        private Type scnGameType;
        private FieldInfo scnGameInstanceField;
        private MethodInfo loadAndPlayLevel;
        private FieldInfo levelSelectIslandsField;
        private int sceneHandle = -1;
        private GameObject customIsland;
        private GameObject musicObject;
        private AudioClip musicClip;
        private string status;
        // v2.50.98：放置结果再在屏幕下方中央闪一下。以前只写在左面板最底下，
        // 谁也看不见 ——「点了没反应」和「放出来了但没看见」就分不清了。
        private string flashText;
        private float flashUntil;
        private static GUIStyle flashStyle;
        private string pendingLevelPath;
        private Component visualSelected;
        private bool visualDragging;
        private Vector3 visualDragOffset;
        private OverlayBehaviour overlay;
        private bool editorActive;
        private Component editorIsland;
        private GameObject selectedGridObject;
        private GameObject clipboardGridObject;
        // v2.50.85：地板母版（见 GetFloorTemplate）。母版本体 inactive，挂在临时的
        // devmode_地板模板容器 下；容器是场景根对象 ⇒ 换场景自动消失，不会串贴图。
        private GameObject floorTemplateMaster;
        private GameObject floorTemplateHolder;
        private int floorTemplateMasterScene = -1;
        private int floorTemplateMasterIsland;
        private GameObject highlightedObject;
        private readonly Dictionary<SpriteRenderer, Color> highlightColors = new Dictionary<SpriteRenderer, Color>();
        private Vector2Int selectedGrid;
        private Vector3 editorCameraOriginalPosition;
        private float editorOriginalTimeScale = 1f;
        private Component pinnedPlanet;
        private Vector3 pinnedPlanetPosition;
        // v2.50.53：岛屿编辑时是否固定球（Settings.IslandEditorPinBall 的运行时缓存，
        // 每帧随 settings 刷新）。false = 球交给场景正常驱动，不再每帧写回位置。
        private bool pinBallDuringEdit = true;
        private string editorDebugText = string.Empty;
        internal string EditorDebugText => editorDebugText;
        private float editorOriginalOrthoSize = 5f;
        private float editorZoom = 1f;
        private float editorTargetZoom = 1f;
        private bool cameraDragging;
        private bool editorObjectDragging;
        private int selectedTool;
        private Behaviour editorCameraFollow;
        private Vector3 lastMouseWorld;
        private Texture2D gridTexture;
        private Type floorType;
        private Type speedEffectType;
        private Type gemType;
        private Type planetType;
        private FieldInfo speedEffectField;
        private FieldInfo floorIsPortalField;
        private FieldInfo floorFreeroamField;
        private FieldInfo floorLandableField;
        private FieldInfo floorColliderShouldBeEnabledField;
        private FieldInfo floorIconField;
        // 弱绑定（v2.50.97）：LevelSelectIsland.speedTrial —— 只给「方块清点」诊断用，缺失不影响功能。
        private FieldInfo islandSpeedTrialField;
        private FieldInfo floorHasLitField;
        private FieldInfo floorIsSafeField;
        private FieldInfo floorUnstableField;
        private FieldInfo floorIsFakeField;
        private FieldInfo floorTapsNeededField;
        private FieldInfo floorTapsSoFarField;
        // v2.50.86：落地判定（反编译 20880）与落点基准（21619）用到的字段。
        // 全走 AccessTools.Field，取不到就跳过 —— 不让这些可选字段把整个绑定弄挂。
        private FieldInfo floorFreeroamGeneratedField;
        private FieldInfo floorFreeroamRegionField;
        private FieldInfo floorStartPosField;
        private FieldInfo floorStartRotField;
        private FieldInfo floorTweenRotField;
        private PropertyInfo adoBaseLmProperty;
        private FieldInfo levelMakerFreeroamListField;
        private MethodInfo updateFloorIconMethod;
        private Type foolJokerType;
        private Type foolSwirlType;
        private PropertyInfo gcProperty;
        private PropertyInfo levelSelectChosenPlanetProperty;
        private FieldInfo planetCurrentFloorField;
        private MethodInfo planetMoveMethod;
        private readonly List<GameObject> editorCreatedObjects = new List<GameObject>();
        private readonly Dictionary<Transform, Vector3> movedGemPositions = new Dictionary<Transform, Vector3>();
        private readonly List<string> officialWorlds = new List<string>();
        private int officialWorldIndex;
        private int editedPortalInstanceId = int.MinValue;
        private int editedPortalType;
        private string editedPortalTarget = string.Empty;
        private float lastMRealtime = -10f;
        private Vector2 editorGridOrigin;
        private int editorGridOriginHandle = -1;
        private float editorGridZ;
        private Component currentIsland;
        private Component previousIsland;
        private float lastLocalTeleportRealtime = -10f;
        private int lastModGridMoveFrame = -1;
        private const float LeftPanelWidth = 330f;
        private const float RightPanelWidth = 380f;

        // v2.50.88：编辑期把「世界地图上的入口文案」临时藏起来（关卡编辑器 / 自定义关卡 / 校准 …）。
        // 这些字不是我们的 IMGUI 画的，是场景里的 TextMesh / Canvas 文字（一部分还是别的模组加的），
        // 叠在编辑网格上就是一片乱；退出编辑时逐条还原成原来的可见状态。
        private sealed class HiddenVisual
        {
            internal Renderer Renderer;
            internal Behaviour Behaviour;
            internal bool WasEnabled;
        }

        private readonly List<HiddenVisual> hiddenVisuals = new List<HiddenVisual>();
        private float nextLabelScanRealtime;
        private static readonly string[] MapLabelKeywords =
        {
            "关卡编辑器", "自定义关卡", "校准", "Level Editor", "Custom Level", "Calibration"
        };
        private static Texture2D panelFillTexture;
        private static bool panelFillDark;
        private static bool panelFillReady;

        internal IslandManager(UnityModManager.ModEntry.ModLogger logger, string modDirectory)
        {
            this.logger = logger;
            this.modDirectory = modDirectory;
            InitializeBindings();
            var overlayObject = new GameObject("devmode_IslandEditorOverlay");
            UnityEngine.Object.DontDestroyOnLoad(overlayObject);
            overlay = overlayObject.AddComponent<OverlayBehaviour>();
            overlay.Owner = this;
        }

        internal void OnGUI(Settings settings)
        {
            GUILayout.Space(10f);
            settings.EnableIslandManager = GUILayout.Toggle(settings.EnableIslandManager, "9. 编辑岛屿");
            // 关闭开关后说明文字仍保留在面板，只是灰掉（不再直接从面板移除）。
            bool previousEnabled = GUI.enabled;
            GUI.enabled = settings.EnableIslandManager;
            GUILayout.Label("任意含有球和地板的场景按 M，会编辑球所在的地板区域；再次按 M 或 Esc 退出。");
            GUILayout.Label("编辑中：网格自动对齐原世界地板；鼠标中键/右键拖动视角，左键选择。");
            // v2.50.53：「编辑的时候球要不要动」。默认勾上 = 原行为（球固定在进入编辑时的位置）。
            bool pinBefore = settings.IslandEditorPinBall;
            settings.IslandEditorPinBall = GUILayout.Toggle(settings.IslandEditorPinBall, "编辑时固定球的位置（关闭 = 球跟场景一起动）");
            if (editorActive && settings.IslandEditorPinBall && !pinBefore)
            {
                // 编辑中途重新勾上：按「现在」的位置重新固定，不跳回进入编辑时的旧位置。
                RecapturePinnedPlanet();
            }
            GUI.enabled = previousEnabled;
            if (!string.IsNullOrEmpty(status))
                GUILayout.Label(status);
        }
        internal void Update(Settings settings)
        {
            Scene scene = SceneManager.GetActiveScene();
            if (scene.name == "scnGame" && !string.IsNullOrEmpty(pendingLevelPath))
            {
                object game = scnGameInstanceField.GetValue(null);
                if (game != null)
                {
                    string path = pendingLevelPath;
                    pendingLevelPath = null;
                    loadAndPlayLevel.Invoke(game, new object[] { path });
                    SetStatus("正在游玩自定义谱面：" + Path.GetFileName(path));
                }
            }

            if (SceneKey(scene) != sceneHandle)
            {
                if (editorActive)
                    ExitEditor();
                if (sceneHandle != -1)
                    ClearSceneReferences();
                sceneHandle = SceneKey(scene);
                CaptureOriginals();
            }

            MaintainWalkableFloors();
            pinBallDuringEdit = settings.IslandEditorPinBall;
            UpdateEditorMode(settings);
            UpdateIndependentGridInput(settings);
            if (editorActive && Time.realtimeSinceStartup >= nextLabelScanRealtime)
            {
                nextLabelScanRealtime = Time.realtimeSinceStartup + 1f;
                HideMapLabels();
            }
        }

        private void UpdateIndependentGridInput(Settings settings)
        {
            if (editorActive || !settings.EnableIslandManager || modGridNodes.Count == 0)
                return;
            if (SceneManager.GetActiveScene().name != "scnLevelSelect")
                return;

            object levelSelect = levelSelectProperty.GetValue(null, null);
            if (levelSelect != null)
                ProcessIndependentGridInput(levelSelect);
        }

        internal void ProcessIndependentGridInput(object levelSelect)
        {
            if (!HasIslandWalkInput() || editorActive || modGridNodes.Count == 0 || levelSelect == null)
                return;

            Component orbitingPlanet = levelSelectChosenPlanetProperty.GetValue(levelSelect, null) as Component;
            if (orbitingPlanet == null)
                return;
            Component currentFloor = planetCurrentFloorField.GetValue(orbitingPlanet) as Component;
            if (currentFloor == null)
                return;

            Vector2 offset = (Vector2)(orbitingPlanet.transform.position - currentFloor.transform.position);
            if (offset.sqrMagnitude < 0.01f)
                return;
            bool horizontal = Mathf.Abs(offset.x) >= Mathf.Abs(offset.y);
            int direction = horizontal
                ? (offset.x >= 0f ? 1 : -1)
                : (offset.y >= 0f ? 1 : -1);
            logger.Log("模组任意键移动：外圈球偏移 "
                + offset.x.ToString("0.00", CultureInfo.InvariantCulture) + ","
                + offset.y.ToString("0.00", CultureInfo.InvariantCulture)
                + "；判定 " + (horizontal ? "横向" : "纵向") + " " + direction);
            TryMoveOnEditedGrid(levelSelect, horizontal, direction);
        }

        private bool HasIslandWalkInput()
        {
            // ADOFAI reads keyboard state through RDInput/Rewired, not UnityEngine.Input.
            // Keep M/Esc, arrows, numbers and modifier chords available as hotkeys.
            if (Convert.ToBoolean(rdInputHoldingControlProperty.GetValue(null, null), CultureInfo.InvariantCulture)
                || Convert.ToBoolean(rdInputHoldingAltProperty.GetValue(null, null), CultureInfo.InvariantCulture)
                || Convert.ToBoolean(rdInputHoldingShiftProperty.GetValue(null, null), CultureInfo.InvariantCulture))
                return false;

            for (int index = 0; index < 26; index++)
            {
                KeyCode key = (KeyCode)((int)KeyCode.A + index);
                if (key != KeyCode.M && WentDown(key))
                    return true;
            }

            return WentDown(KeyCode.Space)
                || WentDown(KeyCode.Return)
                || WentDown(KeyCode.KeypadEnter)
                || WentDown(KeyCode.BackQuote)
                || WentDown(KeyCode.Minus)
                || WentDown(KeyCode.Equals)
                || WentDown(KeyCode.LeftBracket)
                || WentDown(KeyCode.RightBracket)
                || WentDown(KeyCode.Backslash)
                || WentDown(KeyCode.Semicolon)
                || WentDown(KeyCode.Quote)
                || WentDown(KeyCode.Comma)
                || WentDown(KeyCode.Period)
                || WentDown(KeyCode.Slash);
        }

        private bool WentDown(KeyCode key)
        {
            return Convert.ToBoolean(rdInputWentDownMethod.Invoke(null, new object[] { key }), CultureInfo.InvariantCulture);
        }
        private void UpdateEditorMode(Settings settings)
        {
            if (!settings.EnableIslandManager)
            {
                if (editorActive)
                    ExitEditor();
                return;
            }

            if (Input.GetKeyDown(KeyCode.M) && Time.realtimeSinceStartup - lastMRealtime > 0.3f)
            {
                lastMRealtime = Time.realtimeSinceStartup;
                if (editorActive)
                {
                    ExitEditor();
                    return;
                }

                Vector3 planetPosition;
                Vector3 gridOrigin;
                editorIsland = FindEditableRegionAtPlanet(out planetPosition, out gridOrigin);
                if (editorIsland != null)
                {
                    // v2.50.98：网格原点以前「每个场景只记一次」。同一场景里只要地图整体挪过
                    // （世界地图切世界、重进关卡、岛屿重排），原点就和实际坐标错开 ——
                    // 按 M 后相机被搬到「旧原点的那个格子」上，画面空白，只剩最初那块地方看得见。
                    // 现在每次进入编辑都按「当前最近格」重新校准：格相位永远是格中心，
                    // 整数部分变了也无所谓，把已登记节点的网格键一起重映射即可。
                    editorGridOriginHandle = SceneKey(SceneManager.GetActiveScene());
                    var newOrigin = new Vector2(gridOrigin.x, gridOrigin.y);
                    // z 每次都跟当前格走：不同岛屿/区域的图层深度不一样，z 留着旧值
                    // 会让新放的东西排在岛屿贴图后面，看上去就是「放不出来」。
                    editorGridZ = gridOrigin.z;
                    if ((editorGridOrigin - newOrigin).sqrMagnitude > 0.0001f)
                    {
                        editorGridOrigin = newOrigin;
                        RemapModGridNodes();
                    }
                    selectedGrid = WorldToGrid(planetPosition);
                    EnterEditor();
                }
                else
                {
                    // v2.50.98：进不去时把「到底缺什么」写进日志，别再只说一句「没有」。
                    int floors = 0;
                    int activeFloors = 0;
                    foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType))
                    {
                        Component floor = item as Component;
                        if (floor == null || floor.gameObject.scene != SceneManager.GetActiveScene())
                            continue;
                        floors++;
                        if (floor.gameObject.activeInHierarchy)
                            activeFloors++;
                    }
                    Main.LogDev("岛屿编辑器：进入失败 —— 场景 " + SceneManager.GetActiveScene().name
                        + " 找到 scrFloor " + floors + " 个（activeInHierarchy " + activeFloors
                        + " 个），editorIsland=" + (editorIsland == null ? "null" : editorIsland.gameObject.name) + "。");
                    SetStatus("当前场景没有可编辑的球和地板。");
                }
            }

            if (!editorActive)
                return;
            bool control = Input.GetKey(KeyCode.LeftControl) || Input.GetKey(KeyCode.RightControl);
            if (control && Input.GetKeyDown(KeyCode.C))
                CopySelectedObject();
            if (control && Input.GetKeyDown(KeyCode.V))
                PasteCopiedObject();

            if (Input.GetKeyDown(KeyCode.T))
            {
                TeleportPlanetToSelectedGrid();
                return;
            }
            if (Input.GetKeyDown(KeyCode.Escape))
            {
                ExitEditor();
                return;
            }

            if (Input.GetKeyDown(KeyCode.P))
            {
                Main.LogDev("[编辑器] " + (editorDebugText ?? string.Empty));
            }

            Camera activeCamera = Camera.main;
            if (activeCamera == null)
                return;

            bool pointerInSidebar = Input.mousePosition.x < LeftPanelWidth || Input.mousePosition.x > Screen.width - RightPanelWidth;
            if (!pointerInSidebar && (Input.GetMouseButtonDown(1) || Input.GetMouseButtonDown(2)))
            {
                cameraDragging = true;
                lastMouseWorld = MouseWorld(activeCamera, Input.mousePosition, editorIsland.transform.position.z);
            }
            if (cameraDragging && (Input.GetMouseButton(1) || Input.GetMouseButton(2)))
            {
                Vector3 current = MouseWorld(activeCamera, Input.mousePosition, editorIsland.transform.position.z);
                activeCamera.transform.position += lastMouseWorld - current;
                lastMouseWorld = MouseWorld(activeCamera, Input.mousePosition, editorIsland.transform.position.z);
            }
            if (Input.GetMouseButtonUp(1) || Input.GetMouseButtonUp(2))
                cameraDragging = false;

            if (!pointerInSidebar && Input.mouseScrollDelta.y != 0f && activeCamera.orthographic)
            {
                editorTargetZoom = Mathf.Clamp(editorTargetZoom + Input.mouseScrollDelta.y * 0.12f, 0.25f, 4f);
            }

            if (activeCamera.orthographic && Mathf.Abs(editorZoom - editorTargetZoom) > 0.0001f)
            {
                editorZoom = Mathf.Lerp(editorZoom, editorTargetZoom, 0.35f);
                activeCamera.orthographicSize = editorOriginalOrthoSize / editorZoom;
            }

            if (!pointerInSidebar && Input.GetMouseButtonDown(0))
            {
                // v2.50.98：投影平面改用「网格原点那一层的 z」，不再用 editorIsland 节点的 z。
                // 两者不一定相同（岛屿节点常挂在别的 z 上），z 一错，鼠标落到哪一格就整体偏，
                // 于是每次点击都压在邻格已有的地板上。
                Vector3 world = MouseWorld(activeCamera, Input.mousePosition, editorGridZ);
                Vector2Int clickedGrid = WorldToGrid(world);
                GameObject existing = FindEditableObject(GridToWorld(clickedGrid));
                bool shift = Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
                // v2.50.98：只有「我们自己放的对象」才把左键抢走做选中/拖动。
                // 以前只要 0.7 格内有任何原版地板就抢 ⇒ 世界地图上满地都是格子，
                // 每一击都变成「选中」，新东西永远放不出来（正是「这几个全都放不出来」）。
                // 想选中/移动原版对象：按住 Shift 再点。
                if (existing != null && (editorCreatedObjects.Contains(existing) || shift))
                {
                    selectedGrid = clickedGrid;
                    selectedGridObject = existing;
                    LocalEndpoint selectedEndpoint = FindLocalEndpoint(existing);
                    if (selectedEndpoint != null)
                        Main.Settings.IslandLinkVariable = selectedEndpoint.Variable;
                    editorObjectDragging = true;
                }
                else
                {
                    selectedGrid = clickedGrid;
                    PlaceSelectedToolAt(clickedGrid);
                }
            }
            if (editorObjectDragging && !pointerInSidebar && Input.GetMouseButton(0) && selectedGridObject != null)
            {
                Vector3 world = MouseWorld(activeCamera, Input.mousePosition, editorGridZ);
                Vector2Int targetGrid = WorldToGrid(world);
                Vector2Int delta = targetGrid - selectedGrid;
                if (delta != Vector2Int.zero)
                    MoveSelected(delta.x, delta.y);
            }
            if (Input.GetMouseButtonUp(0))
                editorObjectDragging = false;        }

        private void EnforceEditorCameraZoom()
        {
            if (!editorActive) return;
            Camera camera = Camera.main;
            if (camera != null && camera.orthographic)
                camera.orthographicSize = editorOriginalOrthoSize / Mathf.Clamp(editorZoom, 0.25f, 4f);
            // 编辑期间固定球的位置：游戏其余部分（动画 / 音乐）继续运行，
            // 但球停留在进入编辑时所在的位置，不会被场景逻辑或移动输入推走。
            // v2.50.53：这个「固定」改成可选（面板「编辑时固定球的位置」）——
            // 关闭后球交给场景正常驱动（跟着动画/输入走），这里不再每帧写回位置。
            if (pinnedPlanet != null)
            {
                if (pinnedPlanet.gameObject == null)
                {
                    pinnedPlanet = null;
                }
                else
                {
                    if (pinBallDuringEdit)
                    {
                        pinnedPlanet.transform.position = pinnedPlanetPosition;
                    }
                    Vector3 p = pinnedPlanet.transform.position;
                    Vector2Int g = WorldToGrid(p);
                    editorDebugText = string.Format(
                        "球世界坐标: ({0:0.00}, {1:0.00}, {2:0.00})\n所在网格: ({3}, {4})\n球朝向角: {5:0.0}°",
                        p.x, p.y, p.z, g.x, g.y, pinnedPlanet.transform.eulerAngles.z);
                }
            }
        }

        private void PinPlanet()
        {
            pinnedPlanet = null;
            object levelSelect = levelSelectProperty.GetValue(null, null);
            if (levelSelect != null)
                pinnedPlanet = levelSelectChosenPlanetProperty.GetValue(levelSelect, null) as Component;
            if (pinnedPlanet == null)
            {
                Scene activeScene = SceneManager.GetActiveScene();
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(planetType))
                {
                    Component planet = item as Component;
                    if (planet != null && planet.gameObject.scene == activeScene && planet.gameObject.activeInHierarchy)
                    {
                        pinnedPlanet = planet;
                        break;
                    }
                }
            }
            RecapturePinnedPlanet();
        }

        private void RecapturePinnedPlanet()
        {
            if (pinnedPlanet != null && pinnedPlanet.gameObject != null)
                pinnedPlanetPosition = pinnedPlanet.transform.position;
            else
                pinnedPlanet = null;
        }

        // v2.50.97：诊断用 —— 进/出编辑模式时把「每座岛的方块还在不在」记一行。
        // 用户报「岛屿编辑模式不显示岛屿，只显示文字、球和灯笼的光晕（岛屿贴图在、方块不在）」。
        // 世界地图上的「方块」= WorldSelectorTile，而游戏自己的 SetSpeedTrial() 里一句
        //     foreach (WorldSelectorTile t in worldTiles.Values) t.gameObject.SetActive(!speedTrial);
        // 就能把**整条普通方块条**隐藏掉 ⇒ 先分清是「speedTrial 被打开了」还是「方块被别的路径禁用了」。
        private void LogIslandTileCensus(string when)
        {
            try
            {
                if (islandSpeedTrialField == null && islandComponentType != null)
                    islandSpeedTrialField = AccessTools.Field(islandComponentType, "speedTrial");

                var parts = new List<string>();
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(islandComponentType))
                {
                    Component island = item as Component;
                    if (island == null || island.gameObject.scene != SceneManager.GetActiveScene())
                        continue;
                    bool speedTrial = false;
                    if (islandSpeedTrialField != null)
                        speedTrial = Convert.ToBoolean(islandSpeedTrialField.GetValue(island), CultureInfo.InvariantCulture);
                    parts.Add(island.gameObject.name
                        + " speedTrial=" + (speedTrial ? "开" : "关")
                        + " 普通方块点亮 " + DescribeTileMap(islandWorldTilesField.GetValue(island))
                        + " 限速方块点亮 " + DescribeTileMap(islandSpeedTrialTilesField.GetValue(island)));
                }

                logger.Log("岛屿方块清点（" + when + "）：" + (parts.Count == 0 ? "当前场景没有岛屿组件" : string.Join("；", parts.ToArray())));
            }
            catch (Exception exception)
            {
                logger.Log("岛屿方块清点失败（不影响功能）：" + RootMessage(exception));
            }
        }

        private static string DescribeTileMap(object map)
        {
            IDictionary dictionary = map as IDictionary;
            if (dictionary == null)
                return "?";
            int total = 0;
            int active = 0;
            foreach (DictionaryEntry entry in dictionary)
            {
                Component tile = entry.Value as Component;
                if (tile == null)
                    continue;
                total++;
                if (tile.gameObject.activeSelf)
                    active++;
            }
            return active + "/" + total;
        }

        private void EnterEditor()
        {
            editorActive = true;
            HideMapLabels();
            Camera camera = Camera.main;
            editorCameraOriginalPosition = camera == null ? Vector3.zero : camera.transform.position;
            if (camera != null)
            {
                editorOriginalOrthoSize = camera.orthographicSize;
                editorZoom = 1f;
                editorTargetZoom = 1f;
                Vector3 center = GridToWorld(selectedGrid);
                Vector3 cameraPosition = camera.transform.position;
                camera.transform.position = new Vector3(center.x, center.y, cameraPosition.z);
            }
            selectedGridObject = FindEditableObject(GridToWorld(selectedGrid));
            LocalEndpoint endpoint = FindLocalEndpoint(selectedGridObject);
            if (endpoint != null)
                Main.Settings.IslandLinkVariable = endpoint.Variable;
            editorOriginalTimeScale = Time.timeScale;
            // 不再用 Time.timeScale = 0 整体暂停游戏。改为只固定球的位置，
            // 让岛屿选择 / 关卡场景的其余动画与音乐继续运行，球停留在原地。
            PinPlanet();
            // 接管相机：禁用关卡选择自带的 scrCamera 跟随，否则右键拖动后相机会被拉回球所在位置。
            editorCameraFollow = null;
            if (controllerProperty != null && camyField != null)
            {
                object controller = controllerProperty.GetValue(null, null);
                if (controller != null)
                {
                    editorCameraFollow = camyField.GetValue(controller) as Behaviour;
                    if (editorCameraFollow != null)
                        editorCameraFollow.enabled = false;
                }
            }
            Main.LogDev("进入岛屿编辑器：已固定活动球 " + (pinnedPlanet != null ? "（" + pinnedPlanet.gameObject.name + "）" : "（未找到活动球）") + "。");
            LogIslandTileCensus("进入编辑");
            SetStatus("岛屿编辑模式：球所在格已居中；右键或中键拖动视角，左键选择方格；M 或 Esc 退出。球已固定，游戏其余部分继续运行。");
        }

        private void ExitEditor()
        {
            editorActive = false;
            RestoreMapLabels();
            Main.LogDev("退出岛屿编辑器：已释放固定球，游戏恢复正常。");
            editorDebugText = string.Empty;
            pinnedPlanet = null;
            cameraDragging = false;
            selectedGridObject = null;
            if (editorCameraFollow != null)
            {
                editorCameraFollow.enabled = true;
                editorCameraFollow = null;
            }
            if (Camera.main != null)
            {
                Camera.main.transform.position = editorCameraOriginalPosition;
                Camera.main.orthographicSize = editorOriginalOrthoSize;
            }
            Time.timeScale = editorOriginalTimeScale;
            LogIslandTileCensus("退出编辑");
            SetStatus("已退出岛屿编辑模式。");
        }

        // v2.50.87：只读暴露「编辑器是否开着」，让其它常驻 overlay 让位。
        // 起因：判定提示写死在 (12,12)，编辑器左面板从 (12,10) 起画，两者当场重叠成一片糊字。
        internal bool IsEditorActive
        {
            get { return editorActive; }
        }

        // v2.50.88：两侧面板原来是半透明 Box，后面的东西直接透上来 —— 典型就是别的模组
        // （LevelLibrary）的「累计游玩时长 / 累计游玩次数」信息卡，正好压在右侧面板的 X-/Y+ 那一行上，
        // 两层字叠成一片。这里先铺一层不透明底色再画 Box，面板区域里的任何背景内容都不再透出。
        private static Texture2D PanelFill
        {
            get
            {
                // 深浅跟着 UMM 皮肤走：Ensure() 只在换皮肤时才真正重建，这里顺手保证主题已就绪
                // （编辑器 overlay 有可能比主面板先画一帧）。
                UmmTheme.Ensure();
                if (panelFillTexture == null)
                {
                    panelFillTexture = new Texture2D(1, 1);
                    panelFillTexture.hideFlags = HideFlags.HideAndDontSave;
                }
                if (panelFillDark != UmmTheme.Dark || !panelFillReady)
                {
                    panelFillDark = UmmTheme.Dark;
                    panelFillTexture.SetPixel(0, 0, panelFillDark
                        ? new Color(0.043f, 0.047f, 0.059f, 1f)
                        : new Color(0.965f, 0.969f, 0.976f, 1f));
                    panelFillTexture.Apply();
                    panelFillReady = true;
                }
                return panelFillTexture;
            }
        }

        private static void FillPanel(Rect rect)
        {
            GUI.DrawTexture(rect, PanelFill);
        }

        // 只关「文字那一个渲染组件」，不动 GameObject、不动父节点：
        // 世界地图的入口文字可能是整块按钮的一部分，SetActive(false) 会连点击区域一起关掉。
        private void HideMapLabels()
        {
            Scene scene = SceneManager.GetActiveScene();
            if (!scene.IsValid() || !scene.isLoaded)
                return;

            int hidden = 0;
            foreach (TextMesh text in Resources.FindObjectsOfTypeAll<TextMesh>())
            {
                if (text == null || !IsMapLabelText(text.text))
                    continue;
                GameObject target = text.gameObject;
                if (target == null || target.scene != scene)
                    continue;
                if (target.name.StartsWith("devmode_", StringComparison.Ordinal))
                    continue;
                Renderer renderer = text.GetComponent<Renderer>();
                if (renderer == null || !renderer.enabled)
                    continue;
                hiddenVisuals.Add(new HiddenVisual { Renderer = renderer, WasEnabled = true });
                renderer.enabled = false;
                hidden++;
            }

            foreach (UnityEngine.UI.Text text in Resources.FindObjectsOfTypeAll<UnityEngine.UI.Text>())
            {
                if (text == null || !text.enabled || !IsMapLabelText(text.text))
                    continue;
                GameObject target = text.gameObject;
                if (target == null || target.scene != scene)
                    continue;
                if (target.name.StartsWith("devmode_", StringComparison.Ordinal))
                    continue;
                hiddenVisuals.Add(new HiddenVisual { Behaviour = text, WasEnabled = true });
                text.enabled = false;
                hidden++;
            }

            if (hidden > 0)
                logger.Log("岛屿编辑器：临时收起世界地图入口文案 " + hidden + " 处（退出编辑自动还原）。");
        }

        private static bool IsMapLabelText(string content)
        {
            if (string.IsNullOrEmpty(content))
                return false;
            string trimmed = content.Trim();
            if (trimmed.Length == 0)
                return false;
            for (int index = 0; index < MapLabelKeywords.Length; index++)
            {
                if (trimmed.IndexOf(MapLabelKeywords[index], StringComparison.OrdinalIgnoreCase) >= 0)
                    return true;
            }
            return false;
        }

        private void RestoreMapLabels()
        {
            for (int index = 0; index < hiddenVisuals.Count; index++)
            {
                HiddenVisual entry = hiddenVisuals[index];
                if (entry.Renderer != null)
                    entry.Renderer.enabled = entry.WasEnabled;
                if (entry.Behaviour != null)
                    entry.Behaviour.enabled = entry.WasEnabled;
            }
            hiddenVisuals.Clear();
        }

        private void DrawEditorOverlay()
        {
            if (!editorActive || !Main.Enabled || Main.Settings == null || !Main.Settings.EnableIslandManager)
                return;

            DrawGrid();
            UpdateSelectionHighlight();
            FillPanel(new Rect(0f, 0f, LeftPanelWidth, Screen.height));
            GUI.Box(new Rect(0f, 0f, LeftPanelWidth, Screen.height), string.Empty);
            GUILayout.BeginArea(new Rect(12f, 10f, LeftPanelWidth - 24f, Screen.height - 20f));
            GUILayout.Label("岛屿编辑器 - 添加");
            GUILayout.Label("左键点哪一格就用当前工具放到哪一格；点自己放过的对象＝选中编辑，Shift+左键＝选原版对象。滚轮缩放；Ctrl+C 复制，Ctrl+V 粘贴；M 或 Esc 退出。");
            GUILayout.Space(8f);
            GUILayout.Label("地板类型（左键在空白格放置）");
            if (GUILayout.Toggle(selectedTool == 0, "普通地板")) selectedTool = 0;
            if (GUILayout.Toggle(selectedTool == 1, "兔子地板")) selectedTool = 1;
            if (GUILayout.Toggle(selectedTool == 2, "蜗牛地板")) selectedTool = 2;
            GUILayout.Space(6f);
            GUILayout.Label("其它对象");
            if (GUILayout.Toggle(selectedTool == 3, "传送宝石")) selectedTool = 3;
            if (GUILayout.Toggle(selectedTool == 4, "岛内传送门")) selectedTool = 4;
            if (GUILayout.Toggle(selectedTool == 5, "返回传送门")) selectedTool = 5;
            if (GUILayout.Toggle(selectedTool == 6, "世界 / 谱面传送门")) selectedTool = 6;
            GUILayout.Space(6f);
            GUILayout.Label("愚人节（仅视觉）");
            if (GUILayout.Toggle(selectedTool == 7, "愚人节方块")) selectedTool = 7;
            if (GUILayout.Toggle(selectedTool == 8, "愚人节漩涡")) selectedTool = 8;
            GUILayout.EndArea();

            FillPanel(new Rect(Screen.width - RightPanelWidth, 0f, RightPanelWidth, Screen.height));
            GUI.Box(new Rect(Screen.width - RightPanelWidth, 0f, RightPanelWidth, Screen.height), string.Empty);
            GUILayout.BeginArea(new Rect(Screen.width - RightPanelWidth + 12f, 10f, RightPanelWidth - 24f, Screen.height - 20f));
            GUILayout.Label("此方格属性");
            GUILayout.Label("网格 X：" + selectedGrid.x + "　Y：" + selectedGrid.y);
            if (selectedGridObject == null)
            {
                GUILayout.Label("此格没有选中对象。");
            }
            else
            {
                GUILayout.Label("对象：" + selectedGridObject.name);
                GUILayout.Label("Ctrl+C 复制 / Ctrl+V 粘贴到当前格");
                GUILayout.BeginHorizontal();
                if (GUILayout.Button("X-")) MoveSelected(-1, 0);
                if (GUILayout.Button("X+")) MoveSelected(1, 0);
                if (GUILayout.Button("Y-")) MoveSelected(0, -1);
                if (GUILayout.Button("Y+")) MoveSelected(0, 1);
                GUILayout.EndHorizontal();

                Component speed = selectedGridObject.GetComponent(speedEffectType);
                if (speed != null)
                {
                    float value = Convert.ToSingle(speedEffectField.GetValue(speed), CultureInfo.InvariantCulture);
                    Component speedFloor = selectedGridObject.GetComponent(floorType) ?? selectedGridObject.GetComponentInChildren(floorType, true);
                    int icon = speedFloor == null ? 0 : Convert.ToInt32(floorIconField.GetValue(speedFloor), CultureInfo.InvariantCulture);
                    string speedName = icon == 3 || icon == 20 ? "兔子倍率" : (icon == 1 || icon == 19 ? "蜗牛倍率" : "速度倍率");
                    GUILayout.Label(speedName + "：×" + value.ToString("0.00", CultureInfo.InvariantCulture));
                    value = GUILayout.HorizontalSlider(value, 0.1f, 4f);
                    speedEffectField.SetValue(speed, value);
                }

                LocalEndpoint endpoint = FindLocalEndpoint(selectedGridObject);
                if (endpoint != null)
                {
                    GUILayout.Label(endpoint.Gem ? "类型：传送宝石" : "类型：岛内传送门");
                    Main.Settings.IslandLinkVariable = DrawText("互通变量", Main.Settings.IslandLinkVariable);
                    if (GUILayout.Button("应用变量"))
                        SetEndpointVariable(endpoint, Main.Settings.IslandLinkVariable);
                    int pairCount = CountEndpoints(endpoint.Variable);
                    GUILayout.Label("同变量端点：" + pairCount + " / 2");
                }

                Component portal = FindPortalComponent(selectedGridObject);
                if (portal != null && endpoint == null)
                    DrawPortalProperties(portal);

                if (editorCreatedObjects.Contains(selectedGridObject) && GUILayout.Button("删除此对象"))
                    DeleteSelectedObject();
                else if (!editorCreatedObjects.Contains(selectedGridObject))
                    GUILayout.Label("原版对象只能移动，不能删除。");
            }
            GUILayout.EndArea();

            DrawFlash();
        }

        // v2.50.98：屏幕下方中央的一行大字提示（2.5 秒后自动消失）。
        private void DrawFlash()
        {
            if (string.IsNullOrEmpty(flashText) || Time.realtimeSinceStartup > flashUntil)
                return;
            if (flashStyle == null)
            {
                flashStyle = new GUIStyle(GUI.skin.label)
                {
                    alignment = TextAnchor.MiddleCenter,
                    fontSize = 18,
                    wordWrap = true
                };
            }
            Color previous = GUI.color;
            GUI.color = new Color(1f, 1f, 1f, 0.9f);
            float width = Mathf.Min(Screen.width - 80f, 900f);
            GUI.Label(new Rect((Screen.width - width) * 0.5f, Screen.height - 96f, width, 56f), flashText, flashStyle);
            GUI.color = previous;
        }

        private void DrawGrid()
        {
            Camera camera = Camera.main;
            if (camera == null)
                return;
            if (gridTexture == null)
            {
                gridTexture = new Texture2D(1, 1, TextureFormat.RGBA32, false);
                gridTexture.SetPixel(0, 0, Color.white);
                gridTexture.Apply();
            }

            Color previous = GUI.color;
            GUI.color = new Color(1f, 1f, 1f, 0.24f);
            Vector2Int center = WorldToGrid(camera.transform.position);
            int minX = center.x - 30;
            int maxX = center.x + 30;
            int minY = center.y - 20;
            int maxY = center.y + 20;
            float left = editorGridOrigin.x + minX - 0.5f;
            float right = editorGridOrigin.x + maxX + 0.5f;
            float bottom = editorGridOrigin.y + minY - 0.5f;
            float top = editorGridOrigin.y + maxY + 0.5f;

            for (int x = minX; x <= maxX + 1; x++)
            {
                float worldX = editorGridOrigin.x + x - 0.5f;
                Vector3 a = camera.WorldToScreenPoint(new Vector3(worldX, bottom, editorGridZ));
                Vector3 b = camera.WorldToScreenPoint(new Vector3(worldX, top, editorGridZ));
                float guiY1 = Screen.height - a.y;
                float guiY2 = Screen.height - b.y;
                GUI.DrawTexture(new Rect(Mathf.Round(a.x), Mathf.Round(Math.Min(guiY1, guiY2)), 1f, Mathf.Round(Math.Abs(guiY2 - guiY1))), gridTexture);
            }
            for (int y = minY; y <= maxY + 1; y++)
            {
                float worldY = editorGridOrigin.y + y - 0.5f;
                Vector3 a = camera.WorldToScreenPoint(new Vector3(left, worldY, editorGridZ));
                Vector3 b = camera.WorldToScreenPoint(new Vector3(right, worldY, editorGridZ));
                float guiX = Math.Min(a.x, b.x);
                GUI.DrawTexture(new Rect(Mathf.Round(guiX), Mathf.Round(Screen.height - a.y), Mathf.Round(Math.Abs(b.x - a.x)), 1f), gridTexture);
            }
            GUI.color = previous;
        }

        private Vector2Int WorldToGrid(Vector3 world)
        {
            return new Vector2Int(
                Mathf.RoundToInt(world.x - editorGridOrigin.x),
                Mathf.RoundToInt(world.y - editorGridOrigin.y));
        }

        private Vector3 GridToWorld(Vector2Int grid)
        {
            return new Vector3(editorGridOrigin.x + grid.x, editorGridOrigin.y + grid.y, editorGridZ);
        }

        private void AddFloorObject(float speed, string suffix, int templateKind)
        {
            try
            {
                Component template = RequireFloorTemplate("放置地板");

                GameObject added = UnityEngine.Object.Instantiate(template.gameObject);
                added.name = "devmode_" + suffix + "地板_" + editorCreatedObjects.Count;
                added.transform.SetParent(editorIsland.transform, true);
                added.transform.position = GridToWorld(selectedGrid);

                Component floor = added.GetComponent(floorType);
                if (floor == null)
                    throw new InvalidOperationException("选中的模板不是 scrFloor。");
                ConfigureActivityFloor(floor, false);

                Component effect = added.GetComponent(speedEffectType);
                if (Math.Abs(speed - 1f) < 0.001f)
                {
                    if (effect != null)
                        UnityEngine.Object.Destroy(effect);
                }
                else
                {
                    effect = effect ?? added.AddComponent(speedEffectType);
                    speedEffectField.SetValue(effect, speed);
                }

                // v2.50.85：母版是 inactive 的 ⇒ 复制品必须先激活，Awake 才会按已写好的字段跑。
                added.SetActive(true);
                ConfigureFloorIcon(floor, templateKind);
                RegisterModGridNode(added, floor, selectedGrid);
                editorCreatedObjects.Add(added);
                selectedGridObject = added;
                SetStatus("已添加" + suffix + "地板；位置已对齐原世界网格。");
            }
            catch (Exception exception)
            {
                SetStatus("添加地板失败：" + RootMessage(exception));
            }
        }

        // 愚人节地板：挂 ffxMenuFoolJoker / ffxMenuFoolSwirl 组件，Awake 时检测 GCS.FOOL_JOKER/SWIRL 自动激活。
        private void AddFoolFloor(bool isJoker)
        {
            try
            {
                Component template = RequireFloorTemplate("放置愚人节地板");

                GameObject added = UnityEngine.Object.Instantiate(template.gameObject);
                added.name = "devmode_" + (isJoker ? "foolJoker" : "foolSwirl") + "地板_" + editorCreatedObjects.Count;
                added.transform.SetParent(editorIsland.transform, true);
                added.transform.position = GridToWorld(selectedGrid);

                Component floor = added.GetComponent(floorType);
                if (floor == null)
                    throw new InvalidOperationException("模板不是地板。");
                ConfigureActivityFloor(floor, false);

                // 移除原有的速度效果
                Component speedEffect = added.GetComponent(speedEffectType);
                if (speedEffect != null) UnityEngine.Object.Destroy(speedEffect);

                // 挂愚人节组件
                Type foolType = isJoker ? foolJokerType : foolSwirlType;
                if (foolType != null)
                {
                    Component fool = added.AddComponent(foolType);
                    // 给 ffxMenuFoolJoker 的 iconSprite 字段填入对应图标
                    if (isJoker && foolJokerType != null)
                    {
                        var iconField = AccessTools.Field(foolJokerType, "iconSprite");
                        if (iconField != null)
                        {
                            object gc = gcProperty?.GetValue(null, null);
                            if (gc != null)
                            {
                                var sprProp = AccessTools.Property(gc.GetType(), "sprIconVfx");
                                if (sprProp != null) iconField.SetValue(fool, sprProp.GetValue(gc, null));
                            }
                        }
                    }
                }

                added.SetActive(true);
                // 漩涡地板需要特殊图标
                if (!isJoker && floor != null)
                {
                    floorIconField.SetValue(floor, Enum.ToObject(floorIconField.FieldType, 20));
                    AccessTools.Field(floorType, "usedCustomFloorIcon")?.SetValue(floor, false);
                    AccessTools.Field(floorType, "hideIcon")?.SetValue(floor, false);
                    updateFloorIconMethod?.Invoke(floor, new object[] { true });
                }

                RegisterModGridNode(added, floor, selectedGrid);
                editorCreatedObjects.Add(added);
                selectedGridObject = added;
                SetStatus("已添加" + (isJoker ? "愚人节方块" : "愚人节漩涡") + "地板（重启游戏后 GCS 开启即可见）。");
            }
            catch (Exception exception)
            {
                SetStatus("添加愚人节地板失败：" + RootMessage(exception));
            }
        }

        private void PlaceSelectedToolAt(Vector2Int grid)
        {
            try
            {
                selectedGrid = grid;
                switch (selectedTool)
                {
                    case 0:
                        AddFloorObject(1f, "普通", 0);
                        break;
                    case 1:
                        AddFloorObject(2f, "兔子", 1);
                        break;
                    case 2:
                        AddFloorObject(0.5f, "蜗牛", -1);
                        break;
                    case 3:
                        AddLocalEndpoint(true, Main.Settings.IslandLinkVariable);
                        break;
                    case 4:
                        AddLocalEndpoint(false, Main.Settings.IslandLinkVariable);
                        break;
                    case 5:
                        AddEditorPortal(Main.Settings, true);
                        break;
                    case 6:
                        AddEditorPortal(Main.Settings, false);
                        break;
                    case 7:
                        AddFoolFloor(true);
                        break;
                    case 8:
                        AddFoolFloor(false);
                        break;
                }
            }
            catch (Exception exception)
            {
                SetStatus("放置失败：" + RootMessage(exception));
            }
        }

        private void ConfigureFloorIcon(Component floor, int templateKind)
        {
            int iconValue = templateKind > 0 ? 3 : (templateKind < 0 ? 1 : 0);
            floorIconField.SetValue(floor, Enum.ToObject(floorIconField.FieldType, iconValue));
            AccessTools.Field(floorType, "usedCustomFloorIcon")?.SetValue(floor, false);
            AccessTools.Field(floorType, "hideIcon")?.SetValue(floor, false);
            updateFloorIconMethod.Invoke(floor, new object[] { true });
        }
        private Component FindCleanFloorTemplate()
        {
            Component nearest = null;
            float nearestDistance = float.MaxValue;
            Vector3 target = GridToWorld(selectedGrid);
            foreach (UnityEngine.Object item in Resources.FindObjectsOfTypeAll(floorType))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != SceneManager.GetActiveScene() || !floor.gameObject.activeInHierarchy)
                    continue;
                if (floor.gameObject.name.StartsWith("devmode_", StringComparison.Ordinal))
                    continue;
                if (floor.GetComponent(selectorType) != null || floor.GetComponentInChildren(gemType, true) != null)
                    continue;
                if (floor.GetComponent(speedEffectType) != null)
                    continue;
                if (Convert.ToBoolean(floorIsPortalField.GetValue(floor), CultureInfo.InvariantCulture)
                    || Convert.ToBoolean(floorHasLitField.GetValue(floor), CultureInfo.InvariantCulture)
                    || !Convert.ToBoolean(floorLandableField.GetValue(floor), CultureInfo.InvariantCulture)
                    || Convert.ToBoolean(floorUnstableField.GetValue(floor), CultureInfo.InvariantCulture)
                    || Convert.ToBoolean(floorIsFakeField.GetValue(floor), CultureInfo.InvariantCulture))
                    continue;

                float distance = ((Vector2)floor.transform.position - (Vector2)target).sqrMagnitude;
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearest = floor;
                }
            }
            return nearest;
        }

        // v2.50.85：地板「母版」——进编辑器后先把一份干净格克隆成 inactive 母版存着，
        // 之后每一次放置都从它复制。三个作用：
        //   ① 同一次编辑里新增格外观一致（不再逐次就近挑，挑到谁就长成谁）；
        //   ② 整座岛的干净格被删光后仍能继续放（原有的就近挑会直接失败）；
        //   ③ 复制品不再是「复制品的复制品」，上一次放置加的速度特效 / 图标不会被带下格。
        // 母版按「场景 + 岛屿」缓存：换岛重建（各岛贴图/样式不同，串了就难看），换场景
        // 随场景根一起销毁。
        // 场景身份：老版本用 scene.handle，但 3.3.x（Unity 较老）运行期没有公开的
        // Scene.get_handle ⇒ MissingMethodException，且本方法在 OnUpdate 里每帧调用，
        // 一抛就把整个 OnUpdate（热键、悬浮球、岛屿编辑器）全废掉。
        // Scene.GetHashCode() 在 Unity 内部就是 return m_Handle，跨版本都有，语义等价。
        private static int SceneKey(UnityEngine.SceneManagement.Scene scene)
        {
            return scene.GetHashCode();
        }

        private Component GetFloorTemplate()
        {
            int scene = SceneKey(SceneManager.GetActiveScene());
            int island = editorIsland == null ? 0 : editorIsland.GetInstanceID();
            if (floorTemplateMaster != null
                && (floorTemplateMasterScene != scene || floorTemplateMasterIsland != island))
                DestroyFloorTemplateMaster();

            if (floorTemplateMaster != null)
            {
                Component cached = floorTemplateMaster.GetComponent(floorType)
                    ?? floorTemplateMaster.GetComponentInChildren(floorType, true);
                if (cached != null)
                    return cached;
                DestroyFloorTemplateMaster();
            }

            // 优先原生干净格；一座岛被清空了就退化成「复制自己已放置的格」。
            Component source = FindCleanFloorTemplate();
            if (source == null)
                source = FindCreatedFloorFallback();
            if (source == null)
                return null;

            floorTemplateHolder = new GameObject("devmode_地板模板容器");
            floorTemplateHolder.transform.SetParent(null, false);
            floorTemplateMaster = UnityEngine.Object.Instantiate(source.gameObject);
            floorTemplateMaster.name = "devmode_模板地板";
            floorTemplateMaster.transform.SetParent(floorTemplateHolder.transform, false);
            floorTemplateMaster.SetActive(false);
            floorTemplateMasterScene = scene;
            floorTemplateMasterIsland = island;
            Main.LogDev("岛屿编辑器：已缓存地板母版（来源 " + source.gameObject.name
                + "），之后新增都从它复制，不再逐格就近挑。");
            return floorTemplateMaster.GetComponent(floorType)
                ?? floorTemplateMaster.GetComponentInChildren(floorType, true);
        }

        private Component RequireFloorTemplate(string action)
        {
            Component template = GetFloorTemplate();
            if (template == null)
                throw new InvalidOperationException(
                    "当前场景找不到可复制的干净地板（没有普通活动地板）；请换到有普通地板的岛屿再" + action + "。");
            return template;
        }

        // 兜底母版来源：从本次编辑里已经放下的格子里挑一个「像普通地板」的。
        // 跳过传送宝石端点（地板渲染被 HideFloorVisuals 关了）和传送门（isPortal）。
        private Component FindCreatedFloorFallback()
        {
            for (int index = editorCreatedObjects.Count - 1; index >= 0; index--)
            {
                GameObject item = editorCreatedObjects[index];
                if (item == null || !item.activeInHierarchy)
                    continue;
                Component floor = item.GetComponent(floorType) ?? item.GetComponentInChildren(floorType, true);
                if (floor == null || localEndpoints.ContainsKey(floor.GetInstanceID()))
                    continue;
                if (Convert.ToBoolean(floorIsPortalField.GetValue(floor), CultureInfo.InvariantCulture))
                    continue;
                SpriteRenderer renderer = item.GetComponentInChildren<SpriteRenderer>(true);
                if (renderer == null || !renderer.enabled)
                    continue;
                return floor;
            }
            return null;
        }

        private void DestroyFloorTemplateMaster()
        {
            if (floorTemplateMaster != null)
                UnityEngine.Object.Destroy(floorTemplateMaster);
            if (floorTemplateHolder != null)
                UnityEngine.Object.Destroy(floorTemplateHolder);
            floorTemplateMaster = null;
            floorTemplateHolder = null;
            floorTemplateMasterScene = -1;
            floorTemplateMasterIsland = 0;
        }

        private void SetFloorGridPosition(Component floor, Vector2Int grid)
        {
            if (floor == null)
                return;
            AccessTools.Field(floorType, "freeroamPosition")?.SetValue(floor, grid);
            SyncFloorAnchor(floor);
        }

        // v2.50.86：落地时游戏直接 `transform.position = floor.startPos`（反编译 21619），
        // 而 Instantiate 克隆来的 startPos 还指着母版原来那一格 ⇒ 球会飞到母版那格去，
        // 看上去就是「转到格子上按了，球却不到那一格」。原生 MakeFreeroamGrid 造格时
        // 也是这么补的（31213-31216）。这里**不调 UpdateAngle**：它会把 legacy 地板的
        // sprite 重刷成箭头图（反编译 57100-57133），而几何量 angleLength 是克隆过来的、与位置无关。
        private void SyncFloorAnchor(Component floor)
        {
            if (floor == null)
                return;
            Transform transform = floor.transform;
            Vector3 rotation = transform.eulerAngles;
            floorStartPosField?.SetValue(floor, transform.position);
            floorStartRotField?.SetValue(floor, rotation);
            floorTweenRotField?.SetValue(floor, rotation);
        }

        // v2.50.86：落地判定只认「isLandable 且 不是『只 freeroam、不 freeroamGenerated』」的格子 ——
        // 反编译 20880：`!isLandable || ((!gen || !fr) && (fr || gen))` ⇒ continue。
        // 也就是说 fr=true / gen=false（区域锚点的取值）会让**整格被跳过**：球从格子上方飞过去，
        // 就是到不了那一格。v2.50.85 之前我们无条件写死 fr=true + gen=false，正好踩这条。
        // 现在改为保留母版取值（普通地块两者都是 false，判定天然放行）；只有母版本身是锚点时才补 gen。
        private void NormalizeFreeroamFlags(Component floor, bool log)
        {
            if (floor == null)
                return;
            bool freeroam = Convert.ToBoolean(floorFreeroamField.GetValue(floor), CultureInfo.InvariantCulture);
            bool generated = floorFreeroamGeneratedField != null
                && Convert.ToBoolean(floorFreeroamGeneratedField.GetValue(floor), CultureInfo.InvariantCulture);
            if (!freeroam && !generated)
                return;
            if (freeroam && !generated)
            {
                floorFreeroamGeneratedField?.SetValue(floor, true);
                if (log)
                    Main.LogDev("岛屿编辑器：新增格补齐 freeroamGenerated（母版是区域锚点，落地判定会整格跳过）。");
            }
            EnsureFreeroamRegion(floor);
        }

        private void EnsureFreeroamRegion(Component floor)
        {
            if (floor == null || floorFreeroamRegionField == null)
                return;
            int region = Convert.ToInt32(floorFreeroamRegionField.GetValue(floor), CultureInfo.InvariantCulture);
            int count = CountFreeroamAreas();
            if (count <= 0 || (region >= 0 && region < count))
                return;
            floorFreeroamRegionField.SetValue(floor, 0);
            Main.LogDev("岛屿编辑器：新增格的 freeroamRegion 越界（原 " + region + "），已归到第 0 区。");
        }

        private int CountFreeroamAreas()
        {
            try
            {
                object levelMaker = adoBaseLmProperty?.GetValue(null, null);
                if (levelMaker == null || levelMakerFreeroamListField == null)
                    return 0;
                IList areas = levelMakerFreeroamListField.GetValue(levelMaker) as IList;
                return areas == null ? 0 : areas.Count;
            }
            catch
            {
                return 0;
            }
        }

        private void ConfigureActivityFloor(Component floor, bool portal)
        {
            if (floor == null)
                return;
            floorIsPortalField.SetValue(floor, portal);
            ResetAddedFloorState(floor);
            AccessTools.Field(floorType, "freeroamRemoved")?.SetValue(floor, false);
            NormalizeFreeroamFlags(floor, true);
            SetFloorGridPosition(floor, selectedGrid);
            EnsureWalkableCollider(floor);
        }

        private void ConfigurePortalFloor(Component floor, bool portal)
        {
            ConfigureActivityFloor(floor, portal);
            Component effect = floor.GetComponent(speedEffectType);
            if (effect != null)
                UnityEngine.Object.Destroy(effect);
            ConfigureFloorIcon(floor, 0);
        }

        private void ResetAddedFloorState(Component floor)
        {
            floorHasLitField.SetValue(floor, false);
            floorIsSafeField.SetValue(floor, true);
            floorUnstableField.SetValue(floor, false);
            floorIsFakeField.SetValue(floor, false);
            floorTapsNeededField.SetValue(floor, 1);
            floorTapsSoFarField.SetValue(floor, 0);
            floorLandableField.SetValue(floor, true);
            floorColliderShouldBeEnabledField.SetValue(floor, true);
            AccessTools.Field(floorType, "freeroamRemoved")?.SetValue(floor, false);
        }

        private void MaintainWalkableFloors()
        {
            foreach (GameObject item in editorCreatedObjects)
            {
                if (item == null)
                    continue;
                Component floor = item.GetComponent(floorType) ?? item.GetComponentInChildren(floorType, true);
                if (floor != null)
                {
                    ResetAddedFloorState(floor);
                    // v2.50.86：老版本放下的格子是 fr=true/gen=false，落地判定会整格跳过；
                    // 每帧静默补一次，不用重新放置就能踩上去。
                    NormalizeFreeroamFlags(floor, false);
                    EnsureWalkableCollider(floor);
                }
            }
            if (editorCreatedObjects.Count > 0)
                Physics2D.SyncTransforms();
        }

        private void EnsureWalkableCollider(Component floor)
        {
            int floorLayer = LayerMask.NameToLayer("Floor");
            if (floorLayer < 0)
                throw new InvalidOperationException("游戏中不存在 Floor 物理层。");
            floor.gameObject.layer = floorLayer;
            foreach (Collider2D childCollider in floor.GetComponentsInChildren<Collider2D>(true))
            {
                if (childCollider.gameObject != floor.gameObject)
                    childCollider.enabled = false;
            }
            Collider2D rootCollider = floor.GetComponent<Collider2D>();
            if (rootCollider == null)
            {
                BoxCollider2D box = floor.gameObject.AddComponent<BoxCollider2D>();
                box.size = Vector2.one;
                box.offset = Vector2.zero;
                rootCollider = box;
            }
            rootCollider.enabled = true;
            floorLandableField.SetValue(floor, true);
            floorColliderShouldBeEnabledField.SetValue(floor, true);
        }

        private void MoveNearestGem()
        {
            try
            {
                Component nearest = null;
                float distance = float.MaxValue;
                Vector3 target = new Vector3(selectedGrid.x, selectedGrid.y, editorIsland.transform.position.z);
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(gemType))
                {
                    Component gem = item as Component;
                    if (gem == null || gem.gameObject.scene != editorIsland.gameObject.scene)
                        continue;
                    float candidate = (gem.transform.position - target).sqrMagnitude;
                    if (candidate < distance)
                    {
                        distance = candidate;
                        nearest = gem;
                    }
                }
                if (nearest == null)
                    throw new InvalidOperationException("当前场景没有宝石。");
                if (!movedGemPositions.ContainsKey(nearest.transform))
                    movedGemPositions[nearest.transform] = nearest.transform.position;
                nearest.transform.position = target;
                selectedGridObject = nearest.gameObject;
                SetStatus("已把最近宝石移动到当前网格。");
            }
            catch (Exception exception)
            {
                SetStatus("移动宝石失败：" + RootMessage(exception));
            }
        }

        private void AddLocalEndpoint(bool gem, string variable)
        {
            try
            {
                variable = (variable ?? string.Empty).Trim();
                if (variable.Length == 0)
                    throw new InvalidOperationException("传送变量不能为空。");
                if (CountEndpoints(variable) >= 2)
                    throw new InvalidOperationException("变量 “" + variable + "” 已有两个端点，只允许两个互通。");

                GameObject endpointObject;
                Component floor;
                if (gem)
                {
                    Component floorTemplate = RequireFloorTemplate("放置传送宝石");
                    endpointObject = UnityEngine.Object.Instantiate(floorTemplate.gameObject);
                    endpointObject.name = "devmode_传送宝石_" + variable + "_" + editorCreatedObjects.Count;
                    endpointObject.transform.SetParent(editorIsland.transform, true);
                    endpointObject.transform.position = GridToWorld(selectedGrid);
                    floor = endpointObject.GetComponent(floorType);
                    floorIsPortalField.SetValue(floor, false);
                    HideFloorVisuals(endpointObject);

                    Component gemTemplate = null;
                    foreach (UnityEngine.Object item in Resources.FindObjectsOfTypeAll(gemType))
                    {
                        Component candidate = item as Component;
                        if (candidate != null
                            && candidate.gameObject.scene == SceneManager.GetActiveScene()
                            && candidate.GetComponent(floorType) == null
                            && !IsUnderDevModeObject(candidate.transform))
                        {
                            gemTemplate = candidate;
                            break;
                        }
                    }
                    if (gemTemplate == null)
                        throw new InvalidOperationException("当前场景没有可克隆的传送宝石外观。");
                    GameObject gemVisual = UnityEngine.Object.Instantiate(gemTemplate.gameObject);
                    gemVisual.name = "传送宝石外观";
                    gemVisual.SetActive(true);
                    gemVisual.transform.SetParent(endpointObject.transform, false);
                    gemVisual.transform.localPosition = Vector3.zero;
                    Behaviour gemBehaviour = gemVisual.GetComponent(gemType) as Behaviour;
                    if (gemBehaviour != null)
                        gemBehaviour.enabled = false;
                    // v2.50.98：母版如果是「渲染被关掉」的实例，复制品会跟着隐形 —— 先全开，
                    // 再单独把文字层关掉。以前只调 HideTextVisuals，母版一隐身成品就永远看不见。
                    foreach (Renderer gemRenderer in gemVisual.GetComponentsInChildren<Renderer>(true))
                        gemRenderer.enabled = true;
                    HideTextVisuals(gemVisual);
                    gemVisual.AddComponent<SpinBehaviour>();
                }
                else
                {
                    Component portalTemplate = FindPortalTemplate();
                    if (portalTemplate == null)
                        throw new InvalidOperationException("当前场景没有可克隆的原生传送门模板。");
                    endpointObject = UnityEngine.Object.Instantiate(portalTemplate.gameObject);
                    endpointObject.name = "devmode_岛内传送门_" + variable + "_" + editorCreatedObjects.Count;
                    endpointObject.transform.SetParent(editorIsland.transform, true);
                    endpointObject.transform.position = GridToWorld(selectedGrid);
                    Component selector = endpointObject.GetComponent(selectorType);
                    if (selector != null)
                        ((Behaviour)selector).enabled = false;
                    floor = endpointObject.GetComponent(floorType) ?? endpointObject.GetComponentInChildren(floorType, true);
                }

                if (floor == null)
                    throw new InvalidOperationException("端点模板不含 scrFloor，无法检测球落点。");
                ConfigurePortalFloor(floor, !gem);
                if (!gem)
                    ResetPortalIcon(endpointObject.GetComponent(selectorType) ?? endpointObject.GetComponentInChildren(selectorType, true), false);
                var endpoint = new LocalEndpoint { Object = endpointObject, Floor = floor, Variable = variable, Gem = gem };
                localEndpoints[floor.GetInstanceID()] = endpoint;
                RegisterModGridNode(endpointObject, floor, selectedGrid);
                editorCreatedObjects.Add(endpointObject);
                endpointObject.SetActive(true);
                selectedGridObject = endpointObject;
                SetStatus("已添加" + (gem ? "传送宝石" : "岛内传送门") + "，变量：" + variable + "（同名放两个后互通）。");
            }
            catch (Exception exception)
            {
                SetStatus("添加岛内传送端点失败：" + RootMessage(exception));
            }
        }

        private static void HideFloorVisuals(GameObject floorObject)
        {
            foreach (Renderer renderer in floorObject.GetComponentsInChildren<Renderer>(true))
                renderer.enabled = false;
        }

        private static void HideTextVisuals(GameObject root)
        {
            foreach (Renderer renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                foreach (Component component in renderer.gameObject.GetComponents<Component>())
                {
                    if (component != null && component.GetType().Name.IndexOf("Text", StringComparison.OrdinalIgnoreCase) >= 0)
                    {
                        renderer.enabled = false;
                        break;
                    }
                }
            }
        }

        private static bool IsUnderDevModeObject(Transform transform)
        {
            for (Transform current = transform; current != null; current = current.parent)
            {
                if (current.gameObject.name.StartsWith("devmode_", StringComparison.Ordinal))
                    return true;
            }
            return false;
        }
        private int CountEndpoints(string variable)
        {
            int count = 0;
            foreach (LocalEndpoint endpoint in localEndpoints.Values)
            {
                if (endpoint.Object != null && string.Equals(endpoint.Variable, variable, StringComparison.Ordinal))
                    count++;
            }
            return count;
        }

        private LocalEndpoint FindLocalEndpoint(GameObject gameObject)
        {
            if (gameObject == null)
                return null;
            foreach (LocalEndpoint endpoint in localEndpoints.Values)
            {
                if (endpoint.Object == gameObject || (endpoint.Object != null && gameObject.transform.IsChildOf(endpoint.Object.transform)))
                    return endpoint;
            }
            return null;
        }

        private void SetEndpointVariable(LocalEndpoint endpoint, string variable)
        {
            variable = (variable ?? string.Empty).Trim();
            if (variable.Length == 0)
            {
                SetStatus("传送变量不能为空。");
                return;
            }
            int others = 0;
            foreach (LocalEndpoint candidate in localEndpoints.Values)
            {
                if (!ReferenceEquals(candidate, endpoint) && candidate.Object != null && candidate.Variable == variable)
                    others++;
            }
            if (others >= 2)
            {
                SetStatus("变量 “" + variable + "” 已有两个端点，不能再加入。");
                return;
            }
            endpoint.Variable = variable;
            endpoint.Object.name = "devmode_" + (endpoint.Gem ? "传送宝石_" : "岛内传送门_") + variable;
            Main.Settings.IslandLinkVariable = variable;
            SetStatus("端点变量已改为：" + variable);
        }

        private Component FindPortalTemplate()
        {
            foreach (UnityEngine.Object item in Resources.FindObjectsOfTypeAll(selectorType))
            {
                Component candidate = item as Component;
                if (candidate != null && candidate.gameObject.scene == SceneManager.GetActiveScene())
                    return candidate;
            }
            return null;
        }

        private void AddEditorPortal(Settings settings, bool returnPrevious)
        {
            try
            {
                if (editorIsland == null)
                    throw new InvalidOperationException("尚未选择编辑区域。");
                Component template = FindPortalTemplate();
                if (template == null)
                    throw new InvalidOperationException("当前场景没有可克隆的原生传送门模板。");

                string target = settings.PortalTarget;
                if (!returnPrevious && string.IsNullOrWhiteSpace(target) && officialWorlds.Count > 0)
                {
                    settings.PortalTargetType = 0;
                    target = officialWorlds[Mathf.Clamp(officialWorldIndex, 0, officialWorlds.Count - 1)];
                    settings.PortalTarget = target;
                }
                if (!returnPrevious && string.IsNullOrWhiteSpace(target))
                    throw new InvalidOperationException("请先选择官谱或填写自定义谱面目标。");

                GameObject portal = UnityEngine.Object.Instantiate(template.gameObject);
                portal.name = returnPrevious ? "devmode_返回上一岛屿传送门" : "devmode_世界传送门_" + editorCreatedObjects.Count;
                portal.transform.SetParent(editorIsland.transform, true);
                portal.transform.position = GridToWorld(selectedGrid);
                Component tile = portal.GetComponent(selectorType);
                Component portalFloor = portal.GetComponent(floorType) ?? portal.GetComponentInChildren(floorType, true);
                ConfigurePortalFloor(portalFloor, true);
                Component owningIsland = editorIsland.GetComponent(islandComponentType)
                    ?? editorIsland.GetComponentInParent(islandComponentType);
                if (owningIsland != null)
                    selectorIslandField.SetValue(tile, owningIsland);
                selectorSpeedTrialField.SetValue(tile, false);
                ((Behaviour)tile).enabled = true;

                if (returnPrevious)
                {
                    selectorWorldField.SetValue(tile, string.Empty);
                    portalTargets[tile.GetInstanceID()] = new PortalTarget { Type = 3, Target = string.Empty, Owner = tile };
                    ResetPortalIcon(tile, false);
                }
                else
                {
                    target = target.Trim();
                    ApplyPortalTarget(tile, settings.PortalTargetType, target);
                }

                if (!string.IsNullOrWhiteSpace(settings.PortalIconPath))
                {
                    Sprite icon = LoadSprite(ResolveAssetPath(settings.PortalIconPath));
                    selectorIconField.SetValue(tile, icon);
                    SpriteRenderer renderer = portal.GetComponentInChildren<SpriteRenderer>(true);
                    if (renderer != null)
                        renderer.sprite = icon;
                }

                portal.SetActive(true);
                // v2.50.98：母版方块可能是「图标渲染被关掉」的状态（限速/隐藏世界），
                // 复制品会跟着隐形 ⇒ 强制点亮一次，避免「放出来了但看不见」。
                foreach (Renderer portalRenderer in portal.GetComponentsInChildren<Renderer>(true))
                    portalRenderer.enabled = true;
                RegisterModGridNode(portal, portalFloor, selectedGrid);
                createdPortals.Add(portal);
                editorCreatedObjects.Add(portal);
                selectedGridObject = portal;
                SetStatus(returnPrevious ? "已添加返回上一岛屿传送门。" : "已添加世界 / 谱面传送门，目标：" + target);
            }
            catch (Exception exception)
            {
                SetStatus("添加传送门失败：" + RootMessage(exception));
            }
        }
        private void ApplyPortalTarget(Component portal, int type, string target)
        {
            if (string.IsNullOrWhiteSpace(target))
            {
                SetStatus("请填写传送门目标。");
                return;
            }
            target = target.Trim();
            if (type == 0)
            {
                IDictionary worldData = worldDataProperty.GetValue(null, null) as IDictionary;
                if (worldData == null || !worldData.Contains(target))
                {
                    SetStatus("未知世界代码：" + target);
                    return;
                }
                portalTargets[portal.GetInstanceID()] = new PortalTarget { Type = 0, Target = target, Owner = portal };
                selectorWorldField.SetValue(portal, target);
                ResetPortalIcon(portal, true);
            }
            else
            {
                selectorWorldField.SetValue(portal, string.Empty);
                portalTargets[portal.GetInstanceID()] = new PortalTarget { Type = type, Target = target, Owner = portal };
                ResetPortalIcon(portal, false);
            }
            editedPortalInstanceId = portal.GetInstanceID();
            editedPortalType = type;
            editedPortalTarget = target;
            SetStatus("传送门目标已更新：" + target);
        }

        private Component FindPortalComponent(GameObject gameObject)
        {
            if (gameObject == null)
                return null;
            return gameObject.GetComponent(selectorType) ?? gameObject.GetComponentInParent(selectorType);
        }

        private PortalTarget GetPortalTarget(Component portal)
        {
            PortalTarget target;
            if (portalTargets.TryGetValue(portal.GetInstanceID(), out target))
                return target;
            return new PortalTarget { Type = 0, Target = selectorWorldField.GetValue(portal) as string ?? string.Empty };
        }

        private void DrawPortalProperties(Component portal)
        {
            PortalTarget current = GetPortalTarget(portal);
            if (current.Type == 3)
            {
                GUILayout.Label("类型：返回上一岛屿（目标由实际移动记录决定）");
                return;
            }

            if (editedPortalInstanceId != portal.GetInstanceID())
            {
                editedPortalInstanceId = portal.GetInstanceID();
                editedPortalType = current.Type;
                editedPortalTarget = current.Target;
            }

            GUILayout.Label("类型：" + (editedPortalType == 0 ? "官谱传送门" : (editedPortalType == 1 ? "场景传送门" : ".adofai 传送门")));
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("官谱")) editedPortalType = 0;
            if (GUILayout.Button("场景")) editedPortalType = 1;
            if (GUILayout.Button(".adofai")) editedPortalType = 2;
            GUILayout.EndHorizontal();

            if (editedPortalType == 0 && officialWorlds.Count > 0)
            {
                int index = officialWorlds.IndexOf(editedPortalTarget);
                if (index >= 0)
                    officialWorldIndex = index;
                GUILayout.BeginHorizontal();
                if (GUILayout.Button("<", GUILayout.Width(40f)))
                    officialWorldIndex = (officialWorldIndex - 1 + officialWorlds.Count) % officialWorlds.Count;
                GUILayout.Label(officialWorlds[officialWorldIndex]);
                if (GUILayout.Button(">", GUILayout.Width(40f)))
                    officialWorldIndex = (officialWorldIndex + 1) % officialWorlds.Count;
                GUILayout.EndHorizontal();
                if (GUILayout.Button("使用所选官谱"))
                    editedPortalTarget = officialWorlds[officialWorldIndex];
            }

            editedPortalTarget = DrawText("目标", editedPortalTarget);
            if (GUILayout.Button("应用此传送门设置"))
                ApplyPortalTarget(portal, editedPortalType, editedPortalTarget);
        }

        private void ResetPortalIcon(Component portal, bool loadOfficialIcon)
        {
            if (portal == null)
                return;
            selectorIconField.SetValue(portal, null);
            if (!loadOfficialIcon)
                return;
            try
            {
                IEnumerator routine = selectorSetIconMethod.Invoke(portal, null) as IEnumerator;
                MonoBehaviour behaviour = portal as MonoBehaviour;
                if (routine != null && behaviour != null)
                    behaviour.StartCoroutine(routine);
            }
            catch (Exception exception)
            {
                logger.Log("传送门图标刷新失败：" + RootMessage(exception));
            }
        }

        private GameObject FindEditableObject(Vector3 position)
        {
            GameObject nearest = null;
            // v2.50.98：0.7 → 0.34（不到半格）。0.7 会跨到相邻格上去，在世界地图这种
            // 格子密集的场景里等于「点哪儿都有东西」，既选不准也放不下。
            float distance = 0.34f;
            foreach (GameObject created in editorCreatedObjects)
            {
                if (created == null || !created.activeInHierarchy) continue;
                float candidate = Vector2.Distance(created.transform.position, position);
                if (candidate < distance) { distance = candidate; nearest = created; }
            }
            foreach (Component component in editorIsland.GetComponentsInChildren(floorType, true))
            {
                float candidate = Vector2.Distance(component.transform.position, position);
                if (candidate < distance)
                {
                    distance = candidate;
                    LocalEndpoint endpoint;
                    nearest = localEndpoints.TryGetValue(component.GetInstanceID(), out endpoint)
                        ? endpoint.Object
                        : component.gameObject;
                }
            }
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(gemType))
            {
                Component gem = item as Component;
                if (gem == null || FindLocalEndpoint(gem.gameObject) != null)
                    continue;
                float candidate = Vector2.Distance(gem.transform.position, position);
                if (candidate < distance)
                {
                    distance = candidate;
                    nearest = gem.gameObject;
                }
            }
            return nearest;
        }

        private void TeleportPlanetToSelectedGrid()
        {
            try
            {
                GameObject targetObject = selectedGridObject ?? FindEditableObject(GridToWorld(selectedGrid));
                Component floor = targetObject == null ? null : (targetObject.GetComponent(floorType) ?? targetObject.GetComponentInChildren(floorType, true));
                if (floor == null) { SetStatus("当前格没有可传送的地板。"); return; }
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(levelSelectChosenPlanetProperty.DeclaringType))
                {
                    Component levelSelect = item as Component;
                    if (levelSelect == null) continue;
                    Component planet = levelSelectChosenPlanetProperty.GetValue(levelSelect, null) as Component;
                    if (planet == null) continue;
                    MovePlanetToFloor(planet, floor);
                    TrackIsland(floor);
                    RecapturePinnedPlanet();
                    SetStatus("已传送到网格 " + selectedGrid.x + ", " + selectedGrid.y + "。");
                    return;
                }
                SetStatus("当前场景没有活动球。");
            }
            catch (Exception exception) { SetStatus("传送失败：" + RootMessage(exception)); }
        }

        private void MoveSelected(int x, int y)
        {
            if (selectedGridObject == null)
                return;
            if (!editorCreatedObjects.Contains(selectedGridObject) && !movedGemPositions.ContainsKey(selectedGridObject.transform))
                movedGemPositions[selectedGridObject.transform] = selectedGridObject.transform.position;
            selectedGrid += new Vector2Int(x, y);
            Vector3 target = GridToWorld(selectedGrid);
            Vector3 position = selectedGridObject.transform.position;
            selectedGridObject.transform.position = new Vector3(target.x, target.y, position.z);
            UpdateModGridNode(selectedGridObject, selectedGrid);
        }

        private void CopySelectedObject()
        {
            if (!editorActive || selectedGridObject == null)
            {
                SetStatus("请先选中要复制的方块。");
                return;
            }
            clipboardGridObject = selectedGridObject;
            SetStatus("已复制方块：" + selectedGridObject.name + "；请选中目标格后按 Ctrl+V。");
        }

        private void PasteCopiedObject()
        {
            if (!editorActive || clipboardGridObject == null)
            {
                SetStatus("剪贴板没有可粘贴的方块。");
                return;
            }
            try
            {
                ModGridNode existing;
                if (modGridNodes.TryGetValue(selectedGrid, out existing) && existing.Object != null && editorCreatedObjects.Contains(existing.Object))
                {
                    selectedGridObject = existing.Object;
                    DeleteSelectedObject();
                }

                GameObject pasted = UnityEngine.Object.Instantiate(clipboardGridObject);
                pasted.name = "devmode_复制_" + editorCreatedObjects.Count;
                pasted.transform.SetParent(editorIsland.transform, true);
                Vector3 oldPosition = pasted.transform.position;
                Vector3 target = GridToWorld(selectedGrid);
                pasted.transform.position = new Vector3(target.x, target.y, oldPosition.z);
                pasted.SetActive(true);
                Component floor = pasted.GetComponent(floorType) ?? pasted.GetComponentInChildren(floorType, true);
                if (floor == null)
                {
                    UnityEngine.Object.Destroy(pasted);
                    throw new InvalidOperationException("复制对象不包含 scrFloor，不能作为可行走方块粘贴。");
                }
                ResetAddedFloorState(floor);
                EnsureWalkableCollider(floor);
                // v2.50.85：粘贴一直漏写 freeroam / freeroamPosition —— 复制品保留源格的网格
                // 坐标，而游戏侧按它算棋盘配色（反编译 57361）⇒ 粘贴格的明暗跟源格一致、
                // 跟它真正所在的那格不符。这里按目标格补齐。
                NormalizeFreeroamFlags(floor, true);
                SetFloorGridPosition(floor, selectedGrid);
                RegisterModGridNode(pasted, floor, selectedGrid);
                editorCreatedObjects.Add(pasted);
                selectedGridObject = pasted;
                SetStatus("已粘贴方块到网格 " + selectedGrid.x + "," + selectedGrid.y + "。");
            }
            catch (Exception exception)
            {
                SetStatus("粘贴方块失败：" + RootMessage(exception));
            }
        }

        private void UpdateSelectionHighlight()
        {
            if (highlightedObject != selectedGridObject)
            {
                ClearSelectionHighlight();
                highlightedObject = selectedGridObject;
                if (highlightedObject != null)
                {
                    foreach (SpriteRenderer renderer in highlightedObject.GetComponentsInChildren<SpriteRenderer>(true))
                    {
                        if (renderer == null) continue;
                        highlightColors[renderer] = renderer.color;
                    }
                }
            }
            float pulse = 0.25f + 0.2f * (0.5f + 0.5f * Mathf.Sin(Time.realtimeSinceStartup * 5f));
            foreach (KeyValuePair<SpriteRenderer, Color> pair in highlightColors)
            {
                if (pair.Key != null)
                    pair.Key.color = Color.Lerp(pair.Value, Color.white, pulse);
            }
        }

        private void ClearSelectionHighlight()
        {
            foreach (KeyValuePair<SpriteRenderer, Color> pair in highlightColors)
            {
                if (pair.Key != null)
                    pair.Key.color = pair.Value;
            }
            highlightColors.Clear();
            highlightedObject = null;
        }
        private void DeleteSelectedObject()
        {
            if (selectedGridObject == null || !editorCreatedObjects.Remove(selectedGridObject))
                return;
            LocalEndpoint endpoint = FindLocalEndpoint(selectedGridObject);
            if (endpoint != null && endpoint.Floor != null)
                localEndpoints.Remove(endpoint.Floor.GetInstanceID());
            UnregisterModGridNode(selectedGridObject);
            Component portal = FindPortalComponent(selectedGridObject);
            if (portal != null)
                portalTargets.Remove(portal.GetInstanceID());
            createdPortals.Remove(selectedGridObject);
            UnityEngine.Object.Destroy(selectedGridObject);
            selectedGridObject = null;
        }

        private static Vector3 MouseWorld(Camera camera, Vector3 mouse, float worldZ)
        {
            float z = camera.WorldToScreenPoint(new Vector3(0f, 0f, worldZ)).z;
            return camera.ScreenToWorldPoint(new Vector3(mouse.x, mouse.y, z));
        }
        internal void Restore()
        {
            if (editorActive)
                ExitEditor();
            RestoreEditorObjects();
            foreach (IslandState state in originals)
            {
                if (state.Island == null)
                    continue;
                state.Island.transform.position = state.Position;
                state.Island.gameObject.SetActive(state.Active);
                foreach (RendererState rendererState in state.Renderers)
                {
                    if (rendererState.Renderer == null)
                        continue;
                    rendererState.Renderer.color = rendererState.Color;
                    rendererState.Renderer.sprite = rendererState.Sprite;
                }
                foreach (KeyValuePair<Behaviour, bool> pair in state.Behaviours)
                {
                    if (pair.Key != null)
                        pair.Key.enabled = pair.Value;
                }
                RemoveLabel(state.Island.gameObject);
            }

            ClearPortals(true);
            RemoveCustomIsland();
            StopMusic();
            DestroyCreatedAssets();
            status = "已恢复本场景全部原版岛屿状态。";
        }

        private void InitializeBindings()
        {
            islandComponentType = AccessTools.TypeByName("LevelSelectIsland");
            selectorType = AccessTools.TypeByName("WorldSelectorTile");
            Type worldDataType = AccessTools.TypeByName("WorldData");
            Type adoBaseType = AccessTools.TypeByName("ADOBase");
            Type levelSelectType = AccessTools.TypeByName("scnLevelSelect");
            scnGameType = AccessTools.TypeByName("scnGame");
            floorType = AccessTools.TypeByName("scrFloor");
            speedEffectType = AccessTools.TypeByName("ffxSpeed");
            gemType = AccessTools.TypeByName("scrGem");
            planetType = AccessTools.TypeByName("scrPlanet");
            if (islandComponentType == null || selectorType == null || worldDataType == null || adoBaseType == null || levelSelectType == null || scnGameType == null || floorType == null || speedEffectType == null || gemType == null || planetType == null)
                throw new MissingMemberException("游戏 3.3.1 的岛屿类型不完整。");

            islandTypeField = RequireField(islandComponentType, "islandType");
            islandWorldTilesField = RequireField(islandComponentType, "worldTiles");
            islandSpeedTrialTilesField = RequireField(islandComponentType, "speedTrialTiles");
            selectorWorldField = RequireField(selectorType, "world");
            selectorIslandField = RequireField(selectorType, "island");
            selectorSpeedTrialField = RequireField(selectorType, "speedTrial");
            selectorIconField = RequireField(selectorType, "levelIcon");
            selectorSetIconMethod = AccessTools.Method(selectorType, "SetIcon", Type.EmptyTypes)
                ?? throw new MissingMethodException(selectorType.FullName, "SetIcon");
            worldDataProperty = AccessTools.Property(adoBaseType, "worldData")
                ?? throw new MissingMemberException("ADOBase.worldData");
            levelSelectProperty = AccessTools.Property(adoBaseType, "levelSelect")
                ?? throw new MissingMemberException("ADOBase.levelSelect");
            Type rdInputType = AccessTools.TypeByName("RDInput")
                ?? throw new MissingMemberException("RDInput");
            rdInputLeftPressProperty = AccessTools.Property(rdInputType, "leftPress")
                ?? throw new MissingMemberException("RDInput.leftPress");
            rdInputRightPressProperty = AccessTools.Property(rdInputType, "rightPress")
                ?? throw new MissingMemberException("RDInput.rightPress");
            rdInputUpPressProperty = AccessTools.Property(rdInputType, "upPress")
                ?? throw new MissingMemberException("RDInput.upPress");
            rdInputDownPressProperty = AccessTools.Property(rdInputType, "downPress")
                ?? throw new MissingMemberException("RDInput.downPress");
            rdInputHoldingControlProperty = AccessTools.Property(rdInputType, "holdingControl")
                ?? throw new MissingMemberException("RDInput.holdingControl");
            rdInputHoldingShiftProperty = AccessTools.Property(rdInputType, "holdingShift")
                ?? throw new MissingMemberException("RDInput.holdingShift");
            rdInputHoldingAltProperty = AccessTools.Property(rdInputType, "holdingAlt")
                ?? throw new MissingMemberException("RDInput.holdingAlt");
            rdInputWentDownMethod = AccessTools.Method(rdInputType, "WentDown", new[] { typeof(KeyCode) })
                ?? throw new MissingMethodException("RDInput.WentDown(KeyCode)");
            levelSelectIslandsField = RequireField(levelSelectType, "islands");
            jumpToWorldPortal = AccessTools.Method(levelSelectType, "JumpToWorldPortal", new[] { typeof(string), typeof(bool), typeof(bool) })
                ?? throw new MissingMethodException(levelSelectType.FullName, "JumpToWorldPortal");
            jumpToIslandFloor = AccessTools.Method(levelSelectType, "JumpToIslandFloor", new[] { islandComponentType, typeof(string), typeof(bool) })
                ?? throw new MissingMethodException(levelSelectType.FullName, "JumpToIslandFloor");
            speedEffectField = RequireField(speedEffectType, "speed");
            floorIsPortalField = RequireField(floorType, "isportal");
            floorFreeroamField = RequireField(floorType, "freeroam");
            floorLandableField = RequireField(floorType, "isLandable");
            floorColliderShouldBeEnabledField = RequireField(floorType, "collShouldBeEnabled");
            floorIconField = RequireField(floorType, "floorIcon");
            floorHasLitField = RequireField(floorType, "hasLit");
            floorIsSafeField = RequireField(floorType, "isSafe");
            floorUnstableField = RequireField(floorType, "unstable");
            floorIsFakeField = RequireField(floorType, "isFake");
            floorTapsNeededField = RequireField(floorType, "tapsNeeded");
            floorTapsSoFarField = RequireField(floorType, "tapsSoFar");
            floorFreeroamGeneratedField = AccessTools.Field(floorType, "freeroamGenerated");
            floorFreeroamRegionField = AccessTools.Field(floorType, "freeroamRegion");
            floorStartPosField = AccessTools.Field(floorType, "startPos");
            floorStartRotField = AccessTools.Field(floorType, "startRot");
            floorTweenRotField = AccessTools.Field(floorType, "tweenRot");
            adoBaseLmProperty = AccessTools.Property(adoBaseType, "lm");
            Type levelMakerType = AccessTools.TypeByName("scrLevelMaker");
            if (levelMakerType != null)
                levelMakerFreeroamListField = AccessTools.Field(levelMakerType, "listFreeroam");
            updateFloorIconMethod = AccessTools.Method(floorType, "UpdateIconSprite", new[] { typeof(bool) })
                ?? throw new MissingMethodException(floorType.FullName, "UpdateIconSprite");
            levelSelectChosenPlanetProperty = AccessTools.Property(levelSelectType, "chosenplanet")
                ?? throw new MissingMemberException(levelSelectType.FullName, "chosenplanet");
            planetCurrentFloorField = RequireField(planetType, "currfloor");
            planetMoveMethod = AccessTools.Method(planetType, "MovePlanet", new[] { typeof(Vector2), typeof(bool), floorType })
                ?? throw new MissingMethodException(planetType.FullName, "MovePlanet");
            foolJokerType = AccessTools.TypeByName("ffxMenuFoolJoker");
            foolSwirlType = AccessTools.TypeByName("ffxMenuFoolSwirl");
            gcProperty = AccessTools.Property(adoBaseType, "gc");
            scnGameInstanceField = RequireField(scnGameType, "instance");
            loadAndPlayLevel = AccessTools.Method(scnGameType, "LoadAndPlayLevel", new[] { typeof(string) })
                ?? throw new MissingMethodException(scnGameType.FullName, "LoadAndPlayLevel");
            // 相机接管（可选）：编辑期间禁用 scrCamera 跟随，让 mod 独占相机（右键拖动后不拉回球）。
            scrControllerType = AccessTools.TypeByName("scrController");
            if (scrControllerType != null)
            {
                controllerProperty = AccessTools.Property(adoBaseType, "controller");
                camyField = AccessTools.Field(scrControllerType, "camy");
            }
        }

        private void CaptureOriginals()
        {
            originals.Clear();
            officialWorlds.Clear();
            IDictionary data = worldDataProperty.GetValue(null, null) as IDictionary;
            if (data != null)
            {
                foreach (object key in data.Keys)
                {
                    string world = key as string;
                    if (!string.IsNullOrWhiteSpace(world))
                        officialWorlds.Add(world);
                }
                officialWorlds.Sort(StringComparer.OrdinalIgnoreCase);
            }
            officialWorldIndex = Mathf.Clamp(officialWorldIndex, 0, Math.Max(0, officialWorlds.Count - 1));
            customIsland = null;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(islandComponentType))
            {
                Component island = item as Component;
                if (island == null || SceneKey(island.gameObject.scene) != sceneHandle)
                    continue;
                var state = new IslandState
                {
                    Island = island,
                    Type = Convert.ToInt32(islandTypeField.GetValue(island), CultureInfo.InvariantCulture),
                    Active = island.gameObject.activeSelf,
                    Position = island.transform.position
                };
                foreach (SpriteRenderer renderer in island.GetComponentsInChildren<SpriteRenderer>(true))
                    state.Renderers.Add(new RendererState { Renderer = renderer, Color = renderer.color, Sprite = renderer.sprite });
                foreach (Component component in island.GetComponentsInChildren(selectorType, true))
                {
                    Behaviour behaviour = component as Behaviour;
                    if (behaviour != null)
                        state.Behaviours[behaviour] = behaviour.enabled;
                }
                originals.Add(state);
            }
            logger.Log("岛屿管理器发现原版岛屿：" + originals.Count + " 个。");
        }

        private void Apply(Settings settings)
        {
            if (SceneManager.GetActiveScene().name != "scnLevelSelect")
            {
                SetStatus("请先进入主菜单的岛屿选择场景。");
                return;
            }
            if (originals.Count == 0)
                CaptureOriginals();

            IslandState selected = FindOriginal(settings.IslandType);
            if (selected == null)
            {
                SetStatus("当前场景没有编号 " + settings.IslandType + " 的岛屿。");
                return;
            }

            ApplyIslandAppearance(
                selected.Island.gameObject,
                selected.Position,
                settings.IslandVisible,
                settings.UnlockIsland,
                settings.IslandOffsetX,
                settings.IslandOffsetY,
                settings.IslandR,
                settings.IslandG,
                settings.IslandB,
                settings.IslandDisplayName,
                ResolveAssetPath(settings.IslandTexturePath));

            if (!string.IsNullOrWhiteSpace(settings.IslandMusicPath))
                PlayMusic(ResolveAssetPath(settings.IslandMusicPath));

            if (settings.EnableCustomIsland)
                CreateOrUpdateCustomIsland(settings);
            else
            {
                RemoveCustomIsland();
            }

            SetStatus("岛屿设置已应用；所有解锁仅在内存中生效，不会改写存档。");
        }

        private void CreateIslandAtMouse(Settings settings)
        {
            try
            {
                Camera camera = Camera.main;
                IslandState template = FindOriginal(settings.CustomTemplateIsland);
                if (camera == null || template == null)
                    throw new InvalidOperationException("请先进入岛屿选择场景并选择有效模板。");
                float z = camera.WorldToScreenPoint(template.Position).z;
                Vector3 world = camera.ScreenToWorldPoint(new Vector3(Input.mousePosition.x, Input.mousePosition.y, z));
                settings.EnableCustomIsland = true;
                settings.CustomIslandOffsetX = world.x - template.Position.x;
                settings.CustomIslandOffsetY = world.y - template.Position.y;
                Apply(settings);
                SetStatus("已在鼠标对应的场景位置创建自定义岛屿，可用 Shift+左键继续拖动。");
            }
            catch (Exception exception)
            {
                SetStatus("可视化添加岛屿失败：" + RootMessage(exception));
            }
        }
        private void CreateOrUpdateCustomIsland(Settings settings)
        {
            IslandState template = FindOriginal(settings.CustomTemplateIsland);
            if (template == null)
                throw new InvalidOperationException("找不到自定义岛屿模板：" + settings.CustomTemplateIsland);

            RemoveCustomIsland();
            customIsland = UnityEngine.Object.Instantiate(template.Island.gameObject);
            customIsland.name = "devmode_CustomIsland";
            Component island = customIsland.GetComponent(islandComponentType);
            islandTypeField.SetValue(island, Enum.ToObject(islandTypeField.FieldType, 100));
            customIsland.transform.position = template.Position + new Vector3(settings.CustomIslandOffsetX, settings.CustomIslandOffsetY, 0f);
            RetargetCustomWorlds(island, ParseWorlds(settings.CustomIslandWorlds));
            ApplyIslandAppearance(
                customIsland,
                template.Position,
                true,
                true,
                settings.CustomIslandOffsetX,
                settings.CustomIslandOffsetY,
                settings.CustomIslandR,
                settings.CustomIslandG,
                settings.CustomIslandB,
                settings.CustomIslandName,
                ResolveAssetPath(settings.CustomIslandTexturePath));

            if (!string.IsNullOrWhiteSpace(settings.CustomIslandMusicPath))
                PlayMusic(ResolveAssetPath(settings.CustomIslandMusicPath));
        }

        private void RemoveCustomIsland()
        {
            try
            {
                object levelSelect = levelSelectProperty.GetValue(null, null);
                IDictionary islands = levelSelect == null ? null : levelSelectIslandsField.GetValue(levelSelect) as IDictionary;
                if (islands != null)
                    islands.Remove(Enum.ToObject(islandTypeField.FieldType, 100));
            }
            catch (Exception exception)
            {
                logger.Log("移除旧自定义岛屿注册失败：" + RootMessage(exception));
            }

            if (customIsland != null)
                UnityEngine.Object.Destroy(customIsland);
            customIsland = null;
        }
        private void RetargetCustomWorlds(Component island, List<string> worlds)
        {
            IDictionary worldData = worldDataProperty.GetValue(null, null) as IDictionary;
            if (worldData == null)
                throw new InvalidOperationException("世界数据尚未加载。");

            var validWorlds = new List<string>();
            foreach (string world in worlds)
            {
                if (worldData.Contains(world))
                    validWorlds.Add(world);
                else
                    logger.Log("自定义岛屿跳过未知世界代码：" + world);
            }
            if (validWorlds.Count == 0)
                throw new InvalidOperationException("自定义岛屿至少需要一个有效世界代码。");

            IDictionary normalTiles = islandWorldTilesField.GetValue(island) as IDictionary;
            IDictionary speedTiles = islandSpeedTrialTilesField.GetValue(island) as IDictionary;
            normalTiles?.Clear();
            speedTiles?.Clear();

            int index = 0;
            foreach (Component tile in island.GetComponentsInChildren(selectorType, true))
            {
                bool speedTrial = (bool)selectorSpeedTrialField.GetValue(tile);
                if (speedTrial || index >= validWorlds.Count)
                {
                    tile.gameObject.SetActive(false);
                    continue;
                }

                string world = validWorlds[index++];
                selectorWorldField.SetValue(tile, world);
                selectorIslandField.SetValue(tile, island);
                tile.gameObject.SetActive(true);
                ((Behaviour)tile).enabled = true;
                normalTiles?.Add(world, tile);
            }
            if (index < validWorlds.Count)
                logger.Log("模板入口数量不足，只放入前 " + index + " 个世界。");
        }

        private void ApplyIslandAppearance(
            GameObject island,
            Vector3 originalPosition,
            bool visible,
            bool unlock,
            float offsetX,
            float offsetY,
            float red,
            float green,
            float blue,
            string displayName,
            string texturePath)
        {
            island.SetActive(visible);
            island.transform.position = originalPosition + new Vector3(offsetX, offsetY, 0f);
            Color tint = new Color(Mathf.Clamp01(red), Mathf.Clamp01(green), Mathf.Clamp01(blue), 1f);
            SpriteRenderer largest = null;
            float largestArea = -1f;
            foreach (SpriteRenderer renderer in island.GetComponentsInChildren<SpriteRenderer>(true))
            {
                renderer.color = tint;
                float area = renderer.bounds.size.x * renderer.bounds.size.y;
                if (area > largestArea)
                {
                    largestArea = area;
                    largest = renderer;
                }
            }

            if (!string.IsNullOrWhiteSpace(texturePath))
            {
                Sprite sprite = LoadSprite(texturePath);
                if (largest != null)
                    largest.sprite = sprite;
                foreach (Component tile in island.GetComponentsInChildren(selectorType, true))
                    selectorIconField.SetValue(tile, sprite);
            }

            foreach (Component tile in island.GetComponentsInChildren(selectorType, true))
            {
                Behaviour behaviour = tile as Behaviour;
                if (unlock && behaviour != null)
                {
                    tile.gameObject.SetActive(true);
                    behaviour.enabled = true;
                }
            }
            SetLabel(island, displayName);
        }

        // v2.50.98：网格原点重新校准后，已登记节点的 grid 键必须跟着换 ——
        // grid 只是「相对原点的整数偏移」，原点一动，同一个对象算出来的键就变了。
        // 用对象自己的世界坐标重算（不是把旧键加常量），这样中途被拖过的对象也不会算歪。
        private void RemapModGridNodes()
        {
            if (modGridNodes.Count == 0)
                return;
            var rebuilt = new Dictionary<Vector2Int, ModGridNode>();
            foreach (ModGridNode node in modGridNodes.Values)
            {
                if (node == null || node.Object == null)
                    continue;
                node.Grid = WorldToGrid(node.Object.transform.position);
                rebuilt[node.Grid] = node;
            }
            modGridNodes.Clear();
            foreach (KeyValuePair<Vector2Int, ModGridNode> pair in rebuilt)
                modGridNodes[pair.Key] = pair.Value;
            Main.LogDev("岛屿编辑器：网格原点已重校准，重映射 " + rebuilt.Count + " 个已放节点的网格键。");
        }

        private void RegisterModGridNode(GameObject nodeObject, Component floor, Vector2Int grid)
        {
            if (nodeObject == null || floor == null)
                throw new InvalidOperationException("模组网格节点缺少对象或地板。");
            ModGridNode oldAtGrid;
            if (modGridNodes.TryGetValue(grid, out oldAtGrid) && oldAtGrid.Floor != null)
                modNodesByFloor.Remove(oldAtGrid.Floor.GetInstanceID());

            var node = new ModGridNode { Object = nodeObject, Floor = floor, Grid = grid };
            modGridNodes[grid] = node;
            modNodesByFloor[floor.GetInstanceID()] = node;
        }

        private void UpdateModGridNode(GameObject nodeObject, Vector2Int grid)
        {
            ModGridNode node = FindModGridNode(nodeObject);
            if (node == null)
                return;
            modGridNodes.Remove(node.Grid);
            node.Grid = grid;
            modGridNodes[grid] = node;
            SetFloorGridPosition(node.Floor, grid);
        }

        private void UnregisterModGridNode(GameObject nodeObject)
        {
            ModGridNode node = FindModGridNode(nodeObject);
            if (node == null)
                return;
            modGridNodes.Remove(node.Grid);
            if (node.Floor != null)
                modNodesByFloor.Remove(node.Floor.GetInstanceID());
        }

        private ModGridNode FindModGridNode(GameObject nodeObject)
        {
            if (nodeObject == null)
                return null;
            foreach (ModGridNode node in modGridNodes.Values)
            {
                if (node.Object == nodeObject || (node.Object != null && nodeObject.transform.IsChildOf(node.Object.transform)))
                    return node;
            }
            return null;
        }

        internal bool TryMoveOnEditedGrid(object levelSelect, bool horizontal, int direction)
        {
            if (lastModGridMoveFrame == Time.frameCount)
                return true;
            if (modGridNodes.Count == 0)
                return false;
            if (editorActive)
                return true;

            Component planet = levelSelectChosenPlanetProperty.GetValue(levelSelect, null) as Component;
            if (planet == null)
                return false;
            Vector3 planetPos = planet.transform.position;

            // 当前所在模组节点：优先按世界坐标近邻判定，避免依赖 scrPlanet.currfloor 是否在关卡选择里被正确赋值。
            ModGridNode currentNode = FindModNodeNear(planetPos, 0.45f, null);
            Component currentFloor = planetCurrentFloorField.GetValue(planet) as Component;
            Vector2Int currentGrid;
            if (currentNode != null)
            {
                currentGrid = currentNode.Grid;
            }
            else
            {
                // 站在原版地板上：用最近原版地板（或球的世界坐标）推导网格，保证与放置时同源。
                Component orig = currentFloor != null
                    ? currentFloor
                    : FindAnyFloorAt(new Vector2(planetPos.x, planetPos.y), null);
                currentGrid = orig != null ? WorldToGrid(orig.transform.position) : WorldToGrid(planetPos);
            }

            Vector2Int step = new Vector2Int(horizontal ? direction : 0, horizontal ? 0 : direction);
            Vector2Int targetGrid = currentGrid + step;

            // 1) 目标格在模组网格里直接命中。
            ModGridNode targetNode = FindModNodeAtGrid(targetGrid, currentNode);
            // 2) 站在模组格上、相邻为空时，沿按压方向桥接一个短空隙（<=2 格）到下一个模组节点。
            if (targetNode == null && currentNode != null)
                targetNode = FindModNodeInDirection(planetPos, step, currentNode, 2);

            logger.Log("模组网格移动请求：当前 " + currentGrid.x + "," + currentGrid.y
                + "（模组格=" + (currentNode != null) + "）-> 方向 " + step.x + "," + step.y
                + "；节点数 " + modGridNodes.Count
                + "；命中 " + (targetNode != null));

            if (targetNode != null)
            {
                MovePlanetToFloor(planet, targetNode.Floor);
                TrackIsland(targetNode.Floor);
                HandleModGridArrival(planet, targetNode);
                lastModGridMoveFrame = Time.frameCount;
                SetStatus("已移动到模组网格：" + targetGrid.x + ", " + targetGrid.y);
                return true;
            }

            // 站在模组格上向外走：附近有原版地板就交回原版链路，否则拦住原生世界跳转。
            if (currentNode != null)
            {
                Component originalFloor = FindAnyFloorAt(
                    new Vector2(planetPos.x, planetPos.y) + new Vector2(step.x, step.y),
                    currentNode.Floor);
                if (originalFloor != null)
                {
                    MovePlanetToFloor(planet, originalFloor);
                    TrackIsland(originalFloor);
                    lastModGridMoveFrame = Time.frameCount;
                    SetStatus("已回到原版网格：" + targetGrid.x + ", " + targetGrid.y);
                    return true;
                }

                lastModGridMoveFrame = Time.frameCount;
                return true;
            }

            return false;
        }

        private ModGridNode FindModNodeAtGrid(Vector2Int grid, ModGridNode except)
        {
            if (except != null && grid == except.Grid)
                return null;
            ModGridNode node;
            if (!modGridNodes.TryGetValue(grid, out node) || node == null)
                return null;
            if (node.Floor == null || node.Object == null || !node.Object.activeInHierarchy)
                return null;
            return node;
        }

        private ModGridNode FindModNodeNear(Vector2 position, float tolerance, ModGridNode except)
        {
            ModGridNode nearest = null;
            float nearestDistance = tolerance * tolerance;
            foreach (ModGridNode node in modGridNodes.Values)
            {
                if (node == null || node.Floor == null || node.Object == null || !node.Object.activeInHierarchy)
                    continue;
                if (except != null && ReferenceEquals(node, except))
                    continue;
                float distance = ((Vector2)node.Floor.transform.position - position).sqrMagnitude;
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearest = node;
                }
            }

            return nearest;
        }

        private ModGridNode FindModNodeInDirection(Vector3 from, Vector2Int step, ModGridNode except, int maxCells)
        {
            Vector2 origin = from;
            ModGridNode nearest = null;
            float nearestDistance = float.MaxValue;
            foreach (ModGridNode node in modGridNodes.Values)
            {
                if (node == null || node.Floor == null || node.Object == null || !node.Object.activeInHierarchy)
                    continue;
                if (except != null && ReferenceEquals(node, except))
                    continue;
                Vector2 delta = (Vector2)node.Floor.transform.position - origin;
                if (delta.sqrMagnitude < 1e-4f)
                    continue;
                if (step.x != 0)
                {
                    if (Mathf.Sign(delta.x) != Mathf.Sign((float)step.x))
                        continue;
                    if (Mathf.Abs(delta.y) > 0.45f * Mathf.Abs(delta.x) + 0.45f)
                        continue;
                }
                else
                {
                    if (Mathf.Sign(delta.y) != Mathf.Sign((float)step.y))
                        continue;
                    if (Mathf.Abs(delta.x) > 0.45f * Mathf.Abs(delta.y) + 0.45f)
                        continue;
                }

                float distance = delta.magnitude;
                if (distance > (float)maxCells + 0.001f)
                    continue;
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearest = node;
                }
            }

            return nearest;
        }

        private void HandleModGridArrival(Component planet, ModGridNode node)
        {
            if (node == null || node.Floor == null)
                return;
            TryHandleFloorLanding(planet, node.Floor);
            Component portal = FindPortalComponent(node.Object);
            if (portal != null)
                TryHandlePortal(portal);
        }

        private Component FindEditorCreatedFloorAt(Vector2 position)
        {
            ModGridNode node;
            Vector2Int grid = WorldToGrid(new Vector3(position.x, position.y, editorGridZ));
            return modGridNodes.TryGetValue(grid, out node) ? node.Floor : null;
        }

        private Component FindAnyFloorAt(Vector2 position, Component except)
        {
            Component nearest = null;
            float nearestDistance = 0.36f * 0.36f;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType))
            {
                Component floor = item as Component;
                if (floor == null || floor == except || floor.gameObject.scene != SceneManager.GetActiveScene() || !floor.gameObject.activeInHierarchy)
                    continue;
                float distance = ((Vector2)floor.transform.position - position).sqrMagnitude;
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearest = floor;
                }
            }
            return nearest;
        }

        private bool IsEditorCreatedFloor(Component floor)
        {
            foreach (GameObject item in editorCreatedObjects)
            {
                if (item == null)
                    continue;
                Component candidate = item.GetComponent(floorType) ?? item.GetComponentInChildren(floorType, true);
                if (candidate == floor)
                    return true;
            }
            return false;
        }
        internal bool TryHandlePortal(object instance)
        {
            UnityEngine.Object unityObject = instance as UnityEngine.Object;
            if (unityObject == null)
                return false;
            PortalTarget target;
            if (!portalTargets.TryGetValue(unityObject.GetInstanceID(), out target))
                return false;
            // 实例 ID 会复用：登记的是别人（已被销毁的传送门）就当作没登记，放行原逻辑。
            if (target.Owner != null && !ReferenceEquals(target.Owner, unityObject))
                return false;
            if (target.Type == 3)
                ReturnToPreviousIsland();
            else
                JumpToLevel(target.Type, target.Target);
            return true;
        }

        internal bool TryHandleFloorLanding(object planetObject, object floorObject)
        {
            Component planet = planetObject as Component;
            Component floor = floorObject as Component;
            if (planet == null || floor == null)
                return false;

            TrackIsland(floor);
            LocalEndpoint source;
            if (!localEndpoints.TryGetValue(floor.GetInstanceID(), out source))
                return false;
            if (Time.realtimeSinceStartup - lastLocalTeleportRealtime < 0.65f)
                return true;

            LocalEndpoint target = null;
            int count = 0;
            foreach (LocalEndpoint endpoint in localEndpoints.Values)
            {
                if (endpoint.Object == null || endpoint.Variable != source.Variable)
                    continue;
                count++;
                if (!ReferenceEquals(endpoint, source))
                    target = endpoint;
            }
            if (count != 2 || target == null || target.Floor == null)
            {
                SetStatus("传送变量 “" + source.Variable + "” 必须正好有两个端点。");
                return true;
            }

            lastLocalTeleportRealtime = Time.realtimeSinceStartup;
            MovePlanetToFloor(planet, target.Floor);
            TrackIsland(target.Floor);
            SetStatus("已通过变量 “" + source.Variable + "” 传送到另一端。");
            return true;
        }

        private void TrackIsland(Component floor)
        {
            Component island = floor.GetComponentInParent(islandComponentType);
            if (island == null || island == currentIsland)
                return;
            previousIsland = currentIsland;
            currentIsland = island;
        }

        private void MovePlanetToFloor(Component planet, Component floor)
        {
            if (planet == null || floor == null)
                return;
            Vector3 position = floor.transform.position;
            // v2.50.86：只写 transform + currfloor，球会**停在格心不动**（currfloor 换了，但没人
            // 起新一圈公转）⇒ 之后按键判定 offset≈0，再也走不动。游戏自带的
            // MovePlanet(position, instant, floor) 末尾就调了 MoveToNextFloor(…, GetSnappedNextAngle())
            // （反编译 21474-21482），所以优先走它。
            if (planetMoveMethod != null)
            {
                try
                {
                    planetMoveMethod.Invoke(planet, new object[] { new Vector2(position.x, position.y), true, floor });
                    return;
                }
                catch (Exception exception)
                {
                    Main.LogDev("恢复公转失败，退回直写位置：" + RootMessage(exception));
                }
            }
            Vector3 planetPosition = planet.transform.position;
            planet.transform.position = new Vector3(position.x, position.y, planetPosition.z);
            planetCurrentFloorField.SetValue(planet, floor);
        }

        private void ReturnToPreviousIsland()
        {
            try
            {
                if (previousIsland == null)
                    throw new InvalidOperationException("还没有记录到上一个岛屿；请先从另一个岛屿移动过来。");
                Component targetFloor = null;
                foreach (Component floor in previousIsland.GetComponentsInChildren(floorType, true))
                {
                    if (floor.GetComponent(selectorType) == null)
                    {
                        targetFloor = floor;
                        break;
                    }
                }
                if (targetFloor == null)
                    throw new InvalidOperationException("上一个岛屿没有可落脚的地板。");

                Component planet = null;
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(planetType))
                {
                    Component candidate = item as Component;
                    if (candidate != null && candidate.gameObject.scene == SceneManager.GetActiveScene() && candidate.gameObject.activeInHierarchy)
                    {
                        planet = candidate;
                        break;
                    }
                }
                if (planet == null)
                    throw new InvalidOperationException("当前场景没有活动球。");

                Component oldCurrent = currentIsland;
                Component targetIsland = previousIsland;
                MovePlanetToFloor(planet, targetFloor);
                currentIsland = targetIsland;
                previousIsland = oldCurrent;
                SetStatus("已返回上一个岛屿。");
            }
            catch (Exception exception)
            {
                SetStatus("返回上一岛屿失败：" + RootMessage(exception));
            }
        }

        private void JumpToLevel(int type, string target)
        {
            if (string.IsNullOrWhiteSpace(target))
            {
                SetStatus("请先填写关卡目标。");
                return;
            }

            target = target.Trim();
            if (type == 0)
            {
                JumpToWorld(target);
                return;
            }
            if (type == 1)
            {
                JumpToScene(target);
                return;
            }

            string path = ResolveAssetPath(target);
            if (!File.Exists(path) || !string.Equals(Path.GetExtension(path), ".adofai", StringComparison.OrdinalIgnoreCase))
            {
                SetStatus("找不到自定义 .adofai 文件：" + path);
                return;
            }
            pendingLevelPath = path;
            GameBindings.LoadScene("scnGame");
            SetStatus("正在进入 scnGame 并加载自定义谱面：" + Path.GetFileName(path));
        }

        private void JumpToIsland(int type)
        {
            try
            {
                Component island = type == 100
                    ? (customIsland == null ? null : customIsland.GetComponent(islandComponentType))
                    : FindOriginal(type)?.Island;
                if (island == null)
                    throw new InvalidOperationException("找不到岛屿编号：" + type);
                IDictionary tiles = islandWorldTilesField.GetValue(island) as IDictionary;
                string world = string.Empty;
                if (tiles != null)
                {
                    foreach (object key in tiles.Keys)
                    {
                        world = key as string ?? string.Empty;
                        break;
                    }
                }
                object levelSelect = levelSelectProperty.GetValue(null, null);
                if (levelSelect == null)
                    throw new InvalidOperationException("请先进入岛屿选择场景。");
                jumpToIslandFloor.Invoke(levelSelect, new object[] { island, world, true });
                SetStatus("正在跳转到岛屿编号：" + type);
            }
            catch (Exception exception)
            {
                SetStatus("岛屿跳转失败：" + RootMessage(exception));
            }
        }

        private void AddPortal(Settings settings)
        {
            try
            {
                Component island = settings.PortalOnCustomIsland
                    ? (customIsland == null ? null : customIsland.GetComponent(islandComponentType))
                    : FindOriginal(settings.IslandType)?.Island;
                if (island == null)
                    throw new InvalidOperationException("目标岛屿不存在，请先创建或选择岛屿。");
                if (string.IsNullOrWhiteSpace(settings.PortalTarget))
                    throw new InvalidOperationException("请填写传送门目标。");

                Component template = null;
                foreach (Component candidate in island.GetComponentsInChildren(selectorType, true))
                {
                    if (!(bool)selectorSpeedTrialField.GetValue(candidate))
                    {
                        template = candidate;
                        break;
                    }
                }
                if (template == null)
                    throw new InvalidOperationException("所选岛屿没有可克隆的普通传送门模板。");

                string oldWorld = selectorWorldField.GetValue(template) as string ?? string.Empty;
                GameObject portal = UnityEngine.Object.Instantiate(template.gameObject);
                portal.name = "devmode_Portal_" + createdPortals.Count.ToString(CultureInfo.InvariantCulture);
                portal.transform.SetParent(island.transform, false);
                portal.transform.localPosition = new Vector3(settings.PortalOffsetX, settings.PortalOffsetY, template.transform.localPosition.z);
                Component tile = portal.GetComponent(selectorType);
                selectorIslandField.SetValue(tile, island);
                selectorSpeedTrialField.SetValue(tile, false);
                ((Behaviour)tile).enabled = true;

                IDictionary tiles = islandWorldTilesField.GetValue(island) as IDictionary;
                if (tiles != null && oldWorld.Length > 0 && tiles.Contains(oldWorld) && ReferenceEquals(tiles[oldWorld], tile))
                    tiles.Remove(oldWorld);

                string target = settings.PortalTarget.Trim();
                if (settings.PortalTargetType == 0)
                {
                    IDictionary worldData = worldDataProperty.GetValue(null, null) as IDictionary;
                    if (worldData == null || !worldData.Contains(target))
                        throw new InvalidOperationException("未知世界代码：" + target);
                    selectorWorldField.SetValue(tile, target);
                    if (tiles != null)
                        tiles[target] = tile;
                }
                else
                {
                    selectorWorldField.SetValue(tile, oldWorld);
                    portalTargets[tile.GetInstanceID()] = new PortalTarget { Type = settings.PortalTargetType, Target = target, Owner = tile };
                }

                if (!string.IsNullOrWhiteSpace(settings.PortalIconPath))
                {
                    Sprite icon = LoadSprite(ResolveAssetPath(settings.PortalIconPath));
                    selectorIconField.SetValue(tile, icon);
                    SpriteRenderer renderer = portal.GetComponentInChildren<SpriteRenderer>(true);
                    if (renderer != null)
                        renderer.sprite = icon;
                }

                portal.SetActive(true);
                createdPortals.Add(portal);
                SetStatus("已添加传送门到 " + (settings.PortalOnCustomIsland ? "自定义岛屿" : "岛屿 " + settings.IslandType) + "，目标：" + target);
            }
            catch (Exception exception)
            {
                SetStatus("添加传送门失败：" + RootMessage(exception));
            }
        }

        private void UpdateVisualEditor(Settings settings)
        {
            if (!Input.GetKey(KeyCode.LeftShift))
            {
                visualDragging = false;
                return;
            }

            Camera camera = Camera.main;
            if (camera == null)
                return;

            if (Input.GetMouseButtonDown(0))
            {
                visualSelected = FindIslandAtScreen(camera, Input.mousePosition);
                visualDragging = visualSelected != null;
                if (visualSelected != null)
                {
                    float z = camera.WorldToScreenPoint(visualSelected.transform.position).z;
                    Vector3 mouseWorld = camera.ScreenToWorldPoint(new Vector3(Input.mousePosition.x, Input.mousePosition.y, z));
                    visualDragOffset = visualSelected.transform.position - mouseWorld;
                    SetStatus("已选中岛屿，按住左 Shift 和鼠标左键拖动。");
                }
            }

            if (visualDragging && visualSelected != null && Input.GetMouseButton(0))
            {
                float z = camera.WorldToScreenPoint(visualSelected.transform.position).z;
                Vector3 mouseWorld = camera.ScreenToWorldPoint(new Vector3(Input.mousePosition.x, Input.mousePosition.y, z));
                visualSelected.transform.position = mouseWorld + visualDragOffset;
                IslandState original = originals.Find(state => state.Island == visualSelected);
                if (original != null)
                {
                    settings.IslandType = original.Type;
                    settings.IslandOffsetX = visualSelected.transform.position.x - original.Position.x;
                    settings.IslandOffsetY = visualSelected.transform.position.y - original.Position.y;
                }
                else if (customIsland != null && visualSelected.gameObject == customIsland)
                {
                    IslandState template = FindOriginal(settings.CustomTemplateIsland);
                    if (template != null)
                    {
                        settings.CustomIslandOffsetX = visualSelected.transform.position.x - template.Position.x;
                        settings.CustomIslandOffsetY = visualSelected.transform.position.y - template.Position.y;
                    }
                }
            }

            if (Input.GetMouseButtonUp(0))
                visualDragging = false;
        }

        private Component FindEditableRegionAtPlanet(out Vector3 planetPosition, out Vector3 gridOrigin)
        {
            Scene activeScene = SceneManager.GetActiveScene();
            planetPosition = Camera.main == null ? Vector3.zero : Camera.main.transform.position;
            gridOrigin = planetPosition;
            bool foundPlanet = false;

            // v2.50.98：先用「关卡选择当前球」，别再拿 FindObjectsOfType 的第一个。
            // 世界地图上一共有两颗球（球越多越乱），第一个不一定是玩家正在用的那颗；
            // 取错 ⇒ 相机搬到那颗球的位置，画面自然一片空白（「只有主菜单中心看得见东西」）。
            object levelSelect = levelSelectProperty == null ? null : levelSelectProperty.GetValue(null, null);
            Component chosen = levelSelect == null ? null : levelSelectChosenPlanetProperty.GetValue(levelSelect, null) as Component;
            if (chosen != null && chosen.gameObject.scene == activeScene && chosen.gameObject.activeInHierarchy)
            {
                planetPosition = chosen.transform.position;
                foundPlanet = true;
            }

            if (!foundPlanet)
            {
                foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(planetType))
                {
                    Component planet = item as Component;
                    if (planet == null || planet.gameObject.scene != activeScene || !planet.gameObject.activeInHierarchy)
                        continue;
                    planetPosition = planet.transform.position;
                    foundPlanet = true;
                    break;
                }
            }

            Component nearestFloor = null;
            float nearestDistance = float.MaxValue;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != activeScene || !floor.gameObject.activeInHierarchy)
                    continue;
                float distance = ((Vector2)floor.transform.position - (Vector2)planetPosition).sqrMagnitude;
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearestFloor = floor;
                }
            }

            if (nearestFloor == null)
                return null;
            if (!foundPlanet)
                planetPosition = nearestFloor.transform.position;
            gridOrigin = nearestFloor.transform.position;

            Component owningIsland = nearestFloor.GetComponentInParent(islandComponentType);
            if (owningIsland != null)
                return owningIsland;

            Transform candidate = nearestFloor.transform.parent ?? nearestFloor.transform;
            for (Transform current = candidate.parent; current != null; current = current.parent)
            {
                if (current.gameObject.scene != activeScene)
                    break;
                int count = current.GetComponentsInChildren(floorType, true).Length;
                if (count < 1)
                    break;
                candidate = current;
            }
            return candidate;
        }
        private Component FindIslandAtScreen(Camera camera, Vector3 mouse)
        {
            Component nearest = null;
            float nearestDistance = float.MaxValue;
            foreach (IslandState state in originals)
            {
                if (state.Island == null || !state.Island.gameObject.activeInHierarchy)
                    continue;
                foreach (SpriteRenderer renderer in state.Island.GetComponentsInChildren<SpriteRenderer>(true))
                {
                    Vector3 screen = camera.WorldToScreenPoint(renderer.bounds.center);
                    float distance = Vector2.Distance(new Vector2(screen.x, screen.y), new Vector2(mouse.x, mouse.y));
                    if (distance < nearestDistance)
                    {
                        nearestDistance = distance;
                        nearest = state.Island;
                    }
                }
            }

            Component nearestFloor = null;
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != SceneManager.GetActiveScene())
                    continue;
                Vector3 screen = camera.WorldToScreenPoint(floor.transform.position);
                float distance = Vector2.Distance(new Vector2(screen.x, screen.y), new Vector2(mouse.x, mouse.y));
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearestFloor = floor;
                    nearest = null;
                }
            }

            if (nearest != null)
                return nearest;
            if (nearestFloor == null)
                return null;

            Component owningIsland = nearestFloor.GetComponentInParent(islandComponentType);
            if (owningIsland != null)
                return owningIsland;

            Transform candidate = nearestFloor.transform;
            for (Transform current = nearestFloor.transform.parent; current != null; current = current.parent)
            {
                int floorCount = current.GetComponentsInChildren(floorType, true).Length;
                if (floorCount > 64)
                    break;
                if (floorCount >= 2)
                    candidate = current;
            }
            return candidate;
        }
        private void JumpToWorld(string world)
        {
            if (string.IsNullOrWhiteSpace(world))
            {
                SetStatus("请先填写世界代码，例如 1、XO、RJ。");
                return;
            }
            try
            {
                IDictionary worldData = worldDataProperty.GetValue(null, null) as IDictionary;
                if (worldData == null || !worldData.Contains(world.Trim()))
                    throw new InvalidOperationException("未知世界代码：" + world);
                object levelSelect = levelSelectProperty.GetValue(null, null);
                if (levelSelect == null)
                    throw new InvalidOperationException("请先进入岛屿选择场景。");
                bool success = (bool)jumpToWorldPortal.Invoke(levelSelect, new object[] { world.Trim(), true, true });
                SetStatus(success ? "正在跳转到世界：" + world.Trim() : "游戏未找到该世界入口：" + world.Trim());
            }
            catch (Exception exception)
            {
                SetStatus("世界跳转失败：" + RootMessage(exception));
            }
        }

        private void JumpToScene(string scene)
        {
            if (string.IsNullOrWhiteSpace(scene))
            {
                SetStatus("请先填写场景名。");
                return;
            }
            try
            {
                GameBindings.LoadScene(scene.Trim());
                SetStatus("正在加载场景：" + scene.Trim());
            }
            catch (Exception exception)
            {
                SetStatus("场景跳转失败：" + RootMessage(exception));
            }
        }

        private Sprite LoadSprite(string path)
        {
            if (!File.Exists(path))
                throw new FileNotFoundException("找不到 PNG 贴图。", path);
            var texture = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            MethodInfo loadImage = AccessTools.Method(typeof(ImageConversion), "LoadImage", new[] { typeof(Texture2D), typeof(byte[]), typeof(bool) });
            if (loadImage == null || !(bool)loadImage.Invoke(null, new object[] { texture, File.ReadAllBytes(path), false }))
            {
                UnityEngine.Object.Destroy(texture);
                throw new InvalidDataException("PNG 贴图无法读取：" + path);
            }
            texture.name = "devmode_island_texture";
            Sprite sprite = Sprite.Create(texture, new Rect(0f, 0f, texture.width, texture.height), new Vector2(0.5f, 0.5f), 100f);
            sprite.name = "devmode_island_sprite";
            createdAssets.Add(sprite);
            createdAssets.Add(texture);
            return sprite;
        }

        private void PlayMusic(string path)
        {
            if (!File.Exists(path))
                throw new FileNotFoundException("找不到 WAV 音乐。", path);
            StopMusic();
            musicClip = LoadPcm16Wav(path);
            musicObject = new GameObject("devmode_IslandMusic");
            musicSource = musicObject.AddComponent<AudioSource>();
            musicSource.clip = musicClip;
            musicSource.loop = true;
            musicSource.playOnAwake = false;
            musicSource.Play();
        }

        private AudioSource musicSource;

        private static AudioClip LoadPcm16Wav(string path)
        {
            byte[] bytes = File.ReadAllBytes(path);
            if (bytes.Length < 44 || Encoding(bytes, 0, 4) != "RIFF" || Encoding(bytes, 8, 4) != "WAVE")
                throw new InvalidDataException("只支持标准 RIFF/WAVE 文件。");

            int channels = 0;
            int sampleRate = 0;
            int bits = 0;
            int dataOffset = -1;
            int dataLength = 0;
            int offset = 12;
            while (offset + 8 <= bytes.Length)
            {
                string id = Encoding(bytes, offset, 4);
                int length = BitConverter.ToInt32(bytes, offset + 4);
                int body = offset + 8;
                if (length < 0 || body + length > bytes.Length)
                    break;
                if (id == "fmt " && length >= 16)
                {
                    int format = BitConverter.ToInt16(bytes, body);
                    channels = BitConverter.ToInt16(bytes, body + 2);
                    sampleRate = BitConverter.ToInt32(bytes, body + 4);
                    bits = BitConverter.ToInt16(bytes, body + 14);
                    if (format != 1)
                        throw new InvalidDataException("WAV 必须是 PCM 格式。");
                }
                else if (id == "data")
                {
                    dataOffset = body;
                    dataLength = length;
                }
                offset = body + length + (length & 1);
            }
            if (channels < 1 || sampleRate < 1 || bits != 16 || dataOffset < 0)
                throw new InvalidDataException("只支持 PCM 16-bit WAV。");

            int sampleValueCount = dataLength / 2;
            float[] samples = new float[sampleValueCount];
            for (int index = 0; index < sampleValueCount; index++)
                samples[index] = BitConverter.ToInt16(bytes, dataOffset + index * 2) / 32768f;
            AudioClip clip = AudioClip.Create(Path.GetFileNameWithoutExtension(path), sampleValueCount / channels, channels, sampleRate, false);
            MethodInfo setData = AccessTools.Method(typeof(AudioClip), "SetData", new[] { typeof(float[]), typeof(int) });
            if (setData == null || !(bool)setData.Invoke(clip, new object[] { samples, 0 }))
                throw new InvalidOperationException("当前 Unity 版本无法写入 WAV 样本。");
            return clip;
        }

        private static string Encoding(byte[] bytes, int offset, int count)
        {
            return System.Text.Encoding.ASCII.GetString(bytes, offset, count);
        }

        private void StopMusic()
        {
            if (musicSource != null)
                musicSource.Stop();
            if (musicObject != null)
                UnityEngine.Object.Destroy(musicObject);
            if (musicClip != null)
                UnityEngine.Object.Destroy(musicClip);
            musicSource = null;
            musicObject = null;
            musicClip = null;
        }

        internal void QueueCustomLevel(string path)
        {
            pendingLevelPath = path;
        }

        internal void Shutdown()
        {
            Restore();
            if (overlay != null)
                UnityEngine.Object.Destroy(overlay.gameObject);
            overlay = null;
            if (gridTexture != null)
                UnityEngine.Object.Destroy(gridTexture);
            gridTexture = null;
        }

        private void RestoreEditorObjects()
        {
            foreach (GameObject item in editorCreatedObjects)
            {
                if (item != null)
                    UnityEngine.Object.Destroy(item);
            }
            editorCreatedObjects.Clear();
            localEndpoints.Clear();
            modGridNodes.Clear();
            modNodesByFloor.Clear();
            currentIsland = null;
            previousIsland = null;
            foreach (KeyValuePair<Transform, Vector3> pair in movedGemPositions)
            {
                if (pair.Key != null)
                    pair.Key.position = pair.Value;
            }
            movedGemPositions.Clear();
            selectedGridObject = null;
        }
        private void ClearPortals(bool destroy)
        {
            if (destroy)
            {
                foreach (GameObject portal in createdPortals)
                {
                    if (portal != null)
                        UnityEngine.Object.Destroy(portal);
                }
            }
            createdPortals.Clear();
            portalTargets.Clear();
        }
        private void DestroyCreatedAssets()
        {
            foreach (UnityEngine.Object asset in createdAssets)
            {
                if (asset != null)
                    UnityEngine.Object.Destroy(asset);
            }
            createdAssets.Clear();
        }

        private void SetLabel(GameObject island, string value)
        {
            RemoveLabel(island);
            if (string.IsNullOrWhiteSpace(value))
                return;
            var label = new GameObject("devmode_IslandLabel");
            label.transform.SetParent(island.transform, false);
            label.transform.localPosition = new Vector3(0f, 2.5f, -1f);
            TextMesh text = label.AddComponent<TextMesh>();
            text.text = value.Trim();
            text.anchor = TextAnchor.MiddleCenter;
            text.alignment = TextAlignment.Center;
            text.characterSize = 0.35f;
            text.fontSize = 64;
            text.color = Color.white;
        }

        private static void RemoveLabel(GameObject island)
        {
            Transform label = island.transform.Find("devmode_IslandLabel");
            if (label != null)
                UnityEngine.Object.Destroy(label.gameObject);
        }

        private IslandState FindOriginal(int type)
        {
            return originals.Find(state => state.Type == type);
        }

        private List<string> ParseWorlds(string value)
        {
            var worlds = new List<string>();
            foreach (string part in (value ?? string.Empty).Split(','))
            {
                string trimmed = part.Trim();
                if (trimmed.Length > 0 && !worlds.Contains(trimmed))
                    worlds.Add(trimmed);
            }
            return worlds;
        }

        private string ResolveAssetPath(string path)
        {
            if (string.IsNullOrWhiteSpace(path))
                return string.Empty;
            return Path.IsPathRooted(path) ? path : Path.Combine(modDirectory, path);
        }

        private void ClearSceneReferences()
        {
            originals.Clear();
            customIsland = null;
            visualSelected = null;
            visualDragging = false;
            editorActive = false;
            RestoreMapLabels();
            editorIsland = null;
            DestroyFloorTemplateMaster();
            editorCreatedObjects.Clear();
            localEndpoints.Clear();
            // v2.50.86：这里一直漏清网格节点 ⇒ 换场景后字典里还留着已销毁的地板，
            // modGridNodes.Count 永远 > 0，新场景里「任意键移动」会拿死人节点做判定。
            modGridNodes.Clear();
            modNodesByFloor.Clear();
            movedGemPositions.Clear();
            currentIsland = null;
            previousIsland = null;
            ClearPortals(false);
            sceneHandle = -1;
            editorGridOriginHandle = -1;
            StopMusic();
            DestroyCreatedAssets();
        }

        private static string DrawText(string label, string value)
        {
            GUILayout.Label(label);
            return GUILayout.TextField(value ?? string.Empty);
        }

        private static void DrawColor(Settings settings, bool custom)
        {
            float red = custom ? settings.CustomIslandR : settings.IslandR;
            float green = custom ? settings.CustomIslandG : settings.IslandG;
            float blue = custom ? settings.CustomIslandB : settings.IslandB;
            GUILayout.Label("颜色 RGB");
            red = GUILayout.HorizontalSlider(red, 0f, 1f);
            green = GUILayout.HorizontalSlider(green, 0f, 1f);
            blue = GUILayout.HorizontalSlider(blue, 0f, 1f);
            if (custom)
            {
                settings.CustomIslandR = red;
                settings.CustomIslandG = green;
                settings.CustomIslandB = blue;
            }
            else
            {
                settings.IslandR = red;
                settings.IslandG = green;
                settings.IslandB = blue;
            }
        }

        private static FieldInfo RequireField(Type type, string name)
        {
            return AccessTools.Field(type, name) ?? throw new MissingFieldException(type.FullName, name);
        }

        private void SetStatus(string value)
        {
            status = value;
            logger.Log(value);
            flashText = value;
            flashUntil = Time.realtimeSinceStartup + 2.5f;
        }

        private static string RootMessage(Exception exception)
        {
            while (exception.InnerException != null)
                exception = exception.InnerException;
            return exception.Message;
        }
    }
}