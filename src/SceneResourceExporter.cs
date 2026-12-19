using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal static class SceneResourceExporter
    {
        private sealed class FloorAnchor
        {
            internal int SequenceId;
            internal Vector3 Position;
            internal Quaternion Rotation;
        }

        // v2.50.55：提取管线共享快照 —— 场景专有的「移动装饰」组件（ffxSpriteMove / ffxSpriteScale /
        // ffxFadeInPlus）在 ApplyEvent 映射表里没有对应 JSON 事件，只能还原成官方 MoveDecorations；
        // 而组件用 GameObject 直接引用目标、事件用 tag 定位，要接上就必须知道：
        // ① 每个被导出的 SpriteRenderer 在 manifest.txt 里的行号（EditorDecorationWriter 分配的
        //    devmode-auto-NNN 的 NNN = manifest 行号，确定性规则，见 CreateDecoration）；
        // ② 本场景「每格世界单位」的估算值（位移要从场景单位折算成格，与 manifest 归一化同口径）。
        // 两者都在导出贴图（提取流程第 1 步）时才有，存静态快照供 SceneFfxEventExporter（第 4 步）
        // 在同一次提取流程内消费。
        internal static Dictionary<int, List<int>> ManifestIndexesByRenderer;
        internal static float LastWorldUnitsPerTile = 1f;

        internal static int ExportActiveSceneTextures(string directory, string prefix, UnityModManager.ModEntry.ModLogger logger)
        {
            Directory.CreateDirectory(directory);
            Scene activeScene = SceneManager.GetActiveScene();
            var filenames = new Dictionary<int, string>();
            var manifest = new StringBuilder();
            // v2.50.55：本场景的 renderer→manifest 行号快照（每次导出重建，防止残留上一场景的引用）。
            ManifestIndexesByRenderer = new Dictionary<int, List<int>>();
            int manifestRowCount = 0;
            List<FloorAnchor> floorAnchors = FindFloorAnchors(activeScene, logger);
            float worldUnitsPerTile = EstimateWorldUnitsPerTile(floorAnchors);
            LastWorldUnitsPerTile = worldUnitsPerTile;
            logger.Log("照片坐标归一化：每轨道格 " + Format(worldUnitsPerTile) + " 个场景单位。");
            List<SpriteRenderer> renderers = FindDecorationRenderers(activeScene);
            Dictionary<int, int> depths = BuildDepthMap(renderers);
            int exportedCount = 0;

            foreach (SpriteRenderer renderer in renderers)
            {
                // v2.50.46：装饰的作者标签（scrDecoration.decorationTag）——ffxMoveDecorationsPlus.targetTags
                // 按标签成组定位装饰，AddDecoration 不带上它，还原出的 MoveDecorations 事件就全落空。
                string decorationTag = ReadDecorationTag(renderer);

                // v2.50.59：真实装饰字段（color/pivotOffset/parallax/parallaxOffset/stickToFloor/syncFloorDepth）
                DecoSnapshot deco = ReadDecoSnapshot(renderer, worldUnitsPerTile);

                // v2.50.60：视差位置补偿。SetTrans（反编译 60633）：
                //   渲染位 = 参考位 + (相机 − posCamAtStart) × multiplier
                // 提取发生在游戏进行中，相机早已离开参考位 ⇒ 带视差的装饰位置带着位移。
                // 反解参考位：参考位 = 渲染位 − (相机 − posCamAtStart) × multiplier。
                Vector3 center = renderer.bounds.center;
                if (deco.HasParallaxRef && TryGetCameraPosition(out Vector3 cameraPos))
                {
                    Vector2 displacement = new Vector2(
                        (cameraPos.x - deco.CamRefPos.x) * (deco.Parallax.x / 100f),
                        (cameraPos.y - deco.CamRefPos.y) * (deco.Parallax.y / 100f));
                    center.x -= displacement.x;
                    center.y -= displacement.y;
                }

                FloorAnchor anchor = FindNearestFloor(center, floorAnchors);
                if (anchor == null)
                    continue;

                foreach (Texture2D texture in GetRendererTextures(renderer))
                {
                    SpriteRenderer spriteRenderer = renderer as SpriteRenderer;
                    Sprite sprite = spriteRenderer != null && spriteRenderer.sprite != null
                        && spriteRenderer.sprite.texture == texture ? spriteRenderer.sprite : null;
                    int textureId = sprite == null ? texture.GetInstanceID() : sprite.GetInstanceID();
                    string assetName = sprite == null ? texture.name : sprite.name;
                    if (!filenames.TryGetValue(textureId, out string filename))
                    {
                        try
                        {
                            filename = prefix + "_texture_" + exportedCount.ToString("D4") + "_" + Sanitize(assetName) + ".png";
                            File.WriteAllBytes(Path.Combine(directory, filename), sprite == null ? ReadPng(texture) : ReadPng(sprite));
                            filenames.Add(textureId, filename);
                            exportedCount++;
                        }
                        catch (Exception exception)
                        {
                            logger.Log("贴图导出失败：" + assetName + "，" + exception.Message);
                            continue;
                        }
                    }

                    Vector3 localPosition = Quaternion.Inverse(anchor.Rotation) * (center - anchor.Position);
                    localPosition /= worldUnitsPerTile;
                    float scaleX;
                    float scaleY;
                    GetEditorScale(renderer, sprite, worldUnitsPerTile, out scaleX, out scaleY);
                    float rotation = NormalizeAngle(renderer.transform.eulerAngles.z - anchor.Rotation.eulerAngles.z);
                    manifest.Append(assetName).Append('\t')
                        .Append(renderer.name).Append('\t')
                        .Append(filename).Append('\t')
                        .Append(Format(localPosition.x)).Append('\t')
                        .Append(Format(localPosition.y)).Append('\t')
                        .Append(Format(scaleX)).Append('\t')
                        .Append(Format(scaleY)).Append('\t')
                        .Append(Format(rotation)).Append('\t')
                        // v2.50.67：第 9 列 relativeTo 由硬编码 "Tile" 改为真实 placementType
                        // （DecPlacementType：Tile / Global / RedPlanet / BluePlanet / GreenPlanet / Camera / CameraAspect）。
                        // 旧版永远写 "Tile" ⇒ 读端 EditorDecorationWriter 只可能得到 Tile，
                        // 凡是跟着玩家球 / 镜头 / 全局的装饰在副本里全被当成贴着方块 —— 这就是
                        // 「对象是跟着玩家、方块还是啥的」识别不出来的根因。
                        .Append(string.IsNullOrEmpty(deco.PlacementType) ? "Tile" : deco.PlacementType).Append('\t')
                        .Append(anchor.SequenceId.ToString(CultureInfo.InvariantCulture)).Append('\t')
                        .Append(depths[renderer.GetInstanceID()].ToString(CultureInfo.InvariantCulture)).Append('\t')
                        .Append(renderer.GetInstanceID().ToString(CultureInfo.InvariantCulture)).Append('\t')
                        .Append(renderer.enabled && renderer.gameObject.activeInHierarchy && renderer.color.a > 0.001f ? "true" : "false").Append('\t')
                        .Append(Format(renderer.color.a * 100f)).Append('\t')
                        .Append(Format(worldUnitsPerTile)).Append('\t')
                        .Append(decorationTag ?? string.Empty).Append('\t')
                        // v2.50.59：第 16-24 列 —— color / pivotOffset / parallax / parallaxOffset /
                        // stickToFloor / syncFloorDepth（读端 EditorDecorationWriter 同步）。
                        .Append(ColorHex(deco.Color)).Append('\t')
                        .Append(Format(deco.PivotOffset.x)).Append('\t')
                        .Append(Format(deco.PivotOffset.y)).Append('\t')
                        .Append(Format(deco.Parallax.x)).Append('\t')
                        .Append(Format(deco.Parallax.y)).Append('\t')
                        .Append(Format(deco.ParallaxOffset.x)).Append('\t')
                        .Append(Format(deco.ParallaxOffset.y)).Append('\t')
                        .Append(deco.StickToFloor ? "true" : "false").Append('\t')
                        .Append(deco.SyncFloorDepth ? "true" : "false").AppendLine();
                    // v2.50.55：记录该 renderer 写出的 manifest 行号（0 起）。
                    // 一个 renderer 可能带多张贴图 → 多行 → 多个行号（多个 devmode-auto tag），
                    // 还原移动装饰事件时全部带上（MoveDecorations 的 tag 本就支持空格分隔多值）。
                    if (!ManifestIndexesByRenderer.TryGetValue(renderer.GetInstanceID(), out List<int> manifestLines))
                    {
                        manifestLines = new List<int>();
                        ManifestIndexesByRenderer.Add(renderer.GetInstanceID(), manifestLines);
                    }
                    manifestLines.Add(manifestRowCount);
                    manifestRowCount++;
                }
            }

            File.WriteAllText(Path.Combine(directory, "manifest.txt"), manifest.ToString(), new UTF8Encoding(false));
            logger.Log("已导出场景贴图：" + exportedCount + " 张，定位记录：" + directory);
            return exportedCount;
        }

        private static List<SpriteRenderer> FindDecorationRenderers(Scene activeScene)
        {
            var renderers = new List<SpriteRenderer>();
            // v2.50.46：必须含 inactive —— 被 Appear/Disappear 类演出控制的装饰，提取时刻多半
            // 正处于隐藏/禁用状态，旧写法（不含 inactive）把它们整个漏掉（T 系实测 382 个演出组件
            // 只还原出 36 个装饰）。隐藏的装饰照常导出，visible=false 写进谱面，编辑器里可见可恢复。
            foreach (SpriteRenderer renderer in UnityEngine.Object.FindObjectsOfType<SpriteRenderer>(true))
            {
                if (renderer == null || renderer.gameObject.scene != activeScene || !IsExportableDecoration(renderer))
                    continue;
                renderers.Add(renderer);
            }
            return renderers;
        }

        // v2.50.102：编辑器自己的可视化对象，不是谱面装饰。
        // 实测（CI-X 提取副本 579 个装饰 vs 原谱 175 个）多出来的 404 个全是这几类：
        //   selection_borders_visual_decoration × 237 —— 编辑器给每个被选中的装饰画的选中框；
        //   player-bubble × 41 —— 玩家球的气泡，属于玩家不属于谱面；
        //   AddParticle × 38 —— 粒子画笔的预览体。
        // 它们都挂在场景里、都带 scrDecoration（所以旧的黑名单拦不住），只能按贴图/对象名认。
        private static readonly string[] EditorOnlySpriteHints =
        {
            "selection_borders",
            "selection-border",
            "player-bubble",
            "addparticle"
        };

        internal static bool IsExportableDecoration(SpriteRenderer renderer)
        {
            if (renderer == null || IsPlayerPlanet(renderer) || HasComponentInParents(renderer.transform, "scrFloor"))
                return false;
            // UI（屏幕空间 Canvas）不是关卡装饰，导出去只会变成错位的背景图。
            if (renderer.GetComponentInParent<Canvas>() != null)
                return false;
            if (IsEditorOnlySprite(renderer))
                return false;
            return true;
        }

        private static bool IsEditorOnlySprite(SpriteRenderer renderer)
        {
            string spriteName = renderer.sprite != null ? renderer.sprite.name : null;
            string objectName = renderer.name;
            foreach (string hint in EditorOnlySpriteHints)
            {
                if (ContainsIgnoreCase(spriteName, hint) || ContainsIgnoreCase(objectName, hint))
                    return true;
            }
            return false;
        }

        private static bool ContainsIgnoreCase(string value, string hint)
        {
            return !string.IsNullOrEmpty(value)
                && value.IndexOf(hint, StringComparison.OrdinalIgnoreCase) >= 0;
        }

        // 读装饰的作者标签：装饰本体可能挂在父物体上，沿父链找 scrDecoration 再读 decorationTag。
        // v2.50.55 改 internal：SceneFfxEventExtractor 还原 ffxSpriteMove/ffxFadeInPlus → MoveDecorations 时，
        // 也要沿同一父链读目标 GameObject 的作者标签（有标签优先用标签，才轮到 devmode-auto-行号）。
        internal static string ReadDecorationTag(Component renderer)
        {
            try
            {
                Type decorationType = AccessTools.TypeByName("scrDecoration");
                if (decorationType == null)
                    return null;
                for (Transform current = renderer.transform; current != null; current = current.parent)
                {
                    Component deco = current.GetComponent(decorationType) as Component;
                    if (deco == null)
                        continue;
                    FieldInfo field = AccessTools.Field(decorationType, "decorationTag");
                    return field?.GetValue(deco) as string;
                }
            }
            catch (Exception)
            {
                // 标签读不到就留空，EditorDecorationWriter 会退回 devmode-auto-NNN
            }
            return null;
        }
        // v2.50.59：真实 depth = -sortingOrder（官方 SetDepth 逆运算，反编译 59803-59805：
        // depth>=0 → sortingLayer="Bg"、sortingOrder=-depth；depth<0 → "Default" 同式）。
        // 旧实现按排序次序合成 -index，不是官方语义 —— 编辑副本里装饰层级与官谱场景对不上。
        private static Dictionary<int, int> BuildDepthMap(List<SpriteRenderer> renderers)
        {
            var depths = new Dictionary<int, int>();
            foreach (SpriteRenderer renderer in renderers)
                depths[renderer.GetInstanceID()] = -renderer.sortingOrder;
            return depths;
        }

        // v2.50.59：装饰真实字段快照 —— 从 scrDecoration 的运行时值反推 JSON 写回量。
        // 反编译锚点（Assembly-CSharp.decompiled.cs）：
        //   · pivotOffsetVec = JSON pivotOffset × tileSize（54333）⇒ 反除 tileSize；
        //   · parallax.multiplier = JSON parallax × 0.01（SetParallax 53940-53941）⇒ 反乘 100；
        //   · parallaxOffset 运行时 = JSON × tileSize（54303）⇒ 反除 tileSize；
        //   · color 由 SetColor 直写字段（53947-53950）；stickToFloor/syncFloorDepth 原样 bool。
        private struct DecoSnapshot
        {
            internal Color Color;
            internal Vector2 PivotOffset;
            internal Vector2 Parallax;
            internal Vector2 ParallaxOffset;
            internal bool StickToFloor;
            internal bool SyncFloorDepth;
            // v2.50.60：视差参考相机位（scrParallax.posCamAtStart）——位置补偿用。
            internal Vector2 CamRefPos;
            internal bool HasParallaxRef;
            // v2.50.67：装饰的放置参照（relativeTo）——由 scrDecoration.placementType 直读。
            // 枚举 DecPlacementType = Tile / Global / RedPlanet / BluePlanet / GreenPlanet / Camera / CameraAspect，
            // 就是「对象跟着方块 / 全局 / 玩家球 / 镜头」的那个「跟着谁」。
            internal string PlacementType;
        }

        private static DecoSnapshot ReadDecoSnapshot(SpriteRenderer renderer, float unitsPerTile)
        {
            var snapshot = new DecoSnapshot { Color = renderer.color };
            try
            {
                Type decorationType = AccessTools.TypeByName("scrDecoration");
                if (decorationType == null)
                    return snapshot;
                for (Transform current = renderer.transform; current != null; current = current.parent)
                {
                    Component deco = current.GetComponent(decorationType) as Component;
                    if (deco == null)
                        continue;
                    float tileUnits = TryGetTileSize(unitsPerTile);
                    snapshot.Color = ReadColorField(decorationType, deco, "color", snapshot.Color);
                    snapshot.PivotOffset = ReadVector2Field(decorationType, deco, "pivotOffsetVec") / tileUnits;
                    snapshot.ParallaxOffset = ReadVector2Field(decorationType, deco, "parallaxOffset") / tileUnits;
                    // v2.50.60：parallax 字段是 scrParallax 组件引用——multiplier 与参考相机位都在组件上。
                    if (AccessTools.Field(decorationType, "parallax")?.GetValue(deco) is Component parallaxComponent)
                    {
                        Type parallaxType = parallaxComponent.GetType();
                        float x = AccessTools.Field(parallaxType, "multiplier_x")?.GetValue(parallaxComponent) as float? ?? 0f;
                        float y = AccessTools.Field(parallaxType, "multiplier_y")?.GetValue(parallaxComponent) as float? ?? 0f;
                        snapshot.Parallax = new Vector2(x, y) * 100f;   // JSON 百分比 = multiplier × 100（SetParallax 53940 逆运算）
                        if (AccessTools.Field(parallaxType, "posCamAtStart")?.GetValue(parallaxComponent) is Vector3 camRef)
                        {
                            snapshot.CamRefPos = new Vector2(camRef.x, camRef.y);
                            snapshot.HasParallaxRef = true;
                        }
                    }
                    snapshot.StickToFloor = ReadBoolField(decorationType, deco, "stickToFloor");
                    snapshot.SyncFloorDepth = ReadBoolField(decorationType, deco, "syncFloorDepth");
                    // v2.50.67：装饰的「跟着谁」= scrDecoration.placementType（public DecPlacementType，53954）。
                    // SetPlacementType（54395）是唯一写入者；读不到时留空，由写端退回 "Tile"。
                    snapshot.PlacementType = ReadEnumField(decorationType, deco, "placementType");
                    return snapshot;
                }
            }
            catch (Exception)
            {
                // 读不到就退回 renderer 颜色 + 零偏移，行为与旧版本一致
            }
            return snapshot;
        }

        // 控制器相机（camy）当前位置——视差补偿的「现在」端。
        private static bool TryGetCameraPosition(out Vector3 position)
        {
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                object controller = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller")?.GetValue(null, null);
                object camy = controller == null
                    ? null
                    : AccessTools.Field(controller.GetType(), "camy")?.GetValue(controller)
                        ?? AccessTools.Property(controller.GetType(), "camy")?.GetValue(controller, null);
                if (camy is Component camyComponent && camyComponent != null)
                {
                    position = camyComponent.transform.position;
                    return true;
                }
            }
            catch (Exception)
            {
            }
            position = Vector3.zero;
            return false;
        }

        // ADOBase.controller.tileSize（pivotOffset 的官方换算单位）；读不到退回估算的每格单位。
        private static float TryGetTileSize(float fallback)
        {
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                object controller = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller")?.GetValue(null, null);
                object size = controller == null ? null : AccessTools.Property(controller.GetType(), "tileSize")?.GetValue(controller, null)
                    ?? AccessTools.Field(controller.GetType(), "tileSize")?.GetValue(controller);
                float value = size == null ? 0f : Convert.ToSingle(size, CultureInfo.InvariantCulture);
                if (value > 0.001f && !float.IsNaN(value) && !float.IsInfinity(value))
                    return value;
            }
            catch (Exception)
            {
            }
            return fallback > 0.01f ? fallback : 1f;
        }

        private static Color ReadColorField(Type type, Component instance, string name, Color fallback)
        {
            object value = AccessTools.Field(type, name)?.GetValue(instance);
            return value is Color color ? color : fallback;
        }

        private static Vector2 ReadVector2Field(Type type, Component instance, string name)
        {
            object value = AccessTools.Field(type, name)?.GetValue(instance);
            return value is Vector2 vector ? vector : Vector2.zero;
        }

        private static bool ReadBoolField(Type type, Component instance, string name)
        {
            object value = AccessTools.Field(type, name)?.GetValue(instance);
            return value is bool flag && flag;
        }

        // v2.50.67：读枚举字段的名字（如 scrDecoration.placementType 的 DecPlacementType）。
        // 枚举名与 JSON 里的字符串一致（Enum.ToString() == 编辑器写出的值），直接 ToString() 即可；
        // 读不到 / 不是枚举返回 null，由调用方决定退回默认值。
        private static string ReadEnumField(Type type, Component instance, string name)
        {
            try
            {
                object value = AccessTools.Field(type, name)?.GetValue(instance);
                return (value != null && value.GetType().IsEnum) ? value.ToString() : null;
            }
            catch (Exception)
            {
                return null;
            }
        }
        private static List<FloorAnchor> FindFloorAnchors(Scene activeScene, UnityModManager.ModEntry.ModLogger logger)
        {
            var anchors = new List<FloorAnchor>();
            Type floorType = AccessTools.TypeByName("scrFloor");
            if (floorType == null)
            {
                logger.Log("未找到 scrFloor，无法定位照片到轨道格。");
                return anchors;
            }

            FieldInfo sequenceField = AccessTools.Field(floorType, "seqID");
            PropertyInfo sequenceProperty = AccessTools.Property(floorType, "seqID");
            foreach (UnityEngine.Object item in UnityEngine.Object.FindObjectsOfType(floorType))
            {
                Component floor = item as Component;
                if (floor == null || floor.gameObject.scene != activeScene)
                    continue;

                int sequenceId;
                if (!TryReadSequenceId(item, sequenceField, sequenceProperty, out sequenceId))
                    continue;
                anchors.Add(new FloorAnchor { SequenceId = sequenceId, Position = floor.transform.position, Rotation = floor.transform.rotation });
            }

            logger.Log("照片定位使用实际轨道格：" + anchors.Count + " 个。");
            return anchors;
        }

        private static bool TryReadSequenceId(UnityEngine.Object floor, FieldInfo field, PropertyInfo property, out int sequenceId)
        {
            try
            {
                object value = field != null ? field.GetValue(floor) : (property != null ? property.GetValue(floor, null) : null);
                if (value != null)
                {
                    sequenceId = Convert.ToInt32(value, CultureInfo.InvariantCulture);
                    return sequenceId >= 0;
                }
            }
            catch (Exception)
            {
                // Fall through to the name-based compatibility path.
            }

            for (Transform current = ((Component)floor).transform; current != null; current = current.parent)
            {
                string name = current.name ?? string.Empty;
                int slash = name.IndexOf('/');
                int parsed;
                if (slash > 0 && int.TryParse(name.Substring(0, slash), NumberStyles.Integer, CultureInfo.InvariantCulture, out parsed))
                {
                    sequenceId = parsed;
                    return true;
                }
            }

            sequenceId = -1;
            return false;
        }

        private static float EstimateWorldUnitsPerTile(List<FloorAnchor> anchors)
        {
            if (anchors.Count < 2)
                return 1f;
            var distances = new List<float>();
            for (int index = 0; index < anchors.Count; index++)
            {
                float nearest = float.MaxValue;
                for (int other = 0; other < anchors.Count; other++)
                {
                    if (index == other)
                        continue;
                    float distance = Vector2.Distance(anchors[index].Position, anchors[other].Position);
                    if (distance > 0.01f && distance < nearest)
                        nearest = distance;
                }
                if (nearest < float.MaxValue)
                    distances.Add(nearest);
            }
            if (distances.Count == 0)
                return 1f;
            distances.Sort();
            float median = distances[distances.Count / 2];
            return median < 0.01f ? 1f : median;
        }
        private static FloorAnchor FindNearestFloor(Vector3 position, List<FloorAnchor> anchors)
        {
            FloorAnchor nearest = null;
            float nearestDistance = float.MaxValue;
            foreach (FloorAnchor anchor in anchors)
            {
                float x = position.x - anchor.Position.x;
                float y = position.y - anchor.Position.y;
                float distance = x * x + y * y;
                if (distance < nearestDistance)
                {
                    nearestDistance = distance;
                    nearest = anchor;
                }
            }
            return nearest;
        }

        private static bool HasComponentInParents(Transform transform, string componentName)
        {
            for (Transform current = transform; current != null; current = current.parent)
            {
                if (current.GetComponent(componentName) != null)
                    return true;
            }
            return false;
        }

        private static bool IsPlayerPlanet(Renderer renderer)
        {
            for (Transform current = renderer.transform; current != null; current = current.parent)
            {
                if (current.GetComponent("scrPlanet") != null)
                    return true;
                string name = current.name ?? string.Empty;
                if (name.StartsWith("Planet", StringComparison.OrdinalIgnoreCase)
                    || name.StartsWith("Ball", StringComparison.OrdinalIgnoreCase))
                    return true;
            }
            string rendererName = renderer.name ?? string.Empty;
            return rendererName.StartsWith("Planet", StringComparison.OrdinalIgnoreCase)
                || rendererName.StartsWith("Ball", StringComparison.OrdinalIgnoreCase);
        }

        private static IEnumerable<Texture2D> GetRendererTextures(Renderer renderer)
        {
            var seen = new HashSet<int>();
            var spriteRenderer = renderer as SpriteRenderer;
            if (spriteRenderer != null && spriteRenderer.sprite != null && spriteRenderer.sprite.texture != null)
            {
                Texture2D texture = spriteRenderer.sprite.texture;
                seen.Add(texture.GetInstanceID());
                yield return texture;
            }

            foreach (Material material in renderer.sharedMaterials)
            {
                Texture2D texture = material == null ? null : material.mainTexture as Texture2D;
                if (texture != null && seen.Add(texture.GetInstanceID()))
                    yield return texture;
            }
        }

        private static void GetEditorScale(Renderer renderer, Sprite sprite, float worldUnitsPerTile, out float scaleX, out float scaleY)
        {
            float conversion = sprite == null || sprite.pixelsPerUnit <= 0f
                ? 100f / worldUnitsPerTile
                : 10000f / (sprite.pixelsPerUnit * worldUnitsPerTile);
            Vector3 lossyScale = renderer.transform.lossyScale;
            float flipX = sprite != null && ((SpriteRenderer)renderer).flipX ? -1f : 1f;
            float flipY = sprite != null && ((SpriteRenderer)renderer).flipY ? -1f : 1f;
            scaleX = ClampScale(lossyScale.x * conversion * flipX);
            scaleY = ClampScale(lossyScale.y * conversion * flipY);
        }

        private static float ClampScale(float value)
        {
            float sign = value < 0f ? -1f : 1f;
            return sign * Clamp(Mathf.Abs(value), 1f, 1000f);
        }

        private static byte[] ReadPng(Sprite sprite)
        {
            Rect rect = sprite.textureRect;
            return ReadPngRegion(sprite.texture, Mathf.RoundToInt(rect.x), Mathf.RoundToInt(rect.y),
                Mathf.RoundToInt(rect.width), Mathf.RoundToInt(rect.height));
        }

        private static byte[] ReadPng(Texture2D texture)
        {
            return ReadPngRegion(texture, 0, 0, texture.width, texture.height);
        }

        private static byte[] ReadPngRegion(Texture2D texture, int x, int y, int width, int height)
        {
            x = Mathf.Clamp(x, 0, texture.width - 1);
            y = Mathf.Clamp(y, 0, texture.height - 1);
            width = Mathf.Clamp(width, 1, texture.width - x);
            height = Mathf.Clamp(height, 1, texture.height - y);
            var readable = new Texture2D(width, height, TextureFormat.RGBA32, false);
            try
            {
                if (texture.isReadable)
                {
                    readable.SetPixels(texture.GetPixels(x, y, width, height));
                    readable.Apply();
                    return readable.EncodeToPNG();
                }

                RenderTexture previous = RenderTexture.active;
                RenderTexture temporary = RenderTexture.GetTemporary(width, height, 0, RenderTextureFormat.ARGB32);
                try
                {
                    Graphics.Blit(texture, temporary,
                        new Vector2((float)width / texture.width, (float)height / texture.height),
                        new Vector2((float)x / texture.width, (float)y / texture.height));
                    RenderTexture.active = temporary;
                    readable.ReadPixels(new Rect(0, 0, width, height), 0, 0);
                    readable.Apply();
                    return readable.EncodeToPNG();
                }
                finally
                {
                    RenderTexture.active = previous;
                    RenderTexture.ReleaseTemporary(temporary);
                }
            }
            finally
            {
                UnityEngine.Object.Destroy(readable);
            }
        }

        private static float NormalizeAngle(float angle)
        {
            angle %= 360f;
            return angle > 180f ? angle - 360f : (angle < -180f ? angle + 360f : angle);
        }

        private static float Clamp(float value, float minimum, float maximum)
        {
            return value < minimum ? minimum : (value > maximum ? maximum : value);
        }

        private static string Format(float value)
        {
            return value.ToString("0.###", CultureInfo.InvariantCulture);
        }

        // v2.50.59：RGBA 8 位 hex（含真实 alpha）—— JSON color 键就是 "RRGGBBAA"。
        private static string ColorHex(Color color)
        {
            return ByteHex(color.r) + ByteHex(color.g) + ByteHex(color.b) + ByteHex(color.a);
        }

        private static string ByteHex(float channel)
        {
            return Mathf.Clamp(Mathf.RoundToInt(channel * 255f), 0, 255).ToString("x2", CultureInfo.InvariantCulture);
        }

        private static string Sanitize(string value)
        {
            foreach (char invalid in Path.GetInvalidFileNameChars())
                value = value.Replace(invalid, '_');
            return string.IsNullOrWhiteSpace(value) ? "texture" : value;
        }
    }
}