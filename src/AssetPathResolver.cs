using System;
using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;

namespace ADOFAIMemorySwitches
{
    // 谱面引用的素材「怎么找」：先从 JSON 里抠出资源名，再去文件夹里按
    // 「精确相对路径 → 换扩展名（音频）→ 按文件名递归搜索」解析成磁盘文件。
    //
    // 为什么单独一个文件：这里全是纯 System.IO / 正则逻辑、不碰 UnityEngine，
    // 于是 tests/asset-resolver-harness 能在游戏外把它直接编译进来，用真实谱面 + 真实素材目录跑一遍。
    // v2.49.4 的「素材目录」（ExtraAssetFolder）就是这么验的 —— 官谱 CI-X 的 308 张图全在别的文件夹里，
    // 不实际跑一遍，光看代码没法确认它真能找齐。
    internal static class AssetPathResolver
    {
        internal static readonly string[] AudioExtensions = { ".ogg", ".wav", ".mp3", ".flac", ".m4a", ".aiff" };
        internal static readonly string[] ImageExtensions = { ".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp" };

        internal static readonly Regex SongRegex = new Regex("\"songFilename\"\\s*:\\s*\"([^\"]*)\"");
        // 任意键的字符串值只要以图片/音频扩展名结尾就按资源收集（覆盖 image / fileName / texture 等各种写法）。
        internal static readonly Regex ImageRegex =
            new Regex("\"[^\"]*\"\\s*:\\s*\"(?<path>[^\"\\n]+?)\"", RegexOptions.IgnoreCase);

        // ---------- 资源名 ----------

        internal static string ExtractSongFilename(string json)
        {
            if (string.IsNullOrEmpty(json))
            {
                return null;
            }

            Match match = SongRegex.Match(json);
            return match.Success ? match.Groups[1].Value : null;
        }

        internal static List<string> ExtractAssetFilenames(string json)
        {
            List<string> names = new List<string>();
            if (string.IsNullOrEmpty(json))
            {
                return names;
            }

            HashSet<string> seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (Match match in ImageRegex.Matches(json))
            {
                string path = match.Groups["path"].Value;
                if (string.IsNullOrEmpty(path) || path.Contains("\\\\") || path.StartsWith("http", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                // 这个正则会扫到谱面里「任意键」的字符串值，其中有些本来就带路径非法字符：
                // 歌名里的 <size=70> 富文本（CI-X）、author 里的竖线（CE-TTX）、
                // comment 里的换行（CE）。把它们喂给 Path.GetExtension 会抛
                // ArgumentException「Illegal characters in path」，而这里没有兜底 ——
                // 会让整次导出（关卡夹 + exports 副本）一起失败，所以先过滤掉。
                if (HasInvalidPathChars(path))
                {
                    continue;
                }

                string ext = Path.GetExtension(path).ToLowerInvariant();
                if (Array.IndexOf(ImageExtensions, ext) < 0 && Array.IndexOf(AudioExtensions, ext) < 0)
                {
                    continue;
                }

                if (seen.Add(path))
                {
                    names.Add(path);
                }
            }

            return names;
        }

        internal static string SanitizeName(string name)
        {
            if (string.IsNullOrEmpty(name))
            {
                return "level";
            }

            foreach (char c in Path.GetInvalidFileNameChars())
            {
                name = name.Replace(c, '_');
            }

            return name.Trim();
        }

        private static readonly char[] InvalidPathChars = BuildInvalidPathChars();

        private static char[] BuildInvalidPathChars()
        {
            var set = new HashSet<char>(Path.GetInvalidPathChars());
            foreach (char c in Path.GetInvalidFileNameChars())
            {
                set.Add(c);
            }

            var list = new List<char>(set);
            list.Sort();
            return list.ToArray();
        }

        // 谱面 JSON 里的任意字符串都可能被当成资源名，交给 Path.* 之前必须先过这一关。
        internal static bool HasInvalidPathChars(string value)
        {
            return !string.IsNullOrEmpty(value) && value.IndexOfAny(InvalidPathChars) >= 0;
        }

        internal static void RewriteSongFilename(ref string json, string newName)
        {
            string escaped = newName.Replace("\\", "\\\\").Replace("\"", "'");
            if (SongRegex.IsMatch(json))
            {
                json = SongRegex.Replace(json, match =>
                    "\"songFilename\":\"" + escaped + "\"", 1);
                return;
            }

            // v2.50.39：谱面本来就没有 songFilename 键（场景烘焙型官谱的重建谱面）→ 插到 settings 开头。
            json = Regex.Replace(
                json,
                "(\"settings\"\\s*:\\s*\\{)",
                "$1\"songFilename\":\"" + escaped + "\",",
                RegexOptions.None,
                TimeSpan.FromSeconds(2));
        }

        // ---------- 文件定位 ----------

        // 找一张图：先关卡自己的文件夹，再「素材目录」（设置页里那个，可空）。
        // foundInExtra 标记命中来源，日志里要分开报，不然「从素材目录补了 300 张」看不出来。
        internal static string ResolveImage(string levelDir, string extraAssetDir, string refName, out bool foundInExtra)
        {
            foundInExtra = false;
            string hit = ResolveInFolder(levelDir, refName, audioSwap: false);
            if (hit != null)
            {
                return hit;
            }

            hit = ResolveInFolder(extraAssetDir, refName, audioSwap: false);
            if (hit != null)
            {
                foundInExtra = true;
            }

            return hit;
        }

        // 在文件夹里定位谱面引用的文件：精确相对路径 → 换扩展名（音频）→ 按文件名递归搜索。
        //
        // v2.49.4：抽成「单个文件夹」版本，好让关卡目录和素材目录走同一套匹配规则。
        // 这条改动来自一次真实事故：玩家把官谱 CI-X 的单份 JSON 放在游戏根目录、300 张图片和音乐却
        // 留在下载文件夹里，于是换算产物一张图都没带走 → 游戏给装饰退回占位贴图 → 尺寸离谱
        //（装饰尺寸 = 贴图原始像素 × scale/100，而官谱的 scale 是按真实贴图调的）。
        internal static string ResolveInFolder(string folder, string refName, bool audioSwap)
        {
            if (string.IsNullOrEmpty(folder) || string.IsNullOrEmpty(refName) || !Directory.Exists(folder))
            {
                return null;
            }

            string normalized = refName.Replace('/', Path.DirectorySeparatorChar);
            try
            {
                string exact = Path.Combine(folder, normalized);
                if (File.Exists(exact))
                {
                    return exact;
                }

                string fileName = Path.GetFileName(normalized);
                string baseName = Path.GetFileNameWithoutExtension(normalized);

                // 音频引用扩展名对不上时（如引用 .ogg 实际是 .wav），在目录里换扩展名找。
                if (audioSwap)
                {
                    foreach (string ext in AudioExtensions)
                    {
                        string swapped = Path.Combine(Path.GetDirectoryName(exact) ?? folder, baseName + ext);
                        if (File.Exists(swapped))
                        {
                            return swapped;
                        }
                    }
                }

                // 最后按文件名递归搜（限定这一个文件夹，避免全盘扫描）。
                foreach (string hit in Directory.GetFiles(folder, fileName, SearchOption.AllDirectories))
                {
                    return hit;
                }

                if (audioSwap)
                {
                    foreach (string ext in AudioExtensions)
                    {
                        foreach (string hit in Directory.GetFiles(folder, baseName + ext, SearchOption.AllDirectories))
                        {
                            return hit;
                        }
                    }
                }
            }
            catch (Exception)
            {
                return null;
            }

            return null;
        }
    }
}
