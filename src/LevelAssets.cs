using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Text.RegularExpressions;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 导出资源配套：把谱面 JSON 引用的音乐 / 图片复制到导出目录，或打包成单个 zip。
    //
    // 背景问题：exports 目录里只写了一个 .adofai，谱面引用的音乐文件不在旁边。
    // 游戏直接加载该文件时拿不到音频，曲时无法推进，自动播放下球停在原地（只剩拖尾雾），
    // 只有从关卡编辑器打开才能播。复制资源（或打 zip 分享）后即可直接游玩。
    internal static class LevelAssets
    {
        // 资源名的解析（抠引用名 + 在文件夹里定位）全在 AssetPathResolver 里 —— 那个文件不碰 UnityEngine，
        // 所以能在游戏外被 tests/asset-resolver-harness 直接编译、用真实谱面跑一遍。这里只转发。
        private static readonly string[] AudioExtensions = AssetPathResolver.AudioExtensions;
        private static readonly string[] ImageExtensions = AssetPathResolver.ImageExtensions;

        internal sealed class Report
        {
            internal string Json;           // 音乐名被改写（换扩展名 / WAV 转存）后的 JSON
            internal int AudioCopied;       // 0 或 1
            internal int ImagesCopied;
            internal int MissingImages;
            internal string AudioNote = "谱面未引用音乐";
            internal string SongSourcePath; // 音乐来源（磁盘文件或临时 WAV）
            internal string SongEntryName;  // 音乐目标名（zip 条目 / 目标目录内文件名）
            internal bool TempWav;          // 音乐来自临时转存的 WAV，用完要删
            internal string LevelDirectory; // 这次去哪找音乐/图片（缺资源时靠它定位问题）
            internal string ExtraAssetDirectory; // 关卡目录里找不到时又去了哪（素材目录，可空）
            internal int ImagesFromExtraFolder;  // 其中有多少张是从素材目录捞到的
            internal readonly List<string> MissingNames = new List<string>(); // 缺的前几个资源名
            internal readonly List<CollectedAsset> Images = new List<CollectedAsset>();
        }

        // ---------- JSON 引用收集（转发，见 AssetPathResolver） ----------

        internal static string ExtractSongFilename(string json)
        {
            return AssetPathResolver.ExtractSongFilename(json);
        }

        internal static List<string> ExtractAssetFilenames(string json)
        {
            return AssetPathResolver.ExtractAssetFilenames(json);
        }

        internal static string SanitizeName(string name)
        {
            return AssetPathResolver.SanitizeName(name);
        }

        internal static bool HasInvalidPathChars(string value)
        {
            return AssetPathResolver.HasInvalidPathChars(value);
        }

        private static void RewriteSongFilename(ref string json, string newName)
        {
            AssetPathResolver.RewriteSongFilename(ref json, newName);
        }

        private static string ResolveImage(string levelDir, string extraAssetDir, string refName, out bool foundInExtra)
        {
            return AssetPathResolver.ResolveImage(levelDir, extraAssetDir, refName, out foundInExtra);
        }

        private static string ResolveInFolder(string folder, string refName, bool audioSwap)
        {
            return AssetPathResolver.ResolveInFolder(folder, refName, audioSwap);
        }


        // 资源没找齐时，把「到底去哪儿找了、缺了谁」写进日志 —— 排查时最需要的就是这两件事。
        internal static string AssetLookupNote(Report report)
        {
            if (report == null || report.MissingImages == 0)
            {
                return string.Empty;
            }

            string note = "；关卡目录=" + (string.IsNullOrEmpty(report.LevelDirectory) ? "(未能定位)" : report.LevelDirectory);
            if (!string.IsNullOrEmpty(report.ExtraAssetDirectory))
            {
                note += "；素材目录=" + report.ExtraAssetDirectory;
            }
            else
            {
                note += "；素材目录未设置（官谱的图片往往和谱面不在一个文件夹，可在设置页填「素材目录」）";
            }

            if (report.MissingNames.Count > 0)
            {
                note += "；缺：" + string.Join("、", report.MissingNames.ToArray());
                if (report.MissingImages > report.MissingNames.Count)
                {
                    note += " 等 " + report.MissingImages + " 个";
                }
            }

            return note;
        }

        // ---------- 资源收集（复制 / 打包共用） ----------

        internal sealed class CollectedAsset
        {
            internal string SourcePath;   // 磁盘上的来源文件
            internal string EntryName;    // 目标名（zip 条目 / 相对目标路径，'/' 分隔）
        }

        // 返回收集结果；json 可能被改写（音乐换名）。
        // extraAssetDir：关卡目录里找不到时再找的地方（设置页「素材目录」，可空）。
        private static Report Collect(string json, string levelDir, AudioClip fallbackClip, string extraAssetDir = null)
        {
            Report report = new Report { Json = json, LevelDirectory = levelDir, ExtraAssetDirectory = extraAssetDir };
            string songFilename = ExtractSongFilename(json);
            if (HasInvalidPathChars(songFilename))
            {
                // 歌名带路径非法字符时不能拿去拼路径：先放弃它，后面会用游戏内音频转存 WAV。
                report.AudioNote = "音乐名含路径非法字符，未按文件名查找：" + songFilename;
                songFilename = null;
            }

            if (string.IsNullOrEmpty(songFilename) && fallbackClip != null)
            {
                // v2.50.39：谱面本来就没引用音乐（场景烘焙型官谱如 RJ-X，重建谱面里没有 songFilename）。
                // 有游戏内音频就直接转存 WAV 并把引用补进谱面 —— 否则这条分支永远轮不到 fallbackClip。
                try
                {
                    string wavName = "devmode_" + SanitizeName(fallbackClip.name) + ".wav";
                    report.SongSourcePath = Path.Combine(Path.GetTempPath(), wavName);
                    AudioClipWavExporter.Write(fallbackClip, report.SongSourcePath);
                    report.SongEntryName = wavName;
                    report.AudioCopied = 1;
                    report.AudioNote = "谱面未引用音乐，已用游戏内音频转存 WAV：" + wavName;
                    report.Json = json;
                    RewriteSongFilename(ref report.Json, wavName);
                    report.TempWav = true;
                }
                catch (Exception ex)
                {
                    report.AudioNote = "音乐转存失败（" + ex.Message + "）";
                }
            }
            else if (!string.IsNullOrEmpty(songFilename))
            {
                string resolved = ResolveInFolder(levelDir, songFilename, audioSwap: true);
                bool audioFromExtra = false;
                if (resolved == null)
                {
                    resolved = ResolveInFolder(extraAssetDir, songFilename, audioSwap: true);
                    audioFromExtra = resolved != null;
                }

                if (resolved != null)
                {
                    report.AudioCopied = 1;
                    string resolvedName = Path.GetFileName(resolved);
                    string sourceNote = audioFromExtra ? "（取自素材目录）" : string.Empty;
                    if (!string.Equals(resolvedName, Path.GetFileName(songFilename), StringComparison.OrdinalIgnoreCase))
                    {
                        // 实际文件名与引用不一致（换扩展名命中）→ 改写谱面引用，保证游戏能加载。
                        string entryName = SanitizeName(resolvedName);
                        report.Json = json;
                        RewriteSongFilename(ref report.Json, entryName);
                        report.AudioNote = "已复制 " + resolvedName + sourceNote + "（原引用 " + songFilename + "，已改写谱面引用）";
                        songFilename = entryName;
                    }
                    else
                    {
                        report.AudioNote = "已复制 " + resolvedName + sourceNote;
                    }

                    report.SongEntryName = SanitizeName(resolvedName);
                    report.SongSourcePath = resolved;
                }
                else if (fallbackClip != null)
                {
                    // 目录里找不到 → 用游戏内已加载的音频转存 WAV。
                    try
                    {
                        string wavName = SanitizeName(Path.GetFileNameWithoutExtension(songFilename));
                        if (string.IsNullOrEmpty(wavName))
                        {
                            wavName = SanitizeName(fallbackClip.name);
                        }

                        wavName = "devmode_" + wavName + ".wav";
                        report.SongSourcePath = Path.Combine(Path.GetTempPath(), wavName);
                        AudioClipWavExporter.Write(fallbackClip, report.SongSourcePath);
                        report.SongEntryName = wavName;
                        report.AudioCopied = 1;
                        report.AudioNote = "音乐文件未找到，已用游戏内音频转存 WAV：" + wavName;
                        report.Json = json;
                        RewriteSongFilename(ref report.Json, wavName);
                        report.TempWav = true;
                    }
                    catch (Exception ex)
                    {
                        report.AudioNote = "音乐复制失败（" + ex.Message + "）";
                    }
                }
                else
                {
                    report.AudioNote = "音乐文件未找到：" + songFilename;
                }
            }

            foreach (string refName in ExtractAssetFilenames(report.Json))
            {
                if (string.Equals(refName, ExtractSongFilename(report.Json), StringComparison.OrdinalIgnoreCase))
                {
                    continue; // 音频已单独处理
                }

                string resolved = ResolveImage(levelDir, extraAssetDir, refName, out bool fromExtra);
                if (resolved == null)
                {
                    report.MissingImages++;
                    if (report.MissingNames.Count < 8)
                    {
                        report.MissingNames.Add(refName);
                    }

                    continue;
                }

                if (fromExtra)
                {
                    report.ImagesFromExtraFolder++;
                }

                report.Images.Add(new CollectedAsset
                {
                    SourcePath = resolved,
                    EntryName = refName.Replace('\\', '/'),
                });
                report.ImagesCopied++;
            }

            return report;
        }

        // ---------- 对外：导出成「游戏自定义关卡库」里的一个文件夹 ----------
        //
        // 游戏的自定义关卡列表（scnCLS）把 Worlds 根目录下的每个子文件夹当成一个关卡条目
        // （用非递归 Directory.GetDirectories 扫描），条目入口名固定为 main.adofai。
        // 所以一个关卡文件夹里放 main.adofai + 音乐 + 图片，游戏列表里就能直接选到并直接开玩，
        // 不必再走关卡编辑器。重复导出同一关卡 = 更新同一个文件夹：覆盖 main.adofai 与同名资源，
        // 并按上一次记录的清单清掉这一版不再引用的资源。

        internal const string WorldAdofaiName = "main.adofai";
        private const string WorldManifestName = "devmode_export.txt";

        internal sealed class WorldExport
        {
            internal bool Ok;
            internal string FolderPath;
            internal string AdofaiPath;
            internal string Message = string.Empty;
            // v2.50.103：提取体检要报「缺图 N 张」。ExportWorld 内部本来就 Collect 过一次，
            // 直接把计数透出来，免得体检再跑一遍 Collect（会重复搜盘、还可能造临时 WAV）。
            internal int MissingImages;
        }

        internal static WorldExport ExportWorld(string json, string worldName, string worldsRoot, string levelDir, AudioClip fallbackClip, string extraAssetDir = null, string folderSuffix = "_三球")
        {
            WorldExport export = new WorldExport();
            string folder = null;
            bool createdHere = false;
            try
            {
                if (string.IsNullOrEmpty(worldsRoot))
                {
                    export.Message = "拿不到「我的文档」目录，无法写入游戏关卡库";
                    return export;
                }

                // 第一步先把要写的东西全部准备好。这一步最容易出岔子：谱面里「任意」字符串都可能
                // 带路径非法字符（歌名富文本、author 里的竖线、comment 里的换行…），一旦在这里抛异常，
                // 绝不能在磁盘上留下一个空关卡夹 —— 游戏扫描 Worlds 时会给它报
                // "No level file at …!"（CI-X 就是这么坏掉的：文件夹建了、main.adofai 没写成）。
                Report report = Collect(json, levelDir, fallbackClip, extraAssetDir);

                string name = SanitizeName(worldName);
                if (string.IsNullOrEmpty(name))
                {
                    name = "level";
                }

                // folderSuffix：null = 默认 "_三球"（球数换算产物）；空串 = 不加后缀
                // （v2.50.38 官谱提取这类「本来就是正式关卡」的产物直接用关卡名当夹名）。
                string suffix = folderSuffix ?? "_三球";
                folder = Path.Combine(worldsRoot, name + suffix);
                string manifestPath = Path.Combine(folder, WorldManifestName);
                if (Directory.Exists(folder) && !File.Exists(manifestPath) && HasAnyEntry(folder))
                {
                    // 同名文件夹已存在、但不是本模组建的（可能是玩家自己的关卡）→ 改名，绝不覆盖。
                    folder = Path.Combine(worldsRoot, name + suffix + "_" + DateTime.Now.ToString("yyyyMMdd_HHmmss"));
                    manifestPath = Path.Combine(folder, WorldManifestName);
                }

                createdHere = !Directory.Exists(folder);
                Directory.CreateDirectory(folder);
                export.FolderPath = folder;
                export.AdofaiPath = Path.Combine(folder, WorldAdofaiName);

                HashSet<string> previous = ReadManifest(manifestPath);
                // 入口文件先写：这样即使后面的资源复制出问题，文件夹里也始终有一个能加载的谱面。
                File.WriteAllText(export.AdofaiPath, report.Json ?? json, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
                CopyAssets(report, folder);

                List<string> current = new List<string>();
                if (report.AudioCopied > 0 && !string.IsNullOrEmpty(report.SongEntryName))
                {
                    current.Add(report.SongEntryName);
                }

                foreach (CollectedAsset asset in report.Images)
                {
                    current.Add(asset.EntryName);
                }

                int removed = RemoveStale(folder, export.AdofaiPath, previous, current);
                WriteManifest(manifestPath, current);

                export.Ok = true;
                export.MissingImages = report.MissingImages;
                export.Message = report.AudioNote + "；" + ImageSummary(report)
                    + (removed > 0 ? "；清理上一版多余文件 " + removed + " 个" : string.Empty)
                    + AssetLookupNote(report);
                return export;
            }
            catch (Exception ex)
            {
                export.Ok = false;
                export.Message = "写入关卡库失败：" + ex.Message;
                // 把「这次刚建出来、又没写成 main.adofai」的文件夹删掉，别让游戏关卡列表里多一个坏条目。
                if (createdHere && !string.IsNullOrEmpty(folder)
                    && !File.Exists(Path.Combine(folder, WorldAdofaiName)))
                {
                    try
                    {
                        Directory.Delete(folder, recursive: true);
                        Debug.Log("[devmode] 已清理这次创建但没写成功的空关卡夹：" + folder);
                    }
                    catch (Exception)
                    {
                    }
                }

                return export;
            }
        }

        private static bool HasAnyEntry(string dir)
        {
            try
            {
                return Directory.GetFileSystemEntries(dir).Length > 0;
            }
            catch (Exception)
            {
                return true; // 读不到内容时按「有内容」处理（走改名分支，保守不覆盖）
            }
        }

        private static HashSet<string> ReadManifest(string path)
        {
            HashSet<string> set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            try
            {
                if (!File.Exists(path))
                {
                    return set;
                }

                foreach (string line in File.ReadAllLines(path))
                {
                    string trimmed = line.Trim();
                    if (trimmed.Length > 0)
                    {
                        set.Add(trimmed);
                    }
                }
            }
            catch (Exception)
            {
            }

            return set;
        }

        private static void WriteManifest(string path, List<string> entries)
        {
            try
            {
                File.WriteAllLines(path, entries.ToArray(), new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            }
            catch (Exception)
            {
            }
        }

        // 更新语义：只删「上一次导出记过、这一次不再需要」的资源和目录里非 main.adofai 的旧谱面；
        // 玩家自己往这个文件夹里放的东西一律不动。
        private static int RemoveStale(string folder, string keepAdofai, HashSet<string> previous, List<string> current)
        {
            int removed = 0;
            HashSet<string> now = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (string entry in current)
            {
                now.Add(entry);
            }

            foreach (string old in previous)
            {
                if (now.Contains(old) || string.Equals(old, WorldAdofaiName, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                try
                {
                    string full = Path.Combine(folder, old.Replace('/', Path.DirectorySeparatorChar));
                    if (File.Exists(full))
                    {
                        File.Delete(full);
                        removed++;
                    }
                }
                catch (Exception)
                {
                }
            }

            try
            {
                foreach (string file in Directory.GetFiles(folder, "*.adofai"))
                {
                    if (string.Equals(file, keepAdofai, StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }

                    try
                    {
                        File.Delete(file);
                        removed++;
                    }
                    catch (Exception)
                    {
                    }
                }
            }
            catch (Exception)
            {
            }

            return removed;
        }

        // ---------- 对外：从文件夹加载关卡（先把图片音频放好，再加载谱面） ----------
        //
        // 用户的用法：先把关卡文件夹建好、把图片与音频放进去，再加载这张谱。
        // 「加载」= 把文件夹里的谱面交给关卡编辑器打开；这个文件夹本身就是该谱的资源目录，
        // 里面的图片 / 音频会被直接使用（换算成 3 球时也一起带走），不必先加载谱面再满世界找素材。

        internal sealed class FolderScan
        {
            internal string Folder;
            internal string Name;   // 文件夹名（末级目录名，用来在列表里显示）
            internal bool Exists;
            internal readonly List<string> LevelFiles = new List<string>(); // main.adofai 排最前
            internal int Images;   // 文件夹顶层的图片数（列表里的快速预览）
            internal int Audio;    // 文件夹顶层的音频数
        }

        // 扫一个关卡文件夹：找出可作为入口的谱面（main.adofai 优先，其次其它 .adofai，backup 垫底）。
        internal static FolderScan ScanFolder(string folder)
        {
            FolderScan scan = new FolderScan { Folder = folder };
            if (string.IsNullOrEmpty(folder))
            {
                return scan;
            }

            try
            {
                if (!Directory.Exists(folder))
                {
                    return scan;
                }

                scan.Exists = true;
                scan.Name = Path.GetFileName(folder.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar));
                string main = Path.Combine(folder, WorldAdofaiName);
                if (File.Exists(main))
                {
                    scan.LevelFiles.Add(main);
                }

                List<string> backups = new List<string>();
                List<string> others = new List<string>();
                foreach (string file in Directory.GetFiles(folder, "*.adofai"))
                {
                    if (string.Equals(file, main, StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }

                    // backup.adofai 是关卡编辑器自己的自动备份，不当入口（除非文件夹里只有它）。
                    if (string.Equals(Path.GetFileName(file), "backup.adofai", StringComparison.OrdinalIgnoreCase))
                    {
                        backups.Add(file);
                    }
                    else
                    {
                        others.Add(file);
                    }
                }

                others.Sort(StringComparer.OrdinalIgnoreCase);
                backups.Sort(StringComparer.OrdinalIgnoreCase);
                scan.LevelFiles.AddRange(others);
                scan.LevelFiles.AddRange(backups);

                foreach (string file in Directory.GetFiles(folder))
                {
                    string ext = Path.GetExtension(file).ToLowerInvariant();
                    if (Array.IndexOf(ImageExtensions, ext) >= 0)
                    {
                        scan.Images++;
                    }
                    else if (Array.IndexOf(AudioExtensions, ext) >= 0)
                    {
                        scan.Audio++;
                    }
                }
            }
            catch (Exception)
            {
            }

            return scan;
        }

        // 只体检、不复制：走的是导出时同一套解析逻辑，所以这里报的「图片 N 张 / 缺 M」
        // 就是换算那一刻会拿走的东西 —— 加载完立刻能看出素材到底认不认。
        internal static Report Inspect(string json, string levelDir, string extraAssetDir = null)
        {
            return Collect(json, levelDir, null, extraAssetDir);
        }

        // 给面板用的一句话体检：这张谱在哪个目录里找资源、引用了多少图、音乐是什么、缺了谁。
        internal static string Describe(string levelFile, string extraAssetDir = null)
        {
            try
            {
                string json = File.ReadAllText(levelFile);
                Report report = Inspect(json, Path.GetDirectoryName(levelFile), extraAssetDir);
                string song = ExtractSongFilename(report.Json);
                if (string.IsNullOrEmpty(song))
                {
                    song = "(未引用)";
                }

                return Path.GetFileName(levelFile) + "：引用" + ImageSummary(report)
                    + "、音乐 " + song + "（" + report.AudioNote + "）";
            }
            catch (Exception ex)
            {
                return Path.GetFileName(levelFile) + "：读取失败（" + ex.Message + "）";
            }
        }

        // 图片计数文案（导出 / 打包 / 面板共用）：素材目录补了多少张要写出来，
        // 不然「图片 308 张（缺 0 张）」看不出这些图是从关卡目录拿的、还是从素材目录补的。
        internal static string ImageSummary(Report report)
        {
            if (report == null)
            {
                return "图片 0 张";
            }

            string text = "图片 " + report.ImagesCopied + " 张（关 " + (report.ImagesCopied - report.ImagesFromExtraFolder) + " / 素 " + report.ImagesFromExtraFolder
                + "，缺 " + report.MissingImages + "）";
            return text;
        }

        // ---------- 对外：复制到目录 ----------

        internal static Report CopyToDirectory(string json, string targetDir, string levelDir, AudioClip fallbackClip, string extraAssetDir = null)
        {
            Report report = Collect(json, levelDir, fallbackClip, extraAssetDir);
            CopyAssets(report, targetDir);
            return report;
        }

        // 把已经收集好的资源复制进目标目录（收集与复制拆开：关卡夹那条路径要「先全部准备好、再动磁盘」）。
        private static void CopyAssets(Report report, string targetDir)
        {
            Directory.CreateDirectory(targetDir);

            try
            {
                if (report.AudioCopied > 0 && !string.IsNullOrEmpty(report.SongSourcePath))
                {
                    CopyIfNeeded(report.SongSourcePath, Path.Combine(targetDir, report.SongEntryName.Replace('/', Path.DirectorySeparatorChar)));
                }

                foreach (CollectedAsset asset in report.Images)
                {
                    CopyIfNeeded(asset.SourcePath, Path.Combine(targetDir, asset.EntryName.Replace('/', Path.DirectorySeparatorChar)));
                }
            }
            catch (Exception ex)
            {
                report.AudioNote += "；资源复制出错：" + ex.Message;
            }

            if (report.TempWav && File.Exists(report.SongSourcePath))
            {
                try { File.Delete(report.SongSourcePath); } catch (Exception) { }
            }
        }

        private static void CopyIfNeeded(string source, string target)
        {
            if (File.Exists(target))
            {
                long existing = new FileInfo(target).Length;
                if (existing == new FileInfo(source).Length)
                {
                    return; // 同名同大小视为已复制（同一首歌被多个导出副本引用时只复制一次）
                }
            }

            string dir = Path.GetDirectoryName(target);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            File.Copy(source, target, overwrite: true);
        }

        // ---------- 对外：打包 zip ----------

        internal static Report PackZip(string json, string zipPath, string adofaiEntryName, string levelDir, AudioClip fallbackClip, string extraAssetDir = null)
        {
            Report report = Collect(json, levelDir, fallbackClip, extraAssetDir);

            using (FileStream stream = new FileStream(zipPath, FileMode.Create, FileAccess.Write))
            using (ZipArchive zip = new ZipArchive(stream, ZipArchiveMode.Create))
            {
                AddTextEntry(zip, adofaiEntryName, report.Json);
                if (report.AudioCopied > 0 && !string.IsNullOrEmpty(report.SongSourcePath))
                {
                    AddFileEntry(zip, report.SongEntryName, report.SongSourcePath);
                }

                foreach (CollectedAsset asset in report.Images)
                {
                    AddFileEntry(zip, asset.EntryName, asset.SourcePath);
                }
            }

            if (report.TempWav && File.Exists(report.SongSourcePath))
            {
                try { File.Delete(report.SongSourcePath); } catch (Exception) { }
            }

            return report;
        }

        private static void AddTextEntry(ZipArchive zip, string entryName, string text)
        {
            ZipArchiveEntry entry = zip.CreateEntry(entryName, System.IO.Compression.CompressionLevel.Optimal);
            using (Stream stream = entry.Open())
            {
                byte[] bytes = new UTF8Encoding(encoderShouldEmitUTF8Identifier: false).GetBytes(text);
                stream.Write(bytes, 0, bytes.Length);
            }
        }

        private static void AddFileEntry(ZipArchive zip, string entryName, string sourcePath)
        {
            ZipArchiveEntry entry = zip.CreateEntry(entryName, System.IO.Compression.CompressionLevel.Optimal);
            using (Stream entryStream = entry.Open())
            using (FileStream source = new FileStream(sourcePath, FileMode.Open, FileAccess.Read))
            {
                source.CopyTo(entryStream);
            }
        }
    }
}
