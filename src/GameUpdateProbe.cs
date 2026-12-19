using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.112：游戏更新探针 —— 只读比对游戏关键文件的哈希基线。
    //
    // 为什么做：3.4.0 r150 那次核查是手工对新旧程序集 / resources / catalog 做哈希与指纹，
    // 每次游戏更新都要重复一遍。把基线记录 + 差异列举做成按钮，更新后一眼知道动了哪些文件。
    //
    // 边界：不下载、不解压、不修改游戏任何文件；基线写在模组目录 game_update_baseline.txt。
    // 按钮走主线程点击，哈希只读；找不到基线时「检查更新」只回一行提示，不猜基线。
    internal static class GameUpdateProbe
    {
        private sealed class Entry
        {
            internal string Path;
            internal long Size;
            internal long LastWriteTicks;
            internal string Hash;

            internal string Line()
            {
                return Path + "|" + Size.ToString(CultureInfo.InvariantCulture) + "|"
                    + LastWriteTicks.ToString(CultureInfo.InvariantCulture) + "|" + Hash;
            }

            internal static Entry Parse(string line)
            {
                string[] parts = line.Split('|');
                if (parts.Length != 4)
                {
                    return null;
                }
                if (!long.TryParse(parts[1], NumberStyles.Integer, CultureInfo.InvariantCulture, out long size)
                    || !long.TryParse(parts[2], NumberStyles.Integer, CultureInfo.InvariantCulture, out long ticks))
                {
                    return null;
                }
                return new Entry { Path = parts[0], Size = size, LastWriteTicks = ticks, Hash = parts[3] };
            }
        }

        // 相对游戏根目录；带 * 的格式按目录展开（catalog 文件名带哈希后缀）。
        private static readonly string[] ProbePaths =
        {
            "_Data/Managed/Assembly-CSharp.dll",
            "_Data/resources.assets",
            "_Data/globalgamemanagers",
            "_Data/StreamingAssets/aa/StandaloneWindows64/catalog_*.json",
            "_Data/StreamingAssets/aa/StandaloneWindows64/*.bundle",
        };

        private static string modDir;

        internal static string LastStatus { get; set; } = "未记录基线；先点「记录基线」。";
        internal static string[] LastLines { get; set; } = new string[] { "", "", "", "", "" };

        private static string BaselinePath => string.IsNullOrEmpty(modDir)
            ? null
            : Path.Combine(modDir, "game_update_baseline.txt");

        internal static void Initialize(string path)
        {
            modDir = path;
        }

        internal static string Capture()
        {
            string baseline = BaselinePath;
            if (string.IsNullOrEmpty(baseline))
            {
                return "记录失败：模组目录未知。";
            }
            try
            {
                string root = GameRoot();
                if (string.IsNullOrEmpty(root) || !Directory.Exists(root))
                {
                    return "记录失败：找不到游戏根目录。";
                }
                List<Entry> entries = Snapshot(root);
                if (entries.Count == 0)
                {
                    return "记录失败：探针路径一个都没找到。";
                }
                string dir = Path.GetDirectoryName(baseline);
                if (!string.IsNullOrEmpty(dir))
                {
                    Directory.CreateDirectory(dir);
                }
                StringBuilder sb = new StringBuilder();
                sb.Append("# devmode game update baseline\n");
                sb.Append("# captured ").Append(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture)).Append('\n');
                foreach (Entry e in entries)
                {
                    sb.Append(e.Line()).Append('\n');
                }
                File.WriteAllText(baseline, sb.ToString(), Encoding.UTF8);
                LastLines = new string[] { "基线文件：" + baseline, "纳入文件：" + entries.Count.ToString(CultureInfo.InvariantCulture), "", "", "" };
                Main.LogDev("[更新探针] 已记录基线：" + entries.Count + " 个文件 → " + baseline);
                return "已记录基线：" + entries.Count + " 个文件（" + DateTime.Now.ToString("HH:mm:ss") + "）。";
            }
            catch (Exception e)
            {
                return "记录失败：" + e.GetType().Name + " " + e.Message;
            }
        }

        internal static string Check()
        {
            string baseline = BaselinePath;
            if (string.IsNullOrEmpty(baseline) || !File.Exists(baseline))
            {
                LastLines = new string[] { "没有基线文件；先点「记录基线」。", "", "", "", "" };
                return "未记录基线；先点「记录基线」。";
            }
            try
            {
                string root = GameRoot();
                if (string.IsNullOrEmpty(root) || !Directory.Exists(root))
                {
                    return "检查失败：找不到游戏根目录。";
                }
                Dictionary<string, Entry> before = ReadBaseline(baseline);
                if (before.Count == 0)
                {
                    return "检查失败：基线里没有有效条目，请重新记录。";
                }
                Dictionary<string, Entry> after = new Dictionary<string, Entry>(StringComparer.OrdinalIgnoreCase);
                foreach (Entry e in Snapshot(root))
                {
                    after[e.Path] = e;
                }

                List<string> added = new List<string>();
                List<string> removed = new List<string>();
                List<string> changed = new List<string>();
                foreach (KeyValuePair<string, Entry> kv in after)
                {
                    if (!before.ContainsKey(kv.Key))
                    {
                        added.Add("新增 " + kv.Key);
                    }
                }
                foreach (KeyValuePair<string, Entry> kv in before)
                {
                    if (!after.ContainsKey(kv.Key))
                    {
                        removed.Add("缺失 " + kv.Key);
                    }
                    else if (!string.Equals(kv.Value.Hash, after[kv.Key].Hash, StringComparison.Ordinal)
                        || kv.Value.Size != after[kv.Key].Size)
                    {
                        changed.Add("变动 " + kv.Key);
                    }
                }
                added.Sort(StringComparer.Ordinal);
                removed.Sort(StringComparer.Ordinal);
                changed.Sort(StringComparer.Ordinal);

                List<string> detail = new List<string>();
                detail.AddRange(changed);
                detail.AddRange(added);
                detail.AddRange(removed);
                string[] lines = new string[5];
                for (int i = 0; i < lines.Length; i++)
                {
                    lines[i] = i < detail.Count ? detail[i] : "";
                }
                LastLines = lines;

                int total = changed.Count + added.Count + removed.Count;
                string status = "检查完成：探针 " + after.Count.ToString(CultureInfo.InvariantCulture)
                    + " 个文件，变动 " + total.ToString(CultureInfo.InvariantCulture)
                    + "（变动 " + changed.Count + " / 新增 " + added.Count + " / 缺失 " + removed.Count + "）。";
                Main.LogDev("[更新探针] " + status + (detail.Count == 0 ? "" : " 明细：" + string.Join("；", detail)));
                return status;
            }
            catch (Exception e)
            {
                return "检查失败：" + e.GetType().Name + " " + e.Message;
            }
        }

        private static string GameRoot()
        {
            try
            {
                return Directory.GetParent(Application.dataPath).FullName;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static Dictionary<string, Entry> ReadBaseline(string path)
        {
            Dictionary<string, Entry> result = new Dictionary<string, Entry>(StringComparer.OrdinalIgnoreCase);
            foreach (string raw in File.ReadAllLines(path, Encoding.UTF8))
            {
                if (string.IsNullOrWhiteSpace(raw) || raw.StartsWith("#", StringComparison.Ordinal))
                {
                    continue;
                }
                Entry e = Entry.Parse(raw);
                if (e != null && !string.IsNullOrEmpty(e.Path))
                {
                    result[e.Path] = e;
                }
            }
            return result;
        }

        private static List<Entry> Snapshot(string root)
        {
            List<Entry> result = new List<Entry>();
            foreach (string rel in ProbePaths)
            {
                string normalized = rel.Replace('/', Path.DirectorySeparatorChar);
                if (normalized.IndexOf('*') >= 0)
                {
                    string dir = Path.GetDirectoryName(normalized);
                    string pattern = Path.GetFileName(normalized);
                    if (string.IsNullOrEmpty(dir) || !Directory.Exists(Path.Combine(root, dir)))
                    {
                        continue;
                    }
                    foreach (string file in Directory.GetFiles(Path.Combine(root, dir), pattern, SearchOption.TopDirectoryOnly))
                    {
                        Add(result, root, file);
                    }
                }
                else
                {
                    Add(result, root, Path.Combine(root, normalized));
                }
            }
            result.Sort((a, b) => string.CompareOrdinal(a.Path, b.Path));
            return result;
        }

        private static void Add(List<Entry> list, string root, string fullPath)
        {
            try
            {
                if (!File.Exists(fullPath))
                {
                    return;
                }
                FileInfo fi = new FileInfo(fullPath);
                string rel = fullPath.StartsWith(root, StringComparison.OrdinalIgnoreCase)
                    ? fullPath.Substring(root.Length).TrimStart(Path.DirectorySeparatorChar, '/')
                    : fullPath;
                list.Add(new Entry
                {
                    Path = rel.Replace('\\', '/'),
                    Size = fi.Length,
                    LastWriteTicks = fi.LastWriteTimeUtc.Ticks,
                    Hash = HashFile(fullPath),
                });
            }
            catch (Exception e)
            {
                Main.LogDev("[更新探针] 跳过 " + fullPath + "：" + e.GetType().Name);
            }
        }

        private static string HashFile(string path)
        {
            using (SHA256 sha = SHA256.Create())
            using (FileStream fs = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
            {
                byte[] hash = sha.ComputeHash(fs);
                StringBuilder sb = new StringBuilder(hash.Length * 2);
                foreach (byte b in hash)
                {
                    sb.Append(b.ToString("x2", CultureInfo.InvariantCulture));
                }
                return sb.ToString();
            }
        }
    }
}
