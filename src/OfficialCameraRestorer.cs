using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.104：官谱运镜「原文还原」。
    //
    // 起因（用户录屏 QQ20261107-113605.mp4「视角有问题」）：提取出来的 CI-X 副本在编辑器预览里，
    // 球和轨道被挤在画面最左边、右侧 90% 是空蓝天，14 秒后才挪回中间。
    //
    // 证据（原始 CI-X 裸文件 vs Worlds\devmode\scnGame\main.adofai 逐条对拍）：
    //   · MoveCamera 397 → 365 条；relativeTo: Player 111 → 74 条；Tile 47 → 52 条。
    //   · floor 1 入场运镜：原文 Player [0,0] / zoom 100 / duration 2.6667 / angleOffset -480
    //                    副本 Tile [10,0] / 无 zoom  / duration 4      / angleOffset -720
    //   · duration / angleOffset 的 ×1.5 是「换算成 3 球」的正常缩放（angleData 60°→90° 网格）。
    //     ⚠ angleData 是「×倍率后对 360 取模」（240→360→0、300→450→90），逐格比值看着像
    //     -4.5~7.5 的乱数，**不能**拿来算倍率；倍率只从时间字段取（见 ComputeRate）。
    //     而 relativeTo / position / zoom 被改写与换算无关 —— PlanetConverter.AdaptCameraLayout
    //     对 Player 事件明确 `continue`（不碰）。四份副本（含 angleData 未变的 CI-X_三球）
    //     一律 365 条 ⇒ 是 GameBindings.CreateOfficialEditorJson 走的 scnGame.levelData.Encode()
    //     把「相对球」的运镜展平成了「相对格 + 绝对世界位移」。
    //   · 运行时展平值在内存里用没问题，一旦写成 JSON 再让编辑器 Decode，[10,0] 就被当成
    //     「镜头往右挪 10 格」⇒ 球被推到画面边缘。日志里「球出画面兜底…按保留作者演出不回拉」
    //     出现 4 次，说明三层镜头保护都因为这些事件被判成「作者演出」而没有动手。
    //
    // 修法：有官谱原文（游戏根目录无扩展名裸文件 / 内置 TextAsset）且歌名匹配时，
    //   把 actions 里的 MoveCamera 子集整体换成原文条目；只按倍率缩放 duration / angleOffset，
    //   几何（angleData / pathData）、settings、其它事件一律保留 live 的。
    //   没有原文就原样放行（fail open），绝不猜着改。
    internal static class OfficialCameraRestorer
    {
        private const string CameraEvent = "MoveCamera";

        // v2.50.105（用户口径「移动视角的所有配置都要读取」）：MoveCamera 字段全集。
        // ⚠ 这不是白名单 —— 还原是「整条原文 JSON 替换」，任何游戏以后新增的字段都会照样带过来
        // （ReadFieldNames 会把没列在这里的 key 追加进去）。这张表只用来把「读了哪些配置」
        // 显式列出来，让幂等判据与体检报告有据可查。
        internal static readonly string[] CameraFields =
        {
            "floor", "eventType", "duration", "angleOffset", "ease", "dontDisable",
            "minVfxOnly", "eventTag", "zoom", "position", "relativeTo", "rotation", "active"
        };

        private static readonly Regex FieldKey = new Regex(
            "\"([A-Za-z_][A-Za-z0-9_]*)\"\\s*:", RegexOptions.Compiled);

        private static readonly Regex RichTextTag = new Regex("<[^>]*>", RegexOptions.Compiled);
        private static readonly Regex Whitespace = new Regex("\\s+", RegexOptions.Compiled);
        private static readonly Regex TimingField = new Regex(
            "(\"(?:duration|angleOffset)\"\\s*:\\s*)(-?\\d+(?:\\.\\d+)?)", RegexOptions.Compiled);

        internal sealed class Result
        {
            internal bool Applied;
            internal string Json;
            internal string Note = "";
            internal string Short = "";
            internal string Source = "";
            internal int OriginalCameras;
            internal int CurrentCameras;
            internal double Rate = 1.0;
            // v2.50.105：本次读到的全部配置、逐字段命中数、逐条差异，以及一句话汇总。
            internal string[] Fields = new string[0];
            internal string[] FieldHits = new string[0];
            internal string[] FieldDiffs = new string[0];
            internal string FieldNote = "";
            internal List<string> OriginalCameraItems = new List<string>();
            internal List<string> LiveCameraItems = new List<string>();
        }

        /// <summary>最近一次还原（或「没找到原文」）的说明，给提取体检写进报告全文。</summary>
        internal static string LastNote { get; private set; } = "";

        /// <summary>同一件事的一句话版本，只用于体检面板结论行（面板行数恒定，不新增控件）。</summary>
        internal static string LastShort { get; private set; } = "";

        // v2.50.105：给「提取体检」报告全文与诊断包读取的字段快照（只在主线程写）。
        internal static string[] LastFields { get; private set; } = new string[0];
        internal static string[] LastFieldHits { get; private set; } = new string[0];
        internal static string[] LastDiffs { get; private set; } = new string[0];
        internal static string LastFieldNote { get; private set; } = "";

        private static void PublishFields(Result result)
        {
            LastFields = result.Fields ?? new string[0];
            LastFieldHits = result.FieldHits ?? new string[0];
            LastDiffs = result.FieldDiffs ?? new string[0];
            LastFieldNote = result.FieldNote ?? "";
        }

        private static void Remember(string note, string shortText)
        {
            LastNote = note;
            LastShort = shortText;
        }

        private sealed class ActionItem
        {
            internal string Json;
            internal int Floor;
            internal double Offset;
            internal int Order;
        }

        /// <summary>
        /// 找官谱原文。判据只看数据本身：settings.song 去掉富文本标签后完全一致，
        /// 且正文含 angleData。不按场景名硬猜文件名（CI-X / XI-X 只是恰好同名）。
        /// </summary>
        internal static string FindOriginal(string sceneName, string liveJson, string gameRoot, out string source)
        {
            source = "";
            string key = SongKey(liveJson);
            if (key.Length < 3) return null;

            // ① 游戏根目录的无扩展名裸文件（CI-X / XI-X 这类）。
            try
            {
                if (!string.IsNullOrEmpty(gameRoot) && Directory.Exists(gameRoot))
                {
                    foreach (string path in Directory.GetFiles(gameRoot))
                    {
                        string name = Path.GetFileName(path);
                        if (string.IsNullOrEmpty(name) || name.IndexOf('.') >= 0) continue;
                        FileInfo info = new FileInfo(path);
                        if (info.Length < 80 || info.Length > 16 * 1024 * 1024) continue;
                        string text = File.ReadAllText(path, Encoding.UTF8);
                        if (!text.Contains("\"angleData\"")) continue;
                        if (!string.Equals(SongKey(text), key, StringComparison.Ordinal)) continue;
                        source = "根目录裸文件 " + name;
                        return text;
                    }
                }
            }
            catch (Exception) { }

            // ② 内置 TextAsset（RJ-X / XO-X 这类没有裸文件的官谱）。
            try
            {
                if (!string.IsNullOrEmpty(sceneName)
                    && GameBindings.TryLoadInternalLevelJson(sceneName, out string internalJson)
                    && !string.IsNullOrEmpty(internalJson)
                    && string.Equals(SongKey(internalJson), key, StringComparison.Ordinal))
                {
                    source = "内置 TextAsset InternalLevels/" + sceneName.Split('-')[0] + "/main";
                    return internalJson;
                }
            }
            catch (Exception) { }

            return null;
        }

        /// <summary>
        /// 主入口：把 liveJson 的 MoveCamera 换成原文条目。任何一步不合规都原样返回。
        /// 幂等：当前运镜条数与「相对球」条数都与原文一致时判为已还原，不重复改写。
        /// </summary>
        internal static Result Restore(string liveJson, string sceneName, string gameRoot)
        {
            Result result = RestoreCore(liveJson, sceneName, gameRoot);
            // v2.50.105：不论走哪个分支（找到原文 / 没找到 / 已是原文 / 倍率不明），
            // 都把「成品里实际读到哪些移动视角配置」统计出来，写进报告与日志。
            try
            {
                List<string> liveActions = string.IsNullOrEmpty(liveJson)
                    ? new List<string>()
                    : ExtractionAudit.SplitArray(liveJson, "actions");
                List<string> liveCameras = new List<string>();
                foreach (string action in liveActions)
                {
                    if (ExtractionAudit.StringField(action, "eventType") == CameraEvent) liveCameras.Add(action);
                }
                FillFields(result, result.OriginalCameraItems, liveCameras);
            }
            catch (Exception ex)
            {
                result.FieldNote = "移动视角配置：统计失败（不影响提取）：" + ex.Message;
            }
            PublishFields(result);
            return result;
        }

        private static Result RestoreCore(string liveJson, string sceneName, string gameRoot)
        {
            Result result = new Result();
            result.Json = liveJson;
            if (string.IsNullOrEmpty(liveJson))
            {
                result.Note = "运镜还原：跳过（谱面 JSON 为空）。";
                Remember(result.Note, result.Short);
                return result;
            }

            try
            {
                string source;
                string original = FindOriginal(sceneName, liveJson, gameRoot, out source);
                result.Source = source;
                if (string.IsNullOrEmpty(original))
                {
                    result.Note = "运镜还原：没找到同歌名的官谱原文（根目录裸文件 / 内置 TextAsset 都没有），"
                        + "保持 levelData.Encode 的结果 —— 这类谱面无法自动还原。";
                    result.Short = "运镜无原文，未还原";
                    Remember(result.Note, result.Short);
                    return result;
                }

                List<string> liveActions = ExtractionAudit.SplitArray(liveJson, "actions");
                List<string> originalActions = ExtractionAudit.SplitArray(original, "actions");
                if (liveActions.Count == 0 || originalActions.Count == 0)
                {
                    result.Note = "运镜还原：原文或成品的 actions 为空，跳过。";
                    result.Short = "运镜跳过（actions 为空）";
                    Remember(result.Note, result.Short);
                    return result;
                }

                List<string> liveCameras = new List<string>();
                List<string> kept = new List<string>();
                foreach (string action in liveActions)
                {
                    if (ExtractionAudit.StringField(action, "eventType") == CameraEvent) liveCameras.Add(action);
                    else kept.Add(action);
                }
                List<string> originalCameras = new List<string>();
                foreach (string action in originalActions)
                {
                    if (ExtractionAudit.StringField(action, "eventType") == CameraEvent) originalCameras.Add(action);
                }
                result.CurrentCameras = liveCameras.Count;
                result.OriginalCameras = originalCameras.Count;

                if (originalCameras.Count == 0)
                {
                    result.Note = "运镜还原：原文没有 MoveCamera 事件，跳过。";
                    result.Short = "运镜原文为空";
                    Remember(result.Note, result.Short);
                    return result;
                }

                // 倍率只从时间字段取；格数不同 ⇒ 放弃，绝不在重铺过的几何上乱改 floor 索引。
                List<double> originalAngles = ReadAngles(original);
                List<double> liveAngles = ReadAngles(liveJson);
                double rate = ComputeRate(originalAngles, liveAngles, originalCameras, liveCameras);
                result.Rate = rate;
                if (rate <= 0.0)
                {
                    result.Note = "运镜还原：原文与成品的 angleData 不是单一倍率关系（可能已重铺几何），"
                        + "为安全起见不改写运镜。";
                    result.Short = "运镜倍率不明，未还原";
                    Remember(result.Note, result.Short);
                    return result;
                }

                // v2.50.105：幂等判据从「条数 + 相对球条数」升级为「条数 + 全字段逐条值」。
                // 只看条数会漏掉「Encode 后条数恰好没变、但 position / zoom 被展平」的谱面：
                // 那种情况下会被误判成「已是原文」而跳过还原。时间字段按倍率归一后再比。
                List<string> cameraFields = ReadFieldNames(originalCameras, liveCameras);
                List<string> fieldDiffs;
                bool fieldEqual = FieldWiseEqual(originalCameras, liveCameras, rate,
                    cameraFields, out fieldDiffs);
                result.OriginalCameraItems = originalCameras;
                result.LiveCameraItems = liveCameras;
                if (liveCameras.Count == originalCameras.Count
                    && CountPlayer(liveCameras) == CountPlayer(originalCameras)
                    && fieldEqual)
                {
                    result.Note = "运镜还原：这份谱面的 MoveCamera 已经是原文口径（"
                        + liveCameras.Count + " 条，相对球 " + CountPlayer(liveCameras)
                        + " 条），无需改写。来源：" + source + "。";
                    result.Short = "运镜已是原文（" + liveCameras.Count + " 条）· 读到 "
                        + cameraFields.Count + " 项配置";
                    Remember(result.Note, result.Short);
                    return result;
                }

                List<ActionItem> merged = new List<ActionItem>();
                int order = 0;
                foreach (string action in kept)
                {
                    merged.Add(new ActionItem
                    {
                        Json = action,
                        Floor = ExtractionAudit.IntField(action, "floor"),
                        Offset = NumberField(action, "angleOffset"),
                        Order = order++
                    });
                }
                foreach (string action in originalCameras)
                {
                    merged.Add(new ActionItem
                    {
                        Json = ScaleTiming(action, rate),
                        Floor = ExtractionAudit.IntField(action, "floor"),
                        Offset = NumberField(action, "angleOffset") * rate,
                        Order = order++
                    });
                }

                // 游戏按 (floor, angleOffset) 应用事件；Order 保证同格同偏移时顺序稳定。
                merged.Sort(delegate (ActionItem a, ActionItem b)
                {
                    int c = a.Floor.CompareTo(b.Floor);
                    if (c != 0) return c;
                    c = a.Offset.CompareTo(b.Offset);
                    if (c != 0) return c;
                    return a.Order.CompareTo(b.Order);
                });

                List<string> finalActions = new List<string>(merged.Count);
                foreach (ActionItem item in merged) finalActions.Add(item.Json);

                string updated;
                try { updated = ExtractionTools.ReplaceArray(liveJson, "actions", finalActions); }
                catch (Exception ex)
                {
                    result.Note = "运镜还原：重组 actions 失败，原文件未改：" + ex.Message;
                    result.Short = "运镜重组失败";
                    Remember(result.Note, result.Short);
                    return result;
                }

                result.Applied = true;
                result.Json = updated;
                result.OriginalCameraItems = originalCameras;
                result.LiveCameraItems = liveCameras;
                result.Note = "运镜还原：MoveCamera " + liveCameras.Count + " → " + originalCameras.Count
                    + " 条（相对球 " + CountPlayer(liveCameras) + " → " + CountPlayer(originalCameras)
                    + " 条），按原文恢复 relativeTo / position / zoom；时间字段 ×"
                    + rate.ToString("0.####", CultureInfo.InvariantCulture)
                    + "（duration / angleOffset）。来源：" + source + "。";
                result.Short = "运镜已还原 " + originalCameras.Count + " 条（相对球 "
                    + CountPlayer(originalCameras) + "）· 读到 " + cameraFields.Count + " 项配置";
                Remember(result.Note, result.Short);
                return result;
            }
            catch (Exception ex)
            {
                result.Json = liveJson;
                result.Applied = false;
                result.Note = "运镜还原失败（原样放行）：" + ex.Message;
                result.Short = "运镜还原失败";
                Remember(result.Note, result.Short);
                return result;
            }
        }

        /// <summary>
        /// 读「这两组事件里实际出现过哪些配置字段」。预设 13 项按固定顺序排在前面，
        /// 没列进 CameraFields 的新字段按字母序追加 —— 游戏以后加字段也照样读得到。
        /// </summary>
        private static List<string> ReadFieldNames(List<string> originalCameras, List<string> liveCameras)
        {
            SortedSet<string> seen = new SortedSet<string>(StringComparer.Ordinal);
            List<string>[] groups = { originalCameras, liveCameras };
            foreach (List<string> group in groups)
            {
                if (group == null) continue;
                foreach (string action in group)
                {
                    if (string.IsNullOrEmpty(action)) continue;
                    foreach (Match match in FieldKey.Matches(action)) seen.Add(match.Groups[1].Value);
                }
            }
            List<string> names = new List<string>();
            foreach (string name in CameraFields) if (seen.Contains(name)) names.Add(name);
            foreach (string name in seen) if (Array.IndexOf(CameraFields, name) < 0) names.Add(name);
            return names;
        }

        /// <summary>取一个字段的原始 token（字符串 / 数组 / 标量都支持），缺键返回 null。</summary>
        private static string RawField(string element, string key)
        {
            if (string.IsNullOrEmpty(element)) return null;
            int i = element.IndexOf("\"" + key + "\"", StringComparison.Ordinal);
            if (i < 0) return null;
            int colon = element.IndexOf(':', i + key.Length + 2);
            if (colon < 0) return null;
            int k = colon + 1;
            while (k < element.Length && char.IsWhiteSpace(element[k])) k++;
            if (k >= element.Length) return null;
            int end;
            if (element[k] == '"')
            {
                end = k + 1;
                while (end < element.Length)
                {
                    if (element[end] == '\\') { end += 2; continue; }
                    if (element[end] == '"') { end++; break; }
                    end++;
                }
                return element.Substring(k, Math.Min(end, element.Length) - k);
            }
            if (element[k] == '[')
            {
                int depth = 0;
                end = k;
                while (end < element.Length)
                {
                    if (element[end] == '[') depth++;
                    else if (element[end] == ']') { depth--; if (depth == 0) { end++; break; } }
                    end++;
                }
                return Whitespace.Replace(element.Substring(k, Math.Min(end, element.Length) - k), "");
            }
            end = k;
            while (end < element.Length && element[end] != ',' && element[end] != '}') end++;
            return Whitespace.Replace(element.Substring(k, end - k), "");
        }

        /// <summary>
        /// 比对用的归一化：时间字段按 scale 缩放（原文 ×倍率 == 成品），
        /// 其它数值统一到 6 位有效小数（避免 100 vs 100.0、1.33333333333333 vs 1.333333 被误判），
        /// 字符串 / 数组 / 布尔值原样比。
        /// </summary>
        private static string NormalizeField(string field, string raw, double scale)
        {
            if (raw == null) return "<缺>";
            bool timing = field == "duration" || field == "angleOffset";
            if (!timing && (raw.StartsWith("\"", StringComparison.Ordinal)
                || raw.StartsWith("[", StringComparison.Ordinal)
                || raw == "true" || raw == "false" || raw == "null")) return raw;
            double value;
            if (!double.TryParse(raw.TrimEnd(','), NumberStyles.Float,
                CultureInfo.InvariantCulture, out value)) return raw;
            if (timing) value *= scale;
            return value.ToString("0.######", CultureInfo.InvariantCulture);
        }

        private static int CountField(List<string> cameras, string field)
        {
            if (cameras == null) return 0;
            int n = 0;
            foreach (string action in cameras) if (RawField(action, field) != null) n++;
            return n;
        }

        /// <summary>逐条、逐字段比「原文 ×倍率」与「成品」；返回 false 时 diffs 列出差异字段。</summary>
        private static bool FieldWiseEqual(List<string> originalCameras, List<string> liveCameras,
            double rate, List<string> fields, out List<string> diffs)
        {
            diffs = new List<string>();
            if (originalCameras == null || liveCameras == null) return false;
            if (originalCameras.Count != liveCameras.Count)
            {
                diffs.Add("条数 " + originalCameras.Count + " → " + liveCameras.Count);
                return false;
            }
            foreach (string field in fields)
            {
                int bad = 0;
                for (int i = 0; i < originalCameras.Count; i++)
                {
                    string expected = NormalizeField(field, RawField(originalCameras[i], field), rate);
                    string actual = NormalizeField(field, RawField(liveCameras[i], field), 1.0);
                    if (!string.Equals(expected, actual, StringComparison.Ordinal)) bad++;
                }
                if (bad > 0) diffs.Add(field + " 差 " + bad + " 条");
            }
            return diffs.Count == 0;
        }

        /// <summary>把「读到哪些配置 / 逐字段命中数 / 逐条差异」写进 Result（所有分支都会跑）。</summary>
        private static void FillFields(Result result, List<string> originalCameras, List<string> liveCameras)
        {
            List<string> fields = ReadFieldNames(originalCameras, liveCameras);
            List<string> hits = new List<string>();
            foreach (string field in fields)
            {
                hits.Add(field + " 原文 " + CountField(originalCameras, field)
                    + " / Encode " + CountField(liveCameras, field));
            }
            List<string> diffs;
            bool equal = FieldWiseEqual(originalCameras, liveCameras, result.Rate,
                fields, out diffs);
            result.Fields = fields.ToArray();
            result.FieldHits = hits.ToArray();
            result.FieldDiffs = diffs.ToArray();
            result.FieldNote = "移动视角配置：读到 " + fields.Count + " 项（"
                + string.Join("、", fields.ToArray()) + "）；逐字段命中 "
                + string.Join("，", hits.ToArray()) + "；逐条比对 "
                + (equal ? "全部一致" : string.Join("；", diffs.ToArray()));
        }

        private static int CountPlayer(List<string> cameras)
        {
            int n = 0;
            foreach (string camera in cameras)
            {
                if (ExtractionAudit.StringField(camera, "relativeTo") == "Player") n++;
            }
            return n;
        }

        private static string SongKey(string json)
        {
            int settings = json.IndexOf("\"settings\"", StringComparison.Ordinal);
            int from = settings >= 0 ? settings : 0;
            int length = Math.Min(6000, json.Length - from);
            if (length <= 0) return "";
            string window = json.Substring(from, length);
            string song = ExtractionAudit.StringField(window, "song");
            if (string.IsNullOrEmpty(song)) song = ExtractionAudit.StringField(window, "songFilename");
            if (string.IsNullOrEmpty(song)) return "";
            song = RichTextTag.Replace(song, "");
            return Whitespace.Replace(song.ToLowerInvariant(), "");
        }

        private static List<double> ReadAngles(string json)
        {
            List<double> values = new List<double>();
            int key = json.IndexOf("\"angleData\"", StringComparison.Ordinal);
            if (key < 0) return values;
            int start = json.IndexOf('[', key + 12);
            int end = start < 0 ? -1 : json.IndexOf(']', start);
            if (start < 0 || end < 0) return values;
            foreach (string part in json.Substring(start + 1, end - start - 1).Split(','))
            {
                double value;
                if (double.TryParse(part.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out value))
                {
                    values.Add(value);
                }
            }
            return values;
        }

        /// <summary>
        /// 倍率只从「时间字段」取，不从 angleData 取 —— 换算把角度 ×倍率后还要对 360 取模
        /// （240→360→0、300→450→90），逐格比值看着像 -4.5~7.5 的乱数，其实全是同一个倍率。
        /// CI-X 实测：59 个非零 angleOffset 排序后逐对比值全 = 1.5；源头未换算的副本全 = 1.0。
        /// </summary>
        private static double ComputeRate(List<double> originalAngles, List<double> liveAngles,
            List<string> originalCameras, List<string> liveCameras)
        {
            // floor 索引要有意义，格数必须一致。
            if (originalAngles.Count == 0 || originalAngles.Count != liveAngles.Count) return 0.0;

            double rate = RateFromSortedAngleOffsets(originalCameras, liveCameras);
            if (rate > 0.0) return rate;
            rate = RateFromFloorDurations(originalCameras, liveCameras);
            if (rate > 0.0) return rate;

            // 没有任何可比的时间字段（简单谱面）：提取源头本来就没有缩放，按 1.0 照抄。
            return 1.0;
        }

        private static List<double> NonZeroOffsets(List<string> cameras)
        {
            List<double> values = new List<double>();
            foreach (string camera in cameras)
            {
                double offset = NumberField(camera, "angleOffset");
                if (Math.Abs(offset) > 1e-6) values.Add(offset);
            }
            return values;
        }

        private static double RateFromSortedAngleOffsets(List<string> originalCameras, List<string> liveCameras)
        {
            List<double> a = NonZeroOffsets(originalCameras);
            List<double> b = NonZeroOffsets(liveCameras);
            if (a.Count < 8 || b.Count < 8) return 0.0;
            a.Sort();
            b.Sort();
            int n = Math.Min(a.Count, b.Count);
            int startA = a.Count - n;
            int startB = b.Count - n;
            List<double> ratios = new List<double>();
            for (int i = 0; i < n; i++)
            {
                double x = a[startA + i];
                if (Math.Abs(x) < 1e-6) continue;
                ratios.Add(b[startB + i] / x);
            }
            if (ratios.Count < 8) return 0.0;
            ratios.Sort();
            double median = ratios[ratios.Count / 2];
            if (median < 0.05 || median > 20) return 0.0;
            foreach (double ratio in ratios)
            {
                if (Math.Abs(ratio - median) > Math.Max(0.002, Math.Abs(median) * 0.01)) return 0.0;
            }
            return median;
        }

        private static Dictionary<int, double> FloorDurations(List<string> cameras)
        {
            Dictionary<int, double> sums = new Dictionary<int, double>();
            foreach (string camera in cameras)
            {
                int floor = ExtractionAudit.IntField(camera, "floor");
                if (floor == int.MinValue) continue;
                double old;
                sums.TryGetValue(floor, out old);
                sums[floor] = old + NumberField(camera, "duration");
            }
            return sums;
        }

        private static double RateFromFloorDurations(List<string> originalCameras, List<string> liveCameras)
        {
            Dictionary<int, double> a = FloorDurations(originalCameras);
            Dictionary<int, double> b = FloorDurations(liveCameras);
            List<double> ratios = new List<double>();
            foreach (KeyValuePair<int, double> pair in a)
            {
                if (Math.Abs(pair.Value) < 0.01 || !b.ContainsKey(pair.Key)) continue;
                double now = b[pair.Key];
                if (Math.Abs(now) < 0.01) continue;
                ratios.Add(now / pair.Value);
            }
            if (ratios.Count < 8) return 0.0;
            ratios.Sort();
            double median = ratios[ratios.Count / 2];
            if (median < 0.05 || median > 20) return 0.0;
            int outliers = 0;
            foreach (double ratio in ratios)
            {
                // 允许少量 floor 因为展平时丢了某条运镜而偏掉，但不能是主流。
                if (Math.Abs(ratio - median) > Math.Max(0.002, Math.Abs(median) * 0.01)) outliers++;
            }
            return outliers <= Math.Max(2, ratios.Count / 10) ? median : 0.0;
        }

        private static string ScaleTiming(string element, double rate)
        {
            if (Math.Abs(rate - 1.0) < 1e-6) return element;
            return TimingField.Replace(element, delegate (Match match)
            {
                double value;
                if (!double.TryParse(match.Groups[2].Value, NumberStyles.Float,
                    CultureInfo.InvariantCulture, out value)) return match.Value;
                return match.Groups[1].Value
                    + (value * rate).ToString("0.######", CultureInfo.InvariantCulture);
            });
        }

        private static double NumberField(string element, string key)
        {
            if (string.IsNullOrEmpty(element)) return 0.0;
            int i = element.IndexOf("\"" + key + "\"", StringComparison.Ordinal);
            if (i < 0) return 0.0;
            int colon = element.IndexOf(':', i + key.Length + 2);
            if (colon < 0) return 0.0;
            int k = colon + 1;
            while (k < element.Length && char.IsWhiteSpace(element[k])) k++;
            int begin = k;
            if (k < element.Length && (element[k] == '-' || element[k] == '+' || element[k] == '.')) k++;
            while (k < element.Length && (char.IsDigit(element[k]) || element[k] == '.'
                || element[k] == 'e' || element[k] == 'E' || element[k] == '-' || element[k] == '+')) k++;
            double value;
            return k > begin && double.TryParse(element.Substring(begin, k - begin), NumberStyles.Float,
                CultureInfo.InvariantCulture, out value) ? value : 0.0;
        }
    }
}
