using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 装饰隐藏（v2.50.0 起，v2.50.1 扩了一条规则）。
    //
    // 规则一（v2.50.0，用户要求「有些装饰如果大面积的并且透明度很高的话那可以考虑隐藏」）：
    //   **大面积 + 高透明度** → visible=false。落地方式由用户拍板：装饰照旧写进谱面、
    //   只把 visible 设成 false —— 编辑器里翻得出来、可以手动显示回来，不像「干脆不写」那样一藏就没。
    //
    // 规则二（v2.50.1，用户要求「这些轨道也要消失，不然就用作者的，优先用作者的消失，
    //   如果作者没设的话那就自己弄显示消失」）：
    //   **作者从头到尾没用任何事件碰过、且面积够大、初始可见** → 由模组自己写 visible=false。
    //   作者碰过的装饰一律交给作者（显/隐、淡入淡出都按作者的事件来），模组不插手。
    //   注意：CI-X 里作者隐藏轨道的机制其实是 MoveTrack + opacity:0（88/101 个 MoveTrack 带 opacity），
    //   靠 angleOffset 决定格内时刻 —— 那条路径不属于「装饰」，由 PlanetConverter 的 angleOffset 缩放修复覆盖。
    //
    // 作用对象是**谱面顶层的 decorations 数组**（官谱自带的那一批装饰换算时原样带过来，
    // 实测 CI-X 官谱自己就有 175 个装饰、换算产物里一个不少）。
    // 注意它不在 actions 里：LevelData.decorations 是独立容器（DecorationsArray<LevelEvent>），
    // 序列化后写进 JSON 顶层。
    //
    // 面积（格²）= 像素宽 × 像素高 × |scaleX| × |scaleY| / 1e8
    //   推导：SceneResourceExporter / 编辑器写出的 scale 是百分比、100 ≈ 1 格（≈ 100px），
    //   所以 1024×811 的图在 scale 100 时约盖 10.24 × 8.11 ≈ 83 格²。像素尺寸直接读 PNG 的 IHDR。
    //   找不到图片文件 → 面积按 0 算 → **不隐藏**（宁可留着，也不误判）。
    //
    // 不透明度取「峰值」而不是初始值 —— 这是实测踩出来的坑：
    //   官谱里 starfields2 / cloud / st1 这些背景图的初始 opacity 就是 **0**，
    //   但它们的 tag 上挂着 MoveDecorations，运行时会淡入到 **100**。
    //   只看初始 opacity 会把「本来会显现的大背景」当透明装饰删掉。
    //   所以峰值 = max(初始 opacity, 所有匹配 tag 的 MoveDecorations 的 opacity 目标)。
    //   tag 是空格分隔的多标签（游戏自己就是这么切的：scrDecorationManager 把名字按 ' ' Split 建索引），
    //   只要有交集就算命中；MoveDecorations 的 tag 为空则按「对所有装饰生效」处理（把峰值抬高，
    //   偏保守、不会误隐藏）。
    internal static class DecorationHider
    {
        internal sealed class Options
        {
            internal bool Enabled = true;
            // 覆盖面积门槛（格²）。36 = 6×6 格。
            internal double MinAreaTiles = 36.0;
            // 峰值不透明度门槛（%）：opacity <= 这个值才算「透明」。
            internal double MaxOpacity = 60.0;
            // 规则二：作者从没用任何事件碰过、且面积达标的装饰，由模组自己隐藏。
            internal bool HideUntouched = true;
        }

        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal string Json;
            internal bool Changed;
            internal int Total;        // 谱面里的装饰总数
            internal int Hidden;       // 本次隐藏的数量
            internal int HiddenTransparentLarge; // 其中：大面积 + 高透明度
            internal int HiddenUntouched;        // 其中：大面积 + 作者从未用事件控制过
            internal int AlreadyHidden;// 本来就是 visible=false 的
            internal int UnknownSize;  // 找不到图片、面积无法判定的
            internal int SmallOrOpaque;// 面积不够 / 不够透明，保留的
        }

        internal static Result Run(object levelData, Options options, IEnumerable<string> searchDirectories)
        {
            Result result = new Result();
            if (options == null)
            {
                options = new Options();
            }

            if (levelData == null)
            {
                result.Message = "当前没有可读取的关卡数据。";
                return result;
            }

            IList decorations = GameBindings.GetLevelDecorations(levelData);
            if (decorations == null)
            {
                result.Message = "无法读取关卡装饰列表（游戏版本可能不兼容）。";
                return result;
            }

            result.Total = decorations.Count;
            if (decorations.Count == 0)
            {
                result.Ok = true;
                result.Message = "谱面没有装饰，无需处理。";
                return result;
            }

            if (!options.Enabled)
            {
                result.Ok = true;
                result.Message = "装饰隐藏已关闭，保留全部 " + result.Total + " 个装饰。";
                return result;
            }

            SortedDictionary<string, double> tagPeak;
            double globalPeak;
            HashSet<string> touchedTags;
            bool hasTaglessEvent;
            CollectMoveDecorationInfo(levelData, out tagPeak, out globalPeak, out touchedTags, out hasTaglessEvent);

            var directories = new List<string>();
            if (searchDirectories != null)
            {
                foreach (string directory in searchDirectories)
                {
                    if (!string.IsNullOrWhiteSpace(directory) && Directory.Exists(directory)
                        && !directories.Contains(directory))
                    {
                        directories.Add(directory);
                    }
                }
            }

            var pixelAreas = new Dictionary<string, long>(StringComparer.OrdinalIgnoreCase);
            foreach (object decoration in decorations)
            {
                if (decoration == null)
                {
                    continue;
                }

                if (!GameBindings.IsDecorationVisible(decoration))
                {
                    result.AlreadyHidden++;
                    continue;
                }

                double area = AreaTiles(decoration, pixelAreas, directories, out bool unknown);
                if (unknown)
                {
                    result.UnknownSize++;
                    continue;
                }

                if (area < options.MinAreaTiles)
                {
                    result.SmallOrOpaque++;
                    continue;
                }

                double peak = PeakOpacity(decoration, tagPeak, globalPeak);
                bool faintLarge = peak <= options.MaxOpacity;
                bool untouchedLarge = options.HideUntouched
                    && !TagCovered(decoration, touchedTags, hasTaglessEvent);

                if (!faintLarge && !untouchedLarge)
                {
                    result.SmallOrOpaque++;
                    continue;
                }

                if (GameBindings.SetDecorationVisible(decoration, false))
                {
                    result.Hidden++;
                    if (faintLarge)
                    {
                        result.HiddenTransparentLarge++;
                    }
                    else
                    {
                        result.HiddenUntouched++;
                    }
                }
                else
                {
                    result.SmallOrOpaque++;
                }
            }

            result.Changed = result.Hidden > 0;
            result.Ok = true;
            string areaText = FormatArea(options.MinAreaTiles);
            if (!result.Changed)
            {
                result.Message = "装饰隐藏：检查 " + result.Total + " 个装饰，没有可隐藏的（面积 ≥ "
                    + areaText + " 格的里面：峰值不透明度 ≤ " + options.MaxOpacity.ToString("0.#")
                    + "% 的没有，作者从未用事件控制过的也没有）（另有 " + result.AlreadyHidden
                    + " 个本来就隐藏、" + result.UnknownSize + " 个找不到图片无法判定），未做改动。";
                return result;
            }

            result.Json = GameBindings.EncodeLevelData(levelData);
            result.Message = "装饰隐藏：检查 " + result.Total + " 个装饰，把 " + result.Hidden
                + " 个写成了 visible=false（面积门槛 ≥ " + areaText + " 格；"
                + result.HiddenTransparentLarge + " 个「大面积 + 高透明度」、"
                + result.HiddenUntouched + " 个「大面积 + 作者从未用任何事件控制过，按你的要求由模组自己隐藏」；"
                + "它们还在谱面里，编辑器里可以手动显示回来）"
                + (result.AlreadyHidden > 0 ? "，另有 " + result.AlreadyHidden + " 个本来就隐藏" : string.Empty)
                + (result.UnknownSize > 0 ? "，" + result.UnknownSize + " 个找不到图片没法判定面积、原样保留" : string.Empty)
                + "。";
            return result;
        }

        // 一次遍历 MoveDecorations，产出：
        //   tagPeak / globalPeak —— 每个 tag 上「不透明度会被拉到多少」的最大值（判定规则一）；
        //   touchedTags / hasTaglessEvent —— 作者到底控制过哪些 tag（判定规则二）。
        // 注意 touchedTags 收的是**所有** MoveDecorations 的 tag（不管它改的是 opacity 还是 scale/图片），
        // 只要作者对这个 tag 动过任何一下，这条装饰就归作者管、模组不再插手。
        private static void CollectMoveDecorationInfo(object levelData, out SortedDictionary<string, double> tagPeak,
            out double globalPeak, out HashSet<string> touchedTags, out bool hasTaglessEvent)
        {
            tagPeak = new SortedDictionary<string, double>(StringComparer.Ordinal);
            globalPeak = 0.0;
            touchedTags = new HashSet<string>(StringComparer.Ordinal);
            hasTaglessEvent = false;

            IList actions = GameBindings.GetLevelEvents(levelData);
            if (actions == null)
            {
                return;
            }

            foreach (object action in actions)
            {
                if (action == null || GameBindings.GetActionEventType(action) != "MoveDecorations")
                {
                    continue;
                }

                string tag = GameBindings.GetActionText(action, "tag");
                bool tagless = string.IsNullOrWhiteSpace(tag);

                // tag 为空 = 对所有装饰生效。这种事件一出现，就没法再说「作者没碰过某个装饰」了。
                if (tagless)
                {
                    hasTaglessEvent = true;
                }
                else
                {
                    foreach (string token in tag.Split(' '))
                    {
                        if (!string.IsNullOrEmpty(token))
                        {
                            touchedTags.Add(token);
                        }
                    }
                }

                if (!GameBindings.ActionHasKey(action, "opacity"))
                {
                    continue;
                }

                double target = GameBindings.GetActionDouble(action, "opacity", 100.0);
                if (target < 0.0 || double.IsNaN(target))
                {
                    continue;
                }

                if (tagless)
                {
                    if (target > globalPeak)
                    {
                        globalPeak = target;
                    }

                    continue;
                }

                foreach (string token in tag.Split(' '))
                {
                    if (string.IsNullOrEmpty(token))
                    {
                        continue;
                    }

                    double existing;
                    if (!tagPeak.TryGetValue(token, out existing) || target > existing)
                    {
                        tagPeak[token] = target;
                    }
                }
            }
        }

        // 这条装饰的 tag 有没有被作者的任何 MoveDecorations 碰过。
        private static bool TagCovered(object decoration, HashSet<string> touchedTags, bool hasTaglessEvent)
        {
            if (hasTaglessEvent)
            {
                return true;
            }

            string tag = GameBindings.GetActionText(decoration, "tag");
            if (string.IsNullOrWhiteSpace(tag))
            {
                return false;
            }

            foreach (string token in tag.Split(' '))
            {
                if (!string.IsNullOrEmpty(token) && touchedTags.Contains(token))
                {
                    return true;
                }
            }

            return false;
        }

        private static double PeakOpacity(object decoration, SortedDictionary<string, double> tagPeak,
            double globalPeak)
        {
            double peak = GameBindings.ActionHasKey(decoration, "opacity")
                ? GameBindings.GetActionDouble(decoration, "opacity", 100.0)
                : 100.0;

            if (globalPeak > peak)
            {
                peak = globalPeak;
            }

            string tag = GameBindings.GetActionText(decoration, "tag");
            if (string.IsNullOrWhiteSpace(tag) || tagPeak.Count == 0)
            {
                return peak;
            }

            foreach (string token in tag.Split(' '))
            {
                if (string.IsNullOrEmpty(token))
                {
                    continue;
                }

                double target;
                if (tagPeak.TryGetValue(token, out target) && target > peak)
                {
                    peak = target;
                }
            }

            return peak;
        }

        private static double AreaTiles(object decoration, Dictionary<string, long> pixelAreas,
            List<string> directories, out bool unknown)
        {
            unknown = false;

            string image = GameBindings.GetActionText(decoration, "decorationImage");
            if (string.IsNullOrWhiteSpace(image))
            {
                unknown = true;
                return 0.0;
            }

            long pixels;
            if (!pixelAreas.TryGetValue(image, out pixels))
            {
                pixels = FindPixelArea(image, directories);
                pixelAreas[image] = pixels;
            }

            if (pixels <= 0L)
            {
                unknown = true;
                return 0.0;
            }

            float scaleX;
            float scaleY;
            ReadScale(decoration, out scaleX, out scaleY);
            return pixels * Math.Abs((double)scaleX) * Math.Abs((double)scaleY) / 1e8;
        }

        private static long FindPixelArea(string image, List<string> directories)
        {
            string name = Path.GetFileName(image);
            if (string.IsNullOrEmpty(name))
            {
                return 0L;
            }

            for (int i = 0; i < directories.Count; i++)
            {
                long area = ReadPixelArea(Path.Combine(directories[i], name));
                if (area > 0L)
                {
                    return area;
                }
            }

            return 0L;
        }

        // 只读 PNG 文件头（8 字节魔数 + IHDR 块头 + 宽高 4+4），不解码整张图。
        private static long ReadPixelArea(string path)
        {
            try
            {
                if (string.IsNullOrEmpty(path) || !File.Exists(path))
                {
                    return 0L;
                }

                var header = new byte[24];
                using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                {
                    if (stream.Read(header, 0, header.Length) < header.Length)
                    {
                        return 0L;
                    }
                }

                if (header[0] != 0x89 || header[1] != 0x50 || header[2] != 0x4E || header[3] != 0x47)
                {
                    return 0L;
                }

                if (header[12] != (byte)'I' || header[13] != (byte)'H' || header[14] != (byte)'D' || header[15] != (byte)'R')
                {
                    return 0L;
                }

                long width = ((long)header[16] << 24) | ((long)header[17] << 16) | ((long)header[18] << 8) | header[19];
                long height = ((long)header[20] << 24) | ((long)header[21] << 16) | ((long)header[22] << 8) | header[23];
                return width > 0L && height > 0L ? width * height : 0L;
            }
            catch (Exception)
            {
                return 0L;
            }
        }

        // scale 可能是 float[] / List<object> / Vector2（缺省按 100 处理）。
        private static void ReadScale(object decoration, out float scaleX, out float scaleY)
        {
            scaleX = 100f;
            scaleY = 100f;

            object raw = GameBindings.GetActionValue(decoration, "scale");
            if (raw == null)
            {
                return;
            }

            var array = raw as float[];
            if (array != null && array.Length >= 2)
            {
                scaleX = array[0];
                scaleY = array[1];
                return;
            }

            var list = raw as IList;
            if (list != null && list.Count >= 2)
            {
                scaleX = ToFloat(list[0], 100f);
                scaleY = ToFloat(list[1], 100f);
                return;
            }

            if (raw is Vector2)
            {
                Vector2 vector = (Vector2)raw;
                scaleX = vector.x;
                scaleY = vector.y;
            }
        }

        private static float ToFloat(object value, float fallback)
        {
            if (value == null)
            {
                return fallback;
            }

            try
            {
                float number = Convert.ToSingle(value, CultureInfo.InvariantCulture);
                return float.IsNaN(number) || float.IsInfinity(number) ? fallback : number;
            }
            catch (Exception)
            {
                return fallback;
            }
        }

        // 36 → 「6×6」更好读。
        private static string FormatArea(double areaTiles)
        {
            double side = Math.Sqrt(Math.Max(0.0, areaTiles));
            return side >= 1.0
                ? side.ToString("0.#", CultureInfo.InvariantCulture) + "×" + side.ToString("0.#", CultureInfo.InvariantCulture)
                : areaTiles.ToString("0.#", CultureInfo.InvariantCulture);
        }
    }
}
