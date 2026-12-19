using System;
using System.IO;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal sealed class OfficialEditorService
    {
        private readonly UnityModManager.ModEntry.ModLogger logger;
        private string sourceOfficialScene;

        internal OfficialEditorService(UnityModManager.ModEntry.ModLogger logger)
        {
            this.logger = logger;
        }

        internal string Status { get; private set; }

        // v2.50.90：以前这里把 `scnGame` **硬排除**在候选之外，于是面板上那个「允许编辑普通官谱 /
        // scnGame 官谱也能进编辑器改」的开关全项目没有任何代码读它 —— 点了没反应（死开关）。
        // 现在改成「按哪一类官谱分档」，两个开关各自管一类：
        //   特殊官谱（新宇宙 / 场景烘焙：RJ-X / XO-X / MN-X 等）→ Settings.EnableNeoCosmosScene 管；
        //   普通官谱（1-1 … 12-X / B-X，以及万一跑在 scnGame 里的官谱）→ Settings.EnableOfficialLevelEditor 管。
        // 场景名的实测依据：官谱各有独立场景（`OfficialEditorCopies\1-X` 与 `Worlds\1-X` 都是因它命名），
        // 只有自制谱 / 裸文件谱才在 scnGame 里跑，所以这里不再排除 scnGame —— 它由
        // GameBindings.IsOfficialLevel() 兜住，非官谱照样返回 false。
        internal static bool IsCurrentSceneOfficialCopyCandidate()
        {
            try
            {
                Scene scene = SceneManager.GetActiveScene();
                string sceneName = scene.name;
                if (!scene.IsValid()
                    || string.IsNullOrEmpty(sceneName)
                    || sceneName == "scnEditor")
                {
                    return false;
                }

                if (!GameBindings.IsOfficialLevel() && !GameBindings.IsNeoCosmosScene(sceneName))
                {
                    return false;
                }

                Settings settings = Main.Settings;
                if (settings == null)
                {
                    return true;   // 设置还没读进来（启动早期）时不擅自关掉入口。
                }

                return GameBindings.IsNeoCosmosScene(sceneName)
                    ? settings.EnableNeoCosmosEditor
                    : settings.EnableOfficialLevelEditor;
            }
            catch (Exception)
            {
                return false;
            }
        }

        internal void TrackCurrentOfficialScene()
        {
            try
            {
                Scene scene = SceneManager.GetActiveScene();
                string sceneName = scene.name;
                if (!scene.IsValid() || string.IsNullOrEmpty(sceneName) || sceneName == "scnEditor")
                {
                    return;
                }

                if (GameBindings.IsOfficialLevel() || GameBindings.IsNeoCosmosScene(sceneName))
                {
                    sourceOfficialScene = sceneName;
                }
            }
            catch (Exception)
            {
                // Scene transitions can invalidate the active scene for one frame.
            }
        }

        internal bool OpenCurrentSceneOfficialLevel()
        {
            try
            {
                Scene scene = SceneManager.GetActiveScene();
                string sceneName = scene.name;
                bool isOfficialScene = scene.IsValid()
                    && (GameBindings.IsOfficialLevel() || GameBindings.IsNeoCosmosScene(sceneName));
                if (!isOfficialScene)
                {
                    SetStatus("当前不是可提取的官谱场景，未提取。");
                    return false;
                }

                // v2.50.90：开关要能真正挡住入口 —— 面板按钮的 GUI.enabled 是「两类开关任一开着」，
                // 不在这里再判一次的话，只有一类开着时照样能提取另一类。
                if (!IsCurrentSceneOfficialCopyCandidate())
                {
                    SetStatus("这张官谱的编辑入口在设置里关掉了（「基础」页 →「官谱与编辑器」），未提取。");
                    return false;
                }

                sourceOfficialScene = sceneName;
                string safeSceneName = SanitizeFileName(sceneName);

                // v2.50.38：不再是「带时间戳的编辑副本」（用户口径「放进关卡库、不是副本了」）。
                // 流程：贴图先导进固定暂存目录 → 组装谱面 JSON → LevelAssets.ExportWorld 写进
                // Worlds\<场景名>\（正式关卡夹，出现在游戏关卡列表，重复提取 = 更新同一夹）→ 交给编辑器打开。
                string stagingDirectory = Path.Combine(
                    Application.persistentDataPath,
                    "devmode",
                    "OfficialEditorCopies",
                    safeSceneName);
                Directory.CreateDirectory(stagingDirectory);

                // 1) 场景贴图 → 暂存目录。文件名不带时间戳（重复提取直接覆盖同一批）；manifest.txt 只做定位清单。
                int textureCount = 0;
                try
                {
                    textureCount = SceneResourceExporter.ExportActiveSceneTextures(stagingDirectory, safeSceneName, logger);
                }
                catch (Exception resourceException)
                {
                    logger.Log("场景贴图导出失败，仍将提取谱面：" + resourceException);
                }

                // 2) 谱面 JSON。songFilename 传 null = 保留官谱原引用（v2.50.38）：
                //    裸文件官谱（CI-X 等）的音乐能按原引用从「素材目录」直接解析；内部关卡解析不到时，
                //    ExportWorld 会用游戏内已加载的音频转存 WAV 并改写引用 —— 两条路都通。
                string json = GameBindings.CreateOfficialEditorJson(sceneName, null);

                // v2.50.103：补全前的内存快照 —— 提取体检拿它和写盘成品逐项对拍。
                // 用内存快照而不是磁盘原始文件：官谱可能是游戏根目录的裸文件、也可能是
                // 编译进场景的烘焙数据，磁盘上根本找不到可比的那一份；这里永远拿得到。
                string baselineJson = json;

                // v2.50.39：场景烘焙型官谱（RJ-X / XO-X 这类 Mixed 世界的 X 关）在游戏里不存在谱面 JSON
                // ⇒ 重建谱面里不会有任何 eventType。这个标记要在全格扫描（会写 SetSpeed）之前算好。
                bool sceneBaked = json != null && !json.Contains("\"eventType\"");
                // v2.50.103：烘焙型官谱的事件全靠组件还原 —— 报告里同时列出「场景里有哪些
                // ffx 组件类型」与「成品里还原出了哪些 eventType」，先补可见性，别急着加映射。
                string[] ffxTypeNames = sceneBaked ? ExtractionTools.ScanFfxTypeNames() : new string[0];

                // v2.50.102：谱面自己带的东西别再补一遍。
                // 「全格扫描」和「照片装饰」本来是为**场景烘焙型**官谱准备的（游戏里没有事件/装饰数据，
                // 只能从场景组件反推）；但它们以前对**所有**官谱无条件执行 ⇒ 数据驱动的谱面被叠了一层：
                //   · 速度：原版 8 条 SetSpeed + 扫描 8 条 = 16 条，7 个变速格被乘两次
                //     （CI-X 实测 floor 2 ×2×2=×4、floor 337 ×0.25×0.25=×0.0625）；
                //   · 装饰：原版 175 个 + 场景扫描 404 个 = 579 个，多出来的全是编辑器选中框 /
                //     玩家气泡 / 粒子预览（详见 SceneResourceExporter.EditorOnlySpriteHints）。
                // 判据只看谱面自身：有 SetSpeed 事件就不扫速度，有 decorations 就不补照片装饰。
                bool hasNativeSpeed = json != null && json.Contains("\"SetSpeed\"");
                bool hasNativeDecorations = LevelJsonArrayAppender.HasEntries(json, "decorations");

                int floorEventCount = 0;
                if (hasNativeSpeed)
                {
                    logger.Log("全格速度扫描：谱面自带 SetSpeed 事件，跳过扫描（旧行为会把每个变速点再乘一遍）。");
                }
                else
                {
                    try
                    {
                        json = SceneFloorEventExporter.AddLoadedFloorEvents(json, logger, out floorEventCount);
                    }
                    catch (Exception eventException)
                    {
                        logger.Log("全格事件扫描失败，仍将提取基础谱面：" + eventException);
                    }
                }

                // v2.50.40/41：场景烘焙型官谱的演出是挂在方块上的 ffx 组件 —— 映射五个类型
                //（Checkpoint / SetHitsound / SetFilter / Flash / MoveCamera 含旋转）。只在重建谱面上跑：
                // JSON 型官谱的事件会在加载时由 ApplyEvent 生成同样的组件，不设防会把每个事件重复一遍。
                string ffxSummary = null;
                int rotationEventCount = 0;
                string perFloorSummary = null;
                if (sceneBaked)
                {
                    try
                    {
                        json = SceneFfxEventExporter.AddFfxEvents(json, logger, out ffxSummary);
                    }
                    catch (Exception ffxException)
                    {
                        logger.Log("ffx 事件映射失败，继续提取：" + ffxException);
                    }

                    // v2.50.42：旋转球（SetPlanetRotation）没有 ffx 组件，参数序列化在每格 scrFloor 上，逐格重构。
                    try
                    {
                        json = SceneFloorEventExporter.AppendPlanetRotationEvents(json, logger, out rotationEventCount);
                    }
                    catch (Exception rotationException)
                    {
                        logger.Log("旋球扫描失败，继续提取：" + rotationException);
                    }

                    // v2.50.47：其余逐格序列化事件（暂停/自由漫游/连打/多星球/长按/边距/半径/隐藏/轨道尺寸/位置轨道）。
                    try
                    {
                        json = SceneFloorEventExporter.AppendPerFloorEvents(json, logger, out perFloorSummary);
                    }
                    catch (Exception perFloorException)
                    {
                        logger.Log("逐格事件补全失败，继续提取：" + perFloorException);
                    }

                    // v2.50.48：轨道动画（AnimateTrack）—— 出现/消失动画固化在每格 ffxFloorAppearPlus /
                    // ffxFloorDisappearPlus 组件上，按状态机在动画类型变化处还原。
                    string animSummary = null;
                    try
                    {
                        json = SceneFloorEventExporter.AppendAnimateTrackEvents(json, logger, out animSummary);
                    }
                    catch (Exception animException)
                    {
                        logger.Log("轨道动画扫描失败，继续提取：" + animException);
                    }
                    if (!string.IsNullOrEmpty(animSummary))
                    {
                        perFloorSummary = string.IsNullOrEmpty(perFloorSummary) ? animSummary : perFloorSummary + "、" + animSummary;
                    }

                    // v2.50.50：轨道颜色（ColorTrack/ChangeTrack）—— 每格 ffxChangeTrack 序列化状态按状态机还原。
                    string colorSummary = null;
                    try
                    {
                        json = SceneFloorEventExporter.AppendTrackColorEvents(json, logger, out colorSummary);
                    }
                    catch (Exception colorException)
                    {
                        logger.Log("轨道颜色扫描失败，继续提取：" + colorException);
                    }
                    if (!string.IsNullOrEmpty(colorSummary))
                    {
                        perFloorSummary = string.IsNullOrEmpty(perFloorSummary) ? colorSummary : perFloorSummary + "、" + colorSummary;
                    }
                }

                // v2.50.39：场景烘焙型官谱（RJ-X / XO-X 这类 Mixed 世界的 X 关）在游戏里不存在谱面 JSON，
                // 事件无从提取 —— 重建谱面里不会有任何事件，直接在状态里说明，别让用户以为提取坏了。
                string restored = ffxSummary;
                if (rotationEventCount > 0)
                {
                    restored = string.IsNullOrEmpty(restored)
                        ? "旋球 " + rotationEventCount + " 处"
                        : restored + "、旋球 " + rotationEventCount + " 处";
                }
                if (!string.IsNullOrEmpty(perFloorSummary))
                {
                    restored = string.IsNullOrEmpty(restored) ? perFloorSummary : restored + "、" + perFloorSummary;
                }
                string sceneBakedNote = sceneBaked
                    ? (string.IsNullOrEmpty(restored)
                        ? "；注意：这类官谱是「场景烘焙型」，游戏内没有事件数据可提取（轨道/贴图/音乐已带出，演出效果需在编辑器手动补）"
                        : "；场景烘焙型：已从场景组件还原 " + restored + "，其余演出效果需在编辑器手动补")
                    : string.Empty;
                int decorationCount = 0;
                int hiddenDecorationCount = 0;
                if (hasNativeDecorations)
                {
                    logger.Log("场景照片装饰：谱面自带 decorations，跳过追加（原装饰已在，补的只会把编辑器 UI 糊上去）。");
                }
                else
                {
                    try
                    {
                        Settings settings = Main.Settings;
                        var decorationOptions = new EditorDecorationWriter.Options
                        {
                            Enabled = settings == null || settings.EnableHideLargeFaintDecos,
                            MinAreaTiles = settings == null ? 36.0 : settings.DecoHideMinAreaTiles,
                            MaxOpacity = settings == null ? 60.0 : settings.DecoHideMaxOpacity,
                        };
                        json = EditorDecorationWriter.AddExportedImages(
                            json,
                            Path.Combine(stagingDirectory, "manifest.txt"),
                            decorationOptions,
                            out decorationCount,
                            out hiddenDecorationCount);
                    }
                    catch (Exception decorationException)
                    {
                        logger.Log("照片装饰写入失败，仍将提取基础谱面：" + decorationException);
                    }
                }
                if (hiddenDecorationCount > 0)
                {
                    logger.Log("装饰隐藏：有 " + hiddenDecorationCount + " 个装饰覆盖面积 ≥ 6×6 格且不透明度 ≤ 60%，已写成 visible=false（还在谱面里，编辑器里可以手动显示回来）。");
                }

                // v2.50.92：写盘前做一次「谱面时长 vs 音频时长」校验。
                // 谱面比音乐长 ⇒ 游戏里 song.time 越界 →「An invalid seek position」→ 永久卡 Checkpoint
                // （用户报「转换 1-x 后，开始就卡在这」的现场就是这个）。详见 LevelTimingSanity。
                AudioClip sceneClip = GetCurrentSceneClip();
                string timingNote = null;
                try
                {
                    json = LevelTimingSanity.Verify(
                        json,
                        sceneClip != null ? sceneClip.length : 0f,
                        logger,
                        out timingNote);
                }
                catch (Exception timingException)
                {
                    logger.Log("时长校验跳过（不影响提取）：" + timingException.Message);
                }

                // 3) 写进关卡库：Worlds\<场景名>\main.adofai + 音乐 + 图片。
                //    暂存目录里没被谱面引用的文件（manifest.txt 等）不会被带进关卡夹。
                LevelAssets.WorldExport export = LevelAssets.ExportWorld(
                    json,
                    safeSceneName,
                    Main.WorldsExportRoot(),
                    stagingDirectory,
                    sceneClip,
                    Main.ExtraAssetFolder(),
                    string.Empty);
                if (!export.Ok)
                {
                    SetStatus("提取到关卡库失败：" + export.Message);
                    logger.Error("提取到关卡库失败：" + export.Message);
                    return false;
                }

                // v2.50.103：写盘后自动体检。读回真正落盘的那份（ExportWorld 会改写音乐引用），
                // 与补全前快照逐项对拍；结论进 Status，全文落 persistentDataPath/devmode/audits。
                // 体检是纯只读，任何异常都不许把一次成功的提取变成失败。
                string auditNote = "";
                try
                {
                    string finalJson = File.ReadAllText(export.AdofaiPath);
                    ExtractionAudit.Report audit = ExtractionAudit.Compare(
                        baselineJson,
                        finalJson,
                        sceneName,
                        export.AdofaiPath,
                        export.Message,
                        export.MissingImages,
                        ffxTypeNames,
                        Path.Combine(Application.persistentDataPath, "devmode", "audits"),
                        OfficialCameraRestorer.LastNote,
                        OfficialCameraRestorer.LastShort);
                    auditNote = audit.HasProblem
                        ? "；⚠ 提取体检发现 " + audit.ProblemCount + " 处异常（面板「基础」→「官谱提取体检」看详情）"
                        : "；提取体检：正常";
                    logger.Log("提取体检：" + audit.Lines[0]);
                }
                catch (Exception auditException)
                {
                    logger.Log("提取体检跳过（不影响提取）：" + auditException.Message);
                }

                // 4) 交给关卡编辑器打开 —— 关卡库里的这份现在就是编辑副本本体。
                GameBindings.OpenEditorFile(export.AdofaiPath);
                // v2.50.94：从官谱场景进编辑器只能「切场景 + levelToOpenOnLoad」，而编辑器 Start() 里
                // SwitchToEditMode() 抢在读盘之前同步执行 ⇒ 编辑态按上一个场景的数据定下来。
                // 这里登记一次「读完之后再开一遍」（调用与换算成 3 球后打开完全相同：scnEditor.OpenLevel）。
                if (Main.Settings == null || Main.Settings.ReopenOfficialLevelInEditor)
                {
                    EditorReopenAfterExtract.Queue(export.AdofaiPath);
                }
                SetStatus("已提取到关卡库 Worlds\\" + safeSceneName + "\\ 并交给关卡编辑器打开（重复提取更新同一关卡夹）：场景贴图 "
                    + textureCount + " 张、照片装饰 " + decorationCount + " 个"
                    + (hiddenDecorationCount > 0 ? "（其中大面积半透明的 " + hiddenDecorationCount + " 个已隐藏）" : string.Empty)
                    + "；全格事件 " + floorEventCount + " 个；" + export.Message + sceneBakedNote
                    + (string.IsNullOrEmpty(timingNote) ? string.Empty : "；" + timingNote)
                    + (EditorReopenAfterExtract.IsPending ? "；编辑器读完盘后会自动再开一遍" : string.Empty)
                    + auditNote);
                return true;
            }
            catch (Exception exception)
            {
                SetStatus("提取官谱到关卡库失败：" + GetRootMessage(exception));
                logger.Error("提取官谱到关卡库失败：" + exception);
                return false;
            }
        }

        internal void RestoreOfficialLevel()
        {
            try
            {
                TrackCurrentOfficialScene();
                if (string.IsNullOrEmpty(sourceOfficialScene) || sourceOfficialScene == "scnEditor")
                {
                    SetStatus("还没有记录可恢复的官谱场景。请先进入官谱或新宇宙关卡。");
                    return;
                }

                GameBindings.ClearPendingEditorFile();
                GameBindings.LoadScene(sourceOfficialScene);
                SetStatus("正在恢复原版官谱场景：" + sourceOfficialScene);
            }
            catch (Exception exception)
            {
                SetStatus("恢复官谱失败：" + GetRootMessage(exception));
                logger.Error("恢复官谱失败：" + exception);
            }
        }

        internal bool ExportCurrentSceneResources()
        {
            try
            {
                Scene scene = SceneManager.GetActiveScene();
                if (!IsCurrentSceneOfficialCopyCandidate())
                {
                    SetStatus("当前不是可导出的官谱场景，未导出资源。");
                    return false;
                }

                string directory = Path.Combine(Application.persistentDataPath, "devmode", "OfficialEditorCopies", SanitizeFileName(scene.name) + "_Resources_" + DateTime.Now.ToString("yyyyMMdd_HHmmss"));
                int count = SceneResourceExporter.ExportActiveSceneTextures(directory, SanitizeFileName(scene.name), logger);
                SetStatus("已导出当前场景贴图 " + count + " 张：" + directory);
                return true;
            }
            catch (Exception exception)
            {
                SetStatus("导出场景资源失败：" + GetRootMessage(exception));
                logger.Error("导出场景资源失败：" + exception);
                return false;
            }
        }

        // v2.50.39：游戏内音频兜底。场景烘焙型官谱不走 scrConductor 的 songSources
        // （GetCurrentSongClip 拿不到）→ 扫当前场景里的 AudioSource，取时长最长的那条当音乐
        // （BGM 都是两三分钟起步，音效/命中声远短于它，误选概率极低）。
        private static AudioClip GetCurrentSceneClip()
        {
            AudioClip clip = GameBindings.GetCurrentSongClip();
            if (clip != null)
            {
                return clip;
            }

            try
            {
                AudioClip best = null;
                foreach (AudioSource source in UnityEngine.Object.FindObjectsOfType<AudioSource>())
                {
                    if (source == null || source.clip == null)
                    {
                        continue;
                    }

                    if (best == null || source.clip.length > best.length)
                    {
                        best = source.clip;
                    }
                }

                return best;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private void SetStatus(string value)
        {
            Status = value;
            logger.Log(value);
        }

        private static string SanitizeFileName(string value)
        {
            foreach (char invalid in Path.GetInvalidFileNameChars())
            {
                value = value.Replace(invalid, '_');
            }

            return string.IsNullOrWhiteSpace(value) ? "OfficialLevel" : value;
        }

        private static string GetRootMessage(Exception exception)
        {
            while (exception.InnerException != null)
            {
                exception = exception.InnerException;
            }

            return exception.Message;
        }
    }
}