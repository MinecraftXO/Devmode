using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Threading;

namespace ADOFAIMemorySwitches
{
    /// <summary>
    /// v2.50.103：复用「提取体检」那份数据的三个实用工具。
    ///   ① 素材目录自动发现（后台线程；只推荐，点了才写 Settings）；
    ///   ② 存量提取副本一键修复（严格判据 + 改前备份 + 前后计数，绝不碰工坊谱/玩家自己的关卡）；
    ///   ③ 一键诊断包（体检 + 日志 + 设置 + 环境 打成 zip 到 exports）。
    ///
    /// 共同原则：**只读优先，写盘必须用户点按钮**；任何一步失败都只报文字、不抛到 OnGUI 外面。
    /// </summary>
    internal static class ExtractionTools
    {
        private const int MaxFilesPerRoot = 30000;
        private const int MaxMissingNamesToSearch = 6;
        private const int MaxDecoImages = 4000;

        internal sealed class AssetScanResult
        {
            internal string Folder = "";
            internal int Hits;
            internal int Missing;
            internal int Searched;
            internal string Message = "";
        }

        internal sealed class RepairResult
        {
            internal bool Ok;
            internal string Message = "";
            internal string BackupPath = "";
            internal int RemovedSpeeds;
            internal int RemovedDecos;
            internal int BeforeActions;
            internal int AfterActions;
            internal int BeforeDecos;
            internal int AfterDecos;
            internal string CameraNote = "";
        }

        internal static volatile bool AssetScanRunning;
        internal static AssetScanResult LastAssetScan;
        internal static string RecommendedFolder = "";
        internal static string ToolStatus = "";

        // ---------------- ① 素材目录自动发现 ----------------

        /// <summary>
        /// 在常见目录里按「谱面引用但关卡夹里没有」的文件名反查所在目录。
        /// 只统计命中数最多的那个目录并推荐，不复制任何文件、不写 Settings。
        /// 后台线程跑：下载夹/游戏根目录递归可能上百毫秒，不能压在 OnGUI 里。
        /// </summary>
        internal static void QueueAssetScan(string json, string levelFile, string extraFolder,
            string worldsRoot, string gameRoot, string persistentRoot)
        {
            if (AssetScanRunning) return;
            AssetScanRunning = true;
            RecommendedFolder = "";
            LastAssetScan = null;
            ToolStatus = "正在扫描候选目录……";

            string snapshot = json;
            ThreadPool.QueueUserWorkItem(delegate
            {
                AssetScanResult result = new AssetScanResult();
                try
                {
                    result = FindAssetFolder(snapshot, levelFile, extraFolder, worldsRoot, gameRoot, persistentRoot);
                }
                catch (Exception ex)
                {
                    result.Message = "扫描失败：" + ex.Message;
                }
                LastAssetScan = result;
                RecommendedFolder = string.IsNullOrEmpty(result.Folder) ? "" : result.Folder;
                ToolStatus = result.Message;
                AssetScanRunning = false;
                Main.LogDev("素材自动发现：" + result.Message);
            });
        }

        private static AssetScanResult FindAssetFolder(string json, string levelFile, string extraFolder,
            string worldsRoot, string gameRoot, string persistentRoot)
        {
            AssetScanResult result = new AssetScanResult();
            string levelDir = string.IsNullOrEmpty(levelFile) ? "" : Path.GetDirectoryName(levelFile);

            // 谱面引用的图片名（去重）—— 装饰图片是官谱最容易「找不到」的一批。
            HashSet<string> referenced = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            foreach (string deco in ExtractionAudit.SplitArray(json, "decorations"))
            {
                string image = ExtractionAudit.StringField(deco, "decorationImage");
                if (!string.IsNullOrEmpty(image)) referenced.Add(Path.GetFileName(image.Replace('/', Path.DirectorySeparatorChar)));
                if (referenced.Count >= MaxDecoImages) break;
            }
            foreach (string action in ExtractionAudit.SplitArray(json, "actions"))
            {
                string image = ExtractionAudit.StringField(action, "decorationImage");
                if (!string.IsNullOrEmpty(image)) referenced.Add(Path.GetFileName(image.Replace('/', Path.DirectorySeparatorChar)));
                if (referenced.Count >= MaxDecoImages) break;
            }

            // 关卡夹里已有的文件直接算「找得到」。
            HashSet<string> present = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (!string.IsNullOrEmpty(levelDir) && Directory.Exists(levelDir))
            {
                foreach (string file in SafeFiles(levelDir)) present.Add(Path.GetFileName(file));
            }
            if (!string.IsNullOrEmpty(extraFolder) && Directory.Exists(extraFolder))
            {
                foreach (string file in SafeFiles(extraFolder)) present.Add(Path.GetFileName(file));
            }

            List<string> missing = new List<string>();
            foreach (string name in referenced)
            {
                if (!present.Contains(name)) missing.Add(name);
            }
            result.Missing = missing.Count;
            if (missing.Count == 0)
            {
                result.Message = "谱面引用的 " + referenced.Count + " 张图在关卡夹/现有素材目录里都找得到，不用改。";
                return result;
            }

            List<string> names = missing.Take(MaxMissingNamesToSearch).ToList();
            HashSet<string> wanted = new HashSet<string>(names, StringComparer.OrdinalIgnoreCase);

            List<string> roots = new List<string>();
            AddRoot(roots, gameRoot);
            AddRoot(roots, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads"));
            AddRoot(roots, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "Downloads"));
            AddRoot(roots, worldsRoot);
            AddRoot(roots, persistentRoot);
            AddRoot(roots, extraFolder);

            Dictionary<string, HashSet<string>> hitsByDir = new Dictionary<string, HashSet<string>>(StringComparer.OrdinalIgnoreCase);
            int searched = 0;
            foreach (string root in roots)
            {
                foreach (string file in SafeFiles(root))
                {
                    searched++;
                    if (searched > MaxFilesPerRoot * roots.Count) break;
                    string fileName = Path.GetFileName(file);
                    if (!wanted.Contains(fileName)) continue;
                    string dir = Path.GetDirectoryName(file);
                    HashSet<string> hits;
                    if (!hitsByDir.TryGetValue(dir, out hits))
                    {
                        hits = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                        hitsByDir[dir] = hits;
                    }
                    hits.Add(fileName);
                }
            }
            result.Searched = searched;

            string bestDir = "";
            int bestHits = 0;
            foreach (KeyValuePair<string, HashSet<string>> pair in hitsByDir)
            {
                if (pair.Value.Count > bestHits)
                {
                    bestHits = pair.Value.Count;
                    bestDir = pair.Key;
                }
            }
            if (bestHits == 0)
            {
                result.Message = "缺 " + missing.Count + " 张图，在 " + roots.Count + " 个候选目录里扫了 "
                    + searched + " 个文件也没找到（前 " + names.Count + " 个名字："
                    + string.Join("、", names.ToArray()) + "）。请手动填素材目录。";
                return result;
            }

            result.Folder = bestDir;
            result.Hits = bestHits;
            result.Message = "缺 " + missing.Count + " 张图；推荐素材目录命中 " + bestHits + "/"
                + names.Count + " 个样本：" + bestDir + "（扫了 " + searched + " 个文件）。点「填入素材目录」才生效。";
            return result;
        }

        private static void AddRoot(List<string> roots, string path)
        {
            if (string.IsNullOrWhiteSpace(path)) return;
            string full;
            try { full = Path.GetFullPath(path); }
            catch (Exception) { return; }
            if (!Directory.Exists(full)) return;
            foreach (string existing in roots)
            {
                if (string.Equals(existing, full, StringComparison.OrdinalIgnoreCase)) return;
            }
            roots.Add(full);
        }

        /// <summary>递归枚举，单个根目录有文件数上限；权限异常直接跳过该目录。</summary>
        private static IEnumerable<string> SafeFiles(string root)
        {
            if (string.IsNullOrEmpty(root) || !Directory.Exists(root)) yield break;
            int count = 0;
            IEnumerator<string> iterator = null;
            try
            {
                iterator = Directory.EnumerateFiles(root, "*", SearchOption.AllDirectories).GetEnumerator();
            }
            catch (Exception)
            {
                yield break;
            }

            using (iterator)
            {
                while (count < MaxFilesPerRoot)
                {
                    string current;
                    try
                    {
                        if (!iterator.MoveNext()) break;
                        current = iterator.Current;
                    }
                    catch (Exception)
                    {
                        break;
                    }
                    count++;
                    yield return current;
                }
            }
        }

        // ---------------- ② 存量提取副本修复 ----------------

        /// <summary>
        /// 只修「本模组自己提取的旧副本」：目录里必须有 devmode_export.txt 清单。
        /// 判据与 v2.50.102 的三条防护同源：
        ///   · 同一格上有原版 SetSpeed（带 beatsPerMinute/speedType）时，删掉只有 bpmMultiplier 的那条；
        ///   · 装饰图片名命中编辑器 UI 黑名单的删掉（匿名 texture.png 一律留着，可能是作者素材）。
        /// 改前整文件备份，改后逐项报前后计数。绝不就地改写创意工坊谱。
        /// </summary>
        internal static RepairResult RepairOfficialCopy(string levelFile)
        {
            RepairResult result = new RepairResult();
            if (string.IsNullOrEmpty(levelFile) || !File.Exists(levelFile))
            {
                result.Message = "找不到最近一次提取的谱面文件。";
                return result;
            }

            string dir = Path.GetDirectoryName(levelFile);
            if (string.IsNullOrEmpty(dir) || !File.Exists(Path.Combine(dir, "devmode_export.txt")))
            {
                result.Message = "这个关卡夹不是本模组提取的产物（没有 devmode_export.txt 清单），拒绝改写。";
                return result;
            }
            string lower = levelFile.Replace('\\', '/').ToLowerInvariant();
            if (lower.Contains("/steamapps/workshop/content/"))
            {
                result.Message = "这是创意工坊谱面，模组绝不就地改写。";
                return result;
            }

            string json;
            try { json = File.ReadAllText(levelFile); }
            catch (Exception ex) { result.Message = "读取失败：" + ex.Message; return result; }

            List<string> actions = ExtractionAudit.SplitArray(json, "actions");
            List<string> decos = ExtractionAudit.SplitArray(json, "decorations");
            result.BeforeActions = actions.Count;
            result.BeforeDecos = decos.Count;

            // 先标出哪些格子有「原版」SetSpeed，只在这些格子上删扫描追加的那条。
            HashSet<int> nativeSpeedFloors = new HashSet<int>();
            foreach (string action in actions)
            {
                if (ExtractionAudit.StringField(action, "eventType") != "SetSpeed") continue;
                if (!ExtractionAudit.HasField(action, "beatsPerMinute") && !ExtractionAudit.HasField(action, "speedType")) continue;
                int floor = ExtractionAudit.IntField(action, "floor");
                if (floor != int.MinValue) nativeSpeedFloors.Add(floor);
            }

            List<string> keptActions = new List<string>();
            foreach (string action in actions)
            {
                if (ExtractionAudit.StringField(action, "eventType") == "SetSpeed"
                    && !ExtractionAudit.HasField(action, "beatsPerMinute")
                    && !ExtractionAudit.HasField(action, "speedType"))
                {
                    int floor = ExtractionAudit.IntField(action, "floor");
                    if (floor != int.MinValue && nativeSpeedFloors.Contains(floor))
                    {
                        result.RemovedSpeeds++;
                        continue;
                    }
                }
                keptActions.Add(action);
            }

            List<string> keptDecos = new List<string>();
            foreach (string deco in decos)
            {
                if (ExtractionAudit.IsEditorOnlyImage(ExtractionAudit.StringField(deco, "decorationImage")))
                {
                    result.RemovedDecos++;
                    continue;
                }
                keptDecos.Add(deco);
            }

            // v2.50.104：运镜也被 levelData.Encode 展平过，同一份「官谱原文」顺手还原。
            // 放在删减之后，避免 ReplaceArray 把还原结果覆盖回去。
            string updated;
            bool cameraApplied = false;
            try
            {
                updated = ReplaceArray(json, "actions", keptActions);
                updated = ReplaceArray(updated, "decorations", keptDecos);
                OfficialCameraRestorer.Result camera = OfficialCameraRestorer.Restore(
                    updated, null, AppDomain.CurrentDomain.BaseDirectory);
                if (camera.Applied)
                {
                    updated = camera.Json;
                    cameraApplied = true;
                    result.CameraNote = camera.Short;
                }
            }
            catch (Exception ex)
            {
                result.Message = "重组谱面失败，原文件未改：" + ex.Message;
                return result;
            }

            if (result.RemovedSpeeds == 0 && result.RemovedDecos == 0 && !cameraApplied)
            {
                result.Ok = true;
                result.Message = "这份副本已经是干净的（重复变速 0 条、编辑器 UI 装饰 0 个、运镜无需还原），没动文件。";
                return result;
            }

            try
            {
                string stamp = DateTime.Now.ToString("yyyyMMdd_HHmmss", CultureInfo.InvariantCulture);
                string backup = levelFile + ".bak_体检修复_" + stamp;
                File.Copy(levelFile, backup, false);
                result.BackupPath = backup;

                string tmp = levelFile + ".tmp_repair";
                File.WriteAllText(tmp, updated, new UTF8Encoding(false));
                File.Copy(tmp, levelFile, true);
                try { File.Delete(tmp); } catch (Exception) { }
            }
            catch (Exception ex)
            {
                result.Message = "写盘失败（备份可能已生成，原文件未改）：" + ex.Message;
                return result;
            }

            result.AfterActions = keptActions.Count;
            result.AfterDecos = keptDecos.Count;
            result.Ok = true;
            result.Message = "已修复：删重复 SetSpeed " + result.RemovedSpeeds + " 条、编辑器 UI 装饰 "
                + result.RemovedDecos + " 个；actions " + result.BeforeActions + "→" + result.AfterActions
                + "，decorations " + result.BeforeDecos + "→" + result.AfterDecos
                + (result.CameraNote.Length > 0 ? "；" + result.CameraNote : "")
                + "。改前备份 " + Path.GetFileName(result.BackupPath) + "。";
            Main.LogDev("存量副本修复：" + result.Message);
            return result;
        }

        /// <summary>把顶层数组的内容整段替换成 kept 里的原文（kept 元素自带 {}）。</summary>
        internal static string ReplaceArray(string json, string propertyName, List<string> kept)
        {
            if (string.IsNullOrEmpty(json)) throw new InvalidOperationException("谱面 JSON 为空");
            int key = json.IndexOf("\"" + propertyName + "\"", StringComparison.Ordinal);
            // 谱面没有这个数组时原样返回：只有重复速度、没有 decorations 键的旧副本也要能修。
            if (key < 0) return json;
            int start = json.IndexOf('[', key + propertyName.Length + 2);
            if (start < 0) throw new InvalidOperationException("数组格式无效：" + propertyName);

            int depth = 0;
            bool quoted = false;
            bool escaped = false;
            int end = -1;
            for (int i = start; i < json.Length; i++)
            {
                char c = json[i];
                if (quoted)
                {
                    if (escaped) escaped = false;
                    else if (c == '\\') escaped = true;
                    else if (c == '"') quoted = false;
                    continue;
                }
                if (c == '"') { quoted = true; continue; }
                if (c == '[') depth++;
                else if (c == ']' && --depth == 0) { end = i; break; }
            }
            if (end < 0) throw new InvalidOperationException("数组未闭合：" + propertyName);

            string content = string.Join(",", kept.ToArray());
            return json.Substring(0, start + 1) + content + json.Substring(end);
        }

        // ---------------- ③ 一键诊断包 ----------------

        /// <summary>
        /// 把体检全文、模组日志、其它模组探针/异常（日志尾部）、设置、环境打成一个 zip。
        /// 目标目录是 Mods\devmode\exports —— 部署时被保留，不会随更新清掉。
        /// </summary>
        internal static string BuildDiagnosticZip(string exportsDir, string persistentRoot, string gameRoot,
            string version, string levelFile, string extraFolder, string frameLines, string resourceLine)
        {
            try
            {
                Directory.CreateDirectory(exportsDir);
                string stamp = DateTime.Now.ToString("yyyyMMdd_HHmmss", CultureInfo.InvariantCulture);
                string zipPath = Path.Combine(exportsDir, "诊断包_" + stamp + ".zip");

                using (FileStream stream = new FileStream(zipPath, FileMode.Create, FileAccess.Write))
                using (ZipArchive zip = new ZipArchive(stream, ZipArchiveMode.Create))
                {
                    ExtractionAudit.Report report = ExtractionAudit.Last;
                    WriteText(zip, "提取体检.txt", report != null
                        ? report.FullText
                        : "本会话还没跑过官谱提取体检。\n进一首官谱点「提取到关卡库」后会自动生成。\n");

                    StringBuilder env = new StringBuilder();
                    env.AppendLine("devmode 诊断包 · " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture));
                    env.AppendLine("模组版本：" + version);
                    env.AppendLine("dll：" + SelfDllInfo());
                    env.AppendLine("游戏根目录：" + gameRoot);
                    env.AppendLine("当前谱面：" + levelFile);
                    env.AppendLine("素材目录：" + (string.IsNullOrEmpty(extraFolder) ? "(未填)" : extraFolder));
                    env.AppendLine("场景：" + UnityEngine.SceneManagement.SceneManager.GetActiveScene().name);
                    env.AppendLine();
                    env.AppendLine("[帧率]");
                    env.AppendLine(frameLines ?? "");
                    env.AppendLine();
                    env.AppendLine("[资源]");
                    env.AppendLine(resourceLine ?? "");
                    WriteText(zip, "环境.txt", env.ToString());

                    WriteText(zip, "设置.txt", DumpSettings());
                    WriteText(zip, "模组日志.txt", DevOnlyLog(persistentRoot));
                    WriteText(zip, "日志尾部.txt", TailLog(persistentRoot, 2000));
                }

                Main.LogDev("诊断包已生成：" + zipPath);
                return zipPath;
            }
            catch (Exception ex)
            {
                return "生成诊断包失败：" + ex.Message;
            }
        }

        private static void WriteText(ZipArchive zip, string entryName, string text)
        {
            ZipArchiveEntry entry = zip.CreateEntry(entryName, CompressionLevel.Optimal);
            using (Stream stream = entry.Open())
            {
                byte[] bytes = new UTF8Encoding(false).GetBytes(text ?? "");
                stream.Write(bytes, 0, bytes.Length);
            }
        }

        private static string SelfDllInfo()
        {
            try
            {
                string path = Assembly.GetExecutingAssembly().Location;
                using (SHA256 sha = SHA256.Create())
                using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                {
                    byte[] hash = sha.ComputeHash(stream);
                    StringBuilder sb = new StringBuilder();
                    foreach (byte b in hash) sb.Append(b.ToString("x2", CultureInfo.InvariantCulture));
                    return path + "  SHA256=" + sb;
                }
            }
            catch (Exception ex)
            {
                return "读取失败：" + ex.Message;
            }
        }

        private static string DumpSettings()
        {
            StringBuilder sb = new StringBuilder();
            try
            {
                Settings settings = Main.Settings;
                if (settings == null) return "设置还没加载。\n";
                FieldInfo[] fields = typeof(Settings).GetFields(BindingFlags.Public | BindingFlags.Instance);
                Array.Sort(fields, delegate (FieldInfo a, FieldInfo b) { return string.Compare(a.Name, b.Name, StringComparison.Ordinal); });
                foreach (FieldInfo field in fields)
                {
                    object value = null;
                    try { value = field.GetValue(settings); } catch (Exception) { }
                    sb.Append(field.Name).Append(" = ").Append(value == null ? "(null)" : value.ToString()).AppendLine();
                }
            }
            catch (Exception ex)
            {
                sb.AppendLine("读取设置失败：" + ex.Message);
            }
            return sb.ToString();
        }

        private static string LogPath(string persistentRoot)
        {
            return Path.Combine(persistentRoot, "Player.log");
        }

        /// <summary>Player.log 里所有本模组相关行 + 内存里最近的开发日志。</summary>
        private static string DevOnlyLog(string persistentRoot)
        {
            StringBuilder sb = new StringBuilder();
            string path = LogPath(persistentRoot);
            if (File.Exists(path))
            {
                try
                {
                    foreach (string line in File.ReadLines(path))
                    {
                        if (line.IndexOf("devmode]", StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            sb.AppendLine(line);
                        }
                    }
                }
                catch (Exception ex) { sb.AppendLine("读 Player.log 失败：" + ex.Message); }
            }
            else
            {
                sb.AppendLine("找不到 " + path);
            }
            sb.AppendLine();
            sb.AppendLine("---- 内存里的 devLog（最近若干条）----");
            try
            {
                foreach (string line in Main.RecentDevLog()) sb.AppendLine(line);
            }
            catch (Exception) { }
            return sb.ToString();
        }

        /// <summary>日志尾部：别的模组的探针、Unity 异常堆栈都在里面（v2.50.101 就靠这个定位 30fps）。</summary>
        private static string TailLog(string persistentRoot, int maxLines)
        {
            string path = LogPath(persistentRoot);
            if (!File.Exists(path)) return "找不到 " + path;
            try
            {
                const int maxBytes = 1024 * 1024;
                byte[] bytes;
                using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                {
                    long length = stream.Length;
                    long take = Math.Min(length, maxBytes);
                    stream.Seek(length - take, SeekOrigin.Begin);
                    bytes = new byte[take];
                    int read = stream.Read(bytes, 0, (int)take);
                    if (read != take) Array.Resize(ref bytes, read);
                }
                string text = Encoding.UTF8.GetString(bytes);
                string[] lines = text.Split('\n');
                int from = Math.Max(0, lines.Length - maxLines);
                StringBuilder sb = new StringBuilder();
                sb.AppendLine("（Player.log 尾部最多 " + maxLines + " 行 / 1 MiB，含其它模组探针与异常堆栈）");
                for (int i = from; i < lines.Length; i++) sb.AppendLine(lines[i].TrimEnd('\r'));
                return sb.ToString();
            }
            catch (Exception ex)
            {
                return "读日志尾部失败：" + ex.Message;
            }
        }

        // ---------------- 场景 ffx 组件类型（烘焙型官谱的「还原覆盖率」可见性） ----------------

        /// <summary>
        /// 列出场景里出现的 ffx* 组件类型名（去重）。不是自动判定「有没有漏映射」，
        /// 而是让报告能同时看到「场景里有什么」和「成品里还原出了什么」——
        /// SceneFloorEventExporter 的 moveTrackCovered / CollectMoveTrackWaves 目前只在 XT-X 上验证过，
        /// 先补可见性，别急着再加事件类型。
        /// </summary>
        internal static string[] ScanFfxTypeNames()
        {
            SortedSet<string> names = new SortedSet<string>(StringComparer.Ordinal);
            try
            {
                UnityEngine.MonoBehaviour[] behaviours = UnityEngine.Object.FindObjectsOfType<UnityEngine.MonoBehaviour>();
                foreach (UnityEngine.MonoBehaviour behaviour in behaviours)
                {
                    if (behaviour == null) continue;
                    string name = behaviour.GetType().Name;
                    if (name.StartsWith("ffx", StringComparison.OrdinalIgnoreCase)) names.Add(name);
                    if (names.Count >= 40) break;
                }
            }
            catch (Exception)
            {
                // 场景切换期间找不到组件是正常的，报个空表就行。
            }
            return names.ToArray();
        }
    }
}
