using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace ADOFAIMemorySwitches
{
    /// <summary>
    /// v2.50.103：官谱提取对拍（**纯只读**，不碰游戏状态、不改谱面）。
    ///
    /// 为什么要有这一层：v2.50.99 把「本模组自己写的值」当成外部事实、v2.50.101 只能靠
    /// 别的模组的探针定位 30fps、v2.50.102 靠人肉对比「原始 CI-X vs 提取副本」才发现
    /// 补全逻辑叠了一层 —— 三次返工是同一个缺口：**没有自动对拍**。
    ///
    /// 这里在提取开始时留一份「补全前」的 JSON 快照，写盘后与成品逐项比对：
    ///   · actions 按 eventType 计数差；
    ///   · decorations 逐图计数差（原谱有的图一条不差才算干净）；
    ///   · 同一格既有原版 SetSpeed（带 beatsPerMinute）又有扫描追加的（只有 bpmMultiplier）；
    ///   · 编辑器界面元素（选中框 / 玩家气泡 / 粒子预览）被当成装饰写进谱面；
    ///   · 场景烘焙型官谱还能看到「从场景组件还原出了哪些事件类型」。
    ///
    /// 判据只看谱面自身的数据，不猜「这是哪一类官谱」，也不依赖磁盘上能不能找到原始文件
    /// —— baseline 是内存里的快照，永远拿得到。
    /// </summary>
    internal static class ExtractionAudit
    {
        internal const int LineCount = 6;

        // 与 SceneResourceExporter.EditorOnlySpriteHints 同一份口径：这些是编辑器/玩家界面对象，
        // 不是谱面装饰。大小写不敏感。
        private static readonly string[] EditorOnlyHints =
        {
            "selection_borders", "player-bubble", "addparticle"
        };

        internal sealed class Report
        {
            internal string Scene = "";
            internal string LevelFile = "";
            internal string TimeText = "";
            internal string AssetNote = "";
            internal string[] Lines = new string[LineCount];
            internal string FullText = "";
            internal bool HasProblem;
            internal int ProblemCount;
            internal int BaseActions;
            internal int FinalActions;
            internal int BaseDecorations;
            internal int FinalDecorations;
            internal int DuplicateSpeedFloors;
            internal int EditorUiDecorations;
            internal int MissingImages;
            internal string[] DuplicateFloorText = new string[0];
            internal string[] ExtraDecorationImages = new string[0];
            internal string[] FfxTypeNames = new string[0];
            internal string[] FinalEventTypes = new string[0];
            internal string CameraNote = "";
        }

        /// <summary>最近一次体检。面板、诊断包、素材发现都读它（只在主线程写）。</summary>
        internal static Report Last { get; private set; }

        internal static string[] IdleLines()
        {
            string[] lines = new string[LineCount];
            lines[0] = "官谱提取体检：还没跑过。进一首官谱、点「提取到关卡库」后这里自动出数。";
            lines[1] = "对拍的是「补全前的谱面」与「写盘的成品」，不依赖磁盘上找不找得到原文件。";
            lines[2] = "看的是：事件计数差 / 装饰逐图差 / 重复变速格 / 编辑器 UI 装饰 / 资源缺失。";
            lines[3] = "";
            lines[4] = "";
            lines[5] = "推荐素材目录：尚未扫描";
            return lines;
        }

        /// <summary>
        /// baselineJson = 补全前快照；finalJson = 写盘用的成品 JSON。
        /// assetNote / missingImages 来自 LevelAssets.ExportWorld 的资源报告（不重复跑一遍 Collect）。
        /// ffxTypeNames = 场景里出现的 ffx* 组件类型名（烘焙型官谱才有意义，可为 null）。
        /// </summary>
        internal static Report Compare(string baselineJson, string finalJson, string scene, string levelFile,
            string assetNote, int missingImages, string[] ffxTypeNames, string reportDir,
            string cameraNote, string cameraShort)
        {
            Report report = new Report();
            report.Scene = scene ?? "";
            report.LevelFile = levelFile ?? "";
            report.TimeText = DateTime.Now.ToString("HH:mm:ss", CultureInfo.InvariantCulture);
            report.AssetNote = assetNote ?? "";
            report.MissingImages = missingImages;
            report.FfxTypeNames = ffxTypeNames ?? new string[0];
            report.CameraNote = cameraNote ?? "";

            List<string> baseActions = SplitArray(baselineJson, "actions");
            List<string> finalActions = SplitArray(finalJson, "actions");
            List<string> baseDecos = SplitArray(baselineJson, "decorations");
            List<string> finalDecos = SplitArray(finalJson, "decorations");
            report.BaseActions = baseActions.Count;
            report.FinalActions = finalActions.Count;
            report.BaseDecorations = baseDecos.Count;
            report.FinalDecorations = finalDecos.Count;

            Dictionary<string, int> baseTypes = CountEventTypes(baseActions);
            Dictionary<string, int> finalTypes = CountEventTypes(finalActions);
            report.FinalEventTypes = TopTypeLines(finalTypes, 8);

            // ① 重复变速格：同一格上既有「原版 SetSpeed」（带 beatsPerMinute / speedType）
            //    又有「扫描追加的」（只有 bpmMultiplier）⇒ 该格速度被乘两遍。
            Dictionary<int, int[]> speedFloors = CollectSpeedFloors(finalActions);
            List<int> duplicates = new List<int>();
            foreach (KeyValuePair<int, int[]> pair in speedFloors)
            {
                if (pair.Value[0] > 0 && pair.Value[1] > 0)
                {
                    duplicates.Add(pair.Key);
                }
            }
            duplicates.Sort();
            report.DuplicateSpeedFloors = duplicates.Count;
            List<string> dupText = new List<string>();
            foreach (int floor in duplicates)
            {
                if (dupText.Count < 10) dupText.Add(floor.ToString(CultureInfo.InvariantCulture));
            }
            if (duplicates.Count > dupText.Count)
            {
                dupText.Add("…共 " + duplicates.Count + " 格");
            }
            report.DuplicateFloorText = dupText.ToArray();

            // ② 编辑器 UI 元素混进装饰。
            int uiDecos = 0;
            foreach (string deco in finalDecos)
            {
                string image = StringField(deco, "decorationImage");
                if (IsEditorOnlyImage(image)) uiDecos++;
            }
            report.EditorUiDecorations = uiDecos;

            // ③ 成品比原谱多出来的装饰，按图片名聚合（原谱自带数据才有可比性）。
            Dictionary<string, int> baseImages = CountDecorationImages(baseDecos);
            Dictionary<string, int> finalImages = CountDecorationImages(finalDecos);
            List<string> extra = new List<string>();
            if (report.BaseDecorations > 0)
            {
                List<KeyValuePair<string, int>> diffs = new List<KeyValuePair<string, int>>();
                foreach (KeyValuePair<string, int> pair in finalImages)
                {
                    int was;
                    baseImages.TryGetValue(pair.Key, out was);
                    if (pair.Value > was)
                    {
                        diffs.Add(new KeyValuePair<string, int>(pair.Key, pair.Value - was));
                    }
                }
                diffs.Sort(delegate (KeyValuePair<string, int> a, KeyValuePair<string, int> b)
                {
                    return b.Value.CompareTo(a.Value);
                });
                for (int i = 0; i < diffs.Count && i < 8; i++)
                {
                    extra.Add(diffs[i].Key + " +" + diffs[i].Value.ToString(CultureInfo.InvariantCulture));
                }
                if (diffs.Count > 8) extra.Add("…共 " + diffs.Count.ToString(CultureInfo.InvariantCulture) + " 种图");
            }
            report.ExtraDecorationImages = extra.ToArray();

            // ④ 结论：只有「谱面自己带数据还被补了一层」才算异常。
            //    烘焙型官谱 baseline 本来就是空壳，补出的事件/装饰是唯一的来源，不算叠补丁。
            int problems = 0;
            List<string> reasons = new List<string>();
            if (report.DuplicateSpeedFloors > 0)
            {
                problems++;
                reasons.Add("重复变速格 " + report.DuplicateSpeedFloors + " 处（速度被乘两遍）");
            }
            if (report.EditorUiDecorations > 0)
            {
                problems++;
                reasons.Add("编辑器 UI 装饰 " + report.EditorUiDecorations + " 个");
            }
            bool nativeData = report.BaseActions > 0 || report.BaseDecorations > 0;
            if (nativeData && report.FinalDecorations > report.BaseDecorations)
            {
                problems++;
                reasons.Add("装饰在原有 " + report.BaseDecorations + " 个之上多了 "
                    + (report.FinalDecorations - report.BaseDecorations) + " 个");
            }
            if (nativeData && CountExtraSetSpeed(baseActions, finalActions) > 0)
            {
                problems++;
                reasons.Add("SetSpeed 在原有事件之外多了 " + CountExtraSetSpeed(baseActions, finalActions) + " 条");
            }
            if (report.MissingImages > 0)
            {
                reasons.Add("缺图 " + report.MissingImages + " 张（不是提取 bug，是素材目录没填对）");
            }
            report.ProblemCount = problems;
            report.HasProblem = problems > 0;

            // ---- 面板固定 6 行：控件数永远不变（v2.50.100 的 IMGUI 崩溃链） ----
            string verdict = problems > 0
                ? "发现 " + problems + " 处异常：" + string.Join("；", reasons.ToArray())
                : (nativeData ? "正常：原谱数据一条不差，没有叠补丁" : "正常：场景烘焙型，事件全部来自组件还原");
            if (!string.IsNullOrEmpty(cameraShort)) verdict += "；" + cameraShort;
            report.Lines[0] = "最近体检 " + report.TimeText + " · " + report.Scene + " · " + verdict;
            report.Lines[1] = "事件：补全前 " + report.BaseActions + " 条 → 成品 " + report.FinalActions
                + " 条（+" + (report.FinalActions - report.BaseActions) + "）；成品类型 "
                + (report.FinalEventTypes.Length > 0 ? string.Join(" ", report.FinalEventTypes) : "无");
            report.Lines[2] = "装饰：补全前 " + report.BaseDecorations + " 个 → 成品 " + report.FinalDecorations
                + " 个（+" + (report.FinalDecorations - report.BaseDecorations) + "）；编辑器 UI 元素 "
                + report.EditorUiDecorations + " 个";
            report.Lines[3] = "速度：重复变速格 " + report.DuplicateSpeedFloors + " 处"
                + (dupText.Count > 0 ? "（floor " + string.Join("、", dupText.ToArray()) + "）" : "");
            string note = report.AssetNote;
            if (note.Length > 150) note = note.Substring(0, 150) + "…";
            report.Lines[4] = "资源：" + (note.Length > 0 ? note : "（无可用报告）");
            report.Lines[5] = (Last != null && Last.Lines != null && Last.Lines.Length == LineCount
                && Last.Lines[5] != null && Last.Lines[5].StartsWith("推荐素材目录：")
                && !Last.Lines[5].EndsWith("尚未扫描"))
                ? Last.Lines[5]
                : "推荐素材目录：尚未扫描";

            // ---- 完整报告（日志 / 导出 / 诊断包用） ----
            StringBuilder text = new StringBuilder();
            text.AppendLine("devmode 官谱提取体检 · " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss", CultureInfo.InvariantCulture));
            text.AppendLine("场景：" + report.Scene);
            text.AppendLine("产物：" + report.LevelFile);
            text.AppendLine("结论：" + verdict);
            text.AppendLine();
            text.AppendLine("[对拍] 补全前 → 成品");
            text.AppendLine("  actions     " + report.BaseActions + " → " + report.FinalActions);
            text.AppendLine("  decorations " + report.BaseDecorations + " → " + report.FinalDecorations);
            text.AppendLine("  说明：baseline 是提取开始时的内存快照，不是磁盘上的原始文件；");
            text.AppendLine("        烘焙型官谱 baseline 本来就没有事件/装饰，补出来的都是唯一来源。");
            text.AppendLine();
            text.AppendLine("[成品事件类型]");
            if (report.FinalEventTypes.Length == 0) text.AppendLine("  （无）");
            foreach (string line in report.FinalEventTypes) text.AppendLine("  " + line);
            text.AppendLine();
            text.AppendLine("[事件类型计数差]");
            SortedSet<string> typeNames = new SortedSet<string>(baseTypes.Keys);
            typeNames.UnionWith(finalTypes.Keys);
            foreach (string name in typeNames)
            {
                int was = baseTypes.ContainsKey(name) ? baseTypes[name] : 0;
                int now = finalTypes.ContainsKey(name) ? finalTypes[name] : 0;
                if (was != now)
                {
                    text.AppendLine("  " + name + "  " + was + " → " + now + "（" + (now - was).ToString("+0;-0", CultureInfo.InvariantCulture) + "）");
                }
            }
            text.AppendLine();
            text.AppendLine("[重复变速格] " + report.DuplicateSpeedFloors + " 处");
            if (dupText.Count > 0) text.AppendLine("  floor " + string.Join("、", dupText.ToArray()));
            text.AppendLine("[编辑器 UI 装饰] " + report.EditorUiDecorations + " 个");
            text.AppendLine("[成品多出来的装饰图片] " + (extra.Count > 0 ? string.Join("；", extra.ToArray()) : "无"));
            text.AppendLine();
            text.AppendLine("[场景 ffx 组件类型] " + report.FfxTypeNames.Length + " 种（仅烘焙型官谱有值）");
            foreach (string name in report.FfxTypeNames) text.AppendLine("  " + name);
            text.AppendLine();
            text.AppendLine("[运镜还原] " + (report.CameraNote.Length > 0 ? report.CameraNote : "（本次未执行）"));
            text.AppendLine();
            // v2.50.105：用户口径「移动视角的所有配置都要读取」—— 把实际读到的字段与
            // 逐字段命中数写进报告全文。数据来自 OfficialCameraRestorer 的最近一次快照，
            // 不改 Compare 签名、面板仍固定 6 行。原文 = 官谱原文；Encode = levelData.Encode() 输出。
            text.AppendLine("[运镜字段] " + OfficialCameraRestorer.LastFields.Length
                + " 项（原文 / Encode 两组逐字段命中数；任何新字段也会自动追加）");
            foreach (string hit in OfficialCameraRestorer.LastFieldHits) text.AppendLine("  " + hit);
            text.AppendLine("  逐条比对：" + (OfficialCameraRestorer.LastDiffs.Length == 0
                ? "全部一致" : string.Join("；", OfficialCameraRestorer.LastDiffs)));
            text.AppendLine();
            text.AppendLine("[资源] " + report.AssetNote);
            text.AppendLine("[缺图] " + report.MissingImages + " 张");
            report.FullText = text.ToString();

            Last = report;
            TrySave(report, reportDir);
            return report;
        }

        /// <summary>扫描完成后把推荐目录回填到第 6 行（面板在 Layout 趟采样，下一帧生效）。</summary>
        internal static void SetRecommendedFolder(string folder)
        {
            Report report = Last;
            if (report == null || report.Lines == null || report.Lines.Length != LineCount) return;
            report.Lines[5] = string.IsNullOrEmpty(folder) ? "推荐素材目录：未找到（缺的图在候选目录里都没有）"
                : "推荐素材目录：" + folder;
            if (!string.IsNullOrEmpty(report.FullText))
            {
                report.FullText += Environment.NewLine + "[推荐素材目录] " + folder + Environment.NewLine;
            }
        }

        private static void TrySave(Report report, string reportDir)
        {
            if (string.IsNullOrEmpty(reportDir)) return;
            try
            {
                Directory.CreateDirectory(reportDir);
                string name = "提取体检_" + Sanitize(report.Scene) + "_"
                    + DateTime.Now.ToString("yyyyMMdd_HHmmss", CultureInfo.InvariantCulture) + ".txt";
                File.WriteAllText(Path.Combine(reportDir, name), report.FullText, new UTF8Encoding(false));
            }
            catch (Exception)
            {
                // 报告写不出去不该让提取失败。内存里那份仍在，诊断包还能带走。
            }
        }

        private static string Sanitize(string value)
        {
            if (string.IsNullOrEmpty(value)) return "level";
            foreach (char c in Path.GetInvalidFileNameChars()) value = value.Replace(c, '_');
            return value.Length > 40 ? value.Substring(0, 40) : value;
        }

        private static int CountExtraSetSpeed(List<string> baseActions, List<string> finalActions)
        {
            int was = 0, now = 0;
            foreach (string action in baseActions) if (StringField(action, "eventType") == "SetSpeed") was++;
            foreach (string action in finalActions) if (StringField(action, "eventType") == "SetSpeed") now++;
            return now > was ? now - was : 0;
        }

        private static Dictionary<string, int> CountEventTypes(List<string> actions)
        {
            Dictionary<string, int> map = new Dictionary<string, int>(StringComparer.Ordinal);
            foreach (string action in actions)
            {
                string type = StringField(action, "eventType");
                if (string.IsNullOrEmpty(type)) type = "(无 eventType)";
                int count;
                map.TryGetValue(type, out count);
                map[type] = count + 1;
            }
            return map;
        }

        private static Dictionary<string, int> CountDecorationImages(List<string> decos)
        {
            Dictionary<string, int> map = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            foreach (string deco in decos)
            {
                string image = StringField(deco, "decorationImage");
                if (string.IsNullOrEmpty(image)) image = "(无图名)";
                int count;
                map.TryGetValue(image, out count);
                map[image] = count + 1;
            }
            return map;
        }

        private static string[] TopTypeLines(Dictionary<string, int> types, int max)
        {
            List<KeyValuePair<string, int>> list = new List<KeyValuePair<string, int>>(types);
            list.Sort(delegate (KeyValuePair<string, int> a, KeyValuePair<string, int> b)
            {
                int byCount = b.Value.CompareTo(a.Value);
                return byCount != 0 ? byCount : string.Compare(a.Key, b.Key, StringComparison.Ordinal);
            });
            List<string> lines = new List<string>();
            for (int i = 0; i < list.Count && i < max; i++)
            {
                lines.Add(list[i].Key + "×" + list[i].Value.ToString(CultureInfo.InvariantCulture));
            }
            if (list.Count > max) lines.Add("等 " + list.Count.ToString(CultureInfo.InvariantCulture) + " 种");
            return lines.ToArray();
        }

        /// <summary>floor → [原版条数, 扫描追加条数]。</summary>
        private static Dictionary<int, int[]> CollectSpeedFloors(List<string> actions)
        {
            Dictionary<int, int[]> map = new Dictionary<int, int[]>();
            foreach (string action in actions)
            {
                if (StringField(action, "eventType") != "SetSpeed") continue;
                int floor = IntField(action, "floor");
                if (floor == int.MinValue) continue;
                int[] counts;
                if (!map.TryGetValue(floor, out counts))
                {
                    counts = new int[2];
                    map[floor] = counts;
                }
                // 原版 SetSpeed 带 beatsPerMinute（或 speedType），扫描追加的只有 bpmMultiplier。
                bool native = HasField(action, "beatsPerMinute") || HasField(action, "speedType");
                counts[native ? 0 : 1]++;
            }
            return map;
        }

        internal static bool IsEditorOnlyImage(string image)
        {
            if (string.IsNullOrEmpty(image)) return false;
            foreach (string hint in EditorOnlyHints)
            {
                if (image.IndexOf(hint, StringComparison.OrdinalIgnoreCase) >= 0) return true;
            }
            return false;
        }

        // ---------- 轻量 JSON 读取：项目里所有谱面处理都是手写字符串扫描，不引第三方库 ----------

        /// <summary>取顶层数组 propertyName 的逐元素原文（保留每个 {} 内部的原始文本）。</summary>
        internal static List<string> SplitArray(string json, string propertyName)
        {
            List<string> result = new List<string>();
            if (string.IsNullOrEmpty(json) || string.IsNullOrEmpty(propertyName)) return result;
            int key = json.IndexOf("\"" + propertyName + "\"", StringComparison.Ordinal);
            if (key < 0) return result;
            int start = json.IndexOf('[', key + propertyName.Length + 2);
            if (start < 0) return result;

            int depth = 0;
            bool quoted = false;
            bool escaped = false;
            int itemStart = start + 1;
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
                if (c == '[' || c == '{') { depth++; continue; }
                if (c == ']' || c == '}')
                {
                    depth--;
                    if (depth == 0)
                    {
                        string tail = json.Substring(itemStart, i - itemStart).Trim();
                        if (tail.Length > 0) result.Add(tail);
                        return result;
                    }
                    continue;
                }
                if (c == ',' && depth == 1)
                {
                    string item = json.Substring(itemStart, i - itemStart).Trim();
                    if (item.Length > 0) result.Add(item);
                    itemStart = i + 1;
                }
            }
            return result;
        }

        internal static string StringField(string element, string key)
        {
            if (string.IsNullOrEmpty(element)) return null;
            int i = element.IndexOf("\"" + key + "\"", StringComparison.Ordinal);
            if (i < 0) return null;
            int colon = element.IndexOf(':', i + key.Length + 2);
            if (colon < 0) return null;
            int quote = element.IndexOf('"', colon + 1);
            if (quote < 0) return null;
            StringBuilder sb = new StringBuilder();
            bool escaped = false;
            for (int k = quote + 1; k < element.Length; k++)
            {
                char c = element[k];
                if (escaped) { sb.Append(c); escaped = false; continue; }
                if (c == '\\') { escaped = true; continue; }
                if (c == '"') break;
                sb.Append(c);
            }
            return sb.ToString();
        }

        internal static int IntField(string element, string key)
        {
            if (string.IsNullOrEmpty(element)) return int.MinValue;
            int i = element.IndexOf("\"" + key + "\"", StringComparison.Ordinal);
            if (i < 0) return int.MinValue;
            int colon = element.IndexOf(':', i + key.Length + 2);
            if (colon < 0) return int.MinValue;
            int k = colon + 1;
            while (k < element.Length && char.IsWhiteSpace(element[k])) k++;
            int begin = k;
            if (k < element.Length && (element[k] == '-' || element[k] == '+')) k++;
            while (k < element.Length && char.IsDigit(element[k])) k++;
            int value;
            if (k > begin && int.TryParse(element.Substring(begin, k - begin), NumberStyles.Integer,
                CultureInfo.InvariantCulture, out value)) return value;
            return int.MinValue;
        }

        internal static bool HasField(string element, string key)
        {
            return !string.IsNullOrEmpty(element)
                && element.IndexOf("\"" + key + "\"", StringComparison.Ordinal) >= 0;
        }
    }
}
