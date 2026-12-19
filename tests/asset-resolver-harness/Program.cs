using System;
using System.Collections.Generic;
using System.IO;
using ADOFAIMemorySwitches;

// 离线验证宿主：用真实官谱 + 真实素材目录跑模组里的 AssetPathResolver，
// 证明 v2.49.4 的「素材目录」回退确实能把官谱（CI-X）的 300 多张图一张不落地找齐。
//
// 为什么需要它：v2.49.3 把 GCS.internalLevelName 清空以修「重载显示加载失败」，
// 副作用是官谱图片不再走游戏资源包；官谱 JSON 又是一份没有扩展名的裸文件摆在别处
// （D:\...\A Dance of Fire and Ice\CI-X），图片和音乐却在另一个下载文件夹里 →
// 换算产物一张图都带不走 → 游戏退回占位贴图 → 装饰尺寸完全不对（巨大白块 / 黑点阵）。
// 光看代码没法确认「素材目录」真能补齐，所以拿真实数据跑一遍。
//
// 用法：
//   dotnet run -c Release -- [关卡文件] [素材目录] [期望图片数]
//   默认：D:\steam\steamapps\common\A Dance of Fire and Ice\CI-X
//         C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION
//   退出码 0 = 全部断言通过。
internal static class Program
{
    // 与 LevelAssets.Collect 的资源循环口径保持一致（那边在关卡目录、素材目录两次解析后统计）。
    // 若改动 LevelAssets.Collect 的计数方式，这里要同步。
    private sealed class Scan
    {
        internal int ImagesFound;
        internal int ImagesFromExtra;
        internal int ImagesMissing;
        internal string AudioSource;         // 音乐命中的磁盘文件（null = 没找到）
        internal bool AudioFromExtra;
        internal readonly List<string> Missing = new List<string>();
    }

    private static int Main(string[] args)
    {
        string levelFile = args.Length > 0 ? args[0] : @"D:\steam\steamapps\common\A Dance of Fire and Ice\CI-X";
        string extraDir = args.Length > 1 ? args[1] : @"C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION";
        int expectImages = args.Length > 2 ? int.Parse(args[2]) : -1;

        Console.WriteLine("== asset-resolver-harness ==");
        Console.WriteLine("level file : " + levelFile);
        Console.WriteLine("extra dir  : " + extraDir);

        if (!File.Exists(levelFile))
        {
            Console.WriteLine("FAIL: level file not found.");
            return 2;
        }

        // Main.DirectoryOf 的等价逻辑（镜像，不引用 Main.cs —— 那里拖 UnityEngine 进不来）。
        string levelDir = DirectoryOf(levelFile);
        Console.WriteLine("level dir  : " + levelDir + "   (Directory.Exists=" + Directory.Exists(levelDir) + ")");
        Console.WriteLine("extra dir  : exists=" + Directory.Exists(extraDir));
        Console.WriteLine();

        string json = File.ReadAllText(levelFile);
        string song = AssetPathResolver.ExtractSongFilename(json);
        List<string> refs = AssetPathResolver.ExtractAssetFilenames(json);

        int imageRefs = 0;
        int audioRefs = 0;
        foreach (string r in refs)
        {
            if (IsImage(r))
            {
                imageRefs++;
            }
            else if (IsAudio(r))
            {
                audioRefs++;
            }
        }

        Console.WriteLine("song ref   : " + (song ?? "(none)"));
        Console.WriteLine("asset refs : " + refs.Count + "  (image=" + imageRefs + " audio=" + audioRefs + ")" + Environment.NewLine);

        // A: 只用关卡自己的文件夹（= 玩家没填素材目录时的行为）
        Scan onlyLevel = RunScan(json, levelDir, null);
        Console.WriteLine("-- pass A: level folder only --");
        Console.WriteLine("  audio resolved : " + DescribeAudio(onlyLevel));
        Console.WriteLine("  images found   : " + onlyLevel.ImagesFound);
        Console.WriteLine("  images missing : " + onlyLevel.ImagesMissing);
        Console.WriteLine();

        // B: 关卡文件夹 + 素材目录（= v2.49.4 的修复）
        Scan withExtra = RunScan(json, levelDir, extraDir);
        Console.WriteLine("-- pass B: level folder + extra asset folder --");
        Console.WriteLine("  audio resolved : " + DescribeAudio(withExtra));
        Console.WriteLine("  images found   : " + withExtra.ImagesFound + "  (from extra: " + withExtra.ImagesFromExtra + ")");
        Console.WriteLine("  images missing : " + withExtra.ImagesMissing);
        if (withExtra.Missing.Count > 0)
        {
            Console.WriteLine("  missing names  : " + string.Join(", ", withExtra.Missing.ToArray()));
        }

        Console.WriteLine();

        bool ok = true;

        // 1) 回归事实：官谱 JSON 摆在别处时，关卡目录里一张图都找不到 —— 正是截图里尺寸异常的前提。
        if (onlyLevel.ImagesFound != 0)
        {
            Console.WriteLine("WARN: pass A unexpectedly found " + onlyLevel.ImagesFound + " image(s); this scenario assumes a bare official level file.");
        }

        // 2) 修复目标：填了素材目录后，引用的图片必须一张不缺。
        if (withExtra.ImagesMissing != 0)
        {
            Console.WriteLine("FAIL: " + withExtra.ImagesMissing + " referenced image(s) still unresolved with the extra asset folder.");
            ok = false;
        }

        if (withExtra.ImagesFound != imageRefs)
        {
            Console.WriteLine("FAIL: found " + withExtra.ImagesFound + " image(s) but the level references " + imageRefs + ".");
            ok = false;
        }

        if (withExtra.ImagesFromExtra != imageRefs)
        {
            Console.WriteLine("FAIL: expected all " + imageRefs + " image(s) to come from the extra folder, got " + withExtra.ImagesFromExtra + ".");
            ok = false;
        }

        if (withExtra.AudioSource == null)
        {
            Console.WriteLine("FAIL: song file not resolved even with the extra asset folder.");
            ok = false;
        }
        else if (!withExtra.AudioFromExtra)
        {
            Console.WriteLine("FAIL: song resolved but not from the extra folder (source=" + withExtra.AudioSource + ").");
            ok = false;
        }

        if (expectImages >= 0 && imageRefs != expectImages)
        {
            Console.WriteLine("FAIL: expected " + expectImages + " referenced image(s), found " + imageRefs + ".");
            ok = false;
        }

        // 3) 幂等：同一份数据跑第二遍必须给出完全一样的结果（递归搜索不能"看运气"）。
        Scan again = RunScan(json, levelDir, extraDir);
        if (again.ImagesFound != withExtra.ImagesFound || again.ImagesMissing != withExtra.ImagesMissing
            || again.ImagesFromExtra != withExtra.ImagesFromExtra || again.AudioSource != withExtra.AudioSource)
        {
            Console.WriteLine("FAIL: second run differs from the first (non-deterministic resolution).");
            ok = false;
        }

        Console.WriteLine(ok
            ? "PASS: every referenced image resolves once the extra asset folder is configured."
            : "FAILED.");
        return ok ? 0 : 1;
    }

    // --- 与 LevelAssets.Collect 的资源循环同构 ---

    private static Scan RunScan(string json, string levelDir, string extraDir)
    {
        Scan scan = new Scan();
        string song = AssetPathResolver.ExtractSongFilename(json);

        if (!string.IsNullOrEmpty(song) && !AssetPathResolver.HasInvalidPathChars(song))
        {
            string hit = AssetPathResolver.ResolveInFolder(levelDir, song, audioSwap: true);
            if (hit == null)
            {
                hit = AssetPathResolver.ResolveInFolder(extraDir, song, audioSwap: true);
                scan.AudioFromExtra = hit != null;
            }

            scan.AudioSource = hit;
        }

        foreach (string refName in AssetPathResolver.ExtractAssetFilenames(json))
        {
            if (string.Equals(refName, AssetPathResolver.ExtractSongFilename(json), StringComparison.OrdinalIgnoreCase))
            {
                continue; // 音频已单独处理
            }

            string resolved = AssetPathResolver.ResolveImage(levelDir, extraDir, refName, out bool fromExtra);
            if (resolved == null)
            {
                scan.ImagesMissing++;
                if (scan.Missing.Count < 8)
                {
                    scan.Missing.Add(refName);
                }

                continue;
            }

            if (fromExtra)
            {
                scan.ImagesFromExtra++;
            }

            scan.ImagesFound++;
        }

        return scan;
    }

    // --- Main.DirectoryOf 的镜像 ---

    private static string DirectoryOf(string path)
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

        return string.IsNullOrEmpty(Path.GetExtension(Path.GetFileName(full))) ? full : Path.GetDirectoryName(full);
    }

    private static bool IsImage(string name)
    {
        string ext = Path.GetExtension(name).ToLowerInvariant();
        return Array.IndexOf(AssetPathResolver.ImageExtensions, ext) >= 0;
    }

    private static bool IsAudio(string name)
    {
        string ext = Path.GetExtension(name).ToLowerInvariant();
        return Array.IndexOf(AssetPathResolver.AudioExtensions, ext) >= 0;
    }

    private static string DescribeAudio(Scan scan)
    {
        if (scan.AudioSource == null)
        {
            return "no";
        }

        return "yes" + (scan.AudioFromExtra ? " (from extra)" : " (from level folder)") + " -> " + scan.AudioSource;
    }
}
