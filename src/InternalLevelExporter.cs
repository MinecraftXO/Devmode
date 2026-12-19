using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.36 内置官谱提取（用户口径「想办法把不能用普通编辑器打开的官谱，如RJ-X」）。
    //
    // 背景：官谱有两类落盘方式——
    //   1. 游戏根目录裸文件（CI-X / XI-X）：本来就是明文 JSON，编辑器能开；
    //   2. **内部关卡**（RJ-X / XO-X / 1J-X 教程 / B-X / XN 系列等）：没有裸文件，
    //      谱面 JSON 作为 TextAsset 编译进 A Dance of Fire and Ice_Data/resources.assets。
    //      离线硬啃资源包可以做（tools/_extract_internal.py），但游戏运行时这些 TextAsset
    //      就在内存里——直接 Resources.FindObjectsOfTypeAll<TextAsset>() 拿全部已加载的
    //      TextAsset，凡正文带 "angleData"（关卡 JSON 的标志键）的就是谱面，原文写盘即可。
    //
    // 为什么原文直接写、不解析：编辑器和游戏用的是同一个 LevelData.LoadLevel 解析器，
    // 官方序列化里那些毛病（双逗号 ", ,"、`]` 后漏逗号、尾逗号）游戏自己都吃，编辑器一样吃。
    // 我们一解析再序列化反而可能丢字段 / 改格式。
    internal static class InternalLevelExporter
    {
        private static readonly Regex SongRegex = new Regex(
            "\"song\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"", RegexOptions.Compiled);
        private static readonly Regex ArtistRegex = new Regex(
            "\"artist\"\\s*:\\s*\"((?:[^\"\\\\]|\\\\.)*)\"", RegexOptions.Compiled);
        private static readonly Regex InvalidChars = new Regex("[\\\\/:*?\"<>|\\x00-\\x1f]", RegexOptions.Compiled);

        internal static string ExportAll(string worldsRoot)
        {
            if (string.IsNullOrEmpty(worldsRoot))
            {
                return "提取失败：拿不到 Worlds 目录（我的文档）。";
            }

            TextAsset[] assets;
            try
            {
                assets = Resources.FindObjectsOfTypeAll<TextAsset>();
            }
            catch (Exception e)
            {
                return "提取失败：Resources.FindObjectsOfTypeAll 抛异常 " + e.Message;
            }

            if (assets == null || assets.Length == 0)
            {
                return "内存里没有任何 TextAsset（先回主菜单/内置关卡页让游戏加载一遍再试）。";
            }

            Directory.CreateDirectory(worldsRoot);
            var seen = new HashSet<int>();          // 同一资源可能被多个对象引用，按内容哈希去重
            var written = new List<string>();
            var skippedExists = new List<string>();
            int scanned = 0;

            foreach (TextAsset asset in assets)
            {
                if (asset == null)
                {
                    continue;
                }

                string text;
                try
                {
                    text = asset.text;
                }
                catch (Exception)
                {
                    continue;
                }

                if (string.IsNullOrEmpty(text) || text.Length < 80 || !text.Contains("angleData"))
                {
                    continue;
                }

                scanned++;
                int hash = contentHash(text);
                if (!seen.Add(hash))
                {
                    continue;   // 同一份谱面的重复实例
                }

                string song = ExtractSetting(text, SongRegex);
                string artist = ExtractSetting(text, ArtistRegex);
                string baseName = BuildFolderName(asset.name, artist, song);

                string dir = Path.Combine(worldsRoot, baseName);
                string target = Path.Combine(dir, "main.adofai");
                if (File.Exists(target))
                {
                    // 已有同名文件夹：内容一样 = 重复提取（跳过）；不一样 = 换个名字不覆盖。
                    string old;
                    try
                    {
                        old = File.ReadAllText(target, Encoding.UTF8);
                    }
                    catch (Exception)
                    {
                        old = null;
                    }

                    if (old != null && contentHash(old) == hash)
                    {
                        skippedExists.Add(baseName);
                        continue;
                    }

                    int n = 2;
                    string dir2 = dir + " " + n;
                    while (File.Exists(Path.Combine(dir2, "main.adofai")))
                    {
                        string old2;
                        try
                        {
                            old2 = File.ReadAllText(Path.Combine(dir2, "main.adofai"), Encoding.UTF8);
                        }
                        catch (Exception)
                        {
                            old2 = null;
                        }

                        if (old2 != null && contentHash(old2) == hash)
                        {
                            dir2 = null;
                            break;
                        }

                        n++;
                        dir2 = dir + " " + n;
                    }

                    if (dir2 == null)
                    {
                        skippedExists.Add(baseName);
                        continue;
                    }

                    dir = dir2;
                    target = Path.Combine(dir, "main.adofai");
                    baseName = Path.GetFileName(dir);
                }

                try
                {
                    Directory.CreateDirectory(dir);
                    File.WriteAllText(target, text, new UTF8Encoding(false));
                    written.Add(baseName);
                }
                catch (Exception e)
                {
                    return "提取中断（写到 " + baseName + " 时出错：" + e.Message + "）；已成功 "
                        + written.Count + " 个：" + string.Join("、", written.ToArray());
                }
            }

            var sb = new StringBuilder();
            sb.Append("扫描 TextAsset ").Append(assets.Length).Append(" 个，命中谱面 ").Append(scanned)
                .Append(" 个：新写出 ").Append(written.Count).Append(" 个到 Worlds\\devmode");
            if (skippedExists.Count > 0)
            {
                sb.Append("，已存在且相同跳过 ").Append(skippedExists.Count).Append(" 个");
            }

            sb.Append("。");
            if (written.Count > 0)
            {
                sb.Append("\n新提取：").Append(string.Join("、", written.ToArray()));
            }

            if (scanned > 0 && written.Count == 0 && skippedExists.Count == 0)
            {
                sb.Append("\n（命中但一个都没写？可能是 Worlds 里有同名冲突，看日志。）");
            }

            return sb.ToString();
        }

        // 拿 settings 里的字段值：定位 "settings" 块再在窗口内搜键，防止正文里
        // SetText 歌词之类的自定义文本先被匹配上。
        private static string ExtractSetting(string text, Regex regex)
        {
            int idx = text.IndexOf("\"settings\"", StringComparison.Ordinal);
            string window = idx >= 0
                ? text.Substring(idx, Math.Min(4000, text.Length - idx))
                : text.Substring(0, Math.Min(2000, text.Length));
            Match m = regex.Match(window);
            if (!m.Success)
            {
                return string.Empty;
            }

            try
            {
                return Regex.Unescape(m.Groups[1].Value);
            }
            catch (Exception)
            {
                return m.Groups[1].Value;
            }
        }

        // 文件夹名：歌名优先（「RJ-1 Trickle Down」这类自带前缀），没有歌名退回 TextAsset 名。
        private static string BuildFolderName(string assetName, string artist, string song)
        {
            string raw = null;
            if (!string.IsNullOrEmpty(song) && song != "(no title)" && song.Length <= 60)
            {
                raw = string.IsNullOrEmpty(artist) ? song : artist + " " + song;
            }

            if (string.IsNullOrEmpty(raw))
            {
                raw = "内置-" + (string.IsNullOrEmpty(assetName) ? "未命名" : assetName);
            }

            raw = InvalidChars.Replace(raw, " ").Trim();
            if (raw.Length > 60)
            {
                raw = raw.Substring(0, 60).Trim();
            }

            return string.IsNullOrEmpty(raw) ? "内置-未命名" : raw;
        }

        private static int contentHash(string s)
        {
            unchecked
            {
                int h = 17;
                foreach (char c in s)
                {
                    h = h * 31 + c;
                }

                return h;
            }
        }
    }
}
