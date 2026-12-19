using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    internal static class EditorDecorationWriter
    {
        private sealed class Placement
        {
            internal string Filename;
            internal float X;
            internal float Y;
            internal float ScaleX;
            internal float ScaleY;
            internal float Rotation;
            internal string RelativeTo;
            internal int Floor;
            internal int Depth;
            internal int SourceId;
            internal bool Visible;
            internal float Opacity;
            internal float WorldUnitsPerTile;
            // v2.50.46：作者标签（scrDecoration.decorationTag）—— MoveDecorations 类事件按标签成组定位。
            internal string Tag;
            // v2.50.59：真实装饰字段（manifest 第 16-24 列，写端 SceneResourceExporter 同步）。
            internal string Color;
            internal float PivotX;
            internal float PivotY;
            internal float ParallaxX;
            internal float ParallaxY;
            internal float ParallaxOffX;
            internal float ParallaxOffY;
            internal bool StickToFloor;
            internal bool SyncFloorDepth;
        }

        // 「大面积 + 高透明度」的装饰怎么处理（v2.50.0，用户要求「如果大面积的并且透明度很高的话
        // 那可以考虑隐藏」）。落地方式由用户拍板：**照旧写进谱面，但把 visible 设成 false** ——
        // 装饰还在、编辑器里翻得出来、可以手动恢复，不像「干脆不写」那样一藏就没。
        internal sealed class Options
        {
            internal bool Enabled = true;
            // 覆盖面积门槛（格²）。36 = 6×6 格。
            internal double MinAreaTiles = 36.0;
            // 不透明度门槛（%）：opacity <= 这个值算「透明」。
            internal double MaxOpacity = 60.0;
        }

        internal static string AddExportedImages(string levelJson, string manifestPath, Options options,
            out int decorationCount, out int hiddenCount)
        {
            decorationCount = 0;
            hiddenCount = 0;
            if (string.IsNullOrWhiteSpace(levelJson) || !File.Exists(manifestPath))
                return levelJson;

            // 面积判据要用像素尺寸，而 manifest 里没有 —— 直接读同目录导出 PNG 的文件头。
            var pixelAreas = new Dictionary<string, long>();
            string assetDirectory = Path.GetDirectoryName(manifestPath);

            var placements = new List<Placement>();
            foreach (string line in File.ReadAllLines(manifestPath))
            {
                string[] fields = line.Split('\t');
                if (fields.Length < 3)
                    fields = line.Split(new[] { "\\t" }, StringSplitOptions.None);
                if (fields.Length < 3 || string.IsNullOrWhiteSpace(fields[2]))
                    continue;

                int index = placements.Count;
                placements.Add(new Placement
                {
                    Filename = fields[2].Trim(),
                    X = ReadNumber(fields, 3, (index % 4 - 1.5f) * 4f),
                    Y = ReadNumber(fields, 4, 4f - index / 4 * 4f),
                    ScaleX = ReadNumber(fields, 5, 100f),
                    ScaleY = ReadNumber(fields, 6, 100f),
                    Rotation = ReadNumber(fields, 7, 0f),
                    RelativeTo = ReadText(fields, 8, "Tile"),
                    Floor = ReadInteger(fields, 9, 0),
                    Depth = ReadInteger(fields, 10, 0),
                    SourceId = ReadInteger(fields, 11, 0),
                    Visible = ReadBoolean(fields, 12, true),
                    Opacity = ReadNumber(fields, 13, 100f),
                    WorldUnitsPerTile = Math.Max(0.01f, ReadNumber(fields, 14, 1f)),
                    Tag = ReadText(fields, 15, null),
                    // v2.50.59：旧 manifest 没有这些列时退回旧默认（color 白 / 偏移零 / false）
                    Color = ReadText(fields, 16, "ffffffff"),
                    PivotX = ReadNumber(fields, 17, 0f),
                    PivotY = ReadNumber(fields, 18, 0f),
                    ParallaxX = ReadNumber(fields, 19, 0f),
                    ParallaxY = ReadNumber(fields, 20, 0f),
                    ParallaxOffX = ReadNumber(fields, 21, 0f),
                    ParallaxOffY = ReadNumber(fields, 22, 0f),
                    StickToFloor = ReadBoolean(fields, 23, false),
                    SyncFloorDepth = ReadBoolean(fields, 24, false)
                });
            }

            if (placements.Count == 0)
                return levelJson;

            Options effective = options ?? new Options();
            if (effective.Enabled)
            {
                foreach (Placement placement in placements)
                {
                    if (!ShouldHide(placement, pixelAreas, assetDirectory, effective))
                        continue;
                    placement.Visible = false;
                    hiddenCount++;
                }
            }

            string trimmed = levelJson.TrimEnd();
            if (!trimmed.EndsWith("}", StringComparison.Ordinal))
                throw new InvalidDataException("官谱编码不是 JSON 对象，无法写入自动图片装饰。");

            var decorations = new StringBuilder();
            for (int index = 0; index < placements.Count; index++)
            {
                if (index > 0)
                    decorations.Append(",");
                decorations.Append(CreateDecoration(placements[index], index));
            }

            decorationCount = placements.Count;
            string withDecorations = LevelJsonArrayAppender.Append(trimmed, "decorations", decorations.ToString());
            return AppendDetectedChanges(withDecorations, placements);
        }

        // 「大面积 + 高透明度」判定。
        // 覆盖面积（格²）= 像素宽 × 像素高 × scaleX × scaleY / 1e8。
        // 推导：SceneResourceExporter 写出的 scale 是编辑器百分比、100 ≈ 1 格（≈ 100px），
        // 所以 1024×811 的图在 scale 100 时正好盖 10.24 × 8.11 ≈ 83 格²。
        // 像素面积读不到（不是 PNG / 文件不在）就**不隐藏** —— 宁可留着，也不误判。
        private static bool ShouldHide(Placement placement, Dictionary<string, long> pixelAreas,
            string assetDirectory, Options options)
        {
            if (Math.Abs(placement.Opacity) > options.MaxOpacity)
                return false;

            double areaTiles = AreaTiles(placement, pixelAreas, assetDirectory);
            return areaTiles >= options.MinAreaTiles;
        }

        private static double AreaTiles(Placement placement, Dictionary<string, long> pixelAreas, string assetDirectory)
        {
            long pixels;
            if (!pixelAreas.TryGetValue(placement.Filename, out pixels))
            {
                pixels = string.IsNullOrEmpty(assetDirectory)
                    ? 0L
                    : ReadPixelArea(Path.Combine(assetDirectory, placement.Filename));
                pixelAreas[placement.Filename] = pixels;
            }

            if (pixels <= 0L)
                return 0.0;

            return pixels * Math.Abs((double)placement.ScaleX) * Math.Abs((double)placement.ScaleY) / 1e8;
        }

        // 只读 PNG 文件头（8 字节魔数 + IHDR 块头 + 宽高 4+4 字节），不解码整张图。
        // 返回像素面积；不是 PNG / 读不满 24 字节 / 尺寸非法都返回 0。
        private static long ReadPixelArea(string path)
        {
            try
            {
                if (string.IsNullOrEmpty(path) || !File.Exists(path))
                    return 0L;

                var header = new byte[24];
                using (var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.ReadWrite))
                {
                    if (stream.Read(header, 0, header.Length) < header.Length)
                        return 0L;
                }

                if (header[0] != 0x89 || header[1] != 0x50 || header[2] != 0x4E || header[3] != 0x47)
                    return 0L;
                if (header[12] != (byte)'I' || header[13] != (byte)'H' || header[14] != (byte)'D' || header[15] != (byte)'R')
                    return 0L;

                long width = ((long)header[16] << 24) | ((long)header[17] << 16) | ((long)header[18] << 8) | header[19];
                long height = ((long)header[20] << 24) | ((long)header[21] << 16) | ((long)header[22] << 8) | header[23];
                return width > 0L && height > 0L ? width * height : 0L;
            }
            catch (Exception)
            {
                return 0L;
            }
        }

        private static string CreateDecoration(Placement placement, int index)
        {
            // v2.50.46：优先用作者标签（场景里 ffxMoveDecorationsPlus.targetTags 按 tag 成组定位装饰），
            // 没有标签的才退回 devmode-auto-NNN —— 模组自己的 MoveDecorations 事件按这个自动编号定位。
            string tag = string.IsNullOrWhiteSpace(placement.Tag)
                ? "devmode-auto-" + index.ToString("D3", CultureInfo.InvariantCulture)
                : placement.Tag.Trim();
            return "{\"floor\":" + placement.Floor.ToString(CultureInfo.InvariantCulture) + ",\"eventType\":\"AddDecoration\",\"visible\":" + (placement.Visible ? "true" : "false") + ",\"locked\":false,\"decorationImage\":\"" + Escape(placement.Filename)
                + "\",\"tag\":\"" + Escape(tag)
                + "\",\"position\":[" + Format(placement.X) + "," + Format(placement.Y) + "],\"relativeTo\":\"" + Escape(placement.RelativeTo) + "\",\"stickToFloor\":" + (placement.StickToFloor ? "true" : "false") + ",\"pivotOffset\":[" + Format(placement.PivotX) + "," + Format(placement.PivotY) + "],\"rotation\":" + Format(placement.Rotation) + ",\"lockRotation\":false,\"scale\":[" + Format(placement.ScaleX) + "," + Format(placement.ScaleY) + "],\"lockScale\":false,\"tile\":[1,1],\"color\":\"" + placement.Color + "\",\"opacity\":" + Format(placement.Opacity) + ",\"depth\":" + placement.Depth.ToString(CultureInfo.InvariantCulture) + ",\"syncFloorDepth\":" + (placement.SyncFloorDepth ? "true" : "false") + ",\"parallax\":[" + Format(placement.ParallaxX) + "," + Format(placement.ParallaxY) + "],\"parallaxOffset\":[" + Format(placement.ParallaxOffX) + "," + Format(placement.ParallaxOffY) + "],\"imageSmoothing\":true,\"blendMode\":\"None\",\"maskingType\":\"None\",\"maskingTarget\":\"\",\"useMaskingDepth\":false,\"maskingFrontDepth\":-1,\"maskingBackDepth\":-1,\"hitbox\":\"None\",\"hitboxTriggerType\":\"Once\",\"hitboxRepeatInterval\":1000,\"hitboxEventTag\":\"\",\"hitboxDetectTarget\":\"Planet\",\"hitboxTargetPlanet\":\"Any\",\"hitboxDecoTag\":\"\",\"failHitboxType\":\"Box\",\"failHitboxScale\":[100,100],\"failHitboxOffset\":[0,0],\"failHitboxRotation\":0}";
        }

        private static string AppendDetectedChanges(string levelJson, List<Placement> placements)
        {
            if (Main.SceneEvents == null)
                return levelJson;

            var events = new StringBuilder();
            for (int index = 0; index < placements.Count; index++)
            {
                Placement placement = placements[index];
                SceneEventRecorder.Snapshot initial = Main.SceneEvents.GetInitial(placement.SourceId);
                if (initial == null)
                    continue;

                // manifest 里的 position 就是「相对所在轨道格、按每格场景单位归一化」的格数
                //（SceneResourceExporter：localPosition = 相对锚点位移 / worldUnitsPerTile），
                // 所以位移增量要除以同一个系数才能写进 positionOffset。
                float units = Math.Max(0.01f, placement.WorldUnitsPerTile);

                foreach (SceneEventRecorder.Change change in Main.SceneEvents.GetChanges(placement.SourceId))
                {
                    SceneEventRecorder.Snapshot state = change.State;
                    float rotation = Mathf.DeltaAngle(initial.Rotation, state.Rotation);
                    float offsetX = (state.Position.x - initial.Position.x) / units;
                    float offsetY = (state.Position.y - initial.Position.y) / units;
                    float scaleX = Mathf.Abs(initial.Scale.x) < 1e-6f ? 100f : state.Scale.x / initial.Scale.x * 100f;
                    float scaleY = Mathf.Abs(initial.Scale.y) < 1e-6f ? 100f : state.Scale.y / initial.Scale.y * 100f;

                    bool turned = Mathf.Abs(rotation) > 0.1f;
                    bool moved = Mathf.Abs(offsetX) > 0.01f || Mathf.Abs(offsetY) > 0.01f;
                    bool resized = Mathf.Abs(scaleX - 100f) > 1f || Mathf.Abs(scaleY - 100f) > 1f;
                    bool toggled = state.Visible != initial.Visible;
                    if (!turned && !moved && !resized && !toggled)
                        continue;

                    var one = new StringBuilder();
                    one.Append("{\"floor\":").Append(change.Floor.ToString(CultureInfo.InvariantCulture))
                        .Append(",\"eventType\":\"MoveDecorations\",\"duration\":0,\"tag\":\"devmode-auto-")
                        .Append(index.ToString("D3", CultureInfo.InvariantCulture))
                        .Append("\"");
                    if (turned)
                        one.Append(",\"rotationOffset\":").Append(Format(rotation));
                    if (moved)
                        one.Append(",\"positionOffset\":[").Append(Format(offsetX)).Append(",").Append(Format(offsetY)).Append("]");
                    if (resized)
                        one.Append(",\"scale\":[").Append(Format(scaleX)).Append(",").Append(Format(scaleY)).Append("]");
                    if (toggled)
                        one.Append(",\"visible\":").Append(state.Visible ? "true" : "false");
                    one.Append(",\"angleOffset\":0,\"ease\":\"Linear\",\"eventTag\":\"\"}");

                    if (events.Length > 0)
                        events.Append(',');
                    events.Append(one);
                }
            }
            return events.Length == 0 ? levelJson : LevelJsonArrayAppender.Append(levelJson, "actions", events.ToString());
        }

        private static bool ReadBoolean(string[] fields, int index, bool fallback)
        {
            bool value;
            return index < fields.Length && bool.TryParse(fields[index], out value) ? value : fallback;
        }

        private static string ColorHex(UnityEngine.Color color)
        {
            return Mathf.Clamp(Mathf.RoundToInt(color.r * 255f), 0, 255).ToString("x2", CultureInfo.InvariantCulture)
                + Mathf.Clamp(Mathf.RoundToInt(color.g * 255f), 0, 255).ToString("x2", CultureInfo.InvariantCulture)
                + Mathf.Clamp(Mathf.RoundToInt(color.b * 255f), 0, 255).ToString("x2", CultureInfo.InvariantCulture)
                + "ff";
        }
        private static float ReadNumber(string[] fields, int index, float fallback)
        {
            float value;
            return index < fields.Length && float.TryParse(fields[index], NumberStyles.Float, CultureInfo.InvariantCulture, out value)
                ? value
                : fallback;
        }

        private static string ReadText(string[] fields, int index, string fallback)
        {
            return index < fields.Length && !string.IsNullOrWhiteSpace(fields[index])
                ? fields[index].Trim()
                : fallback;
        }

        private static int ReadInteger(string[] fields, int index, int fallback)
        {
            int value;
            return index < fields.Length && int.TryParse(fields[index], NumberStyles.Integer, CultureInfo.InvariantCulture, out value)
                ? value
                : fallback;
        }

        private static string Format(float value)
        {
            return value.ToString("0.###", CultureInfo.InvariantCulture);
        }

        private static string Escape(string value)
        {
            return value.Replace("\\", "\\\\").Replace("\"", "\\\"");
        }
    }
}