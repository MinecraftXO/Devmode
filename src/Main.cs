using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityModManagerNet;
using ModEntry = UnityModManagerNet.UnityModManager.ModEntry;
using ModSettings = UnityModManagerNet.UnityModManager.ModSettings;
using Object = UnityEngine.Object;

namespace ADOFAIMemorySwitches;

public static class Main
{
	private static Harmony harmony;

	private static RuntimeStateController runtimeState;

	private static OfficialEditorService officialEditor;

	private static IslandManager islandManager;

	private static SceneEventRecorder sceneEventRecorder;

	private static UnityExplorerUmmLoader unityExplorerLoader;

	private static UmmSceneExplorer sceneExplorer;

	private static GameTitleOverride gameTitleOverride;

	private static FrameRateOverride frameRateOverride;

	private static float lastUmmGuiRealtime;

	private static JudgementIndicatorOverlay judgementIndicator;

	private static UnconnectedOverlay unconnectedOverlay;

	// v2.50.64：UMM 面板中文字形预热（打开面板不再现场栅格化近千个汉字）。
	private static UmmFontPrewarmer fontPrewarmer;

	// v2.50.64：面板「刚打开」那几次绘制的耗时统计（写进日志，便于前后对比）。
	private static float ummOpenDrawCost;

	// v2.50.66：打开后第 1 次绘制（UMM 的窗口尺寸自动测量趟）的耗时（毫秒）。
	private static float ummOpenMeasureMs;

	private static int ummOpenDrawCount;

	private static Vector2 modPanelScroll;

	private static Vector2 devLogScroll;

	private static string devLogText = string.Empty;

	private static int devLogCacheCount = -1;

	private static string planetConvertStatus = string.Empty;

	private static string exportZipStatus = string.Empty;

	// 「从文件夹加载关卡」：上次扫描到的 Worlds 关卡夹列表（缓存，避免每帧扫盘）+ 状态文字。
	private static List<LevelAssets.FolderScan> loadFolderList;

	// v2.50.34：列表分批渲染——面板一次只画前 N 个关卡夹，底部按钮往下加载更多。
	private static int loadFolderShown = 15;

	private static string loadFolderStatus = string.Empty;

	// v2.50.36 内置官谱提取（RJ-X / XO-X 等编译进资源包的关卡 → Worlds）。
	private static string internalExportStatus = string.Empty;

	private static string conversionOriginalPath;

	// 轨道整理在后台线程跑（大谱面要十几秒，同步跑会把游戏卡住），算完回到主线程写盘 + 打开编辑器。
	private static UntangleJob pendingUntangle;

	private static int untangleGeneration;

	private static readonly List<string> devLog = new List<string>();

	private static ModEntry modEntryInstance;

	internal static Settings Settings { get; private set; }

	internal static bool Enabled { get; private set; }

	internal static bool ForceAllowDebug { get; set; }

	internal static SceneEventRecorder SceneEvents => sceneEventRecorder;

	internal static IReadOnlyList<string> DevLog => devLog;

	// v2.50.64：给 UmmFontPrewarmer 用——判断「UMM 面板是否正开着」（开着就让位，不抢帧）。
	internal static float LastUmmGuiRealtime => lastUmmGuiRealtime;

	internal static string EditorDebugText => (islandManager != null) ? islandManager.EditorDebugText : string.Empty;

	public static bool Load(ModEntry modEntry)
	{
		//IL_002e: Unknown result type (might be due to invalid IL or missing references)
		//IL_0038: Expected O, but got Unknown
		//IL_00a8: Unknown result type (might be due to invalid IL or missing references)
		//IL_00ae: Expected O, but got Unknown
		//IL_00af: Unknown result type (might be due to invalid IL or missing references)
		//IL_00b9: Expected O, but got Unknown
		//IL_00de: Unknown result type (might be due to invalid IL or missing references)
		//IL_00e4: Expected O, but got Unknown
		//IL_00e5: Unknown result type (might be due to invalid IL or missing references)
		//IL_00ef: Expected O, but got Unknown
		//IL_0100: Unknown result type (might be due to invalid IL or missing references)
		//IL_0106: Expected O, but got Unknown
		//IL_0107: Unknown result type (might be due to invalid IL or missing references)
		//IL_0111: Expected O, but got Unknown
		//IL_0122: Unknown result type (might be due to invalid IL or missing references)
		//IL_0128: Expected O, but got Unknown
		//IL_0129: Unknown result type (might be due to invalid IL or missing references)
		//IL_0133: Expected O, but got Unknown
		try
		{
			Settings = ModSettings.Load<Settings>(modEntry) ?? new Settings();
			MigrateSettings(Settings);
			GameplayOverrides.Initialize();
			GameBindings.Initialize();
			harmony = new Harmony(modEntry.Info.Id);
			PatchEveryClass(harmony, modEntry.Logger);
			HiddenWorldResourceRedirect.Install(harmony);
			MsJudgement.Apply(harmony);
			runtimeState = new RuntimeStateController(modEntry.Logger);
			officialEditor = new OfficialEditorService(modEntry.Logger);
			islandManager = new IslandManager(modEntry.Logger, modEntry.Path);
			sceneEventRecorder = new SceneEventRecorder(modEntry.Logger);
			GameObject val = new GameObject("devmode_GlobalManager");
			Object.DontDestroyOnLoad((Object)val);
			sceneExplorer = val.AddComponent<UmmSceneExplorer>();
			gameTitleOverride = new GameTitleOverride();
			frameRateOverride = new FrameRateOverride();
			// v2.50.101：把一帧拆成「脚本段 / 收尾段 / 等待段」。装不上也不影响任何既有功能。
			FramePhaseProbe.Install();
			GameObject val2 = new GameObject("devmode_JudgementIndicator");
			Object.DontDestroyOnLoad((Object)val2);
			judgementIndicator = val2.AddComponent<JudgementIndicatorOverlay>();
			GameObject val4 = new GameObject("devmode_UnconnectedOverlay");
			Object.DontDestroyOnLoad((Object)val4);
			unconnectedOverlay = val4.AddComponent<UnconnectedOverlay>();
			GameObject val5 = new GameObject("devmode_UmmFontPrewarmer");
			Object.DontDestroyOnLoad((Object)val5);
			fontPrewarmer = val5.AddComponent<UmmFontPrewarmer>();
			Enabled = true;
			modEntryInstance = modEntry;
			GameUpdateProbe.Initialize(modEntry.Path);
			modEntry.OnGUI = OnGUI;
			modEntry.OnSaveGUI = OnSaveGUI;
			modEntry.OnUpdate = OnUpdate;
			modEntry.OnToggle = OnToggle;
			modEntry.OnUnload = OnUnload;
			modEntry.Logger.Log("devmode 已加载（游戏 " + Application.version + "）。");
			return true;
		}
		catch (Exception ex)
		{
			modEntry.Logger.Error("加载失败：" + ex);
			return false;
		}
	}

	private static void OnGUI(ModEntry modEntry)
	{
		float ummGuiStartedAt = Time.realtimeSinceStartup;
		// v2.50.64：距上次绘制超过 0.5 秒 = 这次是「刚打开」，重新开始统计前几次绘制耗时。
		if (ummGuiStartedAt - lastUmmGuiRealtime > 0.5f)
		{
			ummOpenDrawCost = 0f;
			ummOpenDrawCount = 0;
		}

		lastUmmGuiRealtime = ummGuiStartedAt;
		// v2.50.100：结构只在 Layout 趟定一次（为什么必须这样，见「IMGUI 结构稳定器」注释）。
		Event guiEvent = Event.current;
		if (guiEvent != null && guiEvent.type == EventType.Layout)
		{
			ApplyPendingUiState();
			RefreshStructSnapshot();
		}
		// v2.50.75：先把皮肤备好（判 GUI.skin 有没有被 UMM 换掉；没换就只是一次引用比较）。
		UmmTheme.Ensure();
		float panelHeight = Mathf.Clamp((float)Screen.height - 260f, 240f, 620f);
		// v2.50.75：顶栏（标题 + 状态徽章）与页签画在滚动区**外面**：
		// 滚动看下面的内容时它们始终固定在面板上部。
		DrawPanelHeader();
		DrawPanelTabs();
		GUILayout.Space(4f);
		// v2.50.66：主滚动区显式关闭水平滚动条（AlwaysShowHorizontal=false）。
		// BeginScrollView 默认会为「内容是否超宽」做一次预测量；面板里最宽的是一行长 Label
		// （说明文字），它会让 UMM 的「打开时自动测量窗口尺寸」那一趟多算一次 scrollview 宽度。
		// 面板内的控件本来都按窗口宽度自动折行 / 撑满，不需要横向滚动 —— 关掉它省下这趟。
		modPanelScroll = GUILayout.BeginScrollView(modPanelScroll, false, false,
			GUILayout.Height(panelHeight));
		openScrolls++;

		// v2.50.100：面板体整个裹在 try/catch 里。任何一处控件抛异常（历史事故：后台扫完 Worlds、
		// 点开折叠卡、切页签、点开关多出一个输入框）都会跳过下面的 EndScrollView，把 GUIClip 留在
		// 栈上 ⇒ Unity 报「pushing more GUIClips than popping」⇒ 游戏本体把它当致命错误，
		// 直接弹「出问题了呢！」框把玩家拦死。现在最坏情况只是「这一帧面板画残」，下一帧照常。
		bool panelBodyDone = false;
		try
		{

		// ============ 1. 基础 ============
		// 入口开关（isDev / 自动演示 / 旧版自动播放 / 不死 / Debug / 标题 / 帧率 / 编辑器）+ 玩法设置
		// （倍速 / BPM / 球数 / 从文件夹加载关卡 / 球颜色 / 判定区间与文字）。
		// 换算 / 运镜 / 淡出淡入等三球相关开关在「5. 三球」页（v2.50.57 迁出）。
		if (panelTab == 0)
		{
		UmmTheme.BeginCard();
		if (CardGroup("basic.entry", "入口与显示", "8 项", true))
		{
			UmmTheme.BeginBody();
			Settings.EnableIsDev = UmmTheme.Switch(Settings.EnableIsDev, "开启 isDev", "模组总开关，关掉 = 原版游戏（控制台 isdev 也能切）");
			Settings.EnableAutoDemo = UmmTheme.Switch(Settings.EnableAutoDemo, "自动演示", "进关卡后自动播放，用来看谱");
			Settings.EnableOldAuto = UmmTheme.Switch(Settings.EnableOldAuto, "旧版自动播放", "用游戏原生旧版演示行为（开着会连自动演示一起生效）");
			Settings.EnableImmortal = UmmTheme.Switch(Settings.EnableImmortal, "不死模式（noFail）", "死了不算失败，继续播");
			Settings.EnableDebug = UmmTheme.Switch(Settings.EnableDebug, "开启 Debug", "显示游戏调试信息");
			Settings.EnableGameTitle = UmmTheme.Switch(Settings.EnableGameTitle, "修改右上角游戏标题", "开了才会套用下面输入框里的标题");
			// v2.50.100：输入框**永远画**，只按开关置灰。原先「开了才画」—— 点开关那一趟
			// 当场多出第 9 个控件，而分组里 Layout 只记了 8 个，Repaint 直接抛异常
			//（日志原文：Getting control 8's position in a group with only 8 controls）。
			bool titleFieldWasEnabled = GUI.enabled;
			GUI.enabled = structShowTitleField;
			Settings.GameTitleText = GUILayout.TextField(Settings.GameTitleText ?? "Alpha Build", Array.Empty<GUILayoutOption>());
			GUI.enabled = titleFieldWasEnabled;
			Settings.EnableAprilFoolJoker = UmmTheme.Switch(Settings.EnableAprilFoolJoker, "愚人节：方块", "立方体模式，仅视觉");
			Settings.EnableAprilFoolSwirl = UmmTheme.Switch(Settings.EnableAprilFoolSwirl, "愚人节：漩涡", "轨道螺旋方向反转，仅视觉");
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("basic.framerate", "帧率（解锁上限 / 诊断）", "1 项", true))
		{
			UmmTheme.BeginBody();
			// v2.50.100：这一项又回来了 —— v2.50.99 删它的理由是错的，铁证在 v2.50.98 的日志里：
			//   帧率：已接管 targetFrameRate=1000 / VSync=0（接管前 10000 / 1）
			// 上一版拿面板上那两行「1000 / 0」当成了游戏本体的默认值，其实那是本模组自己刚写进去的；
			// 括号里的 10000 / 1 才是本体原值 —— VSync=1 意味着帧率被压在显示器刷新率上
			//（60Hz 屏 = 60 封顶，掉一帧直接 30）。所以这一项是「能不能跑出几百帧」的总闸。
			Settings.EnableFrameRateOverride = UmmTheme.Switch(Settings.EnableFrameRateOverride, "解除帧率限制",
				Settings.EnableFrameRateOverride
					? "开：关掉 VSync、按 Settings.xml 的 TargetFrameRate 限帧 ⇒ 帧率只受性能限制"
					: "关：跟原版一样（VSync=1，帧率压在显示器刷新率上，60Hz 屏最多 60）");
			GUILayout.Label("现在：targetFrameRate=" + Application.targetFrameRate
				+ " / VSync=" + QualitySettings.vSyncCount
				+ "（本模组目标 " + (Settings.TargetFrameRate <= 0 ? 1000 : Settings.TargetFrameRate) + " fps"
				+ " / VSync " + (Settings.DisableVSync ? 0 : 1) + "，两个值在 Settings.xml 里改）",
				UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			UmmTheme.Divider();
			UmmTheme.SectionLabel("帧率诊断（只读）");
			if (structFrameHasData)
			{
				GUILayout.Label(structFrameLine1, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				GUILayout.Label(structFrameLine2, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				if (structSceneTable.Length > 0)
				{
					GUILayout.Label(structSceneTable, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				}
				if (structPhaseLine.Length > 0)
				{
					GUILayout.Label(structPhaseLine, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				}
			}
			else
			{
				GUILayout.Label("还在采样（约 1 秒后出数）…", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			if (GUILayout.Button("抓一份性能快照（写进日志）", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				FrameBudget.CaptureSnapshot();
			}
			if (structSnapshotText.Length > 0)
			{
				GUILayout.Label(structSnapshotText, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("basic.editor", "官谱与编辑器", "3 项", false))
		{
			UmmTheme.BeginBody();
			// v2.50.90：这一项以前没有接线（点了没反应）。现在只管「普通官谱」（1-1 … 12-X / B-X
			// 这类独立场景，以及万一跑在 scnGame 里的官谱）—— 打开后暂停菜单里会出现「关卡编辑器」，
			// 点它把当前官谱提取到关卡库再进编辑器。特殊官谱（新宇宙 / 场景烘焙）由下面那一项管。
			Settings.EnableOfficialLevelEditor = UmmTheme.Switch(Settings.EnableOfficialLevelEditor, "允许编辑普通官谱", "普通官谱（1-1 … 12-X / B-X 这类）暂停菜单里出「关卡编辑器」，点它提取到关卡库再编辑");
			Settings.EnableNeoCosmosEditor = UmmTheme.Switch(Settings.EnableNeoCosmosEditor, "开启特殊官谱编辑器", "RJ-X / MN-X / 新宇宙等场景可一键提取成关卡库正式关卡");
			// v2.50.94：从官谱场景进编辑器是「切场景」，编辑器的编辑态会抢在读盘前面定下来
			// ⇒ 自动再开一遍（用换算后打开的同一条 scnEditor.OpenLevel）。
			Settings.ReopenOfficialLevelInEditor = UmmTheme.Switch(Settings.ReopenOfficialLevelInEditor, "提取后自动再开一遍", "官谱提取进编辑器后，读完盘再自动打开一次（与换算成 3 球后打开同一个调用），编辑态才干净");
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		// v2.50.108：WorldMetadata 里的 T6 / XP / 1EX 是占位条目，没有可玩谱面。
		// 三个按钮 + 重探 + 状态行，控件数恒定；探测结果缓存，不在 OnGUI 里反复 Resources.Load。
		UmmTheme.BeginCard();
		if (		CardGroup("basic.hiddenworld", "隐藏世界入口（XP 可进入）", "3 项", false))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("XP 的谱面/音乐未随游戏发布：模组把 XP 资源请求转到皇冠岛 XO，以 XP-1 的 ID 进入（不是原版 XP 官谱）。T6 / 1EX 仍走替身谱面 1-1。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			BeginHorizontalGroup();
			for (int hiddenIndex = 0; hiddenIndex < HiddenWorldLauncher.Targets.Length; hiddenIndex++)
			{
				HiddenWorldLauncher.Target hiddenTarget = HiddenWorldLauncher.Targets[hiddenIndex];
				string hiddenLabel = hiddenTarget.World == HiddenWorldResourceRedirect.VirtualWorld
					? hiddenTarget.Id + "（" + HiddenWorldResourceRedirect.DonorWorld + " 资源）"
					: hiddenTarget.Id + (HiddenWorldLauncher.HasRealChartCached(hiddenIndex) ? "（真关）" : "（替身）");
				if (GUILayout.Button(hiddenLabel, UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
				{
					HiddenWorldLauncher.Launch(hiddenIndex);
				}
			}
			if (GUILayout.Button("重新探测", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				HiddenWorldLauncher.RefreshProbe();
				Main.LogDev("[隐藏世界入口] " + HiddenWorldLauncher.Status);
			}
			EndHorizontalGroup();
			GUILayout.Label(HiddenWorldLauncher.Status, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		// v2.50.103：官谱提取体检 + 三个复用同一份对拍数据的实用工具。
		// 控件数恒定：说明 1 行 + 体检 6 行 + 5 个按钮 + 状态 1 行；可用性用 GUI.enabled 置灰，
		// 不按条件增删控件 —— Layout / Repaint 两趟永远一致。
		UmmTheme.BeginCard();
		if (CardGroup("basic.audit", "官谱提取体检 / 实用工具", "6 行", true))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("提取完成时自动对拍「补全前」与「写盘成品」；下面六行永远在，内容变、控件数不变。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			for (int auditLine = 0; auditLine < structAuditLines.Length; auditLine++)
			{
				GUILayout.Label(structAuditLines[auditLine], UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.Divider();
			BeginHorizontalGroup();
			if (GUILayout.Button("复制体检报告", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				ExtractionAudit.Report report = ExtractionAudit.Last;
				GUIUtility.systemCopyBuffer = report != null ? report.FullText : "本会话还没跑过官谱提取体检。";
				ExtractionTools.ToolStatus = "体检报告已复制到剪贴板。";
			}
			if (GUILayout.Button("导出诊断包", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				ExtractionTools.ToolStatus = QueueDiagnosticZip();
			}
			EndHorizontalGroup();
			BeginHorizontalGroup();
			bool auditGuiEnabled = GUI.enabled;
			GUI.enabled = auditGuiEnabled && !structAssetScanRunning;
			if (GUILayout.Button("扫描素材目录", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				QueueAssetFolderScan();
			}
			GUI.enabled = auditGuiEnabled && structRecommendedFolder.Length > 0;
			if (GUILayout.Button("填入素材目录", UmmTheme.BtnPrimary, Array.Empty<GUILayoutOption>()))
			{
				Settings.ExtraAssetFolder = structRecommendedFolder;
				ExtractionTools.ToolStatus = "素材目录已填入：" + structRecommendedFolder;
			}
			GUI.enabled = auditGuiEnabled && structAuditAvailable;
			if (GUILayout.Button("修复旧副本（先备份）", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				ExtractionTools.RepairResult repair = ExtractionTools.RepairOfficialCopy(
					ExtractionAudit.Last != null ? ExtractionAudit.Last.LevelFile : null);
				ExtractionTools.ToolStatus = repair.Message;
			}
			GUI.enabled = auditGuiEnabled;
			EndHorizontalGroup();
			GUILayout.Label(structToolStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("basic.gameplay", "玩法覆盖（倍速 / BPM / 球数）", "4 项", true))
		{
			UmmTheme.BeginBody();
			Settings.EnableGameplayOverrides = UmmTheme.Switch(Settings.EnableGameplayOverrides, "自定义玩法总开关", "换算 / 运镜 / 淡出淡入等功能的总闸（那些开关在「三球」页）");
			if (Settings.EnableGameplayOverrides)
			{
				Settings.EnableSpeedOverride = UmmTheme.Switch(Settings.EnableSpeedOverride, "独立设置：倍速", "只改播放速度，不动谱面");
				if (Settings.EnableSpeedOverride)
				{
					Settings.PlaybackSpeed = UmmTheme.Slider(Settings.PlaybackSpeed, 0.25f, 3f, "倍速", Settings.PlaybackSpeed.ToString("0.00") + "x");
				}

				Settings.EnableBpmOverride = UmmTheme.Switch(Settings.EnableBpmOverride, "独立设置：BPM（绝对覆盖）", "直接指定生效 BPM；0 = 用原谱");
				if (Settings.EnableBpmOverride)
				{
					Settings.BpmOverride = UmmTheme.Slider(Settings.BpmOverride, 0f, 300f, "BPM",
						(Settings.BpmOverride <= 0f) ? "原谱" : Settings.BpmOverride.ToString("0.0"));
				}

				Settings.EnableBpmDelta = UmmTheme.Switch(Settings.EnableBpmDelta, "独立设置：BPM 相对调整", "生效 BPM = 原谱 BPM + Δ");
				if (Settings.EnableBpmDelta)
				{
					Settings.BpmDelta = UmmTheme.Slider(Settings.BpmDelta, -120f, 120f, "Δ",
						Settings.BpmDelta.ToString("0") + "（生效 " + Settings.BpmDelta.ToString("+0;-0") + "）");
					BeginHorizontalGroup();
					if (GUILayout.Button("-50", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.BpmDelta = -50f;
					if (GUILayout.Button("-25", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.BpmDelta = -25f;
					if (GUILayout.Button("0", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.BpmDelta = 0f;
					if (GUILayout.Button("+25", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.BpmDelta = 25f;
					EndHorizontalGroup();
				}

				Settings.EnableBallCount = UmmTheme.Switch(Settings.EnableBallCount, "独立设置：球数量", "只改球数，不做换算");
				if (Settings.EnableBallCount)
				{
					Settings.BallCount = (int)UmmTheme.Slider(Settings.BallCount, 2f, 8f, "球数量", Settings.BallCount.ToString());
				}
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		// v2.50.75：这一组从「自定义玩法总开关」的 if 块里搬了出来。
		// 原来它们整段嵌在 if (EnableGameplayOverrides) 内 —— 总开关一关，连「素材目录」
		// 和「从文件夹加载关卡」都跟着消失，而这两件事跟玩法覆盖没有任何关系
		// （官谱提取必须有素材目录才能把图片带走，见 v2.49.x「占位贴图 / 装饰尺寸离谱」）。
		UmmTheme.BeginCard();
		if (CardGroup("basic.load", "关卡加载与素材", "4 项", true))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("文件夹 = 谱面 + 资源目录（图片 / 音频直接用）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			Settings.LoadLevelFolderPath = GUILayout.TextField(Settings.LoadLevelFolderPath ?? string.Empty, Array.Empty<GUILayoutOption>());
			BeginHorizontalGroup();
			if (GUILayout.Button("加载该文件夹里的谱面", UmmTheme.BtnPrimary, Array.Empty<GUILayoutOption>()))
			{
				loadFolderStatus = LoadLevelFromFolder(Settings.LoadLevelFolderPath);
			}
			if (GUILayout.Button("刷新 Worlds 列表", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				loadFolderList = null;
				loadFolderStatus = string.Empty;
				loadFolderShown = 15;
			}
			if (GUILayout.Button("复制 Worlds 路径", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				string worldsRoot = WorldsRoot();
				GUIUtility.systemCopyBuffer = worldsRoot ?? string.Empty;
				loadFolderStatus = string.IsNullOrEmpty(worldsRoot) ? "拿不到「我的文档」目录。" : "已复制到剪贴板：" + worldsRoot;
			}
			EndHorizontalGroup();

			UmmTheme.SectionLabel("素材目录");
			GUILayout.Label("谱面文件夹里找不到图片 / 音乐时，按文件名来这里找（官谱必备）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			Settings.ExtraAssetFolder = GUILayout.TextField(Settings.ExtraAssetFolder ?? string.Empty, Array.Empty<GUILayoutOption>());

			UmmTheme.SectionLabel("Worlds 里的关卡夹（点一下直接加载）");
			EnsureLoadFolderList();
			if (structFolderScanning)
			{
				GUILayout.Label("正在后台扫描 Worlds……", Array.Empty<GUILayoutOption>());
			}
			if (structFolders != null)
			{
				if (structFolders.Length == 0)
				{
					GUILayout.Label("Worlds 里没有可加载的关卡夹。", Array.Empty<GUILayoutOption>());
				}

				// v2.50.34 分批渲染（用户口径「这个UMM加载选项就往下一点加载一点」）：
				// Worlds 关卡夹越攒越多（实测 32 个），一次全画成按钮面板又长又重。
				// 先画前 loadFolderShown 个，底部「往下加载更多」点一次多出 15 个。
				//
				// v2.50.66：按钮标签**预生成**。原来每帧对每个可见关卡都要现拼一次
				// 「加载 <夹名>\<文件名>（图 N / 音 M）」（含 Path.GetFileName + 3 次字符串拼接），
				// 而 UMM 面板每帧跑两趟（测量趟 + 绘制趟）⇒ 这些字符串每帧构造两遍，
				// 是打开面板与拖动滚动条时的主要 GC 来源。列表本身由后台线程一次性扫好、
				// 内容不会在打开面板期间变化，所以按 (列表实例, 已显示数) 做惰性缓存是安全的。
				EnsureLoadFolderLabels();
				int shownFolders = 0;
				int labelIndex = 0;
				foreach (LevelAssets.FolderScan folder in structFolders)
				{
					if (shownFolders >= structFolderShown)
					{
						break;
					}

					shownFolders++;
					foreach (string levelFile in folder.LevelFiles)
					{
						// 缓存表理论上与两次遍历一一对应；索引越界时退回空标签，
						// 宁可按钮少个文字也不要抛异常把整个面板打断。
						string label = (labelIndex < loadFolderLabels.Count) ? loadFolderLabels[labelIndex] : string.Empty;
						labelIndex++;
						if (GUILayout.Button(label, Array.Empty<GUILayoutOption>()))
						{
							Settings.LoadLevelFolderPath = folder.Folder;
							loadFolderStatus = LoadLevelFromFolder(folder.Folder);
						}
					}
				}

				if (structFolders.Length > structFolderShown
					&& GUILayout.Button("往下加载更多（已显示 " + structFolderShown + " / 共 "
						+ structFolders.Length + " 个关卡夹）", Array.Empty<GUILayoutOption>()))
				{
					loadFolderShown += 15;
				}
			}

			if (structLoadStatus.Length > 0)
			{
				GUILayout.Label(structLoadStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("basic.export", "提取内置官谱", "1 项", false))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("RJ-X / XO-X 等编译进游戏的关卡 → 导出到 Worlds（编辑器能开）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			if (GUILayout.Button("提取全部内置官谱到 Worlds", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				internalExportStatus = InternalLevelExporter.ExportAll(WorldsExportRoot());
				if (internalExportStatus.Contains("新写出") && !internalExportStatus.Contains("新写出 0"))
				{
					loadFolderList = null;  // 刷新关卡夹列表
				}
			}
			if (structExportStatus.Length > 0)
			{
				GUILayout.Label(structExportStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("basic.tuning", "球颜色 / 判定区间 / 判定文字", "3 项", false))
		{
			UmmTheme.BeginBody();
			Settings.EnableBallColors = UmmTheme.Switch(Settings.EnableBallColors, "独立设置：球颜色", "分别覆盖两颗球的颜色（每项 0 ~ 1）");
			if (Settings.EnableBallColors)
			{
				GUILayout.Label("第一种球颜色 RGB", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				Settings.BallOneR = GUILayout.HorizontalSlider(Settings.BallOneR, 0f, 1f, Array.Empty<GUILayoutOption>());
				Settings.BallOneG = GUILayout.HorizontalSlider(Settings.BallOneG, 0f, 1f, Array.Empty<GUILayoutOption>());
				Settings.BallOneB = GUILayout.HorizontalSlider(Settings.BallOneB, 0f, 1f, Array.Empty<GUILayoutOption>());
				GUILayout.Label("第二种球颜色 RGB", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				Settings.BallTwoR = GUILayout.HorizontalSlider(Settings.BallTwoR, 0f, 1f, Array.Empty<GUILayoutOption>());
				Settings.BallTwoG = GUILayout.HorizontalSlider(Settings.BallTwoG, 0f, 1f, Array.Empty<GUILayoutOption>());
				Settings.BallTwoB = GUILayout.HorizontalSlider(Settings.BallTwoB, 0f, 1f, Array.Empty<GUILayoutOption>());
			}

			Settings.EnableJudgmentWindow = UmmTheme.Switch(Settings.EnableJudgmentWindow, "独立设置：判定区间", "倍率越大判定越宽松；标准 = 原版");
			if (Settings.EnableJudgmentWindow)
			{
				BeginHorizontalGroup();
				if (GUILayout.Button("严判 0.6", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.JudgmentWindowScale = 0.6f;
				if (GUILayout.Button("标准 1.0", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.JudgmentWindowScale = 1f;
				if (GUILayout.Button("宽松 1.8", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.JudgmentWindowScale = 1.8f;
				if (GUILayout.Button("超宽 3.0", UmmTheme.Btn, Array.Empty<GUILayoutOption>())) Settings.JudgmentWindowScale = 3f;
				EndHorizontalGroup();
				float wScale = Settings.JudgmentWindowScale;
				Settings.JudgmentWindowScale = UmmTheme.Slider(wScale, 0.1f, 5f, "判定倍率",
					(wScale > 1.001f ? "宽判" : (wScale < 0.999f ? "严判" : "标准")) + " ×" + wScale.ToString("0.00"));
			}

			Settings.EnableJudgmentText = UmmTheme.Switch(Settings.EnableJudgmentText, "独立设置：判定文字", "留空 = 用游戏原文案");
			if (Settings.EnableJudgmentText)
			{
				GUILayout.Label("Perfect / Early / Late / Miss", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				Settings.PerfectText = GUILayout.TextField(Settings.PerfectText ?? string.Empty, Array.Empty<GUILayoutOption>());
				Settings.EarlyText = GUILayout.TextField(Settings.EarlyText ?? string.Empty, Array.Empty<GUILayoutOption>());
				Settings.LateText = GUILayout.TextField(Settings.LateText ?? string.Empty, Array.Empty<GUILayoutOption>());
				Settings.MissText = GUILayout.TextField(Settings.MissText ?? string.Empty, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		// v2.50.110：球外观（去球环 / 球大小 / 球+粒子透明度 / 拖尾透明度）。
		// 控件恒定绘制、只切 GUI.enabled —— 切场景时控件数不变，避免 IMGUI 的 GUIClip 崩溃链。
		UmmTheme.BeginCard();
		if (CardGroup("basic.ballvisual", "球外观（去球环 / 大小 / 透明度 / 贴图）", "5 项", false))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("全部默认原样；只在对应开关打开时接管游戏写入，关掉立刻还原。不改判定、不动谱面。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());

			Settings.HideBallRing = UmmTheme.Switch(Settings.HideBallRing, "去球环", "只关球环渲染；判定与选球演出照常");
			Settings.EnableBallVisualScale = UmmTheme.Switch(Settings.EnableBallVisualScale, "调整球大小", "乘在每帧球缩放上；换关/多球自动重建");
			bool prevEnabled = GUI.enabled;
			GUI.enabled = prevEnabled && Settings.EnableBallVisualScale;
			Settings.BallVisualScale = UmmTheme.Slider(Settings.BallVisualScale, 0.1f, 3f, "球大小倍率",
				"×" + Settings.BallVisualScale.ToString("0.00"));
			GUI.enabled = prevEnabled;

			Settings.EnableBallVisualAlpha = UmmTheme.Switch(Settings.EnableBallVisualAlpha, "球与粒子透明度", "球主体 / 光晕 / 表情 + 核心粒子 / 火花");
			GUI.enabled = prevEnabled && Settings.EnableBallVisualAlpha;
			Settings.BallVisualAlpha = UmmTheme.Slider(Settings.BallVisualAlpha, 0f, 1f, "球透明度",
				(BallVisualAlphaPct(Settings.BallVisualAlpha)));
			Settings.BallParticleAlpha = UmmTheme.Slider(Settings.BallParticleAlpha, 0f, 1f, "粒子透明度",
				(BallVisualAlphaPct(Settings.BallParticleAlpha)));
			GUI.enabled = prevEnabled;

			Settings.EnableTrailAlpha = UmmTheme.Switch(Settings.EnableTrailAlpha, "拖尾透明度", "只作用于球的尾迹粒子，独立于球透明度");
			GUI.enabled = prevEnabled && Settings.EnableTrailAlpha;
			Settings.TrailAlpha = UmmTheme.Slider(Settings.TrailAlpha, 0f, 1f, "拖尾透明度",
				(BallVisualAlphaPct(Settings.TrailAlpha)));
			GUI.enabled = prevEnabled;

			Settings.EnableCustomBallTexture = UmmTheme.Switch(Settings.EnableCustomBallTexture, "自定义球贴图", "PNG 替换球主体贴图；关掉显式还原游戏原贴图");
			GUI.enabled = prevEnabled && Settings.EnableCustomBallTexture;
			Settings.CustomBallTexturePath = GUILayout.TextField(Settings.CustomBallTexturePath ?? string.Empty, Array.Empty<GUILayoutOption>());
			GUILayout.Label("填绝对路径或相对模组目录；单张 PNG 自动复制成 11 帧图集，已是图集则原样用", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUI.enabled = prevEnabled;

			GUILayout.Label(PlanetVisualTweaks.LastStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();
		}   // if (panelTab == 0)

		// ============ 2. 三球 ============
		// 球数互转（换算）与换算衍生的演出 / 运镜开关集中到专页（用户口径「加一个类就是三球类，专控三球」）。
		// v2.50.75：从第 5 位提到第 2 位 —— 这是本模组最常用的功能，原来每次都要跨过整排页签去点。
		if (panelTab == 1)
		{
			if (!Settings.EnableGameplayOverrides)
			{
				UmmTheme.BeginCard();
				UmmTheme.BeginBody();
				GUILayout.Label("三球 / 换算功能受「基础」页的【自定义玩法总开关】控制，先去基础页打开它。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				UmmTheme.EndBody();
				UmmTheme.EndCard();
			}
			else
			{
			UmmTheme.BeginCard();
			if (CardGroup("tri.convert", "球数换算", "3 步", true))
			{
				UmmTheme.BeginBody();
				GUILayout.Label("当前 " + Settings.PlanetConvertFrom + " → " + Settings.PlanetConvertTo
					+ " 球；后台线程跑，完成后自动打开编辑器", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				BeginHorizontalGroup();
				for (int from = 2; from <= 4; from++)
				{
					int captured = from;
					if (GUILayout.Button(Settings.PlanetConvertFrom == captured ? "[" + captured + "]" : captured.ToString(),
						(Settings.PlanetConvertFrom == captured ? UmmTheme.BtnPrimary : UmmTheme.Btn),
						Array.Empty<GUILayoutOption>()))
					{
						Settings.PlanetConvertFrom = captured;
					}
				}

				GUILayout.Label("→", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				for (int to = 2; to <= 6; to++)
				{
					int captured = to;
					if (GUILayout.Button(Settings.PlanetConvertTo == captured ? "[" + captured + "]" : captured.ToString(),
						(Settings.PlanetConvertTo == captured ? UmmTheme.BtnPrimary : UmmTheme.Btn),
						Array.Empty<GUILayoutOption>()))
					{
						Settings.PlanetConvertTo = captured;
					}
				}

				EndHorizontalGroup();
				GUILayout.Label("区间（留空 = 整谱；如 1:100:3 = 第 1-100 格转 3 球，多段逗号分隔）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				Settings.PlanetConvertRanges = GUILayout.TextField(Settings.PlanetConvertRanges ?? string.Empty, Array.Empty<GUILayoutOption>());
				if (GUILayout.Button("把当前谱面换算成目标球数并重载", UmmTheme.BtnPrimary, Array.Empty<GUILayoutOption>()))
				{
					planetConvertStatus = ConvertPlanets(Settings.PlanetConvertFrom, Settings.PlanetConvertTo);
				}

				BeginHorizontalGroup();
				if (GUILayout.Button("恢复原始谱面", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
				{
					planetConvertStatus = DisableTripleBall();
				}

				if (GUILayout.Button("跑运镜体检", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
				{
					planetConvertStatus = AuditLiveLevel();
				}

				EndHorizontalGroup();
				GUILayout.Label("运镜体检 = 把「球会出画面」的作者运镜改成跟随玩家；不动球数 / 轨道，写回前先备份",
					UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				if (!string.IsNullOrEmpty(planetConvertStatus))
				{
					GUILayout.Label(planetConvertStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				}

				UmmTheme.EndBody();
			}
			UmmTheme.EndCard();

			UmmTheme.BeginCard();
			if (CardGroup("tri.choreo", "换算编舞（轨道与演出）", "12 项", true))
			{
				UmmTheme.BeginBody();
				Settings.EnableRegionSpeedUp = UmmTheme.Switch(Settings.EnableRegionSpeedUp,
					"密区倍频·保拍（A/B 交替，×" + Settings.RegionSpeedMultiplier.ToString("0.##") + "）",
					"密区段 BPM×倍率 + 轨道重铺，节奏逐格不变；A 段原样、B 段加速交替");
				Settings.EnableTrackDensityAnim = UmmTheme.Switch(Settings.EnableTrackDensityAnim, "轨道淡出淡入",
					"球到前 4 格出现（短段走直接显示）、走过按密度消失；聚拢只给真重合的格");
				int denseAppearSel = Settings.TrackDensityDenseAppear == "Assemble_Far"
					? 1 : (Settings.TrackDensityDenseAppear == "Fade" ? 2 : 0);
				int denseAppearNew = UmmTheme.Segmented("密集处出现方式（重叠格）",
					new string[] { "聚拢（近）", "聚拢（远）", "淡入" }, denseAppearSel);
				if (denseAppearNew != denseAppearSel)
				{
					Settings.TrackDensityDenseAppear = denseAppearNew == 1 ? "Assemble_Far"
						: (denseAppearNew == 2 ? "Fade" : "Assemble");
				}
				Settings.TrackAppearHideAhead = UmmTheme.Switch(Settings.TrackAppearHideAhead, "聚拢前先藏起来",
					"未到出现时刻的格子（含聚拢档）全谱不可见，球到前几格才聚回来并淡入；关掉则散开即可见（远处轨道提前露脸）");
				Settings.TrackDensityShortSegDirectShow = UmmTheme.Switch(Settings.TrackDensityShortSegDirectShow,
					"短段直接显示（≤ " + Settings.TrackAnimShortSegTiles.ToString("0.#") + " 格）",
					"连续轨道不足 " + Settings.TrackAnimShortSegTiles.ToString("0.#") + " 格的段不做出现动画，"
					+ "球踩到前约 " + Settings.TrackAnimDirectShowTiles.ToString("0.#") + " 格才瞬间亮起；长段仍走淡入 / 聚拢");
				Settings.TrackDensityFadeOutByDensity = UmmTheme.Switch(Settings.TrackDensityFadeOutByDensity,
					"淡出按密度（越密越快）",
					"消失时长按段内密度插值 " + Settings.TrackAnimTilesMin.ToString("0.##") + " ~ "
					+ Settings.TrackAnimTilesMax.ToString("0.#") + " 格；关掉则统一走过 "
					+ Settings.TrackAnimBehindTiles.ToString("0.#") + " 格消失");
				Settings.TrackDensityLongSegAheadBySpeed = UmmTheme.Switch(Settings.TrackDensityLongSegAheadBySpeed,
					"长段按速度提前（" + Settings.TrackAnimLongSegAheadMin.ToString("0.#") + "~"
					+ Settings.TrackAnimLongSegAheadMax.ToString("0.#") + " 拍）",
					"长段的出现提前量按该段生效 BPM 取：慢 " + Settings.TrackAnimLongSegAheadMin.ToString("0.#")
					+ " 拍、快 " + Settings.TrackAnimLongSegAheadMax.ToString("0.#")
					+ " 拍（越快越多拍）；关掉则固定 " + Settings.TrackAnimAheadTiles.ToString("0.#") + " 格");
				Settings.StackCameraEnabled = UmmTheme.Switch(Settings.StackCameraEnabled, "堆叠运镜",
					"轨道叠起来上下穿行时，镜头用玩家视角上 / 下移 1 格跟随（作者运镜在场让位）");
				Settings.EnableOcclusionRelocate = UmmTheme.Switch(Settings.EnableOcclusionRelocate, "遮挡搬格",
					"叠在一起的格子平时停到旁边空地，球到前搬回原位落球");
				Settings.SnowflakeDetectEnabled = UmmTheme.Switch(Settings.SnowflakeDetectEnabled, "雪花检测",
					"轨道拼成规律图形的段算雪花，模组不插手它的演出");
				Settings.EnableHideLargeFaintDecos = UmmTheme.Switch(Settings.EnableHideLargeFaintDecos, "隐藏大面积淡装饰",
					"写 visible=false，编辑器里可手动恢复");
				Settings.EnableFlashSoften = UmmTheme.Switch(Settings.EnableFlashSoften, "白闪降档",
					"亮色全屏 Flash 峰值压到 " + Settings.FlashOpacityMax.ToString("0.#") + "%，只压不删");
				Settings.EnableSplitSpeedRotation = UmmTheme.Switch(Settings.EnableSplitSpeedRotation, "速度 / 旋转分格",
					"同一格上的速度与轨道旋转拆到相邻空格，节奏（时刻）不变");
				UmmTheme.EndBody();
			}
			UmmTheme.EndCard();

			UmmTheme.BeginCard();
			if (CardGroup("tri.camera", "镜头", "4 项", true))
			{
				UmmTheme.BeginBody();
				Settings.CameraRespectAuthor = UmmTheme.Switch(Settings.CameraRespectAuthor, "保留作者运镜",
					"作者运镜一个不替换，只补满它没管的空档（体检固定随换算跑）");
				Settings.EnableCameraTrackMoveFollow = UmmTheme.Switch(Settings.EnableCameraTrackMoveFollow, "方块移动镜头跟随",
					"方块计时移动时镜头整体平移，作者构图不删；平移以球不出画面为上限");
				Settings.EnableCameraEdgeGuard = UmmTheme.Switch(Settings.EnableCameraEdgeGuard, "贴边平滑推回",
					"球快碰画面边缘时每帧小位移推回去，不抢作者运镜");
				Settings.EnableCameraKeepInView = UmmTheme.Switch(Settings.EnableCameraKeepInView, "球出画面拉回镜头",
					"兜底手段：球完全跑出画面才拉回");
				UmmTheme.EndBody();
			}
			UmmTheme.EndCard();
			}
		}   // if (panelTab == 1)

		// ============ 3. 其他 ============
		// 可访问性 & 练习、毫秒判定（手机版）、特殊官谱 / 新宇宙基础谱面编辑器、导出、岛屿管理器。
		if (panelTab == 2)
		{
		UmmTheme.BeginCard();
		if (CardGroup("misc.access", "可访问性 & 练习", "15 项", true))
		{
			UmmTheme.BeginBody();
			bool accessibility = UmmTheme.Switch(Settings.EnableAccessibility, "开启可访问性 & 练习总开关", "下面的选项全部归它管");
			if (accessibility && !Settings.EnableAccessibility)
			{
				Settings.EnableAccessibility = true;
			}
			else if (!accessibility && Settings.EnableAccessibility)
			{
				Settings.EnableAccessibility = false;
				SaveSettings();
			}

			if (Settings.EnableAccessibility)
			{
				Settings.EnableBackgroundDim = UmmTheme.Switch(Settings.EnableBackgroundDim, "游玩时背景变暗 / 隐藏", "重开关卡生效");
				Settings.HitsoundVolume = (int)UmmTheme.Slider(Settings.HitsoundVolume, 0f, 150f, "Hitsound 音量", Settings.HitsoundVolume.ToString());
				Settings.EnableColorblindPalette = UmmTheme.Switch(Settings.EnableColorblindPalette, "色弱友好：球轨配色覆盖", "重开关卡生效");
				if (Settings.EnableColorblindPalette)
				{
					GUILayout.Label("主轨色 RGB", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					Settings.ColorblindTrackR = GUILayout.HorizontalSlider(Settings.ColorblindTrackR, 0f, 1f, Array.Empty<GUILayoutOption>());
					Settings.ColorblindTrackG = GUILayout.HorizontalSlider(Settings.ColorblindTrackG, 0f, 1f, Array.Empty<GUILayoutOption>());
					Settings.ColorblindTrackB = GUILayout.HorizontalSlider(Settings.ColorblindTrackB, 0f, 1f, Array.Empty<GUILayoutOption>());
					GUILayout.Label("副轨色 RGB", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					Settings.ColorblindSecondaryR = GUILayout.HorizontalSlider(Settings.ColorblindSecondaryR, 0f, 1f, Array.Empty<GUILayoutOption>());
					Settings.ColorblindSecondaryG = GUILayout.HorizontalSlider(Settings.ColorblindSecondaryG, 0f, 1f, Array.Empty<GUILayoutOption>());
					Settings.ColorblindSecondaryB = GUILayout.HorizontalSlider(Settings.ColorblindSecondaryB, 0f, 1f, Array.Empty<GUILayoutOption>());
				}

				Settings.EnableColorblindShapes = UmmTheme.Switch(Settings.EnableColorblindShapes, "色弱：形状双编码", "普通瓦片按方向显示 □ / ○");
				Settings.EnableReducedMotion = UmmTheme.Switch(Settings.EnableReducedMotion, "减弱动态 / 屏幕震动", "拦截 Screenshake");
				Settings.EnableHudHide = UmmTheme.Switch(Settings.EnableHudHide, "隐藏 HUD", "RDC.noHud，重开关卡生效");
				Settings.EnablePerKeyHitsound = UmmTheme.Switch(Settings.EnablePerKeyHitsound, "逐判定键独立 hitsound", "按瓦片方向分左右手，重开关卡生效");
				if (Settings.EnablePerKeyHitsound)
				{
					BeginHorizontalGroup();
					GUILayout.Label("左手 HitSound 序号", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					if (int.TryParse(GUILayout.TextField(Settings.LeftHandHitsound.ToString(), Array.Empty<GUILayoutOption>()), out int leftHs)) Settings.LeftHandHitsound = leftHs;
					GUILayout.Label("右手 HitSound 序号", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					if (int.TryParse(GUILayout.TextField(Settings.RightHandHitsound.ToString(), Array.Empty<GUILayoutOption>()), out int rightHs)) Settings.RightHandHitsound = rightHs;
					EndHorizontalGroup();
					GUILayout.Label("（0=Hat 1=Kick 2=Shaker 3=Sizzle 4=Chuck 6=Hammer 12=ReverbClack）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
				}

				Settings.EnableKeyRemap = UmmTheme.Switch(Settings.EnableKeyRemap, "完整按键重映射（仅键盘）", "手柄 / 鼠标不受影响");
				if (Settings.EnableKeyRemap)
				{
					GUILayout.Label("左手键（逗号分隔 KeyCode 名称，例：Q,W,E,R,T）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					Settings.RemapLeftKeys = GUILayout.TextField(Settings.RemapLeftKeys ?? string.Empty, Array.Empty<GUILayoutOption>());
					GUILayout.Label("右手键（例：A,S,D,F,G）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					Settings.RemapRightKeys = GUILayout.TextField(Settings.RemapRightKeys ?? string.Empty, Array.Empty<GUILayoutOption>());
					GUILayout.Label("确认键", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					Settings.RemapConfirmKeys = GUILayout.TextField(Settings.RemapConfirmKeys ?? string.Empty, Array.Empty<GUILayoutOption>());
				}

				Settings.EnableSegmentLoop = UmmTheme.Switch(Settings.EnableSegmentLoop, "段落循环练习", "到达终点自动跳回起点");
				if (Settings.EnableSegmentLoop)
				{
					BeginHorizontalGroup();
					GUILayout.Label("起点楼层", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					if (int.TryParse(GUILayout.TextField(Settings.LoopStartFloor.ToString(), Array.Empty<GUILayoutOption>()), out int loopStart)) Settings.LoopStartFloor = loopStart;
					GUILayout.Label("终点楼层", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					if (int.TryParse(GUILayout.TextField(Settings.LoopEndFloor.ToString(), Array.Empty<GUILayoutOption>()), out int loopEnd)) Settings.LoopEndFloor = loopEnd;
					EndHorizontalGroup();
				}

				Settings.EnableLatencyCalibration = UmmTheme.Switch(Settings.EnableLatencyCalibration, "延迟校准：写入输入 / 视觉偏移", "填进游戏的 offset，不用手改 Settings.xml");
				if (Settings.EnableLatencyCalibration)
				{
					Settings.CalibrationInputOffsetMs = (int)UmmTheme.Slider(Settings.CalibrationInputOffsetMs, -300f, 300f, "输入延迟", Settings.CalibrationInputOffsetMs + " ms");
					Settings.CalibrationVisualOffsetMs = (int)UmmTheme.Slider(Settings.CalibrationVisualOffsetMs, -300f, 300f, "视觉延迟", Settings.CalibrationVisualOffsetMs + " ms");
					if (GUILayout.Button("打开延迟自动校准向导（节拍器 + 敲击采样）", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
					{
						UnconnectedOverlay overlay = UnconnectedOverlay.Instance;
						if (overlay != null)
						{
							overlay.ToggleCalibration();
						}
					}
				}

				Settings.EnableTrailAdjust = UmmTheme.Switch(Settings.EnableTrailAdjust, "行星拖尾长度", "实时缩放 startLifetime / startSize");
				if (Settings.EnableTrailAdjust)
				{
					Settings.TrailScale = UmmTheme.Slider(Settings.TrailScale, 0.25f, 4f, "拖尾倍率", Settings.TrailScale.ToString("0.00") + "x");
				}

				Settings.EnableLevelNotes = UmmTheme.Switch(Settings.EnableLevelNotes, "谱面内笔记图层", "游玩时显示在楼层上方");
				if (Settings.EnableLevelNotes)
				{
					GUILayout.Label("每行一条：楼层|文字（例：12|注意三连）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
					Settings.LevelNotesData = GUILayout.TextArea(Settings.LevelNotesData ?? string.Empty, GUILayout.Height(70f));
				}
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("misc.ms", "毫秒判定（手机版）", "2 项", true))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("Ctrl+Shift+M 循环切换模式；Ctrl+Shift+H 开关左上角状态文字", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			BeginHorizontalGroup();
			for (int ms = 0; ms < MsJudgement.ModeOptions.Length; ms++)
			{
				int capturedMs = ms;
				bool activeMs = Settings.MsJudgeMode == capturedMs;
				if (GUILayout.Toggle(activeMs, MsJudgement.ModeOptions[capturedMs],
					activeMs ? UmmTheme.TabOn : UmmTheme.TabOff, Array.Empty<GUILayoutOption>()) && !activeMs)
				{
					Settings.MsJudgeMode = capturedMs;
					SaveSettings();
				}
			}
			EndHorizontalGroup();
			Settings.ShowMsJudgeIndicator = UmmTheme.Switch(Settings.ShowMsJudgeIndicator, "显示左上角毫秒判定状态文字", "关掉就只剩模式本身生效");
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("misc.editor", "官谱编辑器", "3 项", true))
		{
			UmmTheme.BeginBody();
			// v2.50.90：两类开关任一开着就允许点 —— 点下去还会按场景类型再判一次
			// （OfficialEditorService.OpenCurrentSceneOfficialLevel 里调 IsCurrentSceneOfficialCopyCandidate）。
			GUI.enabled = Enabled && (Settings.EnableNeoCosmosEditor || Settings.EnableOfficialLevelEditor);
			if (GUILayout.Button("把当前官谱提取成关卡库关卡并打开编辑", UmmTheme.BtnPrimary, Array.Empty<GUILayoutOption>()))
			{
				OpenCurrentSceneOfficialLevel();
			}
			GUI.enabled = Enabled && OfficialEditorService.IsCurrentSceneOfficialCopyCandidate();
			if (GUILayout.Button("导出当前特殊官谱照片 / 贴图资源", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				officialEditor.ExportCurrentSceneResources();
			}
			GUI.enabled = Enabled;
			if (GUILayout.Button("原场景预览（保留兔子 / 蜗牛 / 特效）", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				officialEditor.RestoreOfficialLevel();
			}
			GUI.enabled = true;
			if (!string.IsNullOrEmpty(officialEditor.Status))
			{
				GUILayout.Label(officialEditor.Status, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("misc.export", "导出", "2 项", true))
		{
			UmmTheme.BeginBody();
			if (GUILayout.Button("导出当前官谱偏移与事件", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				exportZipStatus = ExportCurrentLevelData();
			}
			if (GUILayout.Button("导出当前铺面为 zip（关卡 + 音乐 + 图片，弹窗选保存位置）", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				exportZipStatus = ExportLevelZip();
			}
			if (!string.IsNullOrEmpty(exportZipStatus))
			{
				GUILayout.Label(exportZipStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.SectionLabel("岛屿管理器");
		islandManager.OnGUI(Settings);
		GUILayout.Space(6f);
		}   // if (panelTab == 2)

		// ============ 5. 设置 ============
		// 保存 / 生效值一览 / 面板与 Settings.xml 的说明。（页签顺序由 DrawPanelTabs 决定，与代码顺序无关。）
		if (panelTab == 4)
		{
		UmmTheme.BeginCard();
		UmmTheme.BeginBody();
		if (GUILayout.Button("保存设置到 Settings.xml", UmmTheme.BtnPrimary, Array.Empty<GUILayoutOption>()))
		{
			SaveSettings();
		}
		UmmTheme.EndBody();
		UmmTheme.EndCard();
		DrawSettingsTab();
		}   // if (panelTab == 4)

		// ============ 4. 控制台 ============
		// 日志输出（下拉到底部看最新）+ 自己敲指令（指令表见 RunConsoleCommand 的 help）。
		if (panelTab == 3)
		{
		UmmTheme.BeginCard();
		UmmTheme.BeginBody();
		UmmTheme.SectionLabel("调试输出（控制台镜像）");
		string editorDebug = EditorDebugText;
		if (!string.IsNullOrEmpty(editorDebug))
		{
			GUILayout.Label(editorDebug, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
		}
		devLogScroll = GUILayout.BeginScrollView(devLogScroll, false, false, GUILayout.Height(150f));
		openScrolls++;
		IReadOnlyList<string> log = DevLog;
		if (devLogCacheCount != log.Count)
		{
			StringBuilder builder = new StringBuilder(256);
			int start = (log.Count > 80) ? (log.Count - 80) : 0;
			for (int i = start; i < log.Count; i++)
			{
				if (builder.Length > 0)
				{
					builder.Append('\n');
				}
				builder.Append(log[i]);
			}
			devLogText = builder.ToString();
			devLogCacheCount = log.Count;
		}
		GUILayout.Label(devLogText, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
		EndScrollTracked();
		UmmTheme.EndBody();
		UmmTheme.EndCard();
		DrawConsoleInput();
		}   // if (panelTab == 3)
		panelBodyDone = true;
		}
		catch (Exception panelException)
		{
			LogPatchFailure("UMM 面板 OnGUI", panelException);
		}
		finally
		{
			if (!panelBodyDone)
			{
				CloseOrphanGroups();
			}
			while (openScrolls > 0)
			{
				openScrolls--;
				try
				{
					GUILayout.EndScrollView();
				}
				catch (Exception)
				{
					break;
				}
			}
		}

		// v2.50.66：打开面板后的前 4 次绘制计时（约两帧：Layout + Repaint），并把
		// 「测量趟」与「常规绘制趟」分开记 —— 直接测出卡顿到底出在哪一段。
		//
		// 背景（反编译 UnityModManager.dll 坐实）：UMM 的窗口类 PopupWindow.Render 里，
		//   Recalculating => mRecalculateFrame == Time.frameCount
		// 打开面板时 Opened=true 会 Reset() 把 mRecalculateFrame 设成当前帧，于是**打开那一帧**
		// 走的是「无尺寸 GUILayout.Window」分支 —— Unity 必须把整个面板内容完整布局一遍，
		// 才能反推出窗口该多大（mWidth/mHeight）。这就是「打开卡一下」的确切来源，
		// 它的耗时正比于面板内容量（当前基础页 82 个控件）。
		// 之后每帧走固定尺寸分支，只是常规绘制。
		// 所以这里记两条：meas = 打开后第 1 次绘制（含测量趟），draw = 后续 3 次（常规）。
		if (ummOpenDrawCount < 4)
		{
			float costMs = (Time.realtimeSinceStartup - ummGuiStartedAt) * 1000f;
			if (ummOpenDrawCount == 0)
			{
				ummOpenMeasureMs = costMs;
			}
			else
			{
				ummOpenDrawCost += costMs;
			}
			ummOpenDrawCount++;
			if (ummOpenDrawCount == 4)
			{
				LogDev("UMM 面板打开耗时：测量趟 " + ummOpenMeasureMs.ToString("0.0")
					+ " ms ｜ 后续 3 次绘制合计 " + ummOpenDrawCost.ToString("0.0") + " ms"
					+ "（测量趟 = 打开那一帧的窗口尺寸自动测量，正比于当前页控件数）");
			}
		}
	}

	// ===== 面板五页签（v2.50.75 重排）=====
	// 「三球」提到第 2 位 —— 它是这个模组最常用的功能，原来排在最后（5），每次都要跨过整排页签去点。
	// 其余顺序不变。当前页只存在内存里、不写进 Settings.xml，所以每次开面板都回到「基础」。
	//
	// 分组的折叠状态同样只活在内存里（cardExpanded）。这样「用户调过的 Settings.xml」与
	// 「他上次把哪组收起来了」互不干扰 —— 面板的临时状态不该污染模组配置。
	private static int panelTab;

	private static readonly string[] PanelTabs = { "基础", "三球", "其他", "控制台", "设置" };

	private static readonly Dictionary<string, bool> cardExpanded = new Dictionary<string, bool>();

	/// <summary>
	/// 顶栏：模组名 + 一行状态徽章（版本 / 当前球数换算 / 玩法总开关）。
	/// 徽章是自绘的一行（UmmTheme.ChipRow），从右往左排，不额外开布局组。
	/// </summary>
	private static void DrawPanelHeader()
	{
		BeginHorizontalGroup();
		GUILayout.Label("devmode", UmmTheme.GroupTitle, Array.Empty<GUILayoutOption>());
		GUILayout.Label("适配游戏 3.3.1 ｜ 本面板 = Ctrl+F12", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
		EndHorizontalGroup();

		string version = ((modEntryInstance != null) && (modEntryInstance.Info != null))
			? modEntryInstance.Info.Version
			: "?";
		bool gameplay = Settings.EnableGameplayOverrides;
		UmmTheme.ChipRow(
			new string[]
			{
				"v" + version,
				"三球 " + Settings.PlanetConvertFrom + " → " + Settings.PlanetConvertTo,
				gameplay ? "玩法覆盖 开" : "玩法覆盖 关"
			},
			new bool[] { false, false, gameplay });
	}

	/// <summary>
	/// 一个可折叠分组（卡片）。标题条整条可点；展开状态记在 cardExpanded 里（本次会话内记住）。
	/// defaultExpanded = false 的组默认收起 —— 这是「面板打开更快」的主要来源：
	/// UMM 打开那一帧的窗口尺寸自动测量耗时正比于当前可见控件数（v2.50.66 已坐实）。
	/// </summary>
	// ==================== v2.50.100：IMGUI 结构稳定器 ====================
	//
	// Unity 的 GUILayout 有一条硬规矩：同一帧里 Layout 趟与 Repaint 趟画出的控件个数必须一致。
	// 一旦某个控件是「点了才出现 / 后台扫完才出现」，Repaint 就会抛
	//     ArgumentException: Getting control N's position in a group with only N controls
	// 而这个异常会跳过 GUILayout.EndScrollView，把 GUIClip 栈里那一层留在栈上，于是 Unity 再报
	//     GUI Error: You are pushing more GUIClips than you are popping.
	// 后者被游戏本体的错误钩子接住 ⇒ 玩家被拦在「出问题了呢！」框上
	//（v2.50.99 实测：开着面板约一分钟后弹出，堆栈指向本面板的 Main.OnGUI）。
	//
	// 两道防线：
	//   ① 结构快照：所有「会变的结构依据」只在 Layout 趟采样一次，Repaint / 各事件趟沿用同一份；
	//      页签切换与卡片折叠只登记意图（pending*），下一帧 Layout 趟才真正换；
	//   ② 兜底：面板体裹 try/catch，真抛了也把分组与 GUIClip 收干净 —— 最坏只是这一帧画残。
	private static int openScrolls;
	private static int pendingPanelTab = -1;
	private static readonly Dictionary<string, bool> pendingCardExpanded = new Dictionary<string, bool>();

	private static bool structShowTitleField;
	private static bool structFrameHasData;
	private static string structFrameLine1 = "";
	private static string structFrameLine2 = "";
	private static string structSceneTable = "";
	private static string structSnapshotText = "";
	private static string structPhaseLine = "";
	private static bool structFolderScanning;
	private static LevelAssets.FolderScan[] structFolders;
	private static List<LevelAssets.FolderScan> structFoldersSource;
	private static int structFolderShown;
	private static string structLoadStatus = "";
	private static string structExportStatus = "";
	// v2.50.103：体检卡的**全部结构依据**都在这里。行数固定 6、按钮固定 5，
	// 可变内容只走快照 —— 绝不「点了才出现控件」（v2.50.100 的 IMGUI 崩溃链）。
	private static readonly string[] structAuditLines = new string[ExtractionAudit.LineCount];
	private static readonly string[] auditIdleLines = ExtractionAudit.IdleLines();
	private static bool structAuditAvailable;
	private static string structRecommendedFolder = "";
	private static string structAssetScanApplied = "";
	private static bool structAssetScanRunning;
	private static string structToolStatus = "";

	private static void ApplyPendingUiState()
	{
		if (pendingPanelTab >= 0)
		{
			if (pendingPanelTab != panelTab)
			{
				panelTab = pendingPanelTab;
				// 切页签时把主滚动区归位到顶部：新页签行数可能更少，沿用旧偏移会画到视口外。
				modPanelScroll = Vector2.zero;
			}
			pendingPanelTab = -1;
		}

		if (pendingCardExpanded.Count > 0)
		{
			foreach (KeyValuePair<string, bool> pair in pendingCardExpanded)
			{
				cardExpanded[pair.Key] = pair.Value;
			}
			pendingCardExpanded.Clear();
		}
	}

	private static void RefreshStructSnapshot()
	{
		structShowTitleField = Settings.EnableGameTitle;
		structFrameHasData = FrameBudget.HasData;
		structFrameLine1 = FrameBudget.DisplayLine ?? "";
		structFrameLine2 = FrameBudget.VerdictLine ?? "";
		structSceneTable = FrameBudget.SceneTableLine ?? "";
		structSnapshotText = FrameBudget.LastSnapshot ?? "";
		structPhaseLine = FrameBudget.PhaseLine ?? "";
		structFolderScanning = loadFolderScanning;
		structFolderShown = loadFolderShown;
		structLoadStatus = loadFolderStatus ?? "";
		structExportStatus = internalExportStatus ?? "";
		// v2.50.103：推荐目录由后台线程写、这里在主线程把结论回填进报告全文（避免跨线程改数组）。
		string recommended = ExtractionTools.RecommendedFolder ?? "";
		if (structAuditAvailable && !string.Equals(structAssetScanApplied, recommended, StringComparison.Ordinal))
		{
			structAssetScanApplied = recommended;
			if (recommended.Length > 0) ExtractionAudit.SetRecommendedFolder(recommended);
		}
		ExtractionAudit.Report audit = ExtractionAudit.Last;
		structAuditAvailable = audit != null;
		string[] lines = audit != null ? audit.Lines : auditIdleLines;
		for (int i = 0; i < structAuditLines.Length; i++)
		{
			structAuditLines[i] = (i < lines.Length ? lines[i] : "") ?? "";
		}
		structRecommendedFolder = recommended;
		structAssetScanRunning = ExtractionTools.AssetScanRunning;
		structToolStatus = ExtractionTools.ToolStatus ?? "";
		if (!ReferenceEquals(structFoldersSource, loadFolderList))
		{
			structFoldersSource = loadFolderList;
			structFolders = (loadFolderList != null) ? loadFolderList.ToArray() : null;
		}
	}

	private static void EndScrollTracked()
	{
		if (openScrolls > 0)
		{
			openScrolls--;
		}
		GUILayout.EndScrollView();
	}

	private static void BeginHorizontalGroup()
	{
		GUILayout.BeginHorizontal(Array.Empty<GUILayoutOption>());
		UmmTheme.OpenGroupCount++;
	}

	private static void EndHorizontalGroup()
	{
		if (UmmTheme.OpenGroupCount > 0)
		{
			UmmTheme.OpenGroupCount--;
		}
		GUILayout.EndHorizontal();
	}

	private static void CloseOrphanGroups()
	{
		// 兜底：按我们自己记的层数把没关的分组收回去（Unity 的 EndVertical 就是「弹出栈顶分组」）。
		int guard = 0;
		while (UmmTheme.OpenGroupCount > 0 && guard++ < 64)
		{
			UmmTheme.OpenGroupCount--;
			try
			{
				GUILayout.EndVertical();
			}
			catch (Exception)
			{
				UmmTheme.OpenGroupCount = 0;
				break;
			}
		}
	}

	private static string BallVisualAlphaPct(float alpha)
	{
		return (int)Math.Round(alpha * 100f) + "%";
	}

	private static bool CardGroup(string key, string title, string countText, bool defaultExpanded)
	{
		bool expanded;
		if (!cardExpanded.TryGetValue(key, out expanded))
		{
			expanded = defaultExpanded;
		}

		bool wanted = UmmTheme.GroupHeader(title, countText, expanded);
		if (wanted != expanded)
		{
			// v2.50.100：折叠 / 展开也延迟到下一帧的 Layout 趟再换 —— 否则点开的那一趟里
			// 整块内容凭空多出来，Repaint 立刻抛控件数不匹配。
			pendingCardExpanded[key] = wanted;
		}

		return expanded;
	}

	private static void DrawPanelTabs()
	{
		BeginHorizontalGroup();
		for (int i = 0; i < PanelTabs.Length; i++)
		{
			int captured = i;
			bool active = panelTab == captured;
			if (GUILayout.Toggle(active, PanelTabs[captured], active ? UmmTheme.TabOn : UmmTheme.TabOff,
				Array.Empty<GUILayoutOption>()) != active)
			{
				// v2.50.100：只登记意图，不当场切。当场切页签会让这一趟画出的控件数跟 Layout 趟
				// 差一大截，正是「Getting control N's position in a group with only N controls」的成因。
				pendingPanelTab = captured;
			}

			if (i < PanelTabs.Length - 1)
			{
				GUILayout.Space(3f);
			}
		}

		EndHorizontalGroup();
	}

	private static string OnOff(bool value) => value ? "开" : "关";

	// ===== 5. 设置页 =====
	private static void DrawSettingsTab()
	{
		UmmTheme.BeginCard();
		if (CardGroup("set.values", "文件与当前生效值", "5 项", true))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("设置文件：Settings.xml（就在模组目录里；点上面的按钮写盘）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUILayout.Label("面板只放开关；细调参数（运镜判据、拉回镜头余量、区间与重复事件策略等）在 Settings.xml 里", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			UmmTheme.SectionLabel("当前生效值");
			GUILayout.Label("玩法总开关 " + OnOff(Settings.EnableGameplayOverrides)
				+ "｜倍速 " + (Settings.EnableSpeedOverride ? Settings.PlaybackSpeed.ToString("0.00") + "x" : "关")
				+ "｜BPM 覆盖 " + (Settings.EnableBpmOverride ? Settings.BpmOverride.ToString("0.0") : "关")
				+ "｜BPM Δ " + (Settings.EnableBpmDelta ? Settings.BpmDelta.ToString("+0;-0") : "关")
				+ "｜球数量 " + (Settings.EnableBallCount ? Settings.BallCount.ToString() : "关"), UmmTheme.RowTitle, Array.Empty<GUILayoutOption>());
			GUILayout.Label("球数互转 " + Settings.PlanetConvertFrom + " → " + Settings.PlanetConvertTo
				+ "｜区间 " + (string.IsNullOrEmpty(Settings.PlanetConvertRanges) ? "（整谱）" : Settings.PlanetConvertRanges)
				+ "｜运镜体检判据 " + Settings.CameraAuditMargin.ToString("0.##")
				+ "｜体检提前 " + CameraAudit.LeadBeats + " 拍"
				+ "｜拉回镜头 " + OnOff(Settings.EnableCameraKeepInView), UmmTheme.RowTitle, Array.Empty<GUILayoutOption>());
			GUILayout.Label("可访问性总开关 " + OnOff(Settings.EnableAccessibility)
				+ "｜毫秒判定 " + MsJudgement.ModeOptions[Mathf.Clamp(Settings.MsJudgeMode, 0, MsJudgement.ModeOptions.Length - 1)],
				UmmTheme.RowTitle, Array.Empty<GUILayoutOption>());
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("set.help", "面板说明", "5 项", true))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("基础：进游戏前 / 游玩中最常改的开关与玩法参数。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUILayout.Label("三球：球数换算 + 换算衍生的演出与镜头（最常用，排在第 2 位）。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUILayout.Label("其他：可访问性、逐键 hitsound、按键重映射、段落循环、毫秒判定、官谱编辑器、导出、岛屿管理器。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUILayout.Label("控制台：看日志、自己敲指令（敲 help 列出全部指令）。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUILayout.Label("设置：保存、当前生效值一览、文件位置。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			GUILayout.Label("每个分组标题条都可以点一下收起 —— 收起状态只记在本次会话里，不写进 Settings.xml。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("sys.updateprobe", "游戏更新探针", "2 项", false))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("记录关键文件哈希基线，更新游戏后一点就知道动了哪些文件；只读，不改游戏。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			BeginHorizontalGroup();
			if (GUILayout.Button("记录基线", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				GameUpdateProbe.LastStatus = GameUpdateProbe.Capture();
			}
			if (GUILayout.Button("检查更新", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				GameUpdateProbe.LastStatus = GameUpdateProbe.Check();
			}
			EndHorizontalGroup();
			GUILayout.Label(GameUpdateProbe.LastStatus, UmmTheme.RowTitle, Array.Empty<GUILayoutOption>());
			for (int u = 0; u < GameUpdateProbe.LastLines.Length; u++)
			{
				GUILayout.Label(GameUpdateProbe.LastLines[u] ?? string.Empty, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();

		UmmTheme.BeginCard();
		if (CardGroup("sys.ffxcoverage", "事件识别覆盖率", "2 项", false))
		{
			UmmTheme.BeginBody();
			GUILayout.Label("按当前场景扫一遍 ffx 演出组件：未映射优先列出；只读，不改谱面。", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			BeginHorizontalGroup();
			if (GUILayout.Button("扫描当前场景", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				FfxCoverage.Scan();
			}
			if (GUILayout.Button("写日志", UmmTheme.Btn, Array.Empty<GUILayoutOption>()))
			{
				FfxCoverage.LogSummary();
			}
			EndHorizontalGroup();
			GUILayout.Label(FfxCoverage.LastStatus, UmmTheme.RowTitle, Array.Empty<GUILayoutOption>());
			for (int f = 0; f < FfxCoverage.LastRows.Length; f++)
			{
				GUILayout.Label(FfxCoverage.LastRows[f] ?? string.Empty, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
			UmmTheme.EndBody();
		}
		UmmTheme.EndCard();
	}

	// ===== 4. 控制台页：指令输入 =====
	private static string consoleInput = string.Empty;
	private static string consoleStatus = string.Empty;
	private static readonly List<string> consoleHistory = new List<string>();

	private static void DrawConsoleInput()
	{
		UmmTheme.BeginCard();
		UmmTheme.BeginBody();
		UmmTheme.SectionLabel("指令");
		GUILayout.Label("敲完按回车、或点「执行」；敲 help 列出全部指令", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
		BeginHorizontalGroup();
		consoleInput = GUILayout.TextField(consoleInput ?? string.Empty, Array.Empty<GUILayoutOption>());
		bool submitted = GUILayout.Button("执行", UmmTheme.BtnPrimary, Array.Empty<GUILayoutOption>());
		EndHorizontalGroup();

		// IMGUI 的 TextField 不会自己上报回车，要自己看事件；主键盘与数字键盘的回车都收。
		Event current = Event.current;
		if (current != null && current.type == EventType.KeyDown
			&& (current.keyCode == KeyCode.Return || current.keyCode == KeyCode.KeypadEnter))
		{
			submitted = true;
			current.Use();
		}

		if (submitted)
		{
			consoleStatus = RunConsoleCommand(consoleInput);
			consoleInput = string.Empty;
			devLogCacheCount = -1;   // 让日志区重新渲染（指令本身也会写进日志）
		}

		if (!string.IsNullOrEmpty(consoleStatus))
		{
			GUILayout.Label(consoleStatus, UmmTheme.Hint, Array.Empty<GUILayoutOption>());
		}

		if (consoleHistory.Count > 0)
		{
			GUILayout.Space(4f);
			GUILayout.Label("最近指令（新 → 旧）", UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			for (int i = consoleHistory.Count - 1, shown = 0; i >= 0 && shown < 8; i--, shown++)
			{
				GUILayout.Label("> " + consoleHistory[i], UmmTheme.Hint, Array.Empty<GUILayoutOption>());
			}
		}
		UmmTheme.EndBody();
		UmmTheme.EndCard();
	}

	private static string ConsoleHelpText()
	{
		return "可用指令：\n"
			+ "  help / ?                      列出全部指令\n"
			+ "  cls / clear                   清空日志\n"
			+ "  status                        打印当前关键状态\n"
			+ "  convert <源球> <目标球>        换算当前谱面（省参数 = 用面板里的当前值），如 convert 2 3\n"
			+ "  restore                       恢复原始谱面\n"
			+ "  audit                         对当前关卡单独跑运镜体检\n"
			+ "  load <文件夹路径>              从文件夹加载关卡\n"
			+ "  worlds                        打印 Worlds 关卡库路径\n"
			+ "  speed <0.25~3>                倍速（自动打开对应开关）\n"
			+ "  bpm <0~300>                   BPM 绝对覆盖（0 = 跟随原谱）\n"
			+ "  bpmdelta <-120~120>           BPM 相对调整\n"
			+ "  balls <2~8>                   球数量\n"
			+ "  isdev|auto|oldauto|immortal|debug|overrides <on|off>   单项开关\n"
			+ "  export / exportzip            导出当前官谱偏移与事件 / 导出关卡 zip\n"
			+ "  save                          保存设置到 Settings.xml";
	}

	private static string ConsoleStatusText()
	{
		return "状态：玩法总开关 " + OnOff(Settings.EnableGameplayOverrides)
			+ "｜倍速 " + (Settings.EnableSpeedOverride ? Settings.PlaybackSpeed.ToString("0.00") + "x" : "关")
			+ "｜BPM 覆盖 " + (Settings.EnableBpmOverride ? Settings.BpmOverride.ToString("0.0") : "关")
			+ "｜BPM Δ " + (Settings.EnableBpmDelta ? Settings.BpmDelta.ToString("+0;-0") : "关")
			+ "｜球数量 " + Settings.BallCount
			+ "｜换算 " + Settings.PlanetConvertFrom + " → " + Settings.PlanetConvertTo;
	}

	private static bool ParseOnOff(string text, out bool value)
	{
		value = false;
		if (string.IsNullOrEmpty(text))
		{
			return false;
		}

		string t = text.Trim().ToLowerInvariant();
		if (t == "on" || t == "1" || t == "true" || t == "开")
		{
			value = true;
			return true;
		}

		if (t == "off" || t == "0" || t == "false" || t == "关")
		{
			value = false;
			return true;
		}

		return false;
	}

	private static string RunConsoleCommand(string raw)
	{
		string line = (raw ?? string.Empty).Trim();
		if (line.Length == 0)
		{
			return "（没输入内容）";
		}

		if (consoleHistory.Count == 0 || consoleHistory[consoleHistory.Count - 1] != line)
		{
			consoleHistory.Add(line);
			if (consoleHistory.Count > 40)
			{
				consoleHistory.RemoveAt(0);
			}
		}

		LogDev("[控制台] " + line);

		string[] parts = line.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
		string cmd = parts[0].ToLowerInvariant();
		string a1 = parts.Length > 1 ? parts[1] : null;
		string a2 = parts.Length > 2 ? parts[2] : null;

		try
		{
			switch (cmd)
			{
				case "help":
				case "?":
					return ConsoleHelpText();

				case "cls":
				case "clear":
					devLog.Clear();
					devLogCacheCount = -1;
					return "已清空日志。";

				case "status":
					return ConsoleStatusText();

				case "convert":
				{
					int from = Settings.PlanetConvertFrom;
					int to = Settings.PlanetConvertTo;
					if (a1 != null && !int.TryParse(a1, out from))
					{
						return "源球数不是整数：" + a1;
					}

					if (a2 != null && !int.TryParse(a2, out to))
					{
						return "目标球数不是整数：" + a2;
					}

					if (from < 2 || from > 8 || to < 2 || to > 8)
					{
						return "球数范围是 2..8。";
					}

					Settings.PlanetConvertFrom = from;
					Settings.PlanetConvertTo = to;
					return ConvertPlanets(from, to);
				}

				case "restore":
					return DisableTripleBall();

				case "audit":
					return AuditLiveLevel();

				case "load":
				{
					string path = line.Substring(parts[0].Length).Trim();
					return path.Length == 0 ? "用法：load <关卡文件夹路径>" : LoadLevelFromFolder(path);
				}

				case "worlds":
					return "Worlds 关卡库：" + (WorldsRoot() ?? "（拿不到「我的文档」目录）");

				case "speed":
				{
					if (a1 == null || !float.TryParse(a1, out float speed) || speed < 0.25f || speed > 3f)
					{
						return "用法：speed <0.25~3>";
					}

					Settings.PlaybackSpeed = speed;
					Settings.EnableSpeedOverride = true;
					Settings.EnableGameplayOverrides = true;
					return "倍速 = " + speed.ToString("0.00") + "x（已顺带打开总开关与倍速开关）。";
				}

				case "bpm":
				{
					if (a1 == null || !float.TryParse(a1, out float bpm) || bpm < 0f || bpm > 300f)
					{
						return "用法：bpm <0~300>（0 = 跟随原谱）";
					}

					Settings.BpmOverride = bpm;
					Settings.EnableBpmOverride = true;
					Settings.EnableGameplayOverrides = true;
					return "BPM 覆盖 = " + (bpm <= 0f ? "关闭（跟随原谱）" : bpm.ToString("0.0")) + "。";
				}

				case "bpmdelta":
				{
					if (a1 == null || !float.TryParse(a1, out float delta) || delta < -120f || delta > 120f)
					{
						return "用法：bpmdelta <-120~120>";
					}

					Settings.BpmDelta = delta;
					Settings.EnableBpmDelta = true;
					Settings.EnableGameplayOverrides = true;
					return "BPM Δ = " + delta.ToString("+0;-0") + "。";
				}

				case "balls":
				{
					if (a1 == null || !int.TryParse(a1, out int balls) || balls < 2 || balls > 8)
					{
						return "用法：balls <2~8>";
					}

					Settings.BallCount = balls;
					Settings.EnableBallCount = true;
					Settings.EnableGameplayOverrides = true;
					return "球数量 = " + balls + "。";
				}

				case "isdev":
				case "auto":
				case "oldauto":
				case "immortal":
				case "debug":
				case "overrides":
				{
					if (!ParseOnOff(a1, out bool on))
					{
						return "用法：" + cmd + " <on|off>";
					}

					switch (cmd)
					{
						case "isdev": Settings.EnableIsDev = on; break;
						case "auto": Settings.EnableAutoDemo = on; break;
						case "oldauto":
							Settings.EnableOldAuto = on;
							Settings.EnableAutoDemo = on;
							break;
						case "immortal": Settings.EnableImmortal = on; break;
						case "debug": Settings.EnableDebug = on; break;
						default: Settings.EnableGameplayOverrides = on; break;
					}

					return cmd + " = " + OnOff(on) + "。";
				}

				case "export":
					return ExportCurrentLevelData();

				case "exportzip":
					return ExportLevelZip();

				case "save":
					SaveSettings();
					return "已保存设置到 Settings.xml。";

				default:
					return "未知指令「" + cmd + "」；敲 help 看全部。";
			}
		}
		catch (Exception ex)
		{
			string reason = GameBindings.DescribeException(ex);
			LogDev("指令执行失败：" + reason);
			return "指令执行失败：" + reason;
		}
	}

	// v2.50.90：分档已经落在 IsCurrentSceneOfficialCopyCandidate 里（普通官谱看 EnableOfficialLevelEditor、
	// 特殊官谱看 EnableNeoCosmosEditor）。这里不能再叠一项 EnableNeoCosmosEditor —— 否则用户只开
	// 「允许编辑普通官谱」时，暂停菜单里那个「关卡编辑器」按钮会被永久挡住（正是这个开关以前没反应的一半原因）。
	internal static bool ShouldOverrideSceneOfficialEditorButton()
	{
		return Enabled && OfficialEditorService.IsCurrentSceneOfficialCopyCandidate();
	}

	internal static bool OpenCurrentSceneOfficialLevel()
	{
		return officialEditor.OpenCurrentSceneOfficialLevel();
	}

	// v2.50.87：岛屿编辑器是否开着。给常驻 overlay 当「让位」判据用 ——
	// 判定提示和编辑器左面板都锚在左上角，不互斥就是一团糊字。
	internal static bool IslandEditorActive
	{
		get { return islandManager != null && islandManager.IsEditorActive; }
	}

	internal static bool TryHandleIslandPortal(object instance)
	{
		return Enabled && Settings.EnableIslandManager && islandManager.TryHandlePortal(instance);
	}

	internal static bool TryHandleIslandFloorLanding(object planet, object floor)
	{
		return Enabled && Settings.EnableIslandManager && islandManager.TryHandleFloorLanding(planet, floor);
	}

	internal static bool TryMoveOnEditedIslandGrid(object levelSelect, bool horizontal, int direction)
	{
		return Enabled && Settings.EnableIslandManager && islandManager.TryMoveOnEditedGrid(levelSelect, horizontal, direction);
	}

	internal static void ProcessIslandGridInput(object levelSelect)
	{
		if (Enabled && Settings.EnableIslandManager)
		{
			islandManager.ProcessIndependentGridInput(levelSelect);
		}
	}

	private static void OnSaveGUI(ModEntry modEntry)
	{
		((ModSettings)Settings).Save(modEntry);
	}

	private static void OnUpdate(ModEntry modEntry, float deltaTime)
	{
		// v2.50.96：本模组每帧耗时从这里开始计时（Stopwatch，两次取时间戳，开销在纳秒级）。
		// 放在 TickUntangleJob 之前 —— 那一段也算本模组的开销，不能漏。
		FrameBudget.BeginModTick();
		TickUntangleJob();
		//IL_00d7: Unknown result type (might be due to invalid IL or missing references)
		//IL_00e2: Expected O, but got Unknown
		//IL_00f5: Unknown result type (might be due to invalid IL or missing references)
		//IL_0100: Expected O, but got Unknown
		//IL_0113: Unknown result type (might be due to invalid IL or missing references)
		//IL_011e: Expected O, but got Unknown
		//IL_0131: Unknown result type (might be due to invalid IL or missing references)
		//IL_013c: Expected O, but got Unknown
		if (Enabled)
		{
			MsJudgement.UpdateHotkey(modEntry);
			runtimeState.Update(Settings);
			officialEditor.TrackCurrentOfficialScene();
			GameplayOverrides.Update(Settings, modEntry.Logger);
			// 岛屿管理器每帧都在跑（场景切换、热键、方块清点）。它抛一次就会把本方法后面
			// 全部逻辑（淡入守护 / 自愈守卫 / 编辑器补开 / 帧率采样）一起带走，所以单独兜住。
			try
			{
				islandManager.Update(Settings);
			}
			catch (Exception islandException)
			{
				LogPatchFailure("IslandManager.Update", islandException);
			}
			unityExplorerLoader?.Update();
			sceneExplorer?.Tick();
			gameTitleOverride?.Update(Settings);
			// v2.50.100：接管回来了（v2.50.99 删它的理由被日志推翻，见 FrameRateOverride.cs 头注）。
			// 包一层 try：它每帧都跑，抛一次就会把后面的「自愈守卫 / 编辑器补开 / 帧率采样」一起带走。
			try
			{
				frameRateOverride?.Update(Settings);
			}
			catch (Exception frameRateException)
			{
				LogPatchFailure("FrameRateOverride.Update", frameRateException);
			}
			QualityOfLifeOverrides.ApplyAll(Settings);
			PracticeAndVisualTweaks.ApplyAll(Settings);
			// v2.50.110：把玩家视觉倍率同步给补丁（补丁在游戏写入的当帧 Postfix 上乘，不累积）。
			PlanetVisualTweaks.Configure(Settings);
			UnconnectedFeatures.ApplyAll(Settings);
			GameInputBlocker.SetBlocked(Time.realtimeSinceStartup - lastUmmGuiRealtime < 0.35f || ((Object)sceneExplorer != (Object)null && sceneExplorer.Visible) || ((Object)unconnectedOverlay != (Object)null && unconnectedOverlay.IsOpen));
			// v2.50.79：聚拢（Assemble）档的「未出现前必须不可见」每帧守护 —— 只看守护表里
			// 还没 triggered 的那批格子，谁把它点亮就压回 0。表为空时每秒只花一次 Count 判断。
			TrackAppearOpacity.Tick();
			// v2.50.91：官谱开局停在「预备」的自愈守卫（Start→Countdown 只由音乐排程回调驱动，
			// timeScale 残留 0 时那个协程会死在 Time.deltaTime==0 的等待循环里）。
			StartupGuard.Tick();
			// v2.50.94：官谱提取进编辑器后，等首次读完盘再用 scnEditor.OpenLevel 补开一遍
			//（从官谱场景进编辑器时，编辑器的 SwitchToEditMode 会抢在读盘前面定编辑态）。
			EditorReopenAfterExtract.Tick();
		}

		// v2.50.96：结算本帧本模组耗时并把这一帧的帧时间推进滑窗。
		// 放在 if (Enabled) 之外 —— 模组关掉时也继续采样，才能对比「开/关」的差别。
		FrameBudget.EndModTick();
	}

	private static bool OnToggle(ModEntry modEntry, bool value)
	{
		Enabled = value;
		if (value)
		{
			runtimeState.Update(Settings);
			GameplayOverrides.Update(Settings, modEntry.Logger);
			officialEditor.TrackCurrentOfficialScene();
		}
		else
		{
			runtimeState.RestoreAll();
			GameplayOverrides.RestoreAll();
			QualityOfLifeOverrides.RestoreAll();
			PracticeAndVisualTweaks.RestoreAll();
			PlanetVisualTweaks.Reset();
			UnconnectedFeatures.RestoreAll();
			gameTitleOverride?.Restore();
			frameRateOverride?.Restore();
			GameInputBlocker.Restore();
			islandManager.Restore();
		}
		return true;
	}

	internal static void SaveSettings()
	{
		if (modEntryInstance != null)
		{
			((ModSettings)Settings).Save(modEntryInstance);
		}
	}

	internal static void DrawIslandManagerGui()
	{
		islandManager?.OnGUI(Settings);
	}

	// v2.50.89：逐类应用补丁。Harmony 的 PatchAll 遇到第一个不匹配的目标就整体抛异常 ⇒
	// 换游戏版本时一次只能看到一条报错，且整个模组判为加载失败。
	// 这里按补丁类分别 try：失败的记一行日志、继续下一个，模组仍可加载（缺的只是那一项功能）。
	private static void PatchEveryClass(Harmony harmony, ModEntry.ModLogger logger)
	{
		Type[] types;
		try
		{
			types = typeof(Main).Assembly.GetTypes();
		}
		catch (ReflectionTypeLoadException ex)
		{
			types = ex.Types;
		}
		int applied = 0;
		int failed = 0;
		foreach (Type type in types)
		{
			if (type == null || type.GetCustomAttributes(typeof(HarmonyPatch), true).Length == 0)
			{
				continue;
			}
			try
			{
				harmony.CreateClassProcessor(type).Patch();
				applied++;
			}
			catch (Exception ex)
			{
				failed++;
				logger.Error("补丁类 " + type.Name + " 应用失败（该功能停用）：" + ex);
			}
		}
		logger.Log("补丁：" + applied + " 个补丁类已应用" + (failed > 0 ? "，" + failed + " 个失败" : "") + "。");
	}

	internal static void LogDev(string line)
	{
		devLog.Add(line);
		if (devLog.Count > 400)
		{
			devLog.RemoveAt(0);
		}
		ModEntry val = modEntryInstance;
		if (val != null)
		{
			val.Logger.Log(line);
		}
	}

	// v2.50.103：诊断包要带走内存里最近的开发日志（Player.log 未必把 UMM 每一行都落盘）。
	internal static string[] RecentDevLog()
	{
		lock (devLog)
		{
			return devLog.ToArray();
		}
	}

	// v2.50.103：面板按钮的两个落点。都只在点击时跑，失败只回一行文字、不往 OnGUI 外抛。
	private static string QueueDiagnosticZip()
	{
		try
		{
			string exportsDir = Path.Combine(modEntryInstance.Path, "exports");
			string gameRoot = Directory.GetParent(Application.dataPath).FullName;
			string version = (modEntryInstance != null && modEntryInstance.Info != null)
				? modEntryInstance.Info.Version : "?";
			string levelFile = (ExtractionAudit.Last != null && !string.IsNullOrEmpty(ExtractionAudit.Last.LevelFile))
				? ExtractionAudit.Last.LevelFile : GameBindings.GetLiveLevelPath();
			string frameLines = (FrameBudget.DisplayLine ?? "") + "\n" + (FrameBudget.VerdictLine ?? "")
				+ "\n" + (FrameBudget.SceneTableLine ?? "") + "\n" + (FrameBudget.PhaseLine ?? "");
			string resourceLine;
			try { resourceLine = LevelAssets.Describe(levelFile, ExtraAssetFolder()); }
			catch (Exception ex) { resourceLine = "资源体检失败：" + ex.Message; }
			return ExtractionTools.BuildDiagnosticZip(exportsDir, Application.persistentDataPath,
				gameRoot, version, levelFile, ExtraAssetFolder(), frameLines, resourceLine);
		}
		catch (Exception ex)
		{
			return "生成诊断包失败：" + ex.Message;
		}
	}

	private static void QueueAssetFolderScan()
	{
		try
		{
			string levelFile = (ExtractionAudit.Last != null && !string.IsNullOrEmpty(ExtractionAudit.Last.LevelFile))
				? ExtractionAudit.Last.LevelFile : GameBindings.GetLiveLevelPath();
			string json = "";
			if (!string.IsNullOrEmpty(levelFile) && File.Exists(levelFile))
			{
				json = File.ReadAllText(levelFile);
			}
			string gameRoot = Directory.GetParent(Application.dataPath).FullName;
			ExtractionTools.QueueAssetScan(json, levelFile, ExtraAssetFolder(), WorldsRoot(),
				gameRoot, Application.persistentDataPath);
		}
		catch (Exception ex)
		{
			ExtractionTools.ToolStatus = "扫描启动失败：" + ex.Message;
		}
	}

	// v2.50.97：补丁里出异常一律「记一条 + 放行原逻辑」。
	// 以前这些前置补丁没有兜底，抛一次就把游戏的宿主方法整个跳过 —— 外观上是「游戏 UI 少一块」，
	// 而且日志里只有一行 Harmony 异常，很难和模组功能对上号。
	// 同一个补丁 30 秒内只详细记一次，其余只累计次数，避免每帧刷屏。
	private static readonly Dictionary<string, float> patchFailureLoggedAt = new Dictionary<string, float>();
	private static readonly Dictionary<string, int> patchFailureCount = new Dictionary<string, int>();

	internal static void LogPatchFailure(string patch, Exception exception)
	{
		try
		{
			int count;
			patchFailureCount.TryGetValue(patch, out count);
			patchFailureCount[patch] = count + 1;

			float last;
			if (patchFailureLoggedAt.TryGetValue(patch, out last)
				&& Time.realtimeSinceStartup - last < 30f)
			{
				return;
			}

			patchFailureLoggedAt[patch] = Time.realtimeSinceStartup;
			LogDev("[补丁] " + patch + " 处理失败（累计 " + (count + 1) + " 次），本次已放行原逻辑："
				+ exception.GetType().Name + ": " + exception.Message);
		}
		catch (Exception)
		{
		}
	}

	// 暂停菜单按钮条诊断（见 Patches.PauseMenuDiagnosticPatch）。只在打开暂停菜单时打一行。
	internal static void LogPauseMenuCensus(string pauseButtons, string currentButtons)
	{
		LogDev("[诊断] 暂停菜单已打开：底部按钮条点亮 " + pauseButtons + "，currentButtons 点亮 " + currentButtons);
	}

	// 浮点「正好等于旧默认值」判定（Settings.xml 反序列化有精度误差，用容差）。
	private static bool Near(float value, float reference)
	{
		return Math.Abs(value - reference) < 0.05f;
	}

internal static string ConvertPlanets(int fromPlanets, int toPlanets)
	{
		if (modEntryInstance == null)
		{			return "模组尚未完成加载，无法转换。";
		}
		try
		{
			CancelUntangleJob();
			object liveLevelData = GameBindings.GetLiveLevelData();
			if (liveLevelData == null)
			{
				return "当前不在 scnGame 或无法读取关卡数据，无法转换。";
			}
			string originalJson = GameBindings.EncodeLevelData(liveLevelData);
			if (originalJson == null)
			{
				return "无法编码原始关卡数据，无法转换。";
			}
			// v2.50.97：先把「源谱面是不是旧格式」记下来。旧格式（pathData + legacySpriteTiles）
			// 的成品必须照样写回 pathData，否则整关方块会从旧版贴图变成新版贴图
			//（用户口径：「场景转换器跟旧版格式关卡不兼容，导致路径轨道被存进新版 adofai 文件格式」）。
			bool sourceLegacy = GameBindings.IsLegacyPathLevel(liveLevelData);
			string originalPath = SaveConversionFile(originalJson, "original");
			System.Collections.Generic.List<float> anglesBefore = GameBindings.GetAngleData(liveLevelData);
			int tileCountBefore = anglesBefore == null ? -1 : anglesBefore.Count;
			string rangeNote;
			System.Collections.Generic.List<PlanetRange.Range> ranges = PlanetRange.Parse(
				Settings.PlanetConvertRanges, toPlanets, out rangeNote);
            PlanetConverter.Result result = PlanetConverter.Convert(liveLevelData, fromPlanets, toPlanets,
                Settings.PlanetConvertSnapToLattice, Settings.PlanetConvertPreserveRepeats, ranges, Settings.CameraAdaptLayout);
			if (!result.Ok)
			{
				LogDev("球数互转失败：" + result.Message);
				return "球数互转失败：" + result.Message;
			}
			GameBindings.ForceNewFormatAngleData(liveLevelData);
			System.Collections.Generic.List<float> anglesAfter = GameBindings.GetAngleData(liveLevelData);
			int tileCountAfter = anglesAfter == null ? -1 : anglesAfter.Count;
			string countNote = tileCountBefore == tileCountAfter
				? ("格数 " + tileCountBefore + " 未变")
				: ("格数 " + tileCountBefore + " → " + tileCountAfter + "，不一致！请检查原始副本");
			// 轨道整理要用的「带事件的格子」必须在生成跟球运镜之前采集 —— 运镜是模组自己加的事件，
			// 不算谱面本身的演出事件，不该让视角事件把整理目标挤满。
			bool[] eventFloors = toPlanets == 3 ? CollectEventFloors(liveLevelData, tileCountAfter) : null;

			// 轨道密度高 → 插入「轨道出现 / 消失」事件（AnimateTrack，Fade 淡入淡出）：
			// 只在前面的「密区」进 / 出各插一个事件，让糊在一起的轨道逐格显现、走过即消失，其余区段原样。
			// 必须放在 CollectEventFloors 之后：这两个是模组自己加的演出事件，不该算进「原谱带事件的格子」。
			string densityNote = "";
			if (toPlanets == 3)
			{
				// v2.50.9 雪花段检测（用户口径「有规律的图形 + 节奏差不多一样 = 雪花」）：
				// 雪花段里的轨道重叠是作者的规律图形演出，淡出 / 堆叠运镜都不进。
				List<SnowflakeDetector.Range> snowflakes = SnowflakeDetector.Find(liveLevelData,
					new SnowflakeDetector.Options { Enabled = Settings.SnowflakeDetectEnabled });
				string snowflakeNote = "";
				if (snowflakes != null && snowflakes.Count > 0)
				{
					int snowTiles = 0;
					List<string> parts = new List<string>();
					foreach (SnowflakeDetector.Range range in snowflakes)
					{
						snowTiles += range.End - range.Start + 1;
						parts.Add(range.Start + "~" + range.End);
						if (parts.Count >= 4)
						{
							break;
						}
					}

					snowflakeNote = " 雪花检测：命中 " + snowflakes.Count + " 段（共 " + snowTiles + " 格，如格 "
						+ string.Join("、", parts.ToArray()) + (snowflakes.Count > 4 ? "…" : "")
						+ "）——规律图形 + 节奏均匀，模组在这些段不插手。";
				}

				// v2.50.17：淡出时长改按「格」配置（用户口径「这种淡出要 4~7 格」），按换算倍率折算成拍
				// —— 换算成品里 1 格 = rate 拍（2→3 球 rate = 2/3，4~7 格 ≈ 2.7~4.7 拍）。
				double convRate = (double)fromPlanets / toPlanets;
				TrackDensityAnimator.Options densityOptions = new TrackDensityAnimator.Options
				{
					Enabled = Settings.EnableTrackDensityAnim,
					Radius = Settings.TrackAnimRadius,
					OverlapRadius = Settings.TrackAnimOverlapRadius,
					MinCrowd = Settings.TrackAnimMinCrowd,
					MinRun = Settings.TrackAnimMinRun,
					BeatsMin = (float)(Settings.TrackAnimTilesMin * convRate),
					BeatsMax = (float)(Settings.TrackAnimTilesMax * convRate),
					AppearAnimation = Settings.TrackAnimAppear,
					OthersAppearAnimation = Settings.TrackAnimOthersAppear,
					DisappearAnimation = Settings.TrackAnimDisappear,
					ChunkTiles = Math.Max(4, Settings.TrackAnimChunkTiles),
					StackCamera = Settings.StackCameraEnabled,
					StackMinTracks = Settings.StackCameraMinTracks,
					StackCameraTiles = Settings.StackCameraTiles,
					StackMinTravelTiles = Settings.StackCameraMinTravelTiles,
					// v2.50.23 角度密度检测（用户口径「>=50 的密度就要淡出淡入，淡出 0.5~3 格」）。
					AngleDensity = Settings.TrackAnimAngleDensity,
					AngleWindow = Math.Max(4, Settings.TrackAnimAngleWindow),
					AngleDensityCap = Settings.TrackAnimAngleDensityMax,
					// v2.50.72：阈值随换算倍率缩放 + 真重合直接判密（见 Options 里的长注释）。
					RateScaleAngleDensity = Settings.TrackDensityRateScaleAngleDensity,
					OverlapCountsAsDense = Settings.TrackDensityOverlapCountsAsDense,
					// v2.50.73：聚合（聚拢）只在真重合时用（用户口径「有淡出的话就不必要聚拢了，
					// 如果重叠才聚拢」）—— 不重叠的密格段改用淡入淡出。
					AssembleOnlyWhenOverlap = Settings.TrackDensityAssembleOnlyWhenOverlap,
					// v2.50.76：密集处（真重合的密格）出现动画可选 —— 聚拢·近 / 聚拢·远 / 淡入。
					DenseAppearAnimation = Settings.TrackDensityDenseAppear,
					// v2.50.78：全谱统一「朝前 4 格出现 / 走过 2 格消失」（用户口径「不要一下子显示
					// 那么多，哪怕是聚拢也不行」）—— 按换算倍率折成拍（成品里 1 格 = rate 拍）。
					AheadBeats = (float)(Settings.TrackAnimAheadTiles * convRate),
					BehindBeats = (float)(Settings.TrackAnimBehindTiles * convRate),
					// v2.50.80：短段（段长 ≤ 15 格）直接显示 + 淡出时长按密度（用户口径「在短距离
					// （15格以内）里的轨道可以直接显示，不用动画，但是要看密度怎么样，密度高淡出就快」）。
					ShortSegDirectShow = Settings.TrackDensityShortSegDirectShow,
					ShortSegTiles = Math.Max(1, (int)Math.Round(Settings.TrackAnimShortSegTiles)),
					DirectShowBeats = (float)(Settings.TrackAnimDirectShowTiles * convRate),
					FadeOutByDensity = Settings.TrackDensityFadeOutByDensity,
					// v2.50.81：长段的出现提前量改按「段首生效 BPM」取（越快越多拍）——
					// 用户口径「显示要 5 拍到 10 拍，主要是要看速度」；v2.50.82 → 10~20、v2.50.84 → 16~32。
					// 短段仍走直接显示（v2.50.84 起 1 → 3 格）。
					LongSegAheadBySpeed = Settings.TrackDensityLongSegAheadBySpeed,
					LongAheadBeatsMin = Settings.TrackAnimLongSegAheadMin,
					LongAheadBeatsMax = Settings.TrackAnimLongSegAheadMax,
					ConvRate = convRate,
				};
				// v2.50.18 密区规整化；v2.50.20 起倍频路径升级为「倍频保拍重铺」（BeatLockRetile）：
				// 必须跑在密度淡出**之前** —— 重铺后的轨道不再是密区，淡出 / 堆叠运镜在新几何上
				// 自然不再命中；圆弧重铺没接住的块走倍频保拍（点击时刻与音乐逐格一致）。
				RegionRegularizer.Options regOptions = new RegionRegularizer.Options
				{
					Enabled = Settings.EnableRegionRegularize,
					MaxTurnDeg = Settings.RegionRegularizeMaxTurn,
					SpeedUp = Settings.EnableRegionSpeedUp,
					SpeedMultiplier = Settings.RegionSpeedMultiplier,
					ConvRate = convRate,
				};
				// v2.50.72：判密口径的两项修复（阈值随倍率缩放 / 真重合判密）只作用于**淡出编舞**。
				// 密区规整化会重铺几何（动作者轨形），沿用旧口径传一份副本 —— 不扩大几何重写的范围。
				TrackDensityAnimator.Options regularizeDensityOptions = densityOptions.Clone();
				regularizeDensityOptions.RateScaleAngleDensity = false;
				regularizeDensityOptions.OverlapCountsAsDense = false;
				RegionRegularizer.Result regularize = RegionRegularizer.Run(liveLevelData, regularizeDensityOptions, regOptions,
					snowflakes);
				string regularizeNote = regularize.Ok ? regularize.Message : "密区规整化失败：" + regularize.Message;
				TrackDensityAnimator.Result density = TrackDensityAnimator.Run(liveLevelData, densityOptions, snowflakes);
				// v2.50.25 遮挡搬格（用户配方）：跨段叠在一起的格子 → PositionTrack(justThisTile) 停到
				// 周围空地 + 前第 N 格 MoveTrack(范围=该格, 反向偏移) 球到前搬回原位。
				// 必须跑在淡出编舞之后（两套 MoveTrack 通道独立：预隐藏管 opacity、搬格管 positionOffset），
				// 且要看到淡出编舞写入后的完整事件表做作者让位判定。
				string relocNote = "";
				if (Settings.EnableOcclusionRelocate)
				{
					OcclusionRelocator.Options relocOptions = new OcclusionRelocator.Options
					{
						Enabled = true,
						OverlapRadius = Settings.TrackAnimOverlapRadius,
						MinSeparation = Settings.RelocateMinSeparation,
						LeadTiles = Settings.RelocateLeadTiles,
						ParkDistance = Settings.RelocateParkDistance,
						MaxTiles = Settings.RelocateMaxTiles,
					};
					OcclusionRelocator.Result reloc = OcclusionRelocator.Run(liveLevelData, relocOptions, snowflakes);
					relocNote = reloc.Ok ? (" " + reloc.Message) : (" 遮挡搬格未执行：" + reloc.Message);
				}

				if (density.Ok)
				{
					densityNote = regularizeNote + " " + snowflakeNote + " " + density.Message + relocNote;
				}
				else
				{
					densityNote = regularizeNote + " " + snowflakeNote + " 轨道出现/消失事件未插入：" + density.Message + relocNote;
				}
			}

			// 大面积 + 高透明度的装饰 → visible=false（用户要求「有些装饰如果大面积的并且透明度很高的话
			// 那可以考虑隐藏」）。作用对象是谱面**顶层的 decorations 数组** —— 不是 actions：
			// 官谱自带那批装饰换算时是原样带过来的（实测 CI-X 官谱自己就有 175 个装饰、换算产物一个不少），
			// 所以规则必须落在这里，而不是「导出官谱编辑副本」那条 devmode-auto 的路径上。
			// 必须排在后面几个模块重新编码之前，改动才会进最终 JSON。
			string decoNote = "";
			if (Settings.EnableHideLargeFaintDecos)
			{
				DecorationHider.Options decoOptions = new DecorationHider.Options
				{
					Enabled = true,
					MinAreaTiles = Settings.DecoHideMinAreaTiles,
					MaxOpacity = Settings.DecoHideMaxOpacity,
					HideUntouched = Settings.HideDecosAuthorNeverTouched,
				};
				DecorationHider.Result deco = DecorationHider.Run(liveLevelData, decoOptions,
					new[] { DirectoryOf(GameBindings.GetLiveLevelPath()), ExtraAssetFolder() });
				decoNote = deco.Ok ? (" " + deco.Message) : (" 装饰隐藏未执行：" + deco.Message);
			}

			// 白闪降档（v2.50.13，用户口径「有些光污染会导致轨道看不清，你可以降一点」）：
			// 亮色全屏 Flash（Nightingale 实测 100 个白色 ffffff Flash 跟着节拍刷屏）的峰值不透明度
			// 按比例压到上限（保形 45→15、100→15）；黑场演出不动。只压不删，节拍闪光手感保留。
			string flashNote = "";
			if (Settings.EnableFlashSoften)
			{
				FlashSoften.Options flashOptions = new FlashSoften.Options
				{
					Enabled = true,
					MaxOpacity = Settings.FlashOpacityMax,
					BrightLuma = Settings.FlashBrightLuma,
				};
				FlashSoften.Result flash = FlashSoften.Run(liveLevelData, flashOptions);
				flashNote = flash.Ok ? (" " + flash.Message) : (" 白闪降档未执行：" + flash.Message);
			}

			// 速度 / 轨道旋转同格拆开（v2.50.65，用户口径「设置如果速度和旋转在一个格子上，就想办法把他们
			// 分在不同的格子上，节奏不变」）：把带 rotationOffset 的 MoveTrack 挪到相邻最空的格子，
			// angleOffset 按拍数补回来 ⇒ 绝对时刻不变。必须排在**所有**改事件 / 改角度的模块之后
			//（换算、密区重铺、淡出淡入、搬格、装饰、白闪），因为它要按最终的角度数据与变速事件表递推时间轴。
			string splitNote = "";
			if (Settings.EnableSplitSpeedRotation)
			{
				SpeedRotationSplit.Options splitOptions = new SpeedRotationSplit.Options
				{
					Enabled = true,
					SearchRange = Mathf.Max(1, Settings.SplitSpeedRotationRange),
					MaxAngleOffset = Settings.SplitSpeedRotationMaxAngle
				};
				SpeedRotationSplit.Result split = SpeedRotationSplit.Run(liveLevelData, anglesAfter, splitOptions);
				splitNote = split.Ok ? (" " + split.Message) : (" 速度/旋转分格未执行：" + split.Message);
			}

			string json = GameBindings.EncodeLevelData(liveLevelData);
			// 跟球运镜只随「换算成 3 球」的导出一起产出，不另做独立功能：
			// 开局放一个 MoveCamera 接管镜头并锁定到球，之后按轨道速度（每格固定 1 拍）沿途补跟随事件。
			// 参数取自 Settings（CameraFollowZoom / CameraFollowIntervalSeconds / CameraFollowClearExisting
			// 以及视角自适应 CameraFollowBpmReference / CameraFollowBpmZoomStrength / CameraFollowZoomMin / Max，可在 Settings.xml 调整）。
			string cameraNote = densityNote + decoNote + flashNote + splitNote;
			if (toPlanets == 3)
			{
				CameraFollowGenerator.Options cameraOptions = new CameraFollowGenerator.Options
				{
					Zoom = Settings.CameraFollowZoom,
					IntervalSeconds = Settings.CameraFollowIntervalSeconds,
					ClearExisting = Settings.CameraFollowClearExisting,
					PreserveOriginal = Settings.CameraFollowPreserveOriginal,
					BpmReference = Settings.CameraFollowBpmReference,
					ZoomStrength = Settings.CameraFollowBpmZoomStrength,
					ZoomMin = Settings.CameraFollowZoomMin,
					ZoomMax = Settings.CameraFollowZoomMax,
					ZoomWaitFirstSpeed = Settings.CameraFollowZoomWaitFirstSpeed,
					KeepInView = Settings.CameraFollowKeepInView,
					BaseOrthoSize = Settings.CameraFollowBaseOrthoSize,
					LeadOffset = Settings.CameraFollowLeadOffset,
					LeadLookahead = Settings.CameraFollowLeadLookahead,
					LeadMaxRatio = Settings.CameraFollowLeadMaxRatio,
				};
				CameraFollowGenerator.Result camera = CameraFollowGenerator.Generate(liveLevelData, cameraOptions);
				if (camera.Ok && !string.IsNullOrEmpty(camera.Json))
				{
					json = camera.Json;
					cameraNote = densityNote + " " + camera.Message;
				}
				else
				{
					cameraNote = densityNote + " 运镜未生成：" + camera.Message;
				}

				// 「换算成 3 球」运镜体检：静态推演整张谱，把「球会被留在画面外」的地方改成跟随玩家。
				// 必须放在跟球运镜生成之后：作者运镜被整段保留（CameraFollowPreserveOriginal）时同样要体检 ——
				// 实测三球关卡里作者运镜的最大空档到 12 / 16 / 89 / 106 格，而可视半高只有 5 格，
				// 那些空档里相机停着不动、球一路跑远，正是「球跑出画面」的主因。
				// **固定随换算一起跑**（v2.49.0 起没有开关）：运镜修复是换算本身的一部分，
				// 不靠用户记得去打开。体检产出 / 替换出来的跟随事件统一提前 CameraAudit.LeadBeats 拍就位。
				// v2.49.9：默认「保留作者演出（不替换作者的运镜）+ 补满空档」，补插的跟随事件沿轨道方向前瞻。
				{
					CameraAudit.Options auditOptions = new CameraAudit.Options
					{
						Margin = Settings.CameraAuditMargin,
						BaseOrthoSize = Settings.CameraFollowBaseOrthoSize,
						FixFarCamera = Settings.CameraAuditFixFarCamera,
						LeadBeats = CameraAudit.LeadBeats,
						RespectAuthorCamera = Settings.CameraRespectAuthor,
						AuthorHoldFactor = Settings.CameraAuditAuthorHold,
						LeadOffset = Settings.CameraFollowLeadOffset,
						LeadLookahead = Settings.CameraFollowLeadLookahead,
						LeadMaxRatio = Settings.CameraFollowLeadMaxRatio,
						TransitionBeats = Settings.CameraFollowTransitionBeats,
						TransitionEase = Settings.CameraFollowTransitionEase,
					};
					CameraAudit.Result audit = CameraAudit.Run(liveLevelData, auditOptions);
					if (audit.Ok && !string.IsNullOrEmpty(audit.Json))
					{
						json = audit.Json;
						cameraNote += " " + audit.Message;
					}
					else
					{
						cameraNote += " 运镜体检：" + audit.Message;
					}
				}
			}

			// v2.50.97：旧格式源谱面 → 把最终谱面的 angleData 重新编码回 pathData。
			// 放在**所有**改角度 / 加事件的模块之后、落盘之前：这样前面的模块照旧吃 angleData，
			// 只有最后写进文件的那一份是旧格式。转不了（角度落不到 15° 网格）就保持新版格式并说明。
			string formatNote = "";
			bool keepsLegacy = false;
			if (sourceLegacy)
			{
				string legacyJson = PathDataMigrator.ToLegacyJson(json);
				if (legacyJson != null)
				{
					json = legacyJson;
					keepsLegacy = true;
					formatNote = " 成品保持原谱的旧版格式（写回 pathData + 旧版方块贴图；本次不跑轨道整理，整理会改写 angleData）";
				}
				else
				{
					formatNote = " 原谱是旧格式，但换算后有格角度不在 15° 网格上、pathData 表达不出来 ⇒ 成品只能写新版格式（方块会用新版贴图）";
				}
			}

			// 换算成 3 球 → 写成游戏自定义关卡库里的一个关卡文件夹（main.adofai + 音乐 + 图片，
			// 重复换算即更新）；其它目标球数保持原来的 exports 副本。
			// 先落盘再整理：整理要十几秒（后台跑），落盘保证这次的换算成果任何情况下都不会丢。
			string convertedPath = null;
			string worldFolder = null;
			if (toPlanets == 3)
			{
				convertedPath = SaveTripleBallWorld(json, out worldFolder);
			}
			if (convertedPath == null)
			{
				// 关卡库写不进去（拿不到「我的文档」等）→ 退回 exports 时间戳副本，别让换算白做。
				convertedPath = SaveConversionFile(json, "from" + fromPlanets + "to" + toPlanets);
				worldFolder = null;
			}
			if (convertedPath == null)
			{
				// 连副本都写不出来（资源收集出岔子等）→ 至少写出谱面本身，保证编辑器能打开这次换算的结果。
				convertedPath = SaveEmergencyFile(json);
				worldFolder = null;
			}
			if (convertedPath == null)
			{
				return "写入转换后的谱面失败（关卡夹与 exports 副本都写不出去，详见日志）。";
			}

			conversionOriginalPath = originalPath;
			Settings.EnableTripleBall = (fromPlanets == 2 && toPlanets == 3);
			string worldNote = string.IsNullOrEmpty(worldFolder)
				? string.Empty
				: " 关卡夹：" + Path.GetFileName(worldFolder) + "（游戏自定义关卡列表里可直接选到）";
			if (!string.IsNullOrEmpty(rangeNote))
			{
				worldNote += " " + rangeNote;
			}

			if (ranges != null)
			{
				// 区间转换得到的是「原球数 / 目标球数」混合谱面，整理器的步进角只对一个球数成立，
				// 所以不自动跑轨道整理（要整理请先整谱转换）。
				worldNote += " 区间转换为混合球数，未跑轨道整理";
			}
			if (!string.IsNullOrEmpty(formatNote))
			{
				worldNote += formatNote;
			}

			// 3 球：轨道整理放后台线程（大谱面十几秒，不能卡住主线程），算完回主线程重写谱面并打开编辑器。
			// 保持旧格式时**不跑**整理：整理器会把成品重写成 angleData，一转就白改了格式。
			if (toPlanets == 3 && ranges == null && !keepsLegacy && Settings.EnableTrackUntangle && tileCountAfter > 3)
			{
				string started = StartUntangleJob(anglesAfter, eventFloors, json, convertedPath,
					"球数互转完成：" + result.Message + " " + countNote + cameraNote, worldNote);
				if (started != null)
				{
					LogDev("球数互转完成（先落盘）：" + result.Message + " " + countNote + cameraNote + " " + started
						+ worldNote + " 原始副本=" + originalPath + " 转换副本=" + convertedPath);
					return result.Message + " " + countNote + cameraNote + " " + started + worldNote;
				}
			}

			string openNote = OpenLevelViaEditor(convertedPath);
			LogDev("球数互转完成：" + result.Message + " " + countNote + cameraNote + " " + openNote + worldNote + " 原始副本=" + originalPath + " 转换副本=" + convertedPath);
			return result.Message + " " + countNote + cameraNote + " " + openNote + worldNote;
		}
		catch (Exception ex)
		{
			string reason = GameBindings.DescribeException(ex);
			LogDev("球数互转异常：" + reason);
			return "球数互转异常：" + reason;
		}
	}

	// 对「当前已经加载的关卡」跑一次运镜体检并写回（不改球数、不动轨道）：
	// 给那些「已经在 Worlds 里、直接加载来玩」的现成三球谱用 —— 它们不会再走一次换算，
	// 所以换算入口的体检覆盖不到。写回前先备份，写回后交给关卡编辑器重新打开。
	internal static string AuditLiveLevel()
	{
		try
		{
			// 数据来源：玩关卡时读 scnGame.instance.levelData；人已经在关卡编辑器里时读
			// scnEditor.instance.customLevel.levelData（两者是同一个关卡对象，后者是兜底）。
			object liveLevelData = GameBindings.GetLiveLevelData();
			if (liveLevelData == null)
			{
				liveLevelData = GameBindings.GetEditorLiveLevelData();
			}

			if (liveLevelData == null)
			{
				return "当前没有可读取的关卡：先打开一张谱（关卡编辑器或直接玩都行）再点这个按钮。";
			}

			CameraAudit.Options options = new CameraAudit.Options
			{
				Margin = Settings.CameraAuditMargin,
				BaseOrthoSize = Settings.CameraFollowBaseOrthoSize,
				FixFarCamera = Settings.CameraAuditFixFarCamera,
				LeadBeats = CameraAudit.LeadBeats,
				RespectAuthorCamera = Settings.CameraRespectAuthor,
				// 与换算路径用同一套参数：手动体检出来的结果必须和换算时补出来的空档一致，
				// 少传这两组参数会让「体检」和「换算」给出不同的空档/前瞻。
				AuthorHoldFactor = Settings.CameraAuditAuthorHold,
				LeadOffset = Settings.CameraFollowLeadOffset,
				LeadLookahead = Settings.CameraFollowLeadLookahead,
				LeadMaxRatio = Settings.CameraFollowLeadMaxRatio,
			};
			CameraAudit.Result result = CameraAudit.Run(liveLevelData, options);
			if (!result.Ok)
			{
				LogDev("运镜体检失败：" + result.Message);
				return "运镜体检失败：" + result.Message;
			}

			if (!result.Changed)
			{
				LogDev("运镜体检（当前关卡）：" + result.Message);
				return result.Message;
			}

			string path = GameBindings.GetLiveLevelPath();
			if (string.IsNullOrEmpty(path))
			{
				path = GameBindings.GetEditorLiveLevelPath();
			}

			if (string.IsNullOrEmpty(path) || !File.Exists(path))
			{
				LogDev("运镜体检：拿不到当前谱面的文件路径，改动未落盘。");
				return result.Message + " 但拿不到当前谱面的文件路径，改动没有写回文件（内存里已改，别在该谱面上按保存）。";
			}

			string json = result.Json;
			if (string.IsNullOrEmpty(json))
			{
				return result.Message + " 但没有生成新的谱面内容，未写回。";
			}

			// 创意工坊的谱面绝不就地改写（v2.49.8 起）：那是 Steam 订阅下来的别人的谱，
			// 写进去会破坏订阅内容（v2.49.7 实测把 3296306648「Wild! West! Showdown!」的
			// main.adofai 从 183 个运镜改成 231 个，且 .bak 不会自动还原）。
			// 改成把关卡另存进用户自己的关卡库（Worlds）再打开那份副本 —— 改动不丢，原文件不动。
			if (IsWorkshopPath(path))
			{
				string workshopWorld;
				string copy = SaveTripleBallWorld(json, out workshopWorld, "_运镜体检", ExtractLevelTitle(json, "level"));
				if (string.IsNullOrEmpty(copy))
				{
					LogDev("运镜体检：这是创意工坊谱面，模组不就地改写它，另存副本又失败，改动未落盘。");
					return result.Message + " 但这是创意工坊下载的谱面，模组不就地改写它（会破坏订阅内容），另存副本也失败了，所以改动没有写回。";
				}

				string copyOpen = OpenLevelViaEditor(copy);
				LogDev("运镜体检（当前关卡）：" + result.Message + " 检测到创意工坊谱面，未就地改写，已另存到关卡库 "
					+ workshopWorld + " " + copyOpen);
				return result.Message + " 这是创意工坊下载的谱面，模组不就地改写它（会破坏订阅内容），已把关卡另存到你的关卡库："
					+ workshopWorld + " " + copyOpen;
			}

			string backup = path + ".bak_" + DateTime.Now.ToString("yyyyMMdd_HHmmss");
			File.Copy(path, backup, overwrite: true);
			File.WriteAllText(path, json, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
			string openNote = OpenLevelViaEditor(path);
			LogDev("运镜体检（当前关卡）：" + result.Message + " 已写回 " + Path.GetFileName(path)
				+ "（备份 " + Path.GetFileName(backup) + "） " + openNote);
			return result.Message + " 已写回 " + Path.GetFileName(path) + "（原文件备份为 "
				+ Path.GetFileName(backup) + "） " + openNote;
		}
		catch (Exception ex)
		{
			string reason = GameBindings.DescribeException(ex);
			LogDev("运镜体检异常：" + reason);
			return "运镜体检异常：" + reason;
		}
	}

	internal static string ConvertToTripleBall()
	{
		return ConvertPlanets(2, 3);
	}

	internal static string DisableTripleBall()
	{
		if (modEntryInstance == null)
		{
			return "模组尚未完成加载。";
		}
		try
		{
			CancelUntangleJob();
			if (!string.IsNullOrEmpty(conversionOriginalPath) && File.Exists(conversionOriginalPath))
			{
				string openNote = OpenLevelViaEditor(conversionOriginalPath);
				Settings.EnableTripleBall = false;
				conversionOriginalPath = null;
				LogDev("已恢复转换前的原始谱面。" + openNote);
				return "已恢复原始谱面。" + openNote;
			}
			Settings.EnableTripleBall = false;
			return "未记录原始谱面；已关闭球数互转开关（请手动重载关卡）。";
		}
		catch (Exception ex)
		{
			string reason = GameBindings.DescribeException(ex);
			LogDev("恢复原始谱面失败：" + reason);
			return "恢复原始谱面失败：" + reason;
		}
	}

	// 换算 / 体检完成后让玩家在关卡编辑器里看到新谱面。
	// 两种情况分开走，别混：
	//   ① 人已经在关卡编辑器里 → 必须用编辑器自己的入口 scnEditor.OpenLevel(path)：
	//      它会 PauseIfUnpaused() 再开协程 OpenLevelCo(path)：读盘 → customLevel.LoadLevel →
	//      RemakePath / UpdateSongAndLevelSettings / ReloadAssets，即「把这张谱重新加载进编辑器」。
	//      以前一律走 ADOBase.GoToLevelEditor()，而在编辑器里那等于重载整个 scnEditor 场景
	//      （玩家按了按钮却看不到本关重新加载，就是这里）。
	//   ② 人在玩关卡（scnGame）/其它场景 → 照旧把谱面登记给编辑器再切场景。
	// 编辑器入口不可用时回退为原来的就地重载（QueueCustomLevel），不让换算白做。
	private static string OpenLevelViaEditor(string path)
	{
		try
		{
			if (GameBindings.IsLevelEditor() && GameBindings.OpenLevelInEditor(path))
			{
				LogDev("已让关卡编辑器重新加载谱面：" + path);
				return "已让关卡编辑器重新加载这张谱（按播放键开始）：" + Path.GetFileName(path);
			}

			GameBindings.OpenEditorFile(path);
			LogDev("已把谱面交给关卡编辑器打开：" + path);
			return "已交给关卡编辑器打开（在编辑器里按播放键开始）：" + Path.GetFileName(path);
		}
		catch (Exception ex)
		{
			string reason = GameBindings.DescribeException(ex);
			LogDev("切到关卡编辑器失败，回退为就地重载：" + reason);
			islandManager.QueueCustomLevel(path);
			return "切到关卡编辑器失败（" + reason + "），已回退为就地重载：" + Path.GetFileName(path);
		}
	}

	// ---------- 从文件夹加载关卡 ----------
	//
	// 先把关卡文件夹建好、把图片与音频放进去，再加载这张谱：把文件夹里的谱面交给关卡编辑器打开，
	// 这个文件夹就是该谱的资源目录（游戏按谱面所在目录找 songFilename 与图片），所以里面的素材
	// 会被直接使用；之后换算成 3 球时 LevelAssets 也从这里取素材一起带走。
	private static string LoadLevelFromFolder(string folder)
	{
		if (modEntryInstance == null)
		{
			return "模组尚未完成加载，无法加载。";
		}

		try
		{
			if (string.IsNullOrEmpty(folder))
			{
				return "请先填关卡文件夹路径（或点下面 Worlds 列表里的关卡）。";
			}

			LevelAssets.FolderScan scan = LevelAssets.ScanFolder(folder);
			if (!scan.Exists)
			{
				return "文件夹不存在：" + folder;
			}

			if (scan.LevelFiles.Count == 0)
			{
				return "这个文件夹里没有 .adofai 谱面：" + folder;
			}

			string levelFile = scan.LevelFiles[0];
			string describe = LevelAssets.Describe(levelFile, ExtraAssetFolder());
			string openNote = OpenLevelViaEditor(levelFile);
			string extra = scan.LevelFiles.Count > 1
				? "（文件夹里另有 " + (scan.LevelFiles.Count - 1) + " 个谱面未选：用上面的路径框指到具体一个再加载）"
				: string.Empty;
			LogDev("从文件夹加载关卡：" + levelFile + "（" + describe + "）" + openNote);
			return "从文件夹加载：" + describe + "。" + openNote + extra;
		}
		catch (Exception ex)
		{
			string reason = GameBindings.DescribeException(ex);
			LogDev("从文件夹加载关卡失败：" + reason);
			return "从文件夹加载关卡失败：" + reason;
		}
	}

	// 面板里那份 Worlds 关卡夹列表：只在第一次画 / 手动刷新后扫一次盘。
	// v2.50.28 改后台线程：Worlds 关卡夹一多，同步扫盘把首次打开面板卡住好几秒
	// （纯文件 IO，不碰任何 Unity API，ThreadPool 安全；结果用引用赋值交回主线程）。
	private static volatile bool loadFolderScanning;

	private static void EnsureLoadFolderList()
	{
		if (loadFolderList != null || loadFolderScanning)
		{
			return;
		}

		loadFolderScanning = true;
		System.Threading.ThreadPool.QueueUserWorkItem(delegate
		{
			List<LevelAssets.FolderScan> list = new List<LevelAssets.FolderScan>();
			try
			{
				string worldsRoot = WorldsRoot();
				if (!string.IsNullOrEmpty(worldsRoot) && Directory.Exists(worldsRoot))
				{
					string[] topDirs = Directory.GetDirectories(worldsRoot);
					foreach (string dir in topDirs)
					{
						// devmode 是模组自己的产物根目录（提取/编辑副本），里面才是关卡夹，
						// 单独往下扫一层；别的目录照旧只扫一层。
						string name = Path.GetFileName(dir);
						if (string.Equals(name, "devmode", StringComparison.OrdinalIgnoreCase))
						{
							// devmode 是模组自己的产物根目录，它本身不是关卡夹，下面单独往下扫一层。
							continue;
						}

						LevelAssets.FolderScan scan = LevelAssets.ScanFolder(dir);
						if (scan.LevelFiles.Count > 0)
						{
							list.Add(scan);
						}
					}

					string exportRoot = WorldsExportRoot();
					if (!string.IsNullOrEmpty(exportRoot) && Directory.Exists(exportRoot))
					{
						foreach (string dir in Directory.GetDirectories(exportRoot))
						{
							LevelAssets.FolderScan scan = LevelAssets.ScanFolder(dir);
							if (scan.LevelFiles.Count > 0)
							{
								list.Add(scan);
							}
						}
					}
				}
			}
			catch (Exception ex)
			{
				loadFolderStatus = "扫描 Worlds 失败：" + ex.Message;
			}

			loadFolderList = list;
			loadFolderScanning = false;
		});
	}

	// v2.50.66：Worlds 关卡夹按钮标签缓存。
	// 原来每帧（且 UMM 每帧两趟）都要为每个可见关卡现拼一次标签字符串，含 Path.GetFileName
	// 与 3 次拼接 —— 面板打开与拖动滚动条时的高频分配源。列表内容在面板存续期间不变，
	// 所以按「列表实例 + 已显示关卡夹数」做惰性重建：只有这两个变了才重算。
	private static List<LevelAssets.FolderScan> loadFolderLabelSource;

	private static int loadFolderLabelShown = -1;

	private static List<string> loadFolderLabels = new List<string>();

	private static void EnsureLoadFolderLabels()
	{
		if (ReferenceEquals(loadFolderList, loadFolderLabelSource) && loadFolderShown == loadFolderLabelShown)
		{
			return;
		}

		List<string> labels = new List<string>();
		try
		{
			int shown = 0;
			foreach (LevelAssets.FolderScan folder in loadFolderList)
			{
				if (shown >= loadFolderShown)
				{
					break;
				}

				shown++;
				foreach (string levelFile in folder.LevelFiles)
				{
					labels.Add("加载 " + folder.Name + "\\" + System.IO.Path.GetFileName(levelFile)
						+ "（图 " + folder.Images + " / 音 " + folder.Audio + "）");
				}
			}
		}
		catch (Exception)
		{
			// 缓存不是关键路径：出问题就退回空表（按钮会画成空标签，但不会崩）
			labels.Clear();
		}

		loadFolderLabels = labels;
		loadFolderLabelSource = loadFolderList;
		loadFolderLabelShown = loadFolderShown;
	}

	// ---------- 轨道整理：后台线程算，主线程写盘 + 打开编辑器 ----------
	//
	// 为什么放后台：1132 格的谱面整理到底要 16 秒左右，同步跑会把 Unity 主线程卡住十几秒
	// （窗口会「未响应」）。整理本身是纯数学（只碰 float[]，不碰任何 Unity API），
	// 所以丢到后台线程很安全；算完在主线程做文件写入与场景切换。
	// 谱面在启动整理之前就已经落盘，所以后台任务失败也不会丢成果。
	private sealed class UntangleJob
	{
		internal LevelUntangler.Options Options;
		internal bool[] EventFloors;
		internal float[] Angles;
		internal string Json;
		internal string ConvertedPath;
		internal string StatusPrefix;
		internal string WorldNote;
		internal int Generation;
		internal volatile bool Done;
		internal LevelUntangler.Result Result;
	}

	// 采集「带事件的格子」：谱面自身的动作事件 / 装饰事件都算，模组自己生成的跟球运镜不算。
	private static bool[] CollectEventFloors(object levelData, int tileCount)
	{
		try
		{
			System.Collections.IList events = GameBindings.GetLevelEvents(levelData);
			if (events == null || tileCount <= 0)
			{
				return null;
			}

			bool[] floors = new bool[tileCount];
			foreach (object action in events)
			{
				if (string.Equals(GameBindings.GetActionEventType(action), "MoveCamera", StringComparison.Ordinal))
				{
					continue;
				}

				int floor = GameBindings.GetActionFloor(action);
				if (floor >= 0 && floor < tileCount)
				{
					floors[floor] = true;
				}
			}

			return floors;
		}
		catch (Exception ex)
		{
			LogDev("采集事件楼层失败（本次整理不启用事件保护）：" + ex.Message);
			return null;
		}
	}

	private static string StartUntangleJob(System.Collections.Generic.List<float> angles, bool[] eventFloors,
		string json, string convertedPath, string statusPrefix, string worldNote)
	{
		try
		{
			if (angles == null || angles.Count < 4 || string.IsNullOrEmpty(convertedPath))
			{
				return null;
			}

			UntangleJob job = new UntangleJob
			{
				Options = new LevelUntangler.Options
				{
					Planets = 3,
					Crowd = Settings.UntangleCrowd,
					EventClearance = Settings.UntangleEventClearance,
					ProtectEvents = Settings.UntangleProtectEvents,
					TimeBudgetSeconds = Settings.UntangleMaxSeconds,
					MaxEdits = Settings.UntangleMaxEdits,
					PlateauPatience = Settings.UntanglePlateauSteps,
					MirrorOnly = Settings.UntangleMirrorOnly,
				},
				EventFloors = eventFloors,
				Angles = angles.ToArray(),
				Json = json,
				ConvertedPath = convertedPath,
				StatusPrefix = statusPrefix,
				WorldNote = worldNote,
				Generation = ++untangleGeneration,
			};

			System.Threading.Thread worker = new System.Threading.Thread(() => RunUntangleJob(job));
			worker.IsBackground = true;
			worker.Name = "devmode-untangle";
			pendingUntangle = job;
			worker.Start();
			LogDev("轨道整理已在后台开始：格数 " + job.Angles.Length + "，带事件格子 " + CountFloors(eventFloors)
				+ "，预算 " + Settings.UntangleMaxSeconds.ToString("0.#") + " 秒");
			return "轨道整理已在后台开始（" + Settings.UntangleMaxSeconds.ToString("0.#")
				+ " 秒内出结果，完成后自动写入关卡夹并打开编辑器）";
		}
		catch (Exception ex)
		{
			LogDev("轨道整理线程启动失败：" + ex.Message);
			pendingUntangle = null;
			return null;
		}
	}

	// 后台线程里只做纯计算：不碰任何 UnityEngine API。
	private static void RunUntangleJob(UntangleJob job)
	{
		try
		{
			job.Result = LevelUntangler.Solve(job.Angles, job.EventFloors, job.Options);
		}
		catch (Exception ex)
		{
			job.Result = new LevelUntangler.Result { Ok = false, Message = "轨道整理异常：" + ex.Message };
		}

		job.Done = true;
	}

	private static void CancelUntangleJob()
	{
		if (pendingUntangle != null)
		{
			pendingUntangle = null;
			untangleGeneration++;
			LogDev("已取消上一次的轨道整理任务。");
		}
	}

	private static void TickUntangleJob()
	{
		UntangleJob job = pendingUntangle;
		if (job == null || !job.Done)
		{
			return;
		}

		pendingUntangle = null;
		if (job.Generation != untangleGeneration)
		{
			return; // 已被新的换算顶掉，产物不要了
		}

		FinishUntangleJob(job);
	}

	private static void FinishUntangleJob(UntangleJob job)
	{
		string note;
		string openNote;
		try
		{
			bool changed = job.Result != null && job.Result.Ok && job.Result.Angles != null;
			if (changed)
			{
				string patched = ReplaceAngleData(job.Json, job.Result.Angles);
				if (patched == null)
				{
					changed = false;
					note = "轨道整理算完了但没能写回谱面（找不到 angleData），保留原样";
				}
				else
				{
					File.WriteAllText(job.ConvertedPath, patched, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
					note = "轨道整理：" + job.Result.Message
						+ "（" + job.Result.Seconds.ToString("0.0") + " 秒）";
				}
			}
			else
			{
				note = "轨道整理未改动：" + (job.Result != null ? job.Result.Message : "计算未返回结果");
			}

			if (changed)
			{
				LogDev("轨道整理完成：" + job.Result.Message + "；用时 " + job.Result.Seconds.ToString("0.00")
					+ " 秒；接缝：" + job.Result.EditLog);
			}
			else
			{
				LogDev("轨道整理：" + note);
			}

			openNote = OpenLevelViaEditor(job.ConvertedPath);
		}
		catch (Exception ex)
		{
			note = "轨道整理收尾失败：" + ex.Message;
			LogDev(note);
			try
			{
				openNote = OpenLevelViaEditor(job.ConvertedPath);
			}
			catch (Exception inner)
			{
				openNote = "打开编辑器也失败了：" + inner.Message;
			}
		}

		planetConvertStatus = job.StatusPrefix + " " + note + " " + openNote + job.WorldNote;
	}

	private static int CountFloors(bool[] floors)
	{
		if (floors == null)
		{
			return 0;
		}

		int count = 0;
		for (int i = 0; i < floors.Length; i++)
		{
			if (floors[i])
			{
				count++;
			}
		}

		return count;
	}

	// 把整理后的 angleData 写回已经编码好的谱面 JSON。
	// 只做一次「数组替换」：定位 "angleData" 后的 '['，按括号配平找到配对的 ']'（该数组里只有数字，不会有字符串干扰），
	// 中间整段换成新数组 —— 这样不必重新走一遍游戏侧编码，也就不会碰到已经交回去的关卡数据对象。
	private static string ReplaceAngleData(string json, float[] angles)
	{
		if (string.IsNullOrEmpty(json) || angles == null)
		{
			return null;
		}

		int key = json.IndexOf("\"angleData\"", StringComparison.Ordinal);
		if (key < 0)
		{
			return null;
		}

		int open = json.IndexOf('[', key + 11);
		if (open < 0)
		{
			return null;
		}

		int depth = 0;
		int close = -1;
		for (int i = open; i < json.Length; i++)
		{
			char c = json[i];
			if (c == '[')
			{
				depth++;
			}
			else if (c == ']')
			{
				depth--;
				if (depth == 0)
				{
					close = i;
					break;
				}
			}
		}

		if (close < 0)
		{
			return null;
		}

		StringBuilder text = new StringBuilder(json.Length + 32);
		text.Append(json, 0, open);
		text.Append('[');
		for (int i = 0; i < angles.Length; i++)
		{
			if (i > 0)
			{
				text.Append(',');
			}

			text.Append(FormatAngle(angles[i]));
		}

		text.Append(']');
		text.Append(json, close + 1, json.Length - close - 1);
		return text.ToString();
	}

	private static string FormatAngle(float value)
	{
		if (value == 999f)
		{
			return "999";
		}

		double rounded = Math.Round(value, 2);
		return rounded.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);
	}

	// 最后兜底：任何资源收集 / 关卡夹写入都失败时，至少把谱面本身写出来，
	// 保证编辑器还能打开这次换算的结果（v2.41 之前 CI-X 这类谱面就是在这里静默什么都没发生）。
	private static string SaveEmergencyFile(string json)
	{
		try
		{
			string dir = Path.Combine(modEntryInstance.Path, "exports");
			Directory.CreateDirectory(dir);
			string path = Path.Combine(dir, "planets_emergency_" + DateTime.Now.ToString("yyyyMMdd_HHmmss_fff") + ".adofai");
			File.WriteAllText(path, json, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
			LogDev("已写出兜底谱面（没有资源副本）：" + path);
			return path;
		}
		catch (Exception ex)
		{
			LogDev("写出兜底谱面失败：" + ex.Message);
			return null;
		}
	}

	private static void MigrateSettings(Settings settings)
	{
		if (settings == null)
		{
			return;
		}

		// 每条迁移各自一个一次性标记：共用一个门闩的话，先跑过的那条会把后面的永久挡掉。
		if (!settings.CameraFollowZoomMinMigrated)
		{
			settings.CameraFollowZoomMinMigrated = true;
			// v2.41 之前视角下限默认 50，用户 Settings.xml 里留着旧默认值 → 抬到新默认 125（慢速时最低 125）。
			if (settings.CameraFollowZoomMin > 49.5f && settings.CameraFollowZoomMin < 50.5f)
			{
				settings.CameraFollowZoomMin = 125f;
				LogDev("已把跟球运镜的视角下限从旧默认值 50 迁移到 125。");
			}
		}

		if (!settings.UntangleMaxSecondsMigrated)
		{
			settings.UntangleMaxSecondsMigrated = true;
			// v2.44 之前整理预算默认 20 秒，而 1132 格谱面跑到底要约 27 秒 —— 卡在预算上会留下残余缠绕
			// （实测 CETX-X：限 20 秒只从 177 降到 76 就收工）。只抬「正好等于旧默认值」的，用户自己调过的不动。
			if (settings.UntangleMaxSeconds > 19.5f && settings.UntangleMaxSeconds < 20.5f)
			{
				settings.UntangleMaxSeconds = 45f;
				LogDev("已把轨道整理的时间预算从旧默认值 20 秒迁移到 45 秒。");
			}
		}

		if (!settings.TrackUntangleMigrated)
		{
			settings.TrackUntangleMigrated = true;
			// v2.45.0 起「换算后自动整理轨道」默认关闭。这个值以前在面板上没有入口，Settings.xml 里存着
			// true 只可能来自旧默认值 → 首次运行本版时压回 false（之后用户在面板手动打开的会被保留）。
			if (settings.EnableTrackUntangle)
			{
				settings.EnableTrackUntangle = false;
				LogDev("已把「换算后自动整理轨道」从旧默认值 true 迁移到新默认 false（要整理请在面板打开开关）。");
			}
		}

		if (!settings.PlanetConvertSnapToLatticeMigrated)
		{
			settings.PlanetConvertSnapToLatticeMigrated = true;
			// v2.49.6 起「换算角度吸附到 N 球网格」默认关闭。这个值以前在面板上没有入口，
			// Settings.xml 里存着 true 只可能来自旧默认值 → 首次运行本版时压回 false。
			// 原因：吸附会改 degree，而每格旋转量 = degree - invAngle，于是
			// 「每格旋转量 = rate × 源谱旋转量」这条时间轴不变量被破坏，逐格累积成整谱错位
			// （实测 CETX-X 成品 143.5 s vs 源谱 132.4 s）。
			if (settings.PlanetConvertSnapToLattice)
			{
				settings.PlanetConvertSnapToLattice = false;
				LogDev("已把「换算角度吸附到 N 球网格」从旧默认值 true 迁移到新默认 false"
					+ "（该吸附会改变每格旋转量、破坏节奏同步，不要打开）。");
			}
		}

		if (!settings.TrackAnimBeatsMigrated)
		{
			settings.TrackAnimBeatsMigrated = true;
			// v2.50.6 起淡出 / 淡入拍数两档端点从 0.5~5 改为 5~10（用户口径「这个淡出的是 5~10 拍」）。
			// Settings.xml 里存着旧默认值 0.5 / 5 的只可能是 v2.50.3~v2.50.5 写进去的默认值，
			// 用户自己在面板改过的不动（只迁「正好等于旧默认值」的）。
			bool minIsOldDefault = settings.TrackAnimBeatsMin > 0.45f && settings.TrackAnimBeatsMin < 0.55f;
			bool maxIsOldDefault = settings.TrackAnimBeatsMax > 4.5f && settings.TrackAnimBeatsMax < 5.5f;
			if (minIsOldDefault || maxIsOldDefault)
			{
				if (minIsOldDefault)
				{
					settings.TrackAnimBeatsMin = 5f;
				}
				if (maxIsOldDefault)
				{
					settings.TrackAnimBeatsMax = 10f;
				}
				LogDev("已把轨道淡出 / 淡入的拍数档位从旧默认值 0.5~5 迁移到 5~10（按密度在两档间插值）。");
			}
		}

		if (!settings.TrackAnimFadeOutBehindMigrated)
		{
			settings.TrackAnimFadeOutBehindMigrated = true;
			// v2.50.26 起全谱编舞的「其它段」淡出从 10 拍改为 3 拍（用户口径「其它轨道改成3拍淡出」；
			// 密区段保留密度检测的自适应淡出，不走本值）。Settings.xml 里正好是 10 的只可能是
			// v2.50.24~v2.50.25 写进去的默认值，用户自己改过的不动。
			if (settings.TrackAnimFadeOutBehind > 9.5f && settings.TrackAnimFadeOutBehind < 10.5f)
			{
				settings.TrackAnimFadeOutBehind = 3f;
				LogDev("已把全谱编舞的淡出滞后从旧默认值 10 拍迁移到 3 拍（密区段的密度自适应淡出不受影响）。");
			}
		}

		if (!settings.TrackAnimOthersAppearMigrated)
		{
			settings.TrackAnimOthersAppearMigrated = true;
			// v2.50.30 起其它段出现动画从 Assemble（分散·近）改回 Fade（用户口径「这些地方不用轨道
			// 聚合动画，只要淡出淡入就行，因为它不是很密」）。Settings.xml 里正好是 "Assemble" 的
			// 只可能是 v2.50.27~v2.50.29 写进去的默认值，用户自己改过其它值（含 Assemble_Far）的不动。
			if (settings.TrackAnimOthersAppear == "Assemble")
			{
				settings.TrackAnimOthersAppear = "Fade";
				LogDev("已把非密格的出现动画从「分散·近」改回淡入（用户口径：不密的地方只要淡出淡入）。");
			}
		}

		if (!settings.TrackAnimBeatsMigrated2)
		{
			settings.TrackAnimBeatsMigrated2 = true;
			// v2.50.15 起淡出 / 淡入拍数两档端点从 5~10 改为 0.5~2（用户口径「这种密度要消失轨道 0.5~2」：
			// v2.50.12 整块淡出铺开后 5~10 拍在超密缠绕团里太慢，轨道长时间赖着不走）。
			// Settings.xml 里存着 5 / 10 的只可能是 v2.50.6~v2.50.14 写进去的默认值，
			// 用户自己在面板改过的不动（只迁「正好等于旧默认值」的）。
			bool minIsOld = settings.TrackAnimBeatsMin > 4.5f && settings.TrackAnimBeatsMin < 5.5f;
			bool maxIsOld = settings.TrackAnimBeatsMax > 9.5f && settings.TrackAnimBeatsMax < 10.5f;
			if (minIsOld || maxIsOld)
			{
				if (minIsOld)
				{
					settings.TrackAnimBeatsMin = 0.5f;
				}
				if (maxIsOld)
				{
					settings.TrackAnimBeatsMax = 2f;
				}
				LogDev("已把轨道淡出 / 淡入的拍数档位从旧默认值 5~10 迁移到 0.5~2（越密越快，超密团 ~0.5 拍快闪）。");
			}
		}

		if (!settings.TrackAnimTilesMigrated)
		{
			settings.TrackAnimTilesMigrated = true;
			// v2.50.17 起淡出 / 淡入时长改按「格」配置（TrackAnimTilesMin/Max，换算时按倍率折算成拍，
			// 用户口径「这种淡出要 4~7 格」）。Settings.xml 里的拍数若等于任何一版默认值
			// （0.5~5 / 5~10 / 0.5~2）就直接用新默认 4~7 格；用户自己调过的按 2→3 倍率（÷2/3 = ×1.5）
			// 折回格数，保留他的意图。
			bool minDefault = Near(settings.TrackAnimBeatsMin, 0.5f) || Near(settings.TrackAnimBeatsMin, 5f);
			bool maxDefault = Near(settings.TrackAnimBeatsMax, 2f) || Near(settings.TrackAnimBeatsMax, 5f)
				|| Near(settings.TrackAnimBeatsMax, 10f);
			if (!minDefault && !maxDefault)
			{
				settings.TrackAnimTilesMin = settings.TrackAnimBeatsMin * 1.5f;
				settings.TrackAnimTilesMax = settings.TrackAnimBeatsMax * 1.5f;
				LogDev("已把淡出拍数自定义值 " + settings.TrackAnimBeatsMin.ToString("0.##") + "~"
					+ settings.TrackAnimBeatsMax.ToString("0.##") + " 拍按 2→3 倍率折算为 "
					+ settings.TrackAnimTilesMin.ToString("0.#") + "~" + settings.TrackAnimTilesMax.ToString("0.#")
					+ " 格（淡出时长自 v2.50.17 起按格配置）。");
			}
		}

		if (!settings.TrackAnimTilesMigrated2)
		{
			settings.TrackAnimTilesMigrated2 = true;
			// v2.50.23：角度密度口径下淡出档位 4~7 格 → 0.5~3 格（用户口径「淡出的格子时间就 0.5~3」）。
			// 只压回「正好等于旧默认值」的；用户自己调过的不动。
			if (Near(settings.TrackAnimTilesMin, 4f) && Near(settings.TrackAnimTilesMax, 7f))
			{
				settings.TrackAnimTilesMin = 0.5f;
				settings.TrackAnimTilesMax = 3f;
				LogDev("淡出档位已按角度密度口径迁移为 0.5~3 格（越密越快）——旧默认 4~7 格。");
			}
		}

		if (!settings.CameraFollowLeadMigrated)
		{
			settings.CameraFollowLeadMigrated = true;
			// v2.50.11 起补插跟球事件的前瞻偏移默认 1.5 → 0（用户口径「球尽量居中 / 彻底跟球」）。
			// 只迁「正好等于旧默认值 1.5」的；用户自己调过的不动。
			if (settings.CameraFollowLeadOffset > 1.45f && settings.CameraFollowLeadOffset < 1.55f)
			{
				settings.CameraFollowLeadOffset = 0f;
				LogDev("已把补插跟球事件的前瞻偏移从旧默认值 1.5 格迁移到 0（球钉在画面正中；要前瞻可在面板调回）。");
			}
		}

		if (!settings.RegionRegularizeDefaultOffMigrated)
		{
			settings.RegionRegularizeDefaultOffMigrated = true;
			// v2.50.19：圆弧重铺默认 true → false。游戏按每格转角算拍数（反编译 31175-31190），
			// 重铺改转角 = 改拍数 —— CI-X 实测 209 格转角被改、净 +34.6 拍，用户口径「节奏要对」。
			// 旧默认值是 true，Settings.xml 里的 true 一律视为没动过 → 压回 false；用户手动关过（false）保持。
			if (settings.EnableRegionRegularize)
			{
				settings.EnableRegionRegularize = false;
				LogDev("已把「圆弧重铺」默认关闭（重铺会改被重铺格的拍数、对拍偏离音乐；确实要换形状可在面板重新打开）。");
			}
		}

		if (!settings.TrackAnimLongSegAheadMigrated)
		{
			settings.TrackAnimLongSegAheadMigrated = true;
			// v2.50.82：长段出现提前量默认 5~10 拍 → 10~20 拍（用户看实效「再提前一些」）。
			// 换算件生效 BPM 中位 ~480：10 拍只有 ~1.25 s，观感仍是球快到了才出现。
			// 只抬「正好等于旧默认值 5 / 10」的；用户自己调过的不动。
			if (Near(settings.TrackAnimLongSegAheadMin, 5f) && Near(settings.TrackAnimLongSegAheadMax, 10f))
			{
				settings.TrackAnimLongSegAheadMin = 10f;
				settings.TrackAnimLongSegAheadMax = 20f;
				LogDev("长段出现提前量已从旧默认 5~10 拍抬到 10~20 拍（约 7.5~15 格，越快越多拍）。");
			}
		}

		if (!settings.TrackAnimAheadMoreMigrated)
		{
			settings.TrackAnimAheadMoreMigrated = true;
			// v2.50.84：用户「再早一点」，两块都提前 —— 长段 10~20 → 16~32 拍、短段 1 → 3 格。
			// 只抬「正好等于旧默认」的：跑过 v2.50.82 迁移的用户 Settings.xml 里正是 10 / 20，
			// 短段默认一直是 1 格；用户自己调过的不动。必须排在上一个迁移块**之后**，
			// 这样从 5~10 一步跳过来的老配置也能在同一轮里连抬两档、停在 16~32。
			bool longMoved = false;
			if (Near(settings.TrackAnimLongSegAheadMin, 10f) && Near(settings.TrackAnimLongSegAheadMax, 20f))
			{
				settings.TrackAnimLongSegAheadMin = 16f;
				settings.TrackAnimLongSegAheadMax = 32f;
				longMoved = true;
			}

			bool shortMoved = false;
			if (Near(settings.TrackAnimDirectShowTiles, 1f))
			{
				settings.TrackAnimDirectShowTiles = 3f;
				shortMoved = true;
			}

			if (longMoved || shortMoved)
			{
				LogDev("轨道出现提前量再提前一档（"
					+ (longMoved ? "长段 10~20 → 16~32 拍（约 24~48 格）" : "长段保持用户设定")
					+ "，"
					+ (shortMoved ? "短段 1 → 3 格（约 2 拍）" : "短段保持用户设定")
					+ "）。");
			}
		}

		if (!settings.OfficialLevelEditorWiredMigrated)
		{
			settings.OfficialLevelEditorWiredMigrated = true;
			// v2.50.90：「允许编辑普通官谱」在旧版本里**没有任何代码读它**（面板能点、运行时零效果），
			// 所以 Settings.xml 里存着的 false 不可能是用户的选择，只可能来自字段默认值 →
			// 首次运行本版抬成 true，保持「普通官谱照样能进编辑器」的既有行为；
			// 之后用户在面板手动关掉的会被保留（标记已置位，不会再动）。
			if (!settings.EnableOfficialLevelEditor)
			{
				settings.EnableOfficialLevelEditor = true;
				LogDev("已把「允许编辑普通官谱」接到运行时（此前该开关没有效果），默认开启；不要的话在面板关掉即可。");
			}
		}
	}

	private static string SaveConversionFile(string json, string kind)
	{
		try
		{
			string text = Path.Combine(modEntryInstance.Path, "exports");
			Directory.CreateDirectory(text);
			string text2 = DateTime.Now.ToString("yyyyMMdd_HHmmss_fff");
			string text3 = Path.Combine(text, "planets_" + kind + "_" + text2 + ".adofai");
			// 谱面引用的音乐/图片复制到同目录（音乐缺失时改引用或转存 WAV），否则游戏直接加载时
			// 拿不到音频、曲时不推进，自动播放下球停在原地。同名同大小的文件只复制一次。
			LevelAssets.Report report = LevelAssets.CopyToDirectory(json, text, DirectoryOf(GameBindings.GetLiveLevelPath()), GameBindings.GetCurrentSongClip(), ExtraAssetFolder());
			if (report.Json != json)
			{
				json = report.Json;
			}
			File.WriteAllText(text3, json, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
			LogDev("导出副本资源：音乐 " + report.AudioNote + "，" + LevelAssets.ImageSummary(report) + LevelAssets.AssetLookupNote(report));
			return text3;
		}
		catch (Exception ex)
		{
			LogDev("保存球数互转文件失败：" + ex.Message);
			return null;
		}
	}

	// 换算成 3 球的成品放进游戏的自定义关卡库文件夹：<我的文档>\A Dance of Fire and Ice\Worlds\<关卡名>_三球\。
	// 里面是 main.adofai（游戏按这个入口名找谱面，见 scnCLS 的扫描逻辑）+ 音乐 + 图片，游戏的自定义关卡
	// 列表会把每个子文件夹当成一个关卡条目，所以换算完在列表里就能直接选到、直接开玩。同一关卡重复换算
	// = 更新同一个文件夹（覆盖谱面与同名资源、清掉上一版多余的资源），不再产生带时间戳的副本。
	// folderSuffix / worldName 只在「不能就地改写的谱面（创意工坊）改存副本」时显式给：
	// 那时既不想用 _三球 这个后缀（根本没换算球数），也不想拿工坊的数字 id 当关卡夹名。
	private static string SaveTripleBallWorld(string json, out string folderPath, string folderSuffix = "_三球", string worldName = null)
	{
		folderPath = null;
		LevelAssets.WorldExport export = LevelAssets.ExportWorld(
			json,
			string.IsNullOrEmpty(worldName) ? ResolveWorldName(json) : worldName,
			WorldsRoot(),
			DirectoryOf(GameBindings.GetLiveLevelPath()),
			GameBindings.GetCurrentSongClip(),
			ExtraAssetFolder(),
			folderSuffix);
		if (!export.Ok)
		{
			LogDev("三球关卡夹写入失败：" + export.Message);
			return null;
		}

		folderPath = export.FolderPath;
		LogDev("三球关卡夹：" + export.FolderPath + "（" + export.Message + "）");
		return export.AdofaiPath;
	}

	// 设置页的「素材目录」（v2.49.4）：关卡自己的文件夹里找不到图片 / 音乐时，再来这里按文件名找一遍。
	// 官谱常常只有一份 JSON 摆在别处（如游戏根目录），300 多张图片和音乐却留在另一个下载文件夹里；
	// 没有这个目录，换算产物会一张图都带不走 → 游戏给装饰退回占位贴图 → 尺寸完全不对（巨大白块/黑点阵）。
	// internal：官谱提取（OfficialEditorService）也要按同一套素材解析规则收资源（v2.50.38）。
	internal static string ExtraAssetFolder()
	{
		string folder = Settings == null ? null : Settings.ExtraAssetFolder;
		return string.IsNullOrWhiteSpace(folder) ? null : folder.Trim();
	}

	// 关卡库根目录：游戏 scnCLS 用 Environment.GetFolderPath(MyDocuments) + "A Dance of Fire and Ice" + "Worlds"。
	// internal：官谱提取（OfficialEditorService）直接把产物写进同一个关卡库（v2.50.38）。
	internal static string WorldsRoot()
	{
		string docs = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
		if (string.IsNullOrEmpty(docs))
		{
			return null;
		}

		return Path.Combine(Path.Combine(docs, "A Dance of Fire and Ice"), "Worlds");
	}

	// 本模组自己的落盘根目录：Worlds\devmode\。
	// 用户口径：**不要把提取出来的官谱一股脑铺在 Worlds 根目录里**（会把自制关卡库冲乱）。
	// 代价说明：游戏把 Worlds 下每个「一级子目录」当成一个关卡条目，往下一层嵌套它不认，
	// 所以这些产物不会出现在游戏的自定义关卡列表里 —— 要玩/编辑就在本模组面板的
	// 「Worlds 里的关卡夹」列表里点（该列表已特意多扫一层 devmode\*）。
	internal static string WorldsExportRoot()
	{
		string root = WorldsRoot();
		if (string.IsNullOrEmpty(root))
		{
			return null;
		}

		return Path.Combine(root, "devmode");
	}

	// 关卡夹用哪个名字：world 的入口惯例是 main.adofai / backup.adofai（这时该用父目录名，也就是关卡名），
	// 本模组自己的副本前缀是 planets_、导出目录是 exports，这些都不适合当名字 → 退回歌名。
	private static string ResolveWorldName(string json)
	{
		try
		{
			string path = GameBindings.GetLiveLevelPath();
			if (!string.IsNullOrEmpty(path))
			{
				string file = Path.GetFileNameWithoutExtension(path);
				string dirName = null;
				try
				{
					dirName = Path.GetFileName(Path.GetDirectoryName(Path.GetFullPath(path)));
				}
				catch (Exception)
				{
				}

				bool genericFile = string.IsNullOrEmpty(file)
					|| string.Equals(file, "main", StringComparison.OrdinalIgnoreCase)
					|| string.Equals(file, "backup", StringComparison.OrdinalIgnoreCase)
					|| file.StartsWith("planets_", StringComparison.OrdinalIgnoreCase);
				bool genericDir = string.IsNullOrEmpty(dirName)
					|| string.Equals(dirName, "exports", StringComparison.OrdinalIgnoreCase);
				if (!genericFile && !genericDir)
				{
					return file;
				}

				if (!genericDir)
				{
					return dirName;
				}
			}
		}
		catch (Exception)
		{
		}

		return ExtractLevelTitle(json, SceneManager.GetActiveScene().name);
	}

	// 这条路径是不是 Steam 创意工坊订阅下来的谱面（…\steamapps\workshop\content\<appid>\<id>\…）。
	// 工坊谱面一律不就地改写 —— 那是别人的谱，改写会破坏订阅内容。
	private static bool IsWorkshopPath(string path)
	{
		if (string.IsNullOrEmpty(path))
		{
			return false;
		}

		try
		{
			string full = Path.GetFullPath(path).Replace('/', '\\');
			return full.IndexOf(@"\steamapps\workshop\content\", StringComparison.OrdinalIgnoreCase) >= 0;
		}
		catch (Exception)
		{
			return false;
		}
	}

	private static string DirectoryOf(string path)
	{
		try
		{
			if (string.IsNullOrEmpty(path))
			{
				return null;
			}

			string full = Path.GetFullPath(path);
			if (Directory.Exists(full))
			{
				return full;
			}

			// levelPath 指向 .adofai 文件本身；不带扩展名时视为已是目录。
			// 注意：这个文件此刻可能已经不在磁盘上（被移动 / 改名 / 还没落盘），
			// 不能因此就把「文件路径」当目录用 —— 那样音乐和图片会一张都找不到。
			return string.IsNullOrEmpty(Path.GetExtension(Path.GetFileName(full)))
				? full
				: Path.GetDirectoryName(full);
		}
		catch (Exception)
		{
			return null;
		}
	}

	internal static string ExportLevelZip()
	{
		if (modEntryInstance == null)
		{
			return "模组尚未完成加载，无法导出。";
		}

		try
		{
			float angleOffset;
			int actionCount;
			string json = GameBindings.GetLiveLevelDataJson(out angleOffset, out actionCount);
			if (json == null)
			{
				return "当前不在 scnGame 或无法读取关卡数据，无法导出。";
			}

			string baseName = LevelAssets.SanitizeName(ExtractLevelTitle(json, SceneManager.GetActiveScene().name));
			string exportsDir = Path.Combine(modEntryInstance.Path, "exports");
			Directory.CreateDirectory(exportsDir);

			// 用户要求：导出 zip 先弹「另存为」选输出路径。取消 = 中止；对话框不可用（非 Windows）才退回自动路径。
			string suggested = baseName + "_pack.zip";
			string chosen = null;
			if (SaveFileDialog.Available)
			{
				chosen = SaveFileDialog.Ask("导出关卡 zip —— 选择保存位置", suggested, "关卡包 zip (*.zip)|*.zip|所有文件 (*.*)|*.*");
				if (chosen == null)
				{
					return "已取消导出（没有选择输出路径）。";
				}
			}

			string zipPath = chosen;
			if (string.IsNullOrEmpty(zipPath))
			{
				// 无对话框环境的兜底：沿用旧行为导到 exports\，带时间戳防覆盖。
				zipPath = Path.Combine(exportsDir, baseName + "_pack_" + DateTime.Now.ToString("yyyyMMdd_HHmmss") + ".zip");
			}
			else if (!zipPath.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
			{
				zipPath += ".zip";
			}

			LevelAssets.Report report = LevelAssets.PackZip(json, zipPath, baseName + ".adofai", DirectoryOf(GameBindings.GetLiveLevelPath()), GameBindings.GetCurrentSongClip(), ExtraAssetFolder());
			string message = "已打包（音乐：" + report.AudioNote + "，" + LevelAssets.ImageSummary(report)
				+ "，事件 " + actionCount + " 个，大小 " + new FileInfo(zipPath).Length + " 字节）：" + zipPath;
			LogDev(message);
			return message;
		}
		catch (Exception ex)
		{
			LogDev("导出 zip 失败：" + ex.Message);
			return "导出 zip 失败：" + ex.Message;
		}
	}

	private static string ExtractLevelTitle(string json, string fallback)
	{
		Match match = Regex.Match(json ?? string.Empty, "\"song\"\\s*:\\s*\"([^\"]*)\"");
		string title = match.Success ? match.Groups[1].Value : null;
		if (string.IsNullOrWhiteSpace(title))
		{
			title = fallback;
		}

		return string.IsNullOrWhiteSpace(title) ? "level" : title;
	}

	internal static string ExportCurrentLevelData()
	{
		//IL_001e: Unknown result type (might be due to invalid IL or missing references)
		//IL_0023: Unknown result type (might be due to invalid IL or missing references)
		if (modEntryInstance == null)
		{
			return "模组尚未完成加载，无法导出。";
		}
		string text;
		try
		{
			text = SceneManager.GetActiveScene().name;
		}
		catch (Exception)
		{
			text = "scene";
		}
		float angleOffset;
		int actionCount;
		string text2 = GameBindings.GetLiveLevelDataJson(out angleOffset, out actionCount);
		int eventCount = 0;
		string text3;
		if (text2 == null)
		{
			try
			{
				text2 = GameBindings.CreateOfficialEditorJson(text, null);
				text3 = "编辑器副本";
			}
			catch (Exception ex2)
			{
				return "导出失败（当前既不在 scnGame，也没有可提取的官谱副本）：" + ex2.Message;
			}
			try
			{
				// v2.50.102：谱面自带 SetSpeed 事件时不再扫描 —— 扫描读的是「已应用原版变速后」的累计速度，
				// 再按变化点写一遍相对倍率 = 把每个变速点乘两次（CI-X 实测 7 个变速格全被叠了一遍）。
				if (text2.IndexOf("\"SetSpeed\"", StringComparison.Ordinal) >= 0)
				{
					text3 = text3 + "（谱面自带速度事件，未扫描）";
				}
				else
				{
					text2 = SceneFloorEventExporter.AddLoadedFloorEvents(text2, modEntryInstance.Logger, out eventCount);
					if (eventCount > 0)
					{
						text3 = text3 + "（全格扫描补 " + eventCount + " 个 SetSpeed）";
					}
				}
			}
			catch (Exception ex3)
			{
				LogDev("全格事件扫描失败：" + ex3.Message);
			}
		}
		else
		{
			text3 = "运行时 scnGame.levelData";
		}
		string text4 = Path.Combine(modEntryInstance.Path, "exports");
		Directory.CreateDirectory(text4);
		string text5 = DateTime.Now.ToString("yyyyMMdd_HHmmss");
		string text6 = Path.Combine(text4, text + "_" + text5 + ".adofai");
		LevelAssets.Report assetReport = LevelAssets.CopyToDirectory(text2, text4, DirectoryOf(GameBindings.GetLiveLevelPath()), GameBindings.GetCurrentSongClip(), ExtraAssetFolder());
		if (assetReport.Json != text2)
		{
			text2 = assetReport.Json;
		}
		File.WriteAllText(text6, text2, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
		int num = actionCount + eventCount;
		string text7 = "已导出 " + text + "（来源：" + text3 + "，全局偏移 " + angleOffset.ToString("0.##") + "，事件数 " + num
			+ "；音乐 " + assetReport.AudioNote + "，" + LevelAssets.ImageSummary(assetReport) + "）：" + text6;
		LogDev(text7);
		return text7;
	}

	private static bool OnUnload(ModEntry modEntry)
	{
		//IL_0080: Unknown result type (might be due to invalid IL or missing references)
		//IL_008b: Expected O, but got Unknown
		//IL_00a6: Unknown result type (might be due to invalid IL or missing references)
		//IL_00b1: Expected O, but got Unknown
		//IL_0095: Unknown result type (might be due to invalid IL or missing references)
		//IL_009f: Expected O, but got Unknown
		//IL_00d1: Unknown result type (might be due to invalid IL or missing references)
		//IL_00dc: Expected O, but got Unknown
		//IL_00c0: Unknown result type (might be due to invalid IL or missing references)
		//IL_00ca: Expected O, but got Unknown
		//IL_00fc: Unknown result type (might be due to invalid IL or missing references)
		//IL_0107: Expected O, but got Unknown
		//IL_00eb: Unknown result type (might be due to invalid IL or missing references)
		//IL_00f5: Expected O, but got Unknown
		//IL_0118: Unknown result type (might be due to invalid IL or missing references)
		//IL_0122: Expected O, but got Unknown
		// v2.50.75：面板皮肤是运行时 new 出来的贴图（HideFlags.HideAndDontSave，
		// 不会被自动回收），卸载时得自己销毁，否则热重载模组会一批批地漏。
		UmmTheme.Dispose();
		Enabled = false;
		runtimeState?.RestoreAll();
		GameplayOverrides.RestoreAll();
		QualityOfLifeOverrides.RestoreAll();
		PracticeAndVisualTweaks.RestoreAll();
		PlanetVisualTweaks.Reset();
		UnconnectedFeatures.RestoreAll();
		gameTitleOverride?.Restore();
		frameRateOverride?.Restore();
		GameInputBlocker.Restore();
		CameraKeepInView.Reset();
		CameraTrackMoveFollow.Reset();
		islandManager?.Shutdown();
		unityExplorerLoader?.Shutdown();
		if ((Object)sceneExplorer != (Object)null)
		{
			Object.Destroy((Object)sceneExplorer);
		}
		if ((Object)judgementIndicator != (Object)null)
		{
			Object.Destroy((Object)((Component)judgementIndicator).gameObject);
		}
		if ((Object)unconnectedOverlay != (Object)null)
		{
			Object.Destroy((Object)((Component)unconnectedOverlay).gameObject);
		}
		Harmony val = harmony;
		if (val != null)
		{
			val.UnpatchAll(modEntry.Info.Id);
		}
		return true;
	}
}
