using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    public sealed class Settings : UnityModManager.ModSettings
    {
        public bool EnableIsDev;
        public bool EnableAutoDemo;
        public bool EnableOldAuto;
        public bool EnableImmortal;
        public bool EnableDebug;
        // v2.50.90 接线：这个开关以前是**空的** —— 面板能点，但全项目没有任何代码读它
        // （`OfficialEditorService.IsCurrentSceneOfficialCopyCandidate` 把 scnGame 硬排除，普通官谱永远不满足候选）。
        // 现在按「哪一类官谱」分两档，见 IsCurrentSceneOfficialCopyCandidate：
        //   开 = 普通官谱（1-1 … 12-X / B-X 这类，以及万一跑在 scnGame 里的官谱）：暂停菜单里出
        //        「关卡编辑器」按钮，点它提取到关卡库再进编辑器；
        //   关 = 两条入口（面板按钮 / 暂停菜单）都拒绝普通官谱；特殊官谱仍由 EnableNeoCosmosEditor 管。
        // 默认开启：接线前它无论如何都不生效，所以「默认启用的既有行为」是普通官谱也能进编辑器。
        public bool EnableOfficialLevelEditor = true;
        // 一次性迁移标记：接线前 Settings.xml 里的 false 只可能来自字段默认值（用户即使点开过也没有效果），
        // 首次运行本版时抬成 true；之后用户在面板手动关掉的会被保留。
        public bool OfficialLevelEditorWiredMigrated;
        // v2.50.94：官谱提取后「再开一遍」。默认开启。
        // 起因：从官谱场景进编辑器只能走「切场景 + levelToOpenOnLoad」，而编辑器 Start() 里
        // `SwitchToEditMode()` 会抢在读盘前面同步执行（39826-39830），编辑态是按上一个场景的数据定的
        // ⇒ 得手动再开一遍才正常。开启后等首次读完盘，再用与「换算成 3 球」完全相同的
        // `scnEditor.OpenLevel(path)` 开第二遍。关掉 = 回到「只打开一次」。
        public bool ReopenOfficialLevelInEditor = true;
        public bool EnableGameplayOverrides;
        public bool EnableSpeedOverride;
        public bool EnableBpmOverride;
        public bool EnableBallCount;
        public bool EnableTripleBall;
        public float TripleBallAngleScale = 0.5f;
        // 球数互转（参照 planetamountconvert 算法）：起始球数与目标球数。
        public int PlanetConvertFrom = 2;
        public int PlanetConvertTo = 3;
        // 换算结果的角度吸附到「N 球允许的角度网格」（网格步长 = 90 / 目标球数，3 球 = 30°）。
        // **默认关闭（v2.49.6 起）—— 实测开它会直接改坏节奏，不是"锦上添花"。**
        // 依据：换算写回的角度是「从上格递推重建」的（PlanetConverter.ComputeAngle 末段），
        // 于是成品的每格旋转量恰好等于 swept_target = degree - invAngle，而 degree 由源谱 swept
        // 乘 rate 得到。所以「每格旋转量 = rate × 源谱旋转量」这条时间轴不变量，**只有在 degree
        // 不被改动时才成立**。吸附把 degree 挪到 30° 网格上 → 每格旋转量偏移最多 15°，逐格累积。
        // 实测 CETX-X（CE-TX Dramatic Entrance!，1132 格）：
        //   不吸附   = 516.667 拍 / 132.250 s  ← 与源谱 775.000 拍 / 132.375 s 严格对齐
        //   吸附(旧 even) = 1002.167 拍 / 268.797 s（243 格被当成 2 拍掉头）
        //   吸附(新 away) =  556.667 拍 / 143.500 s（+8.4%，成品比原曲长 11 秒 → 全程错位）
        // 之前注释里"网格外角度游戏里无法正确落地"的判断是错的：不吸附的产物有 317 格落在网格外，
        // 但它与源谱时长严格一致、可正常游玩。保留此开关仅供诊断对比，不要打开。
        public bool PlanetConvertSnapToLattice;
        // 一次性迁移标记：v2.49.6 之前本字段默认 true 且面板上没有入口，Settings.xml 里存的
        // true 只可能来自旧默认值 → 首次运行本版时压回 false；之后手动写 true 的会被保留。
        public bool PlanetConvertSnapToLatticeMigrated;
        // 换算时是否原样保留「重复事件（RepeatEvents）」的结构。默认 true。
        // 参考实现把 repetitions（重复次数，是个「个数」）也按时间倍率缩放，128 次变成 85.33 次，
        // 引擎按取整只触发 85 次 → 被重复复制出来的 Twirl（编辑器里的红旋转）等事件整批少 1/3。
        // 开启后：次数原样保留，只把按拍计的 interval 乘 rate（1 拍在成品里 = 1/rate 格）。
        // 关闭 = 回到参考算法行为（次数也乘 rate）。
        public bool PlanetConvertPreserveRepeats = true;
        // 区间转换（spec 第 7 条）：留空 = 整谱转换。
        // 写法：1:100:3（第 1..100 格 → 3 球）、50::（第 50 格到末尾 → 目标球数）、
        //       多段用逗号分隔、后面的覆盖前面的；区间外保持原球数。
        public string PlanetConvertRanges = "";
        // 换算时把作者运镜的 position 偏移按「新几何」旋转（v2.50.4）。默认 true。
        // 依据（ffxCameraPlus.StartEffect 反编译）：Tile/Global/Player 的 position 偏移都在世界轴上
        // 直接相加（finalPos = 偏移 + 方块世界坐标），不随轨道朝向旋转；而换算不变量是
        // 「成品每格旋转量 = rate × 源谱」，同一格的轨道走向在换算后可能完全不同
        // （两球往上、三球向下）→ 作者按旧布局取的景必须把偏移向量旋到新方向，镜头才跟着轨道走。
        public bool CameraAdaptLayout = true;
        // v2.50.10「彻底跟球」（用户拍板）：作者运镜把球丢出画面很长的演出（如 CI-X 开场 29 拍看
        // 「灵魂」飞天）——换算时直接改写成 relativeTo=Player + position=[0,0]，镜头回锚到球持续跟随。
        // 只改「球出画 ≥ AuthorPerfMinBeats 成品拍」的长演出；短的急甩 / 快速过场仍原样保留。
        public bool AuthorPerfFollowBall = true;
        public float AuthorPerfMinBeats = 8f;
        // 「从文件夹加载关卡」：上次用过的文件夹路径。该文件夹里的 main.adofai（或任意 .adofai）会被
        // 直接交给关卡编辑器打开，于是「文件夹里的图片 / 音频」就是这张谱的资源，换算时一起带走
        // （不必先加载谱面、再去别处找素材）。留空 = 用 Worlds 关卡库里的关卡夹。
        public string LoadLevelFolderPath = "";
        // 素材目录（v2.49.4）：谱面自己的文件夹里找不到图片/音乐时，再来这个目录按文件名找一遍。
        // 为什么需要它：官谱（CI-X 等）常常只有一份 JSON 摆在别处（如游戏根目录），图片和音乐却在
        // 另一个下载文件夹里。不带素材目录时 300 多张图会全部「缺」→ 换算产物里装饰全部拿不到贴图 →
        // 游戏退回占位图，而 scale 是按真实贴图（有的只有 69 字节）调的，于是尺寸离谱（巨大白块/黑点阵）。
        // 留空 = 只用关卡自己的文件夹。
        public string ExtraAssetFolder = "";
        public int MsJudgeMode = 0;       // 毫秒判定（手机版）模式：0=关闭 1..5 见 MsJudgement.ModeOptions
        public bool EnableBallColors;
        public bool EnableJudgmentWindow;
        public bool EnableJudgmentText;
        public float PlaybackSpeed = 1f;
        public float BpmOverride;
        public bool EnableBallCustomization;
        public int BallCount = 2;
        public float BallOneR = 0.95f;
        public float BallOneG = 0.2f;
        public float BallOneB = 0.2f;
        public float BallTwoR = 0.2f;
        public float BallTwoG = 0.65f;
        public float BallTwoB = 1f;
        public float JudgmentWindowScale = 1f;
        public string MissText;
        public string PerfectText;
        public string EarlyText;
        public string LateText;
        public bool EnableNeoCosmosEditor = true;
        public bool EnableGameTitle;
        public string GameTitleText = "Alpha Build";
        public bool EnableAprilFoolJoker;   // 愚人节方块（立方体模式）
        public bool EnableAprilFoolSwirl;   // 愚人节漩涡（螺旋方向反转）
        // v2.50.100：接管回来了（v2.50.99 删过一版，理由是错的）。
        // 面板上只留一个「解除帧率限制」开关；下面这两个值仍然从这里读，想改就改 Settings.xml：
        //   EnableFrameRateOverride  总开关（开 = 关 VSync + 按 TargetFrameRate 限帧）
        //   DisableVSync             开 = 把 vSyncCount 写成 0（垂直同步会把帧率压在刷新率上）
        //   TargetFrameRate          ≤0 时按 1000 处理
        // 判据：游戏本体默认 VSync=1 / targetFrameRate=10000（见 FrameRateOverride.cs 头注的日志原文）。
        public bool EnableFrameRateOverride;
        public bool DisableVSync = true;
        public int TargetFrameRate = 1000;

        public bool EnableIslandManager;
        public int IslandType;
        public bool IslandVisible = true;
        public bool UnlockIsland;
        public string IslandDisplayName;
        public string IslandTexturePath;
        public string IslandMusicPath;
        public string IslandTargetWorld;
        public string IslandTargetScene;
        public float IslandOffsetX;
        public float IslandOffsetY;
        public float IslandR = 1f;
        public float IslandG = 1f;
        public float IslandB = 1f;
        public bool EnableCustomIsland;
        public int CustomTemplateIsland;
        public string CustomIslandName = "自定义岛屿";
        public string CustomIslandWorlds = "1,2,3";
        public string CustomIslandTexturePath;
        public string CustomIslandMusicPath;
        public float CustomIslandOffsetX = 20f;
        public float CustomIslandOffsetY;
        public float CustomIslandR = 1f;
        public float CustomIslandG = 1f;
        public float CustomIslandB = 1f;
        public int LevelTargetType;
        public string LevelTarget;
        public int JumpIslandType;
        public bool JumpToCustomIsland;
        public bool EnableVisualIslandEditor;
        public bool PortalOnCustomIsland;
        public int PortalTargetType;
        public string PortalTarget;
        public string PortalIconPath;
        public float PortalOffsetX;
        public float PortalOffsetY;
        public string IslandLinkVariable = "A";
        // v2.50.53：岛屿编辑（按 M）时「球要不要动」。默认 true = 原行为：球固定在进入编辑时的
        // 位置，不被场景动画 / 移动输入推走（IslandManager 每帧写回）。关闭 = 球交给场景正常驱动，
        // 会跟着音乐 / 动画继续走；重新勾上时按「当前」位置重新固定（不跳回进入编辑时的旧位置）。
        public bool IslandEditorPinBall = true;

        // ===== 可访问性 & 练习（3.4.0 提案） =====
        // 总开关；关闭则全部还原。
        public bool EnableAccessibility;
        // 已接运行时：游玩时把背景压黑/隐藏（重开关卡生效）。
        public bool EnableBackgroundDim;
        // 已接运行时：Hitsound 音量（全局，0-150）。
        public int HitsoundVolume = 100;
        // 已接运行时：色弱友好球轨配色覆盖（重开关卡生效）。形状编码为待接项。
        public bool EnableColorblindPalette;
        public float ColorblindTrackR = 0.95f;
        public float ColorblindTrackG = 0.20f;
        public float ColorblindTrackB = 0.20f;
        public float ColorblindSecondaryR = 0.20f;
        public float ColorblindSecondaryG = 0.65f;
        public float ColorblindSecondaryB = 1f;
        // 待接游戏运行时 API：
        public bool EnableColorblindShapes;   // 形状双编码（颜色之外再加图标轮廓）
        public bool EnableReducedMotion;      // 减弱动态/闪光/屏幕震动
        public bool EnableHudHide;            // 隐藏 HUD 计数 / BPM
        public bool EnablePerKeyHitsound;     // 逐判定键独立 hitsound + 音量
        public bool EnableKeyRemap;           // 完整按键重映射（含左右手各控一组球）
        public bool EnableSegmentLoop;       // 选 A-B 楼层反复练
        public int LoopStartFloor = 1;        // 段落循环：起点楼层
        public int LoopEndFloor = 32;         // 段落循环：终点楼层（到达即跳回起点）
        public bool EnableLatencyCalibration; // 音频/视觉延迟自动校准向导
        public bool EnableTrailAdjust;        // 行星拖尾长度/粗细
        public float TrailScale = 1f;
        // v2.50.110：玩家侧视觉调节。四项都默认「原样」（开关关 / 倍率 1），
        // 不写迁移 —— 新字段的反序列化零值就是原样，用户 Settings.xml 里没有这些键也不会改变外观。
        public bool HideBallRing;             // 去球环：只关 ring 的 LineRenderer，不动判定/演出
        public bool EnableBallVisualScale;    // 球大小倍率开关
        public float BallVisualScale = 1f;    // 球大小倍率（0.1~3，作用于 scrPlanet.planetScale）
        public bool EnableBallVisualAlpha;    // 球+粒子透明度开关
        public float BallVisualAlpha = 1f;    // 球主体/glow/表情透明度（0~1）
        public float BallParticleAlpha = 1f;  // 核心粒子/火花透明度（0~1）
        public bool EnableTrailAlpha;         // 拖尾透明度开关
        public float TrailAlpha = 1f;         // 拖尾粒子透明度（0~1）
        public bool EnableCustomBallTexture;  // v2.50.112：自定义球主体贴图（PNG → _PlanetTex，11 帧图集）
        public string CustomBallTexturePath = ""; // PNG 绝对路径或相对模组目录
        public bool EnableLevelNotes;         // 谱面内笔记/标记图层

        // ===== 已接入项的参数（3.4.0 补充） =====
        // 按键重映射：逗号分隔的 KeyCode 名称（大写不敏感）。
        public string RemapLeftKeys = "Q,W,E,R,T,A,S,D,F,G,Z,X,C,V,B";
        public string RemapRightKeys = "Y,U,I,O,P,H,J,K,L,N,M,Comma,Period,Slash";
        public string RemapConfirmKeys = "Space,Return";
        // 逐判定键独立 hitsound：HitSound 枚举序号（1=Kick 2=Shaker 3=Sizzle ... 12=ReverbClack 13=Hat）。
        public int LeftHandHitsound = 1;
        public int RightHandHitsound = 2;
        // 延迟校准（毫秒）。输入延迟写入 currentPreset/Persistence.inputOffset；视觉延迟写入 Persistence.visualOffset。
        public int CalibrationInputOffsetMs;
        public int CalibrationVisualOffsetMs;
        public float CalibrationBpm = 120f;
        // 谱面内笔记：每行 "楼层|文字"。
        public string LevelNotesData = "";

        // ===== 跟球运镜（只在「换算成 3 球」时随导出谱面一起生成，没有独立入口） =====
        // 初始镜头缩放（%，对应 MoveCamera.zoom；0 = 不改缩放）。
        public float CameraFollowZoom = 100f;
        // 跟随事件的墙钟间隔（秒）：轨道越快，两事件之间的格数自动越多。
        public float CameraFollowIntervalSeconds = 1f;
        // 生成前是否清空谱面原有 MoveCamera 事件（避免与原作者运镜打架）。
        public bool CameraFollowClearExisting = true;
        // 谱面自带运镜时是否保留它、不生成跟球运镜（默认 true）。
        // 原作者的手工运镜（含 rotation 旋转、relativeTo 跟随目标）是谱面演出的一部分，
        // 整段清掉会直接抹掉这部分观感（实测 CI-X 81 个、XS-X 238 个带 rotation 的运镜被删成 0），
        // 所以默认为「有作者运镜就整段尊重它」；只有本来没有运镜的谱面才补跟球运镜。
        public bool CameraFollowPreserveOriginal = true;
        // 视角自适应：BPM 越高视角越大（游戏内 orthographicSize 正比于 zoom，zoom 越大可见范围越大）。
        // 参考 BPM：当前 BPM 等于它时，视角正好是 CameraFollowZoom。
        public float CameraFollowBpmReference = 120f;
        // 自适应强度：0 = 视角恒定；1 = 视角与 BPM 成正比（此时屏幕内可见的轨道秒数恒定）。
        public float CameraFollowBpmZoomStrength = 1f;
        // 视角上下限（%），防止极端 BPM 下视角失控。慢速段的下限按用户要求为 125。
        public float CameraFollowZoomMin = 125f;
        public float CameraFollowZoomMax = 200f;
        // 视角是否等第一个变速（SetSpeed）之后再开始写：开头保持游戏默认视角（用户要求）。
        public bool CameraFollowZoomWaitFirstSpeed = true;
        // 「出画面兜底」检测：两个跟随事件之间，球最多允许落后画面中心多远（占可视半高的比例）。
        // 可视半高（格）= CameraFollowBaseOrthoSize × 当前 zoom / 100；相邻格间距恒为 1 格，
        // 所以两事件之间跨了 N 格 = 镜头最多可能落后 N 格（BPM 越高、间隔越久，跨得越远）。
        // 一旦可能落后到超过这个比例，就提前补插一个跟随事件，保证球始终留在画面里。
        // 0 = 关闭检测（旧行为：只按时间间隔补事件）。
        public float CameraFollowKeepInView = 0.8f;
        // 基准可视半高：zoom = 100 时画面纵向能看到的格数（游戏基准 orthographicSize = 5）。
        public float CameraFollowBaseOrthoSize = 5f;

        // ===== 「球跑出画面就把镜头拉回球」（游玩时实时检测，独立于上面的生成规则） =====
        // 换算后的谱面里镜头归作者运镜 / 跟球运镜管；偶尔球会被留在画面外（大跳段、带旋转的镜头、
        // 间隔很大的静态镜头）。打开后每帧检测：球不在镜头可视范围里、且球正在移动、持续超过
        // CameraKeepInViewGraceSeconds 秒 → 借游戏自己的跟球逻辑（followMode + UpdateFollowCam）
        // 把镜头平滑拉回球；下一个 MoveCamera 事件会照常接管，所以不会永久改掉作者的运镜。
        // 球静止时（暂停 / 编辑器里静看谱面）不抢镜头。
        public bool EnableCameraKeepInView = true;
        // 判定「在画面内」的余量：球要落在可视范围的这个比例以内才算安全（0.9 = 四周留 10% 边距）。
        public float CameraKeepInViewMargin = 0.9f;
        // 连续出画面多久才动手（秒）。太短会和作者的镜头补间打架。
        public float CameraKeepInViewGraceSeconds = 0.3f;
        // 两次「拉回镜头」之间的最短间隔（秒）。
        public float CameraKeepInViewCooldownSeconds = 0.6f;
        // ===== 「球不要碰到画面边缘」贴边缓和（v2.50.3，用户要求）=====
        // 球超出 CameraKeepInViewMargin 矩形（但还在画面里）时，每帧给镜头一个**平滑的小位移**
        // 把球推回余量矩形内 —— 不开 followMode、不抢作者运镜（作者运镜接管时也生效）。
        // 每帧游戏都会把 camobj 摆回权威位置，所以这里的偏移不会累积。
        // 「球出画面兜底」（上面的拉回）降级为最后手段：贴边缓和几个帧内就能把球推回去，
        // 拉回根本不会被触发 —— 之前「拉回 ↔ 平移」打架的「乱跳」就是这么消失的。
        public bool EnableCameraEdgeGuard = true;
        // 贴边缓和的平滑时间常数（秒）。越小跟得越紧、越大越柔。
        public float CameraEdgeGuardSmoothSeconds = 0.2f;

        // ===== 「导入三球时」运镜体检：球会被留在画面外的地方改成跟随玩家 =====
        // 换算成 3 球时静态推演整张谱的运镜：相邻格间距恒为 1 格、每格 1 拍，所以
        // 「上一个运镜锚点到当前事件跨了几格」就是镜头最多可能落后球几格；一旦逼近可视半高
        // （= CameraFollowBaseOrthoSize × 当前 zoom / 100 格），球必然跑出画面。实测三球关卡里
        // 这个空档最大到 12 / 16 / 89 / 106 格，而可视半高只有 5 格 —— 这就是「球跑出画面」的主因。
        // 处理两条：
        //   (1) 空档过大 → 在这段沿途按不超过阈值的步长补插「跟随玩家」事件（不动作者原事件）；
        //   (2) 运镜自身 position 偏移过远 → 把该事件改成跟随玩家（保留 duration / zoom / 旋转 / ease）。
        // 只动「会出画面」的地方，其余作者运镜原样保留。**固定随「换算成 3 球」一起跑**（v2.49.0 起
        // 不再有开关 —— 运镜修复是换算本身的一部分，不靠用户记得去打开）。
        // 新增 / 替换出来的跟随事件统一提前 CameraAudit.LeadBeats 拍就位，让镜头先到、球不出画。
        // 球最多允许离上一个运镜锚点多远（占可视半高的比例），语义同 CameraFollowKeepInView。0 = 关闭。
        public float CameraAuditMargin = 0.8f;
        // 是否处理「相机被支开看远处」的运镜（判据 2）。
        // **v2.49.9 起默认 false**：这一条处理的是「作者把镜头拉远看全景」的演出，
        // 用户要求「保留作者演出」，所以默认改成不替换它（想回到旧行为再设 true）。
        public bool CameraAuditFixFarCamera = false;
        // ===== 作者运镜怎么处理（v2.49.8 引入，v2.49.9 改语义）=====
        // 用户先要求「保留作者的运镜直到出图形」，随后又反馈「一下作者一下修改的，很乱」，
        // 最终拍板的落地方式是：**保留作者的演出 + 模组只补满作者没事件可管的空档**。
        // true（默认）= (a) 作者的运镜事件一个都不删、不替换（含「拉远看全景 / 带旋转」的演出）；
        //               (b) 但作者事件之间的空档照旧补插跟球事件（按轨道方向前瞻），整谱不留空档；
        //               (c) 游玩时的「球出画面就拉回」兜底在作者演出期间让路（否则就是「一下作者一下修改」）。
        // false = 旧行为：连「支开过远的运镜」也一起替换成跟随玩家。
        // 模组自己生成的跟球运镜（relativeTo=Player + position 偏移很小 + 无旋转）不会被误判成作者演出。
        public bool CameraRespectAuthor = true;
        // 「作者演出」那一格之后允许的额外空档倍率：作者拉远看图形时镜头本来就该停住，
        // 所以它后面这一段用 CameraAuditMargin × 这个倍率 才动手补插，免得把演出剪短。
        // 1 = 不额外放宽（和普通锚点一样）。
        public float CameraAuditAuthorHold = 2.5f;
        // ===== 运镜按轨道方向前瞻（v2.49.9，补空档时用）=====
        // 跟随事件不再固定 position=[0,0]（球永远压在正中），而是沿「球接下来要走的方向」把镜头
        // 往前推 LeadOffset 格，球稍微靠后一点、前方轨道多露一点（用户要求「根据轨道的朝向、方向
        // 自己决定运镜，要让球在镜头，记得自然一点」）。0 = 关闭前瞻（回到 position=[0,0]）。
        // v2.50.11 起默认 0（用户口径「球尽量居中 / 彻底跟球」——±1.5 格的前瞻让球在整个跟球
        // 路段持续偏离中心，正是「视角偏」的持续性来源；要前瞻可在面板 / Settings.xml 调回）。
        public float CameraFollowLeadOffset = 0f;
        // 前瞻时往「前方多少格」取方向（取那一点与当前格的连线方向）。
        public int CameraFollowLeadLookahead = 4;
        // 前瞻上限还会被「当前视角」压住：最多推到可视半高的这个比例，保证球一定还在画面里。
        public float CameraFollowLeadMaxRatio = 0.25f;

        // ===== 强制视角的过渡自然化（v2.50.14，用户口径「强制的视角要提前做的自然一点，
        // 不然到有些地方就会疑惑闪左疑惑闪右」）=====
        // 实测 Nightingale 成品 floor 1368→1369：作者 26.7 拍长推把镜头送上 24 格高空，补插的跟球
        // 在下一格用 3 拍拽回 —— 24 格急拽就是「疑惑闪一下」；堆叠运镜相邻段的进段 / 回中事件
        // 也会 1 格内打架（floor 324 [0,-1] 与 325 [0,0]）。
        // 修三处：①补插跟球的补间时长下限（滑向球而不是拽向球）；②补插跟球缓动 OutQuad
        // （立刻起步、接近球时减速）；③「彻底跟球」回锚 1 拍 → AuthorPerfReturnBeats。
        // 补插跟球的补间时长下限（拍）。跟随是状态型事件，补间结束就停在球上持续跟随，
        // 这里的时长只决定「过渡有多急」；被下一个同目标事件重定向时从当前位置继续滑。
        public float CameraFollowTransitionBeats = 6f;
        // 补插跟球的缓动曲线（游戏 ease 枚举名）。OutQuad = 立刻起步、接近球时减速，最不「闪」。
        public string CameraFollowTransitionEase = "OutQuad";
        // 「彻底跟球」改写后的回锚时长（成品拍）。1 拍 = 急拽；4 拍 = 球出画多等一小会儿换回中不闪。
        public float AuthorPerfReturnBeats = 4f;

        // ===== 「密区规整化」（v2.50.18 建，v2.50.19 起默认关）=====
        // 几何重铺：密缠段用三段等曲率圆弧重铺。⚠ v2.50.19 实锤（反编译 31175-31190 + CI-X 对拍）：
        // 游戏按「每格转角」算拍数（swept = mod(180-转角-inv,360)/180），重铺改转角 = 改拍数 ——
        // CI-X 实测 209 格转角被改、208 格拍数被改、全谱净 +34.6 拍（音乐对齐被推走）。
        // 「格数不变 ⇒ 节拍不变」这个旧假设是错的。要节奏绝对准就别开这个；
        // 开着 = 接受「形状变了、对拍跟着偏」的取舍（自己明确的 opt-in）。
        public bool EnableRegionRegularize = false;
        // 每格转角上限（度）：解出来的弧需要更急的转角就放弃这段（硬铺会很难看）。
        public float RegionRegularizeMaxTurn = 70f;
        // 倍频快速通过：重铺没接住的密区，进段 SetSpeed(Multiplier ×M) / 出段 ×(1/M)，
        // 整段统一变速快速走出（节奏模式不变，音乐对齐会偏 —— 用户点名的取舍）。
        public bool EnableRegionSpeedUp = true;
        public float RegionSpeedMultiplier = 2f;
        // v2.50.23 用户口径「如果两球的某段轨道 <=200，那三球版就用原速和轨道」：
        // 按**两球源谱**口径逐段判——源谱 BPM = 换算成品有效 BPM ÷ rate（2→3 即 ÷ 2/3）。
        // ≤ 此值的密区段不倍频不重铺（原速原轨道，淡出照插）；> 此值才进 A/B 候选。
        public float SpeedUpSourceBpmMin = 200f;

        // ===== 「轨道密度高就插轨道出现 / 消失事件」（v2.49.9）=====
        // 让方块逐格出现、走过之后消失的是 AnimateTrack（**不是** Hide：Hide 只管判定文字与方块图标）。
        // AnimateTrack 是状态型事件：一段密区只需要「进区开、出区关」两个事件。
        // 判据：某格的拥挤度 = 半径内「索引差 > Skip」的格数；拥挤度 >= MinCrowd 视为密格，
        // 连续密格 >= MinRun 构成一段。默认阈值按 31 张真实谱面标定（tools/_dens2499.py）：
        // 只覆盖 12.6% 的格、命中一半的谱面 —— 也就是只动「糊在一起」的地方。
        public bool EnableTrackDensityAnim = true;
        // 近距判定半径（格）。相邻格间距恒为 1，1.25 = 「非相邻但几乎贴在一起」。
        public float TrackAnimRadius = 1.25f;
        // 半径内至少这么多格才算密格。
        public int TrackAnimMinCrowd = 3;
        // 密区至少连续这么多格才值得插事件。
        public int TrackAnimMinRun = 24;
        // 出现 / 消失动画的提前 / 延后量（单位：拍）。1 格在换算后的三球谱里是 2/3 拍。
        // v2.50.3 起改为**按密度自适应**：实际拍数在 TrackAnimBeatsMin ~ TrackAnimBeatsMax 之间
        // 随密区峰值插值（这两个字段只在读旧配置时保留默认，不再直接使用）。
        public float TrackAnimBeatsAhead = 3f;
        public float TrackAnimBeatsBehind = 1.5f;
        // 「真重合」判定半径（格）：非相邻两格中心距 < 这个值 = 轨道真的叠在一起了。
        // 用户口径（v2.50.3）：**有轨道重合就不可以** —— 重合处必须淡出淡入，且拍数取最短档。
        public float TrackAnimOverlapRadius = 0.9f;
        // 淡出 / 淡入时长的两档端点，**单位：格**。v2.50.23 用户口径「淡出的格子时间就 0.5~3」——
        // 密度刚过阈值 → Max（3 格，最慢），越密越快，最密 → Min（0.5 格）。
        // 换算管线按倍率折算成拍：换算成品里 1 格 = rate 拍（2→3 球 rate = 2/3）。
        public float TrackAnimTilesMin = 0.5f;
        public float TrackAnimTilesMax = 3f;
        // v2.50.17 起淡出时长改按「格」配置（上方 Tiles 字段），这两个拍数字段不再直接使用
        // （保留只为 Settings.xml 反序列化兼容；旧拍数自定义值的迁移见 Main 的 TrackAnimTilesMigrated）。
        public float TrackAnimBeatsMin = 0.5f;
        public float TrackAnimBeatsMax = 2f;
        // 动画类型（必须是 TrackAnimationType / TrackAnimationType2 的枚举名）：
        // 出现可用 None/Assemble/Assemble_Far/Extend/Grow/Grow_Spin/Fade/Drop/Rise；
        // 消失可用 None/Scatter/Scatter_Far/Retract/Shrink/Shrink_Spin/Fade。
        public string TrackAnimAppear = "Fade";
        public string TrackAnimDisappear = "Fade";
        // v2.50.11 用户口径「要淡出就要淡 15 格，不要一段一段的」：淡出 / 淡入按**整块**插——
        // 相邻密段间隙 ≤ 6 格就并进同一块，不足 TrackAnimChunkTiles 格的块向后补齐；
        // 不再按带事件的格子把淡出切碎（隐藏只影响轨道外观，块内格子的事件照常触发）。
        public int TrackAnimChunkTiles = 15;
        // ===== v2.50.23 角度密度检测（用户口径「密度检测你用角度检测来推算出密不密，>=50 的密度就要淡出淡入」）=====
        // 密度 = 滑动 AngleWindow 格窗口内的**平均每格转角**（°/格；midspin 沿用上一方向）。
        // 直道 ≈ 0、正常段 29~49、缠绕团 40~58、最挤处 75+（CI-X 实测标定）。
        public float TrackAnimAngleDensity = 50f;
        public int TrackAnimAngleWindow = 8;
        // 密度插值上限：≥ 此值按最密档处理（淡出取 TilesMin、提前量取最大）。
        public float TrackAnimAngleDensityMax = 120f;
        // ===== v2.50.72 判密漏检根因修复（用户口径「轨道都挤在一起」「加强重叠段淡出」）=====
        // 换算把 angleData 整体 ×rate，角度密度随之 ×rate，但上面的 TrackAnimAngleDensity 是
        // 绝对值、没跟着缩放 ⇒ 换算件的密格检测系统性漏掉约 1/3（oyasmy 2→3 实测：原版密度均值
        // 86.7°/格、换算后 57.1°/格；阈值写死 50 → 729/1095 密格，按 50×2/3 → 1078/1095，与原版一致）。
        // 打开 = 判密阈值与插值上限都乘换算倍率（BeatsMin/Max 早就是这么做的）。
        public bool TrackDensityRateScaleAngleDensity = true;
        // 真重合（非相邻两格中心距 < TrackAnimOverlapRadius）也直接判密格 ——
        // 用户口径「有轨道重合了就不可以」。v2.50.23 改成纯角度口径后，角度够不上阈值的叠团不淡出；
        // 而换算会整体放大重叠（oyasmy 2→3 近距重叠对 1149 → 1946），这些团就漏在画面上。
        public bool TrackDensityOverlapCountsAsDense = true;
        // ===== v2.50.73/74 聚合（聚拢）只在真重合时用（v2.50.74 收到格级）=====
        // 用户口径「这个要适当，有淡出的话就不必要聚拢了，如果重叠才聚拢」。承接 v2.50.30 的
        // 「这些地方不用轨道聚合动画，只要淡出淡入就行」：密格段的**出现动画**从「一律 Assemble(聚合)」
        // 收窄为「只有真重合（非相邻中心距 < TrackAnimOverlapRadius）才聚合」；纯角度密度、几何上不重叠的
        // 密格改走 Fade 淡入（淡出仍按密度自适应）。v2.50.73 的段级判定会让整段被一个重合格拉成聚合
        // （换算件实测 84~88% 全谱聚合、淡入只剩 2~12%），v2.50.74 起改成**逐格**判定。
        // 关掉 = 退回 v2.50.72 的「凡判密就聚合」。
        public bool TrackDensityAssembleOnlyWhenOverlap = true;
        // ===== v2.50.76 密集处出现动画可选（用户口径「三球在轨道密集的地方可以选择用聚拢」）=====
        // 作用对象 = 密格中**真重合**的那批（v2.50.74 起会用聚拢的格）。三档：
        //   "Assemble"（默认，等同 v2.50.74 行为）/ "Assemble_Far"（分散·远）/ "Fade"（淡入，密集处不用聚拢）。
        // 不重合的密格不受本项影响（仍走 Fade）；关掉上面 AssembleOnlyWhenOverlap 时本项作用于全部密格。
        public string TrackDensityDenseAppear = "Assemble";
        // ===== v2.50.77 建 / v2.50.79 重做：聚拢档「到点才可见」=====
        // 根因：Assemble / Assemble_Far 的「未出现态」只由游戏 ffxFloorAppearPlus.FloorSetup 写进
        // transform，且**只补位置 / 旋转、不碰透明度**（只有 Fade 才补）；而 FloorSetup 只在
        // scrVfxPlus.ScrubToTime 里被调用，PrepVfx 又**只在 seqID == 0 时**才 ScrubToTime(0f)
        // ⇒ 编辑器里「选中某一格再按播放」（scnEditor.Play 把选中格 seqID 传下去）或
        // remakeFloors == false 的入口，全谱 FloorSetup 一次都不跑 ⇒ 远处轨道原位、不透明、全程可见。
        // v2.50.79 改成三条互补链路（PrepVfx 时收集并压透明 + 每帧守护 + FloorSetup 兜底），
        // 不再依赖 seqID / ScrubToTime。打开 = 未到出现时刻的格子（含聚拢档）全谱不可见，
        // 球到前 tilesAhead 格才一边聚回来一边淡入；关掉 = 退回原版（散开即可见）。
        public bool TrackAppearHideAhead = true;
        // ===== v2.50.24 全谱通用淡出淡入 =====
        // v2.50.78 起这三个字段**已废弃**（管线不再读取，保留只为 Settings.xml 反序列化兼容）：
        // 全谱编舞的「朝前可见 / 走过消失」改由下面 TrackAnimAheadTiles / TrackAnimBehindTiles 统一控制。
        public float TrackAnimFadeOutBehind = 3f;
        public float TrackAnimFadeInAheadMin = 5f;
        public float TrackAnimFadeInAheadMax = 7f;
        public bool TrackAnimFadeOutBehindMigrated;
        // ===== v2.50.78 「不要一下子显示那么多」（用户口径「就是不要一下子显示那么多，哪怕是聚拢
        // 也不行」）=====
        // 全谱编舞（AnimateTrack 出现 / 消失动画）的**朝前可见格数**与**走过消失格数**，统一作用于
        // **所有段**（密格段的聚拢档 / 淡入档，以及其它段），不再分档、不再按密度插值。
        // 单位：**格**（换算管线按 rate 折成拍 —— 成品里 1 格 = rate 拍，2→3 球 rate = 2/3）。
        // 起因：旧参数是「其它段淡入提前 5~7 拍」≈ 球到前 7.5~10.5 格就全部出现，屏幕前方总是一大片；
        // 把密格段改成聚拢也救不了整体。现在默认球前 4 格出现、走过 2 格消失。
        public float TrackAnimAheadTiles = 4f;
        public float TrackAnimBehindTiles = 2f;
        // ===== v2.50.80 「短距离（15 格以内）里的轨道可以直接显示，不用动画」+「密度高淡出就快」=====
        // 用户口径（2026-10-09）：「在短距离（15格以内）里的轨道可以直接显示，不用动画，但是要看
        // 密度怎么样，密度高淡出就快」。追问「15 格量的是什么」→ 用户明确选「**轨道路径的段长**」。
        // 起因（第二个「太提前显示」的来源）：AnimateTrack 的 beatsAhead 是**逐格**生效的 ——
        // 一段只有 3 格的短段，它那 3 格会在「球到段首前 4 格」这个窗口里**全部**淡入完
        // （3 格 = 2 拍 < 4 格 = 2.67 拍）⇒ 整段在球还离着老远时就整条亮起来。
        // 短段（段长 ≤ TrackAnimShortSegTiles 格）改走「直接显示」：出现动画**仍用 Fade**，
        // 但提前量压到 TrackAnimDirectShowTiles 格 ⇒ 每格在球踩到前约这么多格才亮起。
        // v2.50.84：默认由 1 格抬到 **3 格**（用户「再早一点」，两块都提前）—— 1 格时那条亮起线
        // 贴着球走、观感仍是「踩到才冒出来」；3 格（2→3 球 = 2 拍）留出一点提前，仍算直接显示。
        // ⚠ **不能用 None 档**：反编译 67366 是 `if (animationType != TrackAnimationType.None)`
        // 才 `AddComponent<ffxFloorAppearPlus>()` —— None 档游戏**根本不挂出现组件**，既不隐藏、
        // 也绕过 v2.50.79 的运行时守护 ⇒ 那些格子从开局就全程可见（正好是「太提前显示」）。
        public bool TrackDensityShortSegDirectShow = true;
        public float TrackAnimShortSegTiles = 15f;
        public float TrackAnimDirectShowTiles = 3f;
        // 淡出时长是否跟着「段内密度峰值」自适应（密度高 → 淡出快）。范围**复用** TrackAnimTilesMin/Max
        // （默认 0.5 ~ 3 格，换算管线 ×rate 折成拍；2→3 球 = 0.33 ~ 2 拍）—— 也就是用户 2026-09-26
        // 定下的「淡出的格子时间就 0.5~3」那一档。关掉 = 全谱统一用 TrackAnimBehindTiles（v2.50.78 口径）。
        // v2.50.78 把消失也统一成固定值，等于把这条密度联动摘掉了；v2.50.80 按用户口径加回来。
        public bool TrackDensityFadeOutByDensity = true;
        // ===== v2.50.81 长段出现提前量「按速度取 5~10 拍」=====
        // 用户口径（2026-10-17）：「三球的重叠检测要看什么时候轨道加载来适当显示，然后显示要
        // 5 拍到 10 拍，主要是要看速度」。追问三点 → 明确：①这 5~10 拍量的是**提前多少拍开始出现**；
        // ②**BPM 越快取越多拍**（快谱 1 拍更短，多给拍数才够提前量）；③**只套长段**（> 短段门槛），
        // 短段仍走 TrackDensityShortSegDirectShow 的「直接显示」。
        // 速度坐标 = 该段**段首格的生效 BPM**（含作者 SetSpeed 与换算插入的 multiplier，逐格递推）。
        // ⚠ 不能用绝对 BPM 阈值：换算的 multiplier 会把 BPM 连锁放大（实测 Nightingale 换算件
        //   生效 BPM 中位 480、p90 960 —— 写死 90~240 会让全谱饱和到上限）。因此改用**全谱 p10~p90
        //   分位**定标：慢端 → Min 拍、快端 → Max 拍，匀速谱取两者中值。
        public bool TrackDensityLongSegAheadBySpeed = true;
        // v2.50.82：默认整体提前 —— 5~10 拍 → **10~20 拍**（用户看实效「再提前一些」）。
        // 缘由：换算件的生效 BPM 中位约 480、p90 约 960，1 拍只有 0.06~0.13 s ⇒ 拍数少了根本不够提前。
        // v2.50.84：10~20 拍 → **16~32 拍**（用户「再早一点」，两块都提前）。
        // 折回格数按 TilesOfBeats = 拍 / rate（2→3 球 rate = 2/3）⇒ 16~32 拍 = **24~48 格**。
        // 注意：画面高约 10 格、宽约 18 格，24 格以上已出画 ⇒ 快段的效果是「进画时早已就位」，
        // 慢段（取 16 拍）在画面边缘才开始淡入，这才是真正看得见的那一档。
        public float TrackAnimLongSegAheadMin = 16f;
        public float TrackAnimLongSegAheadMax = 32f;
        // v2.50.82：长段提前量默认 5~10 拍 → 10~20 拍的一次性迁移标记（只抬「正好等于旧默认」的）。
        public bool TrackAnimLongSegAheadMigrated;
        // v2.50.84：长段 10~20 → 16~32 拍、短段 1 → 3 格的另一次迁移（同样只抬「正好等于旧默认」的）。
        public bool TrackAnimAheadMoreMigrated;
        // ===== v2.50.27 其它段的出现动画 =====
        // v2.50.27 曾按用户口径改 Assemble（分散·近）；v2.50.30 用户看实效改回 Fade
        // 「这些地方不用轨道聚合动画，只要淡出淡入就行，因为它不是很密」——平缓段聚合显得多余。
        // 非 Fade 出现的段不插 MoveTrack 预隐藏（Assemble 初始散开由 FloorSetup 就位、不碰透明度）。
        public string TrackAnimOthersAppear = "Fade";
        // 一次性迁移：Settings.xml 里正好是 "Assemble" 的（v2.50.27 默认值）压回 "Fade"；
        // 用户自己改过其它值（含 Assemble_Far）的不动。
        public bool TrackAnimOthersAppearMigrated;
        // ===== v2.50.25 遮挡搬格（用户配方：「在遮挡的地方放一个位置轨道，设置在周围没方块的地方，
        // 然后再前几个加一个移动轨道，设置全部起点方块，然后两个数值都填位置轨道在的轨道数，
        // 最后位置偏移填位置轨道偏移的负数」）=====
        // 跨段叠在一起的格子（索引差 ≥ RelocateMinSeparation 且中心距 < 重合半径）：
        // PositionTrack(justThisTile) 停到周围空地 + 前第 RelocateLeadTiles 格 MoveTrack(范围=该格,
        // 反向偏移) 球到前搬回原位。MinSeparation 太小会把螺旋局部贴靠也抓来搬（那些交给淡出编舞）。
        public bool EnableOcclusionRelocate = true;
        public int RelocateMinSeparation = 6;
        public int RelocateLeadTiles = 4;
        public float RelocateParkDistance = 3f;
        public int RelocateMaxTiles = 80;
        // ===== 堆叠运镜（v2.50.8，用户口径「轨道 5 个以上时向上或下，加一个运镜用玩家视角上/下 1 格」）=====
        // 密段里最挤处叠了 ≥ StackCameraMinTracks 条轨道、且轨道穿段走向偏竖直（|Δy| ≥ StackCameraMinTravelTiles）
        // 时：进段前插 MoveCamera(relativeTo=Player, position=[0,±StackCameraTiles])，镜头 = 球 + 上/下 1 格跟随；
        // 出段时回 [0,0]（球回画面中心）。期间作者运镜以此为准，出段后作者事件照常接管。
        public bool StackCameraEnabled = true;
        public int StackCameraMinTracks = 5;
        public float StackCameraTiles = 1f;
        public float StackCameraMinTravelTiles = 0.8f;
        // ===== 雪花段检测（v2.50.9，用户口径「雪花判断就是检测一个有规律的图形并且节奏差不多一样」）=====
        // 四判据：节奏均匀（窗口内每格拍长 max/min ≤ 1.4）+ turn 角序列周期重复（覆盖率 ≥ 85%）
        // + motif 真转弯 ≥ 40° + 走行方向散开（8 象限 ≥ 5 个方向各 ≥ 3 格）。窗口 36 格、最短段 24 格。
        // 雪花段内模组不插手：不插轨道淡出、不插堆叠运镜（作者的规律图形演出原样保留）。
        public bool SnowflakeDetectEnabled = true;

        // ===== 「大面积 + 高透明度」的装饰直接隐藏（v2.50.0）=====
        // 用户要求：「有些装饰如果大面积的并且透明度很高的话那可以考虑隐藏」。
        // 落地方式（用户拍板）：**照旧写进换算产物，但把 visible 设成 false** —— 装饰还在谱面里，
        // 编辑器里翻得出来、可以手动恢复，不像「干脆不写」那样一藏就没。
        //
        // 覆盖面积按「格」算（与换算后的谱面同一尺度）：
        //   面积（格²）= (像素宽 × scaleX / 10000) × (像素高 × scaleY / 10000)
        // 推导：SceneResourceExporter 写出的 scale 是编辑器百分比，100 ≈ 1 格（≈ 100px）——
        // 一张 1024px 的图在 scale 100 时正好盖 10.24 格。像素尺寸直接读导出 PNG 的 IHDR，
        // 读不到尺寸就**不隐藏**（宁可留着，也不误判）。
        //
        // 两个门槛要同时满足才隐藏：面积 ≥ DecoHideMinAreaTiles 且 opacity ≤ DecoHideMaxOpacity。
        public bool EnableHideLargeFaintDecos = true;
        // 面积门槛（格²）：36 = 6×6 格。CI-X 素材最大 1024×811px，scale 100 时约 10×8 格。
        public float DecoHideMinAreaTiles = 36f;
        // 不透明度门槛（%）：谱面里 opacity 是 0~100 的百分比，越小越透明。60 = 半透明偏淡。
        public float DecoHideMaxOpacity = 60f;

        // 「优先用作者的消失；作者没设的话那就自己弄」（v2.50.1，用户要求）。
        // 作者用 MoveDecorations 碰过的装饰一律**尊重作者**（显/隐、淡入淡出全按作者的来，
        // 只看上面的面积+透明度门槛）；作者从头到尾**一个事件都没给过**的装饰，
        // 只要面积 ≥ DecoHideMinAreaTiles 且初始可见，就由模组自己写 visible=false。
        // 实测 CI-X（175 个装饰）：只有 14 个作者没设过消失，其中面积达标的仅 5 个
        // （gd2.png 100.8 格²、star.png ×2 3936 格²、0.png 28390 格²、1.png 33088 格²）。
        public bool HideDecosAuthorNeverTouched = true;

        // ===== 白闪降档（v2.50.13，用户口径「有些光污染会导致轨道看不清，你可以降一点」）=====
        // 实测 Nightingale 有 100 个白色（ffffff）全屏 Flash 跟着节拍刷屏（峰值 5~45%、个别 100%），白光
        // 叠在轨道上把轨道糊掉。换算时把「亮色 Flash」的峰值不透明度**按比例压到上限**（保形：45→15、
        // 100→15，低于上限的不动）；**黑场演出（暗色 Flash）不动**——那是作者的场景切换 / 压暗演出。
        // 亮度判据：startColor 与 endColor 的感知亮度（0.299R+0.587G+0.114B，0~255）都 ≥ FlashBrightLuma。
        public bool EnableFlashSoften = true;
        // 亮色 Flash 的峰值不透明度上限（%，0~100）。15 = 节拍闪光的手感还在，但不再糊住轨道。
        public float FlashOpacityMax = 15f;
        // 「亮色」的感知亮度门槛（0~255）。170 ≈ 接近白 / 高亮纯色；黑色（0）永远不命中。
        public float FlashBrightLuma = 170f;

        // ===== 速度 / 轨道旋转同格拆开（v2.50.65）=====
        // 用户口径：「设置如果速度和旋转在一个格子上，就想办法把他们分在不同的格子上，节奏不变」。
        // 编辑器里同格事件沿 EventCircle 竖排堆着（指示器按 angleOffset 逐个 Instantiate），
        // 「速度(SetSpeed) + 轨道旋转(MoveTrack.rotationOffset)」挤一格既难点又难看。
        // 拆法：SetSpeed 留在原格（它的 angleOffset 被游戏限制在 (0, 该格角度跨度]，跨格即失效），
        // 把 MoveTrack 挪到相邻最空的格子，用 angleOffset 把**绝对时刻**补回来（节奏不变）。
        public bool EnableSplitSpeedRotation = true;
        // 候选邻格搜索半径（±1、±2）。
        public int SplitSpeedRotationRange = 2;
        // 补偿后 |angleOffset| 的上限（度）；超过就不搬，免得事件指示器被甩到圆盘外。
        public float SplitSpeedRotationMaxAngle = 360f;

        // ===== 方块移动时镜头跟着一起走（v2.50.0）=====
        // 用户要求：「移动方块的时候要连视角一起移动，如 CI-X」。
        // 背景：MoveTrack（ffxMoveFloorPlus，positionOffset 单位是**格**，目标是「该格 startPos + 偏移」）
        // 会把方块连着球一起搬走 —— CI-X 有 101 个 MoveTrack、涉及 254 格（41.7%），位移 1.5~20 格。
        // 模组自己补插的运镜是 relativeTo=Player（跟着球走，天然跟着方块），但**作者那 378 个运镜是
        // 定点/绝对坐标**，方块一移构图就废、球直接飞出画面；而运行时兜底在「作者演出接管」期间是
        // 整段让路的，救不回来。
        // 所以这里不删作者的运镜，而是**整体平移镜头**：方块动多少，镜头就动多少，作者构图原样保留。
        //
        // 位移基线 = transform.position - startPos - offsetPos：
        //   offsetPos 是 PositionTrack 烘焙进布局的**静态**偏移（编辑器里看得见，作者运镜本来就照它构图）→ 不补；
        //   MoveTrack 是**计时特效**（编辑器里看不见，作者不可能照它构图）→ 补。
        public bool EnableCameraTrackMoveFollow = true;
        // 位移的平滑时间常数（秒）：0 = 直接跟（方块瞬移时镜头会跟着瞬移）。
        // 取小值把「duration=0 的瞬移」抹成一次快速滑动，符合用户「记得自然一点」的要求。
        public float CameraTrackMoveSmoothSeconds = 0.12f;
        // 死区（格）：位移小于它就当作没动，避免浮点抖动让镜头一直微颤。
        public float CameraTrackMoveDeadZone = 0.01f;

        // 一次性迁移标记：v2.41 之前 CameraFollowZoomMin 的默认值是 50，
        // 用户 Settings.xml 里存的是旧默认值时要抬到新的 125（只迁移「正好等于旧默认值」的那种）。
        public bool CameraFollowZoomMinMigrated;

        // ===== 轨道整理（去缠绕，只在「换算成 3 球」时随导出一起跑，没有独立入口） =====
        // 换算后轨道会「糊在一起」（2 球里 180° 折返 → 3 球 120°，梳形轨会卷成螺旋）。
        // 整理 = 只改若干「接缝」处的拐弯（尾部旋转 / 镜像 / 分段搬家），其余结构全保留；
        // 每一步都要求全谱缠绕数严格下降，所以只会越理越顺，不会越理越乱。
        // **默认关闭**（v2.45.0 起）：换算只做「角度映射 + 补事件 + 跟球运镜」，轨道跟原谱一样
        // （该重叠就重叠）；要整理就去面板「球数互转」那一节把开关打开。
        public bool EnableTrackUntangle;
        // 一次性迁移标记：v2.45.0 之前这个值在面板上没有入口，Settings.xml 里存的 true 只可能来自
        // 旧默认值，所以首次运行本版时压回 false；之后用户在面板手动打开的会被保留。
        public bool TrackUntangleMigrated;
        // 间距小于它就算「缠绕」（相邻格间距恒为 1）。
        public float UntangleCrowd = 0.95f;
        // 带事件的格子用更严的间距判「遮挡」：小于它就算挡住了事件图标。
        public float UntangleEventClearance = 1f;
        // 是否启用「有事件的地方不能被遮住」这条约束（在不让缠绕变多的前提下把事件让开）。
        public bool UntangleProtectEvents = true;
        // 时间预算（秒）：整理在后台线程跑，超预算就带当前最好的结果收工；0 = 不限时跑到底。
        // 参考：1132 格谱面全手法跑到底约 27 秒，476 格约 3 秒，609 格约 12 秒。
        // 卡在预算上会**留下残余缠绕**（实测 CETX-X 1132 格限 20 秒时只从 177 降到 76 就收工）。
        public float UntangleMaxSeconds = 45f;
        // 时间预算的一次性迁移标记（旧默认 20 秒 → 45 秒）。
        public bool UntangleMaxSecondsMigrated;
        // v2.50.6：淡出 / 淡入拍数档位 0.5~5 → 5~10 的一次性迁移标记。
        public bool TrackAnimBeatsMigrated;
        // v2.50.15：淡出 / 淡入拍数档位 5~10 → 0.5~2 的一次性迁移标记。
        public bool TrackAnimBeatsMigrated2;
        // v2.50.17：淡出时长从「拍」改为「格」配置的一次性迁移标记。
        public bool TrackAnimTilesMigrated;
        // v2.50.23：淡出格数档位 4~7 → 0.5~3 的一次性迁移标记（角度密度口径，见 TrackAnimAngleDensity）。
        public bool TrackAnimTilesMigrated2;
        // v2.50.19：圆弧重铺默认 true → false 的一次性迁移标记（重铺会改拍数，见 EnableRegionRegularize 注释）。
        public bool RegionRegularizeDefaultOffMigrated;
        // v2.50.11：跟球前瞻偏移旧默认值 1.5 → 0 的一次性迁移标记。
        public bool CameraFollowLeadMigrated;
        // 最多改多少处接缝。
        public int UntangleMaxEdits = 120;
        // 允许连续走多少步「等分不增」的接缝（逃出局部极小；大谱面里「先搬家再解开」是常态）。
        // 0 = 只接受严格下降。改动永远只让缠绕数不增，所以不会越理越乱。
        public int UntanglePlateauSteps = 25;
        // 只用「保幅手法」（尾部镜像 / 局部镜像）：只把拐弯左右取反，转角幅度一格不变，
        // 于是每格时长完全不变 —— 节奏与音乐同步严格保留，只把局部左右翻过来。
        // 打开后不再用「尾部旋转 / 分段旋转」（那两种会改接缝处 1~2 格的时长）。
        // 代价：能解的缠绕比全手法少（保幅解不动的关卡会留残余缠绕）。
        public bool UntangleMirrorOnly;

        // ===== BPM 相对调整 =====
        // 生效 BPM = 原谱 BPM + BpmDelta（部分谱面要把 BPM 减 50 → BpmDelta = -50）。
        // 与绝对覆盖 BpmOverride 互斥：绝对覆盖优先。
        public bool EnableBpmDelta;
        public float BpmDelta = -50f;

        // 左上角毫秒判定状态文字（Ctrl+Shift+H 或本面板开关控制显隐）。
        public bool ShowMsJudgeIndicator = true;

        public override void Save(UnityModManager.ModEntry modEntry)
        {
            Save(this, modEntry);
        }
    }
}