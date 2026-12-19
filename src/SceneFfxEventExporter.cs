using System;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;
using System.Text;
using HarmonyLib;
using UnityModManagerNet;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace ADOFAIMemorySwitches
{
    // v2.50.40：场景烘焙型官谱（RJ-X / XO-X / 新宇宙 T 系）里，作者把演出做成挂在方块上的 ffx 组件
    //（游戏里不存在 .adofai 事件数据）。本模块把「字段简单、可与 JSON 事件一一对应」的组件还原成事件。
    // 映射依据 = 游戏 ApplyEvent → ffxPlusBase.Decode 的反编译逻辑（反向写回）：
    //   ffxCheckpoint    → Checkpoint   （floor + tileOffset；Decode 读 "tileOffset"）
    //   ffxSetHitsound   → SetHitsound  （gameSound / hitsound / hitsoundVolume；Decode: volume = GetInt("hitsoundVolume")/100）
    //   ffxSetFilterPlus → SetFilter    （filter / enabled / intensity / disableOthers / duration / ease）
    //   ffxFlashPlus     → Flash        （startColor/endColor/startOpacity/endOpacity/duration/ease/plane）
    //   ffxCameraPlus    → MoveCamera   （position/rotation/zoom/relativeTo/duration/ease；v2.50.41 第二批）
    //   ffxMoveFloorPlus → MoveTrack    （startTile/endTile/positionOffset/rotationOffset/scale/opacity/gapLength/duration/ease；v2.50.42 第三批）
    //   ffxRecolorFloorPlus → RecolorTrack（trackColor/secondaryTrackColor/trackColorAnimDuration/trackColorType/pulse/style/texture/glow；v2.50.42 第三批）
    //   ffxShakeScreenPlus → ShakeScreen （intensity/strength/fadeOut/duration/ease；v2.50.42 第三批）
    //   v2.50.47 第四批（DLC 事件全集，各映射严格镜像组件 Decode 的读键与换算）：
    //   ffxCustomBackgroundPlus → CustomBackground（Decode 只读 color）、ffxScreenTilePlus → ScreenTile（tile=[x,y]）、
    //   ffxScreenScrollPlus → ScreenScroll（scroll=scroll×100）、ffxKillPlayer → KillPlayer（playAnimation=!instant）、
    //   ffxScalePlanetsPlus → ScalePlanets、ffxPlaySound → PlaySound（offset/playDuration=秒×1000、pitch/音量=×100）、
    //   ffxSetHoldsound → SetHoldSound、ffxSetTextPlus → SetText（tag=targetTags 空格连接）、
    //   ffxSetDefaultText → SetDefaultText（Used 门控逐字段）、ffxCallMethod → CallMethod、
    //   ffxAddComponent → AddComponent（component/properties/duration）、ffxSetObjectPlus → SetObject（17 字段 Used 门控）。
    //   ffxChangeTrack 故意不映射（JSON 关加载时游戏给每格都挂它，逐组件还原=每格一条重复 ColorTrack）。
    //   v2.50.55 移动装饰识别：ffxSpriteMove / ffxSpriteScale / ffxFadeInPlus → MoveDecorations ——
    //   这三个组件不来自任何 JSON 事件（ApplyEvent 映射表里没有），是关卡工具放进场景的装饰演出；
    //   组件用 GameObject 直接引用目标、事件用 tag 定位，靠 SceneResourceExporter 的 manifest 行号
    //   快照接上（详见映射块注释）。
    //   v2.50.93 第六批（场景手挂演出，用户口径「能识别的事件好少，要能识别所有事件」）：
    //   ffxFlash / ffxJerkCam / ffxCamRestore / ffxHueSpriteTween / ffxFadeIn / ffxSpriteRotate → 官方
    //   Flash / MoveCamera / MoveDecorations。这六类同样不属于任何 JSON 事件（全程序集零实例化点），
    //   映射依据是各自 StartEffect 的实际行为；ffxSpeed 与 ffxPulseMag 明确不映射（见映射块注释）。
    //   另：SetPlanetRotation（旋转球）不在本模块 —— 它没有 ffx 组件，参数序列化在每格 scrFloor.planetEase* 上，
    //   由 SceneFloorEventExporter.AppendPlanetRotationEvents 逐格重构（v2.50.42）。
    // 单位换算（组件=运行时口径，事件=JSON 口径）：
    //   duration 组件里是「秒」（Decode: GetFloat("duration") * crotchet）→ 写回 拍 = 秒 × bpm × floor.speed / 60；
    //   intensity / opacity 组件里是 0..1 → 写回百分比（×100）；颜色 alpha 即不透明度（Decode: startColor.a = startOpacity/100）；
    //   targetPos 组件里是世界单位（Decode: position × tileSize）→ 写回 position = targetPos / tileSize；
    //   targetZoom 组件里是倍率（Decode: zoom / 100）→ 写回 zoom = targetZoom × 100；targetRot 与 rotation 直接对应（度）。
    // 字段禁用 = JSON 键缺失（Decode: disabled[key] = !dict.ContainsKey(key)）→ positionUsed 等为 false 时不写对应键。
    // 只在「重建谱面」（JSON 里本没有事件）时调用 —— JSON 型官谱（CI-X 等）的事件在加载时会由 ApplyEvent
    // 现场生成同样的 ffx 组件，不设防会把每个事件都重复一遍。
    internal static class SceneFfxEventExporter
    {
        internal static string AddFfxEvents(string levelJson, UnityModManager.ModEntry.ModLogger logger, out string summary)
        {
            summary = null;
            if (string.IsNullOrEmpty(levelJson))
            {
                return levelJson;
            }

            Type floorType = AccessTools.TypeByName("scrFloor");
            FieldInfo seqIdField = floorType == null ? null : AccessTools.Field(floorType, "seqID");
            FieldInfo floorSpeedField = floorType == null ? null : AccessTools.Field(floorType, "speed");
            MethodInfo parentMethod = typeof(Component).GetMethod("GetComponentInParent", new[] { typeof(Type) });
            if (floorType == null || seqIdField == null || parentMethod == null)
            {
                logger.Log("ffx 事件映射缺少 scrFloor / seqID，跳过。");
                return levelJson;
            }

            float bpm = ReadConductorBpm();
            Scene scene = SceneManager.GetActiveScene();

            var counts = new Dictionary<string, int>();
            var events = new List<KeyValuePair<int, string>>();
            int noFloor = 0;

            AddType("ffxCheckpoint", "Checkpoint", (Component component, StringBuilder item) =>
            {
                object raw = AccessTools.Field(component.GetType(), "checkpointTileOffset")?.GetValue(component);
                int tileOffset = raw == null ? 0 : Convert.ToInt32(raw, CultureInfo.InvariantCulture);
                if (tileOffset != 0)
                {
                    item.Append(",\"tileOffset\":").Append(tileOffset.ToString(CultureInfo.InvariantCulture));
                }
            });
            AddType("ffxSetHitsound", "SetHitsound", (Component component, StringBuilder item) =>
            {
                string gameSound = EnumName(AccessTools.Field(component.GetType(), "gameSound")?.GetValue(component), "Hitsound");
                string hitSound = EnumName(AccessTools.Field(component.GetType(), "hitSound")?.GetValue(component), null);
                object rawVolume = AccessTools.Field(component.GetType(), "volume")?.GetValue(component);
                float volume = rawVolume == null ? 1f : Convert.ToSingle(rawVolume, CultureInfo.InvariantCulture);
                int percent = (int)Math.Round(Mathf.Clamp01(volume) * 100f);
                item.Append(",\"gameSound\":\"").Append(gameSound).Append('"');
                if (!string.IsNullOrEmpty(hitSound))
                {
                    item.Append(",\"hitsound\":\"").Append(hitSound).Append('"');
                }
                item.Append(",\"hitsoundVolume\":").Append(percent.ToString(CultureInfo.InvariantCulture));
            });
            AddType("ffxSetFilterPlus", "SetFilter", (Component component, StringBuilder item) =>
            {
                string filter = EnumName(AccessTools.Field(component.GetType(), "filter")?.GetValue(component), null);
                object rawEnable = AccessTools.Field(component.GetType(), "enableFilter")?.GetValue(component);
                object rawIntensity = AccessTools.Field(component.GetType(), "intensity")?.GetValue(component);
                object rawDisableOthers = AccessTools.Field(component.GetType(), "disableOthers")?.GetValue(component);
                bool enabled = rawEnable is bool b && b;
                float intensity = rawIntensity == null ? 0f : Mathf.Clamp01(Convert.ToSingle(rawIntensity, CultureInfo.InvariantCulture));
                bool disableOthers = rawDisableOthers is bool d && d;
                if (!string.IsNullOrEmpty(filter))
                {
                    item.Append(",\"filter\":\"").Append(filter).Append('"');
                }
                item.Append(",\"enabled\":").Append(enabled ? "true" : "false");
                item.Append(",\"intensity\":").Append(Percent(intensity));
                item.Append(",\"disableOthers\":").Append(disableOthers ? "true" : "false");
                AppendDuration(component, item, bpm);
            });
            AddType("ffxFlashPlus", "Flash", (Component component, StringBuilder item) =>
            {
                UnityEngine.Color start = ReadColor(component, "startColor");
                UnityEngine.Color end = ReadColor(component, "endColor");
                item.Append(",\"startColor\":\"").Append(Hex(start)).Append('"');
                item.Append(",\"endColor\":\"").Append(Hex(end)).Append('"');
                item.Append(",\"startOpacity\":").Append(Percent(Mathf.Clamp01(start.a)));
                item.Append(",\"endOpacity\":").Append(Percent(Mathf.Clamp01(end.a)));
                object rawFg = AccessTools.Field(component.GetType(), "FG")?.GetValue(component);
                bool fg = rawFg is bool f && f;
                item.Append(",\"plane\":\"").Append(fg ? "Foreground" : "Background").Append('"');
                AppendDuration(component, item, bpm);
            });

            // ffxCameraPlus → MoveCamera（v2.50.41 第二批）：position / rotation / zoom / relativeTo / duration / ease。
            // ffxMoveFloorPlus → MoveTrack（v2.50.42 第三批）：positionOffset / rotationOffset / scale / opacity。
            // 两者都要位置换算的 tileSize；拿不到就不映射（写错单位比不映射更糟）。
            StubCamera stub = ReadStubCameraSettings();
            float tileSize = ReadTileSize(logger);
            if (tileSize > 0f)
            {
                AddType("ffxMoveFloorPlus", "MoveTrack", (Component component, StringBuilder item) =>
                {
                    AppendTileRange(component, item);
                    AppendGapLength(component, item);
                    Vector2 pos = ReadVector2(component, "targetPos");
                    if (ReadBool(component, "positionUsed", true) && !float.IsNaN(pos.x) && !float.IsNaN(pos.y))
                    {
                        item.Append(",\"positionOffset\":[")
                            .Append(Num(pos.x / tileSize)).Append(',')
                            .Append(Num(pos.y / tileSize)).Append(']');
                    }
                    if (ReadBool(component, "rotationUsed", true))
                    {
                        item.Append(",\"rotationOffset\":").Append(Num(ReadFloat(component, "targetRot")));
                    }
                    Vector2 scale = ReadVector2(component, "targetScaleV2");
                    if (ReadBool(component, "scaleUsed", true) && !float.IsNaN(scale.x) && !float.IsNaN(scale.y))
                    {
                        item.Append(",\"scale\":[").Append(Num(scale.x * 100f)).Append(',').Append(Num(scale.y * 100f)).Append(']');
                    }
                    if (ReadBool(component, "opacityUsed", true))
                    {
                        item.Append(",\"opacity\":").Append(Percent(Mathf.Clamp01(ReadFloat(component, "targetOpacity"))));
                    }
                    AppendDuration(component, item, bpm);
                });

                // ffxMoveDecorationsPlus → MoveDecorations（v2.50.46 第四批：装饰的出现/消失/移动演出）。
                // Decode 反编译（_ffxmovedeco_25045.cs 431-484）：positionOffset×tileSize→targetPos、
                // scale/100→targetScaleV2、opacity/100→targetOpacity、rotationOffset→targetRot（度，相对装饰原始朝向）、
                // visible=GetBool、tag 按空格拆成 targetTags（装饰必须带作者标签才能被定位 —— SceneResourceExporter 已导出）。
                AddType("ffxMoveDecorationsPlus", "MoveDecorations", (Component component, StringBuilder item) =>
                {
                    object rawTags = AccessTools.Field(component.GetType(), "targetTags")?.GetValue(component);
                    var tagText = new StringBuilder();
                    if (rawTags is System.Collections.IEnumerable tags)
                    {
                        foreach (object tag in tags)
                        {
                            string one = tag as string;
                            if (string.IsNullOrWhiteSpace(one))
                                continue;
                            if (tagText.Length > 0)
                            {
                                tagText.Append(' ');
                            }
                            tagText.Append(one.Replace("\\", "\\\\").Replace("\"", "'"));
                        }
                    }
                    if (tagText.Length > 0)
                    {
                        item.Append(",\"tag\":\"").Append(tagText).Append('"');
                    }
                    if (ReadBool(component, "positionUsed", true))
                    {
                        Vector2 pos = ReadVector2(component, "targetPos");
                        if (!float.IsNaN(pos.x) && !float.IsNaN(pos.y))
                        {
                            item.Append(",\"positionOffset\":[")
                                .Append(Num(pos.x / tileSize)).Append(',')
                                .Append(Num(pos.y / tileSize)).Append(']');
                        }
                    }
                    if (ReadBool(component, "rotationUsed", true))
                    {
                        item.Append(",\"rotationOffset\":").Append(Num(ReadFloat(component, "targetRot")));
                    }
                    if (ReadBool(component, "scaleUsed", true))
                    {
                        Vector2 scale = ReadVector2(component, "targetScaleV2");
                        if (!float.IsNaN(scale.x) && !float.IsNaN(scale.y))
                        {
                            item.Append(",\"scale\":[").Append(Num(scale.x * 100f)).Append(',').Append(Num(scale.y * 100f)).Append(']');
                        }
                    }
                    if (ReadBool(component, "opacityUsed", true))
                    {
                        item.Append(",\"opacity\":").Append(Percent(Mathf.Clamp01(ReadFloat(component, "targetOpacity"))));
                    }
                    if (ReadBool(component, "visibleUsed", false))
                    {
                        item.Append(",\"visible\":").Append(ReadBool(component, "visible", true) ? "true" : "false");
                    }
                    if (ReadBool(component, "colorUsed", true))
                    {
                        item.Append(",\"color\":\"").Append(HexWithAlpha(ReadColor(component, "targetColor"))).Append('"');
                    }
                    AppendDuration(component, item, bpm);
                });

                // 防假事件：ApplyEventsToFloors 会无条件在 floors[0] 上加一个「基线相机组件」
                //（值全部来自 LevelData 的 cameraSettings，duration=0 / Linear）。场景型谱面若走了这条路径，
                // floor 0 上就会出现这个非作者放置的组件 —— 与 stub 设置完全一致时跳过。
                AddType("ffxCameraPlus", "MoveCamera", (Component component, StringBuilder item) =>
                {
                    Vector2 targetPos = ReadVector2(component, "targetPos");
                    bool positionUsed = ReadBool(component, "positionUsed", true);
                    float rotation = ReadFloat(component, "targetRot");
                    bool rotationUsed = ReadBool(component, "rotationUsed", true);
                    float zoom = ReadFloat(component, "targetZoom");
                    bool zoomUsed = ReadBool(component, "zoomUsed", true);
                    bool movementTypeUsed = ReadBool(component, "movementTypeUsed", true);
                    if (positionUsed && !float.IsNaN(targetPos.x) && !float.IsNaN(targetPos.y))
                    {
                        item.Append(",\"position\":[")
                            .Append(Num(targetPos.x / tileSize)).Append(',')
                            .Append(Num(targetPos.y / tileSize)).Append(']');
                    }
                    if (rotationUsed)
                    {
                        item.Append(",\"rotation\":").Append(Num(rotation));
                    }
                    if (zoomUsed)
                    {
                        item.Append(",\"zoom\":").Append(Num(zoom * 100f));
                    }
                    if (movementTypeUsed)
                    {
                        item.Append(",\"relativeTo\":\"").Append(EnumName(
                            AccessTools.Field(component.GetType(), "movementType")?.GetValue(component), "Tile")).Append('"');
                    }
                    AppendDuration(component, item, bpm);
                }, (Component component, int floorIndex) =>
                    floorIndex == 0 && stub != null && MatchesStub(component, stub));
            }

            // ---- v2.50.55：移动装饰识别（场景专有组件 → 官方 MoveDecorations）----
            // ffxSpriteMove / ffxSpriteScale / ffxFadeInPlus（XT-X 实测 2/1/25 个）是关卡工具直接放进
            // 场景的装饰演出组件：ApplyEvent 的「事件类型 → 组件」映射表里没有任何 JSON 事件生成它们，
            // 也就没法「还原成自己的事件类型」，只能映射到语义最接近的官方 MoveDecorations。两套口径对接：
            //   ① 组件用 GameObject 直接引用目标，事件用 tag 定位 —— 靠 SceneResourceExporter 的导出快照
            //     接上（renderer 的 manifest 行号 = EditorDecorationWriter 分配的 devmode-auto-NNN；
            //     有作者标签的装饰优先用作者标签，标签本身就是成组键）。
            //   ② 组件的位移/缩放是「绝对终点」（DOLocalMove / DOScale），事件的 positionOffset 是
            //     「相对装饰初始位置的增量」（ffxMoveDecorationsPlus.StartEffect: startPos + targetPos）、
            //     scale/opacity 是「相对 AddDecoration 初始值」的目标 —— 换算时都要减去/除以当前值。
            // ffxSpriteRotate 故意不映射：rotateMode 是 NonSerialized（运行时才被赋值），旋转模式信息
            // 在场景数据里就丢了，瞎猜会写出错误演出 —— 让它留在未映射直方图里可见。
            int spriteDecorHits = 0;
            int spriteDecorSkipped = 0;
            // v2.50.61：跳过原因直方图（诊断「为什么没还原」）
            var spriteSkipReasons = new Dictionary<string, int>();
            bool SkipSpriteDecor(Component component, string fieldName)
            {
                if (TryResolveTargetTagsDetailed(ReadGameObject(component, fieldName), out _, out string reason))
                {
                    return false;
                }
                spriteDecorSkipped++;
                spriteSkipReasons[reason] = (spriteSkipReasons.TryGetValue(reason, out int c) ? c : 0) + 1;
                return true;
            }
            AddType("ffxSpriteMove", "MoveDecorations", (Component component, StringBuilder item) =>
            {
                GameObject target = ReadGameObject(component, "targetSprite");
                if (!TryResolveTargetTags(target, out List<string> tags))
                {
                    throw new InvalidOperationException("目标树里没有可定位的装饰 SpriteRenderer");
                }
                WriteTagList(item, tags);
                // ffxSpriteMove.StartEffect: DOLocalMove(targetLocalPosition, durationBeats × crotchet)。
                // 终点是局部坐标（相对其父对象），位移要在世界系里算（TransformPoint 自动处理父链
                // 缩放/旋转 —— XT-X 场景整体被放大），再按 manifest 归一化的每格世界单位折成格。
                Vector2 localEnd = ReadVector2(component, "targetLocalPosition");
                Transform targetTransform = target.transform;
                Vector3 localEnd3 = new Vector3(localEnd.x, localEnd.y, targetTransform.localPosition.z);
                Transform parent = targetTransform.parent;
                Vector3 worldEnd = parent != null ? parent.TransformPoint(localEnd3) : localEnd3;
                float units = Mathf.Max(0.0001f, SceneResourceExporter.LastWorldUnitsPerTile);
                float dx = (worldEnd.x - targetTransform.position.x) / units;
                float dy = (worldEnd.y - targetTransform.position.y) / units;
                if (Mathf.Abs(dx) > 0.0005f || Mathf.Abs(dy) > 0.0005f)
                {
                    item.Append(",\"positionOffset\":[").Append(Num(dx)).Append(',').Append(Num(dy)).Append(']');
                }
                float offsetBeats = ReadFloat(component, "offsetBeats");
                if (Mathf.Abs(offsetBeats) > 0.0005f)
                {
                    // StartEffect 里 DOVirtual.DelayedCall(crotchet × offsetBeats, ...) = 过格后再等
                    // offsetBeats 拍才动；JSON 侧对应 angleOffset（度，180° = 1 拍，ffxPlusBase.SetStartTime）。
                    item.Append(",\"angleOffset\":").Append(Num(offsetBeats * 180f));
                }
                item.Append(",\"duration\":").Append(Num(Mathf.Max(0f, ReadFloat(component, "durationBeats"))));
                AppendEase(component, item);
                spriteDecorHits++;
            }, (Component component, int floorIndex) => SkipSpriteDecor(component, "targetSprite"));
            AddType("ffxSpriteScale", "MoveDecorations", (Component component, StringBuilder item) =>
            {
                GameObject target = ReadGameObject(component, "spriteObject");
                if (!TryResolveTargetTags(target, out List<string> tags))
                {
                    throw new InvalidOperationException("目标树里没有可定位的装饰 SpriteRenderer");
                }
                WriteTagList(item, tags);
                // StartEffectStatic: spriteObject.transform.DOScale(scale, time) —— scale 是绝对局部缩放。
                // MoveDecorations 的 scale 是相对 AddDecoration 初始 scale 的百分比，初始 lossyScale
                // 就是分母（父链缩放对两者同倍放大，比值不受影响）。
                Vector3 scale = ReadVector3(component, "scale");
                Vector3 lossy = target.transform.lossyScale;
                float sx = Mathf.Abs(lossy.x) < 1e-5f ? 100f : scale.x / lossy.x * 100f;
                float sy = Mathf.Abs(lossy.y) < 1e-5f ? 100f : scale.y / lossy.y * 100f;
                item.Append(",\"scale\":[").Append(Num(sx)).Append(',').Append(Num(sy)).Append(']');
                item.Append(",\"duration\":").Append(Num(BeatsFromSeconds(ReadFloat(component, "time"), component, bpm)));
                AppendEase(component, item);
                spriteDecorHits++;
            }, (Component component, int floorIndex) => SkipSpriteDecor(component, "spriteObject"));
            AddType("ffxFadeInPlus", "MoveDecorations", (Component component, StringBuilder item) =>
            {
                GameObject target = ReadGameObject(component, "objFade");
                if (!TryResolveTargetTags(target, out List<string> tags))
                {
                    throw new InvalidOperationException("目标树里没有可定位的装饰 SpriteRenderer（可能是 UI）");
                }
                WriteTagList(item, tags);
                // StartEffect: ffxFadeIn.StartEffectStatic(objFade, duration != 0 ? duration : time, value)
                // → DOFade tween 到**绝对 alpha**；value > 0 时组件还会先 SetActive(true) —— 提取副本里
                // 用 visible:true 还原这一步（隐藏中的装饰 AddDecoration 会写成 visible=false，仅改
                // opacity 不会让它显示；forceHide 只由编辑器「隐藏所有装饰」开关设置，不拦这条路）。
                float value = ReadFloat(component, "value");
                item.Append(",\"opacity\":").Append(Num(Mathf.Clamp01(value) * 100f));
                if (value > 0.001f)
                {
                    item.Append(",\"visible\":true");
                }
                float seconds = ReadFloat(component, "duration");
                if (seconds <= 0f)
                {
                    seconds = ReadFloat(component, "time");
                }
                item.Append(",\"duration\":").Append(Num(BeatsFromSeconds(seconds, component, bpm)));
                AppendEase(component, item);
                spriteDecorHits++;
            }, (Component component, int floorIndex) => SkipSpriteDecor(component, "objFade"));

            // ---- v2.50.93 第六批：场景手挂演出 → 最接近的官方事件 ----
            // 与前面五批的本质差别：这一批类在**整个程序集里没有任何代码实例化它们**（grep 类名只命中
            // 定义本身），说明它们不是任何 JSON 事件生成的，而是作者用 Unity 编辑器直接摆在方块上的
            // 老式脚本 —— 没有 Decode 可以反向抄，只能按各自 StartEffect 的实际行为挑语义最近的
            // 官方事件 + 官方字段（都写成官方键，保证编辑器/游戏能正常 Decode；不用自定义键）。
            // 统一 ease=Linear：这些脚本用的是 DOTween 默认缓动或瞬时赋值，没有可读的 ease 字段。
            //   ffxFlash          → Flash           color / secondaryColor / timeInCrotchets / flashstyle
            //   ffxJerkCam        → MoveCamera      size（正交尺寸）→ zoom%；对准球 → relativeTo=Player
            //   ffxCamRestore     → MoveCamera      zoom 100 / rotation 0 / position [0,0] / Player（恢复）
            //   ffxHueSpriteTween → MoveDecorations color + time（秒→拍）
            //   ffxFadeIn         → MoveDecorations opacity=value（+ visible）
            //   ffxSpriteRotate   → MoveDecorations rotationOffset=angleDegrees.z（time<0 时按拍）
            // 明确不映射（官方事件没有对应字段，硬写就是假演出）：
            //   ffxSpeed    → controller.d_speed，只推进背景滚动/纹理动画的时间，**不是轨道速度**
            //                （当成 SetSpeed 写会把谱面时长算错 —— v2.50.92 之前踩过这个坑）；
            //   ffxPulseMag → cam.pulsemagnitude，每拍命中时的相机脉冲幅度，MoveCamera 没有这个字段。
            float camNormalSize = ReadCameraNormalSize();
            AddType("ffxFlash", "Flash", (Component component, StringBuilder item) =>
            {
                Type type = component.GetType();
                string style = EnumName(AccessTools.Field(type, "flashstyle")?.GetValue(component), "Flash");
                UnityEngine.Color color = ReadColor(component, "color");
                UnityEngine.Color secondary = ReadColor(component, "secondaryColor");
                float beats = ReadFloat(component, "timeInCrotchets");
                // ffxFlash.StartEffect 的五个分支：Flash 全屏闪一次（本文 color → 透明）、
                // Reverse 反过来（透明 → color）、StayBlack 定格黑屏、Kill 立刻清掉当前闪光、
                // FlashEx 从 color 过渡到 secondaryColor。Flash 事件只有「起止颜色+不透明度+时长」，
                // 所以 Kill 用「0 不透明度 + 0 时长」等价表达（= 把画面清空）。
                if (string.Equals(style, "StayBlack", StringComparison.Ordinal))
                {
                    item.Append(",\"startColor\":\"000000\",\"endColor\":\"000000\",\"startOpacity\":100,\"endOpacity\":100");
                    beats = 0f;
                }
                else if (string.Equals(style, "Kill", StringComparison.Ordinal))
                {
                    item.Append(",\"startColor\":\"000000\",\"endColor\":\"000000\",\"startOpacity\":0,\"endOpacity\":0");
                    beats = 0f;
                }
                else if (string.Equals(style, "Reverse", StringComparison.Ordinal))
                {
                    item.Append(",\"startColor\":\"").Append(Hex(UnityEngine.Color.clear)).Append('"');
                    item.Append(",\"endColor\":\"").Append(Hex(color)).Append('"');
                    item.Append(",\"startOpacity\":0,\"endOpacity\":").Append(Percent(Mathf.Clamp01(color.a)));
                }
                else if (string.Equals(style, "FlashEx", StringComparison.Ordinal))
                {
                    item.Append(",\"startColor\":\"").Append(Hex(color)).Append('"');
                    item.Append(",\"endColor\":\"").Append(Hex(secondary)).Append('"');
                    item.Append(",\"startOpacity\":").Append(Percent(Mathf.Clamp01(color.a)));
                    item.Append(",\"endOpacity\":").Append(Percent(Mathf.Clamp01(secondary.a)));
                }
                else
                {
                    item.Append(",\"startColor\":\"").Append(Hex(color)).Append('"');
                    item.Append(",\"endColor\":\"").Append(Hex(UnityEngine.Color.clear)).Append('"');
                    item.Append(",\"startOpacity\":").Append(Percent(Mathf.Clamp01(color.a)));
                    item.Append(",\"endOpacity\":0");
                }
                item.Append(",\"plane\":\"Background\"");
                item.Append(",\"duration\":").Append(Num(Mathf.Max(0f, beats))).Append(",\"ease\":\"Linear\"");
            });

            // ffxJerkCam.StartEffect：setCamSizeInstant(size) → setCamSizeLerp(size, size-0.3, 1)，
            // 然后 ViewObjectInstant(planet) 把镜头瞬间对准球。size 是**正交尺寸**（世界单位），
            // 而 MoveCamera 的 zoom 是倍率百分比（camobj.orthographicSize = camsizenormal × zoomSize，
            // 25778/26086 行）⇒ zoom = size / camsizenormal × 100。
            AddType("ffxJerkCam", "MoveCamera", (Component component, StringBuilder item) =>
            {
                float size = ReadFloat(component, "size");
                float zoom = size > 0.01f && camNormalSize > 0.01f ? size / camNormalSize * 100f : 100f;
                item.Append(",\"position\":[0,0]");
                item.Append(",\"relativeTo\":\"Player\"");
                item.Append(",\"zoom\":").Append(Num(zoom));
                // shouldSkewAngle → SetRotAngleLerp(2.5, 5, 1)：只写终点 5°，缓动差异忽略。
                if (ReadBool(component, "shouldSkewAngle", false))
                {
                    item.Append(",\"rotation\":5");
                }
                item.Append(",\"duration\":0,\"ease\":\"Linear\"");
            });

            // ffxCamRestore.StartEffect：把相机恢复成跟随球 + 默认尺寸/角度（torot=fromrot=0，
            // 关掉灰度和模糊）。官方事件里对应的就是「回到默认」= zoom 100 / rotation 0 / Player。
            AddType("ffxCamRestore", "MoveCamera", (Component component, StringBuilder item) =>
            {
                item.Append(",\"position\":[0,0]");
                item.Append(",\"relativeTo\":\"Player\"");
                item.Append(",\"zoom\":100");
                item.Append(",\"rotation\":0");
                item.Append(",\"duration\":0,\"ease\":\"Linear\"");
            });

            // 三个「改某个装饰」的手挂脚本：目标用 GameObject 直接引用，事件用 tag 定位 ——
            // 走 v2.50.55 已经建好的 manifest/tag 接续（TryResolveTargetTags），定位不到就记跳过原因。
            AddType("ffxHueSpriteTween", "MoveDecorations", (Component component, StringBuilder item) =>
            {
                GameObject target = ReadGameObject(component, "spriteObject");
                if (!TryResolveTargetTags(target, out List<string> tags))
                {
                    throw new InvalidOperationException("目标树里没有可定位的装饰 SpriteRenderer");
                }
                WriteTagList(item, tags);
                item.Append(",\"color\":\"").Append(HexWithAlpha(ReadColor(component, "color"))).Append('"');
                item.Append(",\"duration\":").Append(Num(BeatsFromSeconds(ReadFloat(component, "time"), component, bpm)));
                item.Append(",\"ease\":\"Linear\"");
                spriteDecorHits++;
            }, (Component component, int floorIndex) => SkipSpriteDecor(component, "spriteObject"));
            AddType("ffxFadeIn", "MoveDecorations", (Component component, StringBuilder item) =>
            {
                GameObject target = ReadGameObject(component, "objFade");
                if (!TryResolveTargetTags(target, out List<string> tags))
                {
                    throw new InvalidOperationException("目标树里没有可定位的装饰 SpriteRenderer（可能是 UI）");
                }
                WriteTagList(item, tags);
                float value = ReadFloat(component, "value");
                item.Append(",\"opacity\":").Append(Num(Mathf.Clamp01(value) * 100f));
                if (value > 0.001f)
                {
                    item.Append(",\"visible\":true");
                }
                item.Append(",\"duration\":").Append(Num(BeatsFromSeconds(ReadFloat(component, "time"), component, bpm)));
                item.Append(",\"ease\":\"Linear\"");
                spriteDecorHits++;
            }, (Component component, int floorIndex) => SkipSpriteDecor(component, "objFade"));
            AddType("ffxSpriteRotate", "MoveDecorations", (Component component, StringBuilder item) =>
            {
                GameObject target = ReadGameObject(component, "spriteObject");
                if (!TryResolveTargetTags(target, out List<string> tags))
                {
                    throw new InvalidOperationException("目标树里没有可定位的装饰 SpriteRenderer");
                }
                WriteTagList(item, tags);
                // StartEffect：time < 0 表示「按拍」——源码 `time *= -60 / (bpm × floor.speed) / pitch`，
                // 即负数取绝对值当拍数；time > 0 才是秒。rotateMode 是 NonSerialized（场景里没存），
                // 只能用 Linear 兜底 —— 角度和时长是准的，差的只是缓动曲线。
                Vector3 angle = ReadVector3(component, "angleDegrees");
                item.Append(",\"rotationOffset\":").Append(Num(angle.z));
                float time = ReadFloat(component, "time");
                item.Append(",\"duration\":").Append(Num(time < 0f ? -time : BeatsFromSeconds(time, component, bpm)));
                item.Append(",\"ease\":\"Linear\"");
                spriteDecorHits++;
            }, (Component component, int floorIndex) => SkipSpriteDecor(component, "spriteObject"));

            AddType("ffxShakeScreenPlus", "ShakeScreen", (Component component, StringBuilder item) =>
            {
                item.Append(",\"intensity\":").Append(Percent(Mathf.Clamp01(ReadFloat(component, "intensity"))));
                item.Append(",\"strength\":").Append(Percent(Mathf.Clamp01(ReadFloat(component, "strength"))));
                item.Append(",\"fadeOut\":").Append(ReadBool(component, "fadeOut", false) ? "true" : "false");
                AppendDuration(component, item, bpm);
            });

            AddType("ffxRecolorFloorPlus", "RecolorTrack", (Component component, StringBuilder item) =>
            {
                AppendTileRange(component, item);
                AppendGapLength(component, item);
                Type type = component.GetType();
                if (ReadBool(type, "usedColor1", component, true))
                {
                    item.Append(",\"trackColor\":\"").Append(HexWithAlpha(ReadColor(component, "color1"))).Append('"');
                }
                if (ReadBool(type, "usedColor2", component, true))
                {
                    item.Append(",\"secondaryTrackColor\":\"").Append(HexWithAlpha(ReadColor(component, "color2"))).Append('"');
                }
                if (ReadBool(type, "usedColorAnimDuration", component, true))
                {
                    item.Append(",\"trackColorAnimDuration\":").Append(Num(ReadFloat(type, component, "colorAnimDuration")));
                }
                if (ReadBool(type, "usedColorType", component, true))
                {
                    item.Append(",\"trackColorType\":\"").Append(EnumName(
                        AccessTools.Field(type, "colorType")?.GetValue(component), "Single")).Append('"');
                }
                if (ReadBool(type, "usedPulseType", component, true))
                {
                    item.Append(",\"trackColorPulse\":\"").Append(EnumName(
                        AccessTools.Field(type, "pulseType")?.GetValue(component), "None")).Append('"');
                }
                if (ReadBool(type, "usedPulseLength", component, true))
                {
                    object rawPulse = AccessTools.Field(type, "pulseLength")?.GetValue(component);
                    item.Append(",\"trackPulseLength\":").Append(rawPulse == null ? 10 : Convert.ToInt32(rawPulse, CultureInfo.InvariantCulture));
                }
                if (ReadBool(type, "usedStyle", component, true))
                {
                    item.Append(",\"trackStyle\":\"").Append(EnumName(
                        AccessTools.Field(type, "style")?.GetValue(component), "Standard")).Append('"');
                }
                if (ReadBool(type, "usedTrackTexture", component, true))
                {
                    string texture = Convert.ToString(AccessTools.Field(type, "trackTexture")?.GetValue(component), CultureInfo.InvariantCulture);
                    if (!string.IsNullOrEmpty(texture))
                    {
                        item.Append(",\"trackTexture\":\"").Append(texture.Replace("\\", "\\\\").Replace("\"", "'")).Append('"');
                    }
                }
                if (ReadBool(type, "usedTrackTextureScale", component, true))
                {
                    item.Append(",\"trackTextureScale\":").Append(Num(ReadFloat(type, component, "trackTextureScale")));
                }
                if (ReadBool(type, "usedGlowMult", component, true))
                {
                    item.Append(",\"trackGlowIntensity\":").Append(Num(Mathf.Clamp(ReadFloat(type, component, "glowMult"), 0f, 100f) * 100f));
                }
                AppendDuration(component, item, bpm);
            });

            // ---- v2.50.47 第四批（DLC 事件全集）：每个映射都严格镜像该组件 Decode 的读键与换算 ----
            // ffxCustomBackgroundPlus.Decode 只读 color（其余字段是场景序列化值，JSON 事件里不参与运行时）。
            AddType("ffxCustomBackgroundPlus", "CustomBackground", (Component component, StringBuilder item) =>
            {
                item.Append(",\"color\":\"").Append(Hex(ReadColor(component, "color"))).Append('"');
            });
            AddType("ffxScreenTilePlus", "ScreenTile", (Component component, StringBuilder item) =>
            {
                item.Append(",\"tile\":[").Append(Num(ReadFloat(component, "tileX")))
                    .Append(',').Append(Num(ReadFloat(component, "tileY"))).Append(']');
                AppendDuration(component, item, bpm);
            });
            AddType("ffxScreenScrollPlus", "ScreenScroll", (Component component, StringBuilder item) =>
            {
                item.Append(",\"scroll\":[").Append(Num(ReadFloat(component, "scrollX") * 100f))
                    .Append(',').Append(Num(ReadFloat(component, "scrollY") * 100f)).Append(']');
            });
            AddType("ffxKillPlayer", "KillPlayer", (Component component, StringBuilder item) =>
            {
                bool instant = ReadBool(component, "instant", false);
                item.Append(",\"playAnimation\":").Append(instant ? "false" : "true");
                string failMessage = AccessTools.Field(component.GetType(), "failMessage")?.GetValue(component) as string;
                if (!string.IsNullOrEmpty(failMessage))
                {
                    item.Append(",\"failMessage\":\"").Append(EscapeJson(failMessage)).Append('"');
                }
            });
            AddType("ffxScalePlanetsPlus", "ScalePlanets", (Component component, StringBuilder item) =>
            {
                item.Append(",\"targetPlanet\":\"").Append(EnumName(
                    AccessTools.Field(component.GetType(), "targetPlanet")?.GetValue(component), "All")).Append('"');
                item.Append(",\"scale\":").Append(Num(Mathf.Clamp(ReadFloat(component, "targetScale"), 0.01f, 100f) * 100f));
                AppendDuration(component, item, bpm);
            });
            AddType("ffxPlaySound", "PlaySound", (Component component, StringBuilder item) =>
            {
                // Decode: text = GetString("hitsound")；是枚举名→hitSound，否则 soundKey = text + "*external"
                string hitSound = EnumName(AccessTools.Field(component.GetType(), "hitSound")?.GetValue(component), null);
                string soundKey = AccessTools.Field(component.GetType(), "soundKey")?.GetValue(component) as string;
                if (!string.IsNullOrEmpty(hitSound))
                {
                    item.Append(",\"hitsound\":\"").Append(hitSound).Append('"');
                }
                else if (!string.IsNullOrEmpty(soundKey))
                {
                    item.Append(",\"hitsound\":\"").Append(EscapeJson(soundKey.Replace("*external", ""))).Append('"');
                }
                item.Append(",\"offset\":").Append(((int)Math.Round(ReadDouble(component, "offset") * 1000.0)).ToString(CultureInfo.InvariantCulture));
                item.Append(",\"playDuration\":").Append(((int)Math.Round(ReadDouble(component, "playDuration") * 1000.0)).ToString(CultureInfo.InvariantCulture));
                item.Append(",\"pitch\":").Append(((int)Math.Round(ReadFloat(component, "pitch") * 100f)).ToString(CultureInfo.InvariantCulture));
                item.Append(",\"hitsoundVolume\":").Append(((int)Math.Round(ReadFloat(component, "volume") * 100f)).ToString(CultureInfo.InvariantCulture));
            });
            AddType("ffxSetHoldsound", "SetHoldSound", (Component component, StringBuilder item) =>
            {
                Type type = component.GetType();
                item.Append(",\"holdStartSound\":\"").Append(EnumName(AccessTools.Field(type, "holdStartSound")?.GetValue(component), "Pause")).Append('"');
                item.Append(",\"holdLoopSound\":\"").Append(EnumName(AccessTools.Field(type, "holdLoopSound")?.GetValue(component), "None")).Append('"');
                item.Append(",\"holdEndSound\":\"").Append(EnumName(AccessTools.Field(type, "holdEndSound")?.GetValue(component), "Pause")).Append('"');
                item.Append(",\"holdMidSound\":\"").Append(EnumName(AccessTools.Field(type, "holdMidSound")?.GetValue(component), "None")).Append('"');
                item.Append(",\"holdMidSoundType\":\"").Append(EnumName(AccessTools.Field(type, "holdMidSoundType")?.GetValue(component), "Single")).Append('"');
                item.Append(",\"holdMidSoundTimingRelativeTo\":\"").Append(EnumName(AccessTools.Field(type, "holdMidSoundTiming")?.GetValue(component), "HoldStart")).Append('"');
                float delaySeconds = ReadFloat(type, component, "holdMidSoundDelay");
                float speed = ReadFloorSpeed(component);
                item.Append(",\"holdMidSoundDelay\":").Append(Num(delaySeconds * Mathf.Max(bpm, 1f) * Mathf.Max(speed, 0.0001f) / 60f));
                item.Append(",\"holdSoundVolume\":").Append(((int)Math.Round(ReadFloat(type, component, "volume") * 100f)).ToString(CultureInfo.InvariantCulture));
            });
            AddType("ffxSetTextPlus", "SetText", (Component component, StringBuilder item) =>
            {
                string text = AccessTools.Field(component.GetType(), "targetString")?.GetValue(component) as string;
                item.Append(",\"decText\":\"").Append(EscapeJson(text ?? "")).Append('"');
                item.Append(",\"tag\":\"").Append(EscapeJson(JoinTags(AccessTools.Field(component.GetType(), "targetTags")?.GetValue(component)))).Append('"');
            });
            AddType("ffxSetDefaultText", "SetDefaultText", (Component component, StringBuilder item) =>
            {
                Type type = component.GetType();
                AppendDuration(component, item, bpm);
                if (ReadBool(type, "defaultTextColorUsed", component, false))
                {
                    item.Append(",\"defaultTextColor\":\"").Append(Hex(ReadColor(component, "defaultTextColor"))).Append('"');
                }
                if (ReadBool(type, "defaultTextShadowColorUsed", component, false))
                {
                    item.Append(",\"defaultTextShadowColor\":\"").Append(Hex(ReadColor(component, "defaultTextShadowColor"))).Append('"');
                }
                if (ReadBool(type, "levelTitlePositionUsed", component, false))
                {
                    Vector2 pos = ReadVector2(component, "levelTitlePosition");
                    item.Append(",\"levelTitlePosition\":[").Append(Num(pos.x)).Append(',').Append(Num(pos.y)).Append(']');
                }
                if (ReadBool(type, "levelTitleTextUsed", component, false))
                {
                    item.Append(",\"levelTitleText\":\"").Append(EscapeJson(AccessTools.Field(type, "levelTitleText")?.GetValue(component) as string ?? "")).Append('"');
                }
                if (ReadBool(type, "congratsTextUsed", component, false))
                {
                    item.Append(",\"congratsText\":\"").Append(EscapeJson(AccessTools.Field(type, "congratsText")?.GetValue(component) as string ?? "")).Append('"');
                }
                if (ReadBool(type, "perfectTextUsed", component, false))
                {
                    item.Append(",\"perfectText\":\"").Append(EscapeJson(AccessTools.Field(type, "perfectText")?.GetValue(component) as string ?? "")).Append('"');
                }
            });
            AddType("ffxCallMethod", "CallMethod", (Component component, StringBuilder item) =>
            {
                string method = AccessTools.Field(component.GetType(), "methodName")?.GetValue(component) as string;
                if (!string.IsNullOrEmpty(method))
                {
                    item.Append(",\"method\":\"").Append(EscapeJson(method)).Append('"');
                }
            });
            AddType("ffxAddComponent", "AddComponent", (Component component, StringBuilder item) =>
            {
                string name = AccessTools.Field(component.GetType(), "componentName")?.GetValue(component) as string;
                string props = AccessTools.Field(component.GetType(), "properties")?.GetValue(component) as string;
                if (!string.IsNullOrEmpty(name))
                {
                    item.Append(",\"component\":\"").Append(EscapeJson(name)).Append('"');
                }
                item.Append(",\"properties\":\"").Append(EscapeJson(props ?? "")).Append('"');
                AppendDuration(component, item, bpm);
            });
            AddType("ffxSetObjectPlus", "SetObject", (Component component, StringBuilder item) =>
            {
                Type type = component.GetType();
                AppendDuration(component, item, bpm);
                item.Append(",\"tag\":\"").Append(EscapeJson(JoinTags(AccessTools.Field(type, "targetTags")?.GetValue(component)))).Append('"');
                if (ReadBool(type, "planetColorUsed", component, true))
                {
                    item.Append(",\"planetColor\":\"").Append(Hex(ReadColor(component, "planetColor"))).Append('"');
                }
                if (ReadBool(type, "planetTailColorUsed", component, true))
                {
                    item.Append(",\"planetTailColor\":\"").Append(Hex(ReadColor(component, "planetTailColor"))).Append('"');
                }
                if (ReadBool(type, "trackAngleUsed", component, true))
                {
                    item.Append(",\"trackAngle\":").Append(Num(ReadFloat(type, component, "trackAngle")));
                }
                if (ReadBool(type, "trackColorTypeUsed", component, true))
                {
                    item.Append(",\"trackColorType\":\"").Append(EnumName(AccessTools.Field(type, "trackColorType")?.GetValue(component), "Single")).Append('"');
                }
                if (ReadBool(type, "trackColorUsed", component, true))
                {
                    item.Append(",\"trackColor\":\"").Append(Hex(ReadColor(component, "trackColor"))).Append('"');
                }
                if (ReadBool(type, "secondaryTrackColorUsed", component, true))
                {
                    item.Append(",\"secondaryTrackColor\":\"").Append(Hex(ReadColor(component, "secondaryTrackColor"))).Append('"');
                }
                if (ReadBool(type, "trackColorAnimDurationUsed", component, true))
                {
                    item.Append(",\"trackColorAnimDuration\":").Append(Num(ReadFloat(type, component, "trackColorAnimDuration")));
                }
                if (ReadBool(type, "trackOpacityUsed", component, true))
                {
                    item.Append(",\"trackOpacity\":").Append(Num(Mathf.Clamp01(ReadFloat(type, component, "trackOpacity")) * 100f));
                }
                if (ReadBool(type, "trackStyleUsed", component, true))
                {
                    item.Append(",\"trackStyle\":\"").Append(EnumName(AccessTools.Field(type, "trackStyle")?.GetValue(component), "Standard")).Append('"');
                }
                if (ReadBool(type, "trackIconUsed", component, true))
                {
                    item.Append(",\"trackIcon\":\"").Append(EnumName(AccessTools.Field(type, "trackIcon")?.GetValue(component), "None")).Append('"');
                }
                if (ReadBool(type, "trackIconAngleUsed", component, true))
                {
                    item.Append(",\"trackIconAngle\":").Append(Num(ReadFloat(type, component, "trackIconAngle")));
                }
                if (ReadBool(type, "trackIconFlippedUsed", component, true))
                {
                    item.Append(",\"trackIconFlipped\":").Append(ReadBool(type, "trackIconFlipped", component, false) ? "true" : "false");
                }
                if (ReadBool(type, "trackRedSwirlUsed", component, true))
                {
                    item.Append(",\"trackRedSwirl\":").Append(ReadBool(type, "trackRedSwirl", component, false) ? "true" : "false");
                }
                if (ReadBool(type, "trackGraySetSpeedIconUsed", component, true))
                {
                    item.Append(",\"trackGraySetSpeedIcon\":").Append(ReadBool(type, "trackGraySetSpeedIcon", component, false) ? "true" : "false");
                }
                if (ReadBool(type, "trackGlowEnabledUsed", component, true))
                {
                    item.Append(",\"trackGlowEnabled\":").Append(ReadBool(type, "trackGlowEnabled", component, false) ? "true" : "false");
                }
                if (ReadBool(type, "trackGlowColorUsed", component, true))
                {
                    item.Append(",\"trackGlowColor\":\"").Append(Hex(ReadColor(component, "trackGlowColor"))).Append('"');
                }
                if (ReadBool(type, "trackIconOutlinesUsed", component, true))
                {
                    item.Append(",\"trackIconOutlines\":").Append(ReadBool(type, "trackIconOutlines", component, false) ? "true" : "false");
                }
            });

            // v2.50.44 诊断：扫一遍 ffxPlusBase 全部子组件，列出**没有映射**的类型的直方图 ——
            // 用来发现「用户看得见演出、我们却没有还原」的漏网组件（如旋球/旋转/偏移类）。
            // ffxChangeTrack 故意不映射：JSON 关加载时游戏会给**每一格**都挂它（GetOrAddComponent），
            // 按 AddType 逐组件还原 = 每格一条重复 ColorTrack。若诊断日志里场景真有它，再按状态机单独做。
            try
            {
                Type baseType = AccessTools.TypeByName("ffxPlusBase");
                if (baseType != null)
                {
                    var unmapped = new Dictionary<string, int>();
                    var mappedNames = FfxCoverage.MappedNames;
                    // v2.50.93：这两个**不是漏映射**，是官方事件里确实没有对应字段 —— 单独报，
                    // 别混进「未映射」让用户以为还能再捞回来：
                    //   ffxSpeed   改的是 controller.d_speed（背景滚动/纹理动画的时间推进），
                    //              不是轨道速度；写成 SetSpeed 会把整谱时长算错。
                    //   ffxPulseMag 改的是 cam.pulsemagnitude（每拍命中时的相机脉冲幅度），
                    //              MoveCamera 事件没有这个字段。
                    var noEventNames = FfxCoverage.NoEventNames;
                    var noEventCounts = new Dictionary<string, int>();
                    foreach (UnityEngine.Object found in UnityEngine.Object.FindObjectsOfType(baseType, true))
                    {
                        Component comp = found as Component;
                        if (comp == null || comp.gameObject.scene != scene || comp.GetType() == baseType)
                        {
                            continue;
                        }
                        string typeName = comp.GetType().Name;
                        if (mappedNames.Contains(typeName))
                        {
                            continue;
                        }
                        if (noEventNames.Contains(typeName))
                        {
                            noEventCounts[typeName] = (noEventCounts.TryGetValue(typeName, out int nc) ? nc : 0) + 1;
                            continue;
                        }
                        unmapped[typeName] = (unmapped.TryGetValue(typeName, out int c) ? c : 0) + 1;
                    }
                    if (unmapped.Count > 0)
                    {
                        var unParts = new List<KeyValuePair<string, int>>(unmapped);
                        unParts.Sort((a, b) => string.CompareOrdinal(a.Key, b.Key));
                        var unText = new StringBuilder();
                        foreach (KeyValuePair<string, int> pair in unParts)
                        {
                            if (unText.Length > 0)
                            {
                                unText.Append('、');
                            }
                            unText.Append(pair.Key).Append('×').Append(pair.Value.ToString(CultureInfo.InvariantCulture));
                        }
                        logger.Log("ffx 事件映射：场景中还有未映射的演出组件：" + unText);
                    }
                    else
                    {
                        logger.Log("ffx 事件映射：场景中没有未映射的 ffx 组件。");
                    }
                    if (noEventCounts.Count > 0)
                    {
                        var neParts = new List<KeyValuePair<string, int>>(noEventCounts);
                        neParts.Sort((a, b) => string.CompareOrdinal(a.Key, b.Key));
                        var neText = new StringBuilder();
                        foreach (KeyValuePair<string, int> pair in neParts)
                        {
                            if (neText.Length > 0)
                            {
                                neText.Append('、');
                            }
                            neText.Append(pair.Key).Append('×').Append(pair.Value.ToString(CultureInfo.InvariantCulture));
                        }
                        logger.Log("ffx 事件映射：以下组件官方事件里没有对应字段，未还原（不是漏扫）：" + neText
                            + "。ffxSpeed 改的是背景滚动速度（controller.d_speed），不是轨道速度；ffxPulseMag 改的是每拍相机脉冲幅度（cam.pulsemagnitude），MoveCamera 没有这个字段。");
                    }
                }
            }
            catch (Exception diagException)
            {
                logger.Log("ffx 事件映射：未映射组件统计失败：" + diagException.Message);
            }

            if (events.Count == 0)
            {
                if (spriteDecorSkipped > 0)
                {
                    logger.Log("移动装饰识别：有 " + spriteDecorSkipped + " 个 Sprite 系演出组件的目标不是可导出装饰，未还原。"
                        + SkipReasonSummary(spriteSkipReasons));
                }
                logger.Log("ffx 事件映射完成：没有发现可还原的 ffx 组件（映射 30 类：24 类事件型组件 Checkpoint / SetHitsound / SetFilter / Flash / MoveCamera / MoveTrack / RecolorTrack / ShakeScreen / MoveDecorations / CustomBackground / ScreenTile / ScreenScroll / KillPlayer / ScalePlanets / PlaySound / SetHoldSound / SetText / SetDefaultText / CallMethod / AddComponent / SetObject / SpriteMove / SpriteScale / FadeInPlus ＋ 6 类场景手挂脚本 ffxFlash / ffxJerkCam / ffxCamRestore / ffxHueSpriteTween / ffxFadeIn / ffxSpriteRotate）。");
                return levelJson;
            }

            events.Sort((left, right) => left.Key.CompareTo(right.Key));
            string joined = string.Join(",", events.ConvertAll(entry => entry.Value).ToArray());

            var parts = new List<KeyValuePair<string, int>>(counts);
            parts.Sort((a, b) => string.CompareOrdinal(a.Key, b.Key));
            var detail = new StringBuilder();
            foreach (KeyValuePair<string, int> pair in parts)
            {
                if (detail.Length > 0)
                {
                    detail.Append('、');
                }
                detail.Append(pair.Key).Append(' ').Append(pair.Value).Append(" 个");
            }
            summary = detail.ToString() + "（时长按 拍≈秒×BPM×speed/60 折算）";
            logger.Log("ffx 事件映射：" + summary + "；无方块归属跳过 " + noFloor + " 个。");
            if (spriteDecorHits > 0)
            {
                logger.Log("移动装饰识别：ffxSpriteMove / ffxSpriteScale / ffxFadeInPlus 共还原为 MoveDecorations " + spriteDecorHits + " 个（目标装饰按 manifest 行号/作者标签定位）。");
            }
            if (spriteDecorSkipped > 0)
            {
                logger.Log("移动装饰识别：有 " + spriteDecorSkipped + " 个 Sprite 系演出组件的目标不是可导出装饰，未还原。"
                    + SkipReasonSummary(spriteSkipReasons));
            }
            return LevelJsonArrayAppender.Append(levelJson, "actions", joined);

            // ---- 局部函数 ----
            void AddType(string componentTypeName, string eventTypeName, Action<Component, StringBuilder> writeExtra, Func<Component, int, bool> skip = null)
            {
                Type type = AccessTools.TypeByName(componentTypeName);
                if (type == null)
                {
                    logger.Log("ffx 事件映射：找不到类型 " + componentTypeName + "，跳过。");
                    return;
                }
                foreach (UnityEngine.Object found in UnityEngine.Object.FindObjectsOfType(type, true))
                {
                    Component component = found as Component;
                    if (component == null || component.gameObject.scene != scene)
                    {
                        continue;
                    }
                    Component floorComponent = parentMethod.Invoke(component, new object[] { floorType }) as Component;
                    if (floorComponent == null)
                    {
                        noFloor++;
                        continue;
                    }
                    int floorIndex;
                    try
                    {
                        floorIndex = Convert.ToInt32(seqIdField.GetValue(floorComponent), CultureInfo.InvariantCulture);
                    }
                    catch (Exception)
                    {
                        continue;
                    }
                    if (floorIndex < 0)
                    {
                        continue;
                    }
                    if (skip != null && skip(component, floorIndex))
                    {
                        continue;
                    }
                    var item = new StringBuilder();
                    item.Append("{\"floor\":").Append(floorIndex.ToString(CultureInfo.InvariantCulture))
                        .Append(",\"eventType\":\"").Append(eventTypeName).Append('"');
                    try
                    {
                        writeExtra(component, item);
                    }
                    catch (Exception exception)
                    {
                        logger.Log("ffx 事件映射：读取 " + componentTypeName + "（floor " + floorIndex + "）失败，跳过该组件：" + exception.Message);
                        continue;
                    }
                    item.Append('}');
                    events.Add(new KeyValuePair<int, string>(floorIndex, item.ToString()));
                    counts[eventTypeName] = (counts.TryGetValue(eventTypeName, out int existing) ? existing : 0) + 1;
                }
            }
        }

        // MoveTrack / RecolorTrack 组件上的 start/end 是「已解析的绝对格号」（IDFromTile 的结果）。
        // JSON 口径是 PropertyType.Tile = 二元数组 [格号, "RelativeTile"]（官方原文 [7,"ThisTile"] / [0,"Start"]），
        // 绝不能写成 "(N,Start)" 字符串 —— Decode 里 obj as List<object> 得 null → list[0] 直接 NRE（v2.50.42 实锤）。
        // TileRelativeTo.Start 解析结果就是绝对格号 N，可精确往返。
        private static void AppendTileRange(Component component, StringBuilder item)
        {
            Type type = component.GetType();
            object rawStart = AccessTools.Field(type, "start")?.GetValue(component);
            object rawEnd = AccessTools.Field(type, "end")?.GetValue(component);
            int start = rawStart == null ? 0 : Convert.ToInt32(rawStart, CultureInfo.InvariantCulture);
            int end = rawEnd == null ? 0 : Convert.ToInt32(rawEnd, CultureInfo.InvariantCulture);
            item.Append(",\"startTile\":[").Append(start).Append(",\"Start\"]");
            item.Append(",\"endTile\":[").Append(end).Append(",\"Start\"]");
        }

        private static void AppendGapLength(Component component, StringBuilder item)
        {
            object raw = AccessTools.Field(component.GetType(), "gapLength")?.GetValue(component);
            int gap = raw == null ? 0 : Convert.ToInt32(raw, CultureInfo.InvariantCulture);
            if (gap != 0)
            {
                item.Append(",\"gapLength\":").Append(gap.ToString(CultureInfo.InvariantCulture));
            }
        }

        private static string HexWithAlpha(UnityEngine.Color color)
        {
            string rgb = Hex(color);
            int alpha = Mathf.Clamp(Mathf.RoundToInt(color.a * 255f), 0, 255);
            return alpha >= 250 ? rgb : rgb + alpha.ToString("x2", CultureInfo.InvariantCulture);
        }

        // duration 在组件上是「秒」（ffxPlusBase.duration，AccessTools.Field 遍历基类）；JSON 事件里是「拍」。
        // 每拍秒数 = 60 / (bpm × 本格累计速度)，所以 拍 = 秒 × bpm × speed / 60。
        private static void AppendDuration(Component component, StringBuilder item, float bpm)
        {
            object raw = AccessTools.Field(component.GetType(), "duration")?.GetValue(component);
            float seconds = raw == null ? 0f : Convert.ToSingle(raw, CultureInfo.InvariantCulture);
            float speed = ReadFloorSpeed(component);
            float beats = float.IsNaN(seconds) || seconds <= 0f
                ? 0f
                : seconds * Mathf.Max(bpm, 1f) * Mathf.Max(speed, 0.0001f) / 60f;
            item.Append(",\"duration\":").Append(Num(beats));
            string ease = EnumName(AccessTools.Field(component.GetType(), "ease")?.GetValue(component), "Linear");
            item.Append(",\"ease\":\"").Append(ease).Append('"');
        }

        private static float ReadFloorSpeed(Component component)
        {
            Type floorType = AccessTools.TypeByName("scrFloor");
            MethodInfo parentMethod = typeof(Component).GetMethod("GetComponentInParent", new[] { typeof(Type) });
            FieldInfo speedField = floorType == null ? null : AccessTools.Field(floorType, "speed");
            if (floorType == null || parentMethod == null || speedField == null)
            {
                return 1f;
            }
            Component floor = parentMethod.Invoke(component, new object[] { floorType }) as Component;
            if (floor == null)
            {
                return 1f;
            }
            try
            {
                object raw = speedField.GetValue(floor);
                float speed = raw == null ? 1f : Convert.ToSingle(raw, CultureInfo.InvariantCulture);
                return speed > 0f ? speed : 1f;
            }
            catch (Exception)
            {
                return 1f;
            }
        }

        // 组件上的 double 字段（ffxPlaySound.offset / playDuration 是 double 秒）
        private static double ReadDouble(Component component, string fieldName)
        {
            object raw = AccessTools.Field(component.GetType(), fieldName)?.GetValue(component);
            return raw == null ? 0.0 : Convert.ToDouble(raw, System.Globalization.CultureInfo.InvariantCulture);
        }

        // Decode: targetTags = ((string)evnt["tag"]).Split(' ') ⇒ 写回 = 空格连接
        private static string JoinTags(object rawList)
        {
            var list = rawList as List<string>;
            if (list == null || list.Count == 0)
            {
                return "";
            }
            return string.Join(" ", list.ToArray());
        }

        // ---- v2.50.55：移动装饰识别的支撑（ffxSpriteMove / ffxSpriteScale / ffxFadeInPlus → MoveDecorations）----

        // v2.50.61：跳过原因直方图 → 日志摘要（「原因×个数」按次数降序）。
        private static string SkipReasonSummary(Dictionary<string, int> reasons)
        {
            if (reasons == null || reasons.Count == 0)
            {
                return "";
            }
            var parts = new List<KeyValuePair<string, int>>(reasons);
            parts.Sort((a, b) => b.Value.CompareTo(a.Value));
            var text = new StringBuilder(" 原因分布：");
            foreach (KeyValuePair<string, int> pair in parts)
            {
                if (text.Length > 5)
                {
                    text.Append('；');
                }
                text.Append(pair.Key).Append("×").Append(pair.Value.ToString(CultureInfo.InvariantCulture));
            }
            return text.ToString();
        }

        // 目标树 → MoveDecorations 的 tag 列表。树里一个可定位的装饰都没有（UI / 轨道贴图 /
        // 未导出对象）返回 false —— 这类组件只能跳过（MoveDecorations 只认 tag，别无定位手段）。
        // 定位优先级：①作者标签（沿父链读 scrDecoration.decorationTag，本身就是成组键）；
        // ②devmode-auto-NNN（NNN = renderer 在 manifest 里的行号 —— EditorDecorationWriter
        // CreateDecoration 的确定性分配规则，快照由 SceneResourceExporter 在导出贴图时记录）。
        private static bool TryResolveTargetTags(GameObject target, out List<string> tags)
        {
            bool resolved = TryResolveTargetTagsDetailed(target, out tags, out _);
            return resolved;
        }

        // v2.50.61：带跳过原因的详细版 —— 「目标不是可导出装饰」太笼统（XT-X 25 个 ffxFadeInPlus
        // 全被跳过，分不清是教程选项 UI（本来就无法还原，正常）还是定位链断了（漏还原，要修））。
        private static bool TryResolveTargetTagsDetailed(GameObject target, out List<string> tags, out string reason)
        {
            tags = null;
            if (target == null)
            {
                reason = "目标引用为空（字段未连接）";
                return false;
            }
            Dictionary<int, List<int>> manifestIndexes = SceneResourceExporter.ManifestIndexesByRenderer;
            SpriteRenderer[] renderers = target.GetComponentsInChildren<SpriteRenderer>(true);
            if (renderers == null || renderers.Length == 0)
            {
                reason = "目标树没有 SpriteRenderer（Canvas UI Image / 粒子等）";
                return false;
            }
            string authorTag = null;
            var autoLines = new List<int>();
            int uiRenderers = 0;
            foreach (SpriteRenderer renderer in renderers)
            {
                if (renderer == null)
                {
                    continue;
                }
                // 与 SceneResourceExporter.IsExportableDecoration 同口径：Canvas 下的是屏幕 UI
                if (renderer.GetComponentInParent<Canvas>() != null)
                {
                    uiRenderers++;
                    continue;
                }
                if (authorTag == null)
                {
                    string candidate = SceneResourceExporter.ReadDecorationTag(renderer);
                    if (!string.IsNullOrWhiteSpace(candidate))
                    {
                        authorTag = candidate.Trim();
                    }
                }
                if (manifestIndexes != null && manifestIndexes.TryGetValue(renderer.GetInstanceID(), out List<int> lines))
                {
                    autoLines.AddRange(lines);
                }
            }
            if (authorTag != null)
            {
                tags = new List<string> { authorTag };
                reason = null;
                return true;
            }
            if (autoLines.Count > 0)
            {
                autoLines.Sort();
                tags = new List<string>(autoLines.Count);
                int lastLine = -1;
                foreach (int line in autoLines)
                {
                    if (line == lastLine)
                    {
                        continue;
                    }
                    lastLine = line;
                    tags.Add("devmode-auto-" + line.ToString("D3", CultureInfo.InvariantCulture));
                }
                reason = null;
                return true;
            }
            reason = uiRenderers >= renderers.Length
                ? "目标全部在 Canvas 下（屏幕 UI，无装饰载体）"
                : "目标 Sprite 均未被导出（轨道贴图 / 特效层 / 无贴图）";
            return false;
        }

        // MoveDecorations 的 tag 是空格分隔多值（Decode: ((string)evnt["tag"]).Split(' ')）。
        private static void WriteTagList(StringBuilder item, List<string> tags)
        {
            item.Append(",\"tag\":\"");
            for (int index = 0; index < tags.Count; index++)
            {
                if (index > 0)
                {
                    item.Append(' ');
                }
                item.Append(EscapeJson(tags[index]));
            }
            item.Append('"');
        }

        // 基类字段 ease（ffxPlusBase.ease，默认 Linear）—— 枚举名直写（Decode 侧按同名枚举读回）。
        private static void AppendEase(Component component, StringBuilder item)
        {
            item.Append(",\"ease\":\"").Append(EnumName(AccessTools.Field(component.GetType(), "ease")?.GetValue(component), "Linear")).Append('"');
        }

        // 秒 → 拍（与 AppendDuration 同公式，但用于秒数存在自定义字段而非基类 duration 的组件）。
        private static float BeatsFromSeconds(float seconds, Component component, float bpm)
        {
            if (float.IsNaN(seconds) || seconds <= 0f)
            {
                return 0f;
            }
            return seconds * Mathf.Max(bpm, 1f) * Mathf.Max(ReadFloorSpeed(component), 0.0001f) / 60f;
        }

        private static GameObject ReadGameObject(Component component, string fieldName)
        {
            return AccessTools.Field(component.GetType(), fieldName)?.GetValue(component) as GameObject;
        }

        private static Vector3 ReadVector3(Component component, string fieldName)
        {
            object raw = AccessTools.Field(component.GetType(), fieldName)?.GetValue(component);
            return raw is Vector3 value ? value : new Vector3(float.NaN, float.NaN, float.NaN);
        }

        private static string EscapeJson(string text)
        {
            if (string.IsNullOrEmpty(text))
            {
                return "";
            }
            return text.Replace("\\", "\\\\").Replace("\"", "\\\"")
                .Replace("\r", "\\r").Replace("\n", "\\n").Replace("\t", "\\t");
        }

        private static float ReadTileSize(UnityModManager.ModEntry.ModLogger logger)
        {
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                PropertyInfo controllerProperty = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller");
                object controller = controllerProperty == null ? null : controllerProperty.GetValue(null, null);
                PropertyInfo tileSizeProperty = controller == null ? null : AccessTools.Property(controller.GetType(), "tileSize");
                if (tileSizeProperty == null)
                {
                    return 0f;
                }
                float tileSize = Convert.ToSingle(tileSizeProperty.GetValue(controller, null), CultureInfo.InvariantCulture);
                return tileSize > 0f ? tileSize : 0f;
            }
            catch (Exception exception)
            {
                logger.Log("ffx 事件映射：读取 tileSize 失败，MoveCamera（含旋转）不映射：" + exception.Message);
                return 0f;
            }
        }

        // ApplyEventsToFloors 在 floors[0] 上加的「基线相机组件」的值来源：LevelData 的 cameraSettings
        //（Decode 里没有独立方法 —— 见 23115-23119：targetPos=camPosition×tileSize / targetRot=camRotation /
        // targetZoom=camZoom/100 / movementType=camRelativeTo / dontDisable=camEnabledOnLowVFX，ease=Linear、duration=0）。
        private sealed class StubCamera
        {
            internal Vector2 Position;
            internal float Rotation;
            internal float Zoom;
            internal string RelativeTo;
            internal bool DontDisable;
        }

        private static StubCamera ReadStubCameraSettings()
        {
            try
            {
                Type adoBaseType = AccessTools.TypeByName("ADOBase");
                PropertyInfo controllerProperty = adoBaseType == null ? null : AccessTools.Property(adoBaseType, "controller");
                object controller = controllerProperty == null ? null : controllerProperty.GetValue(null, null);
                PropertyInfo levelDataProperty = controller == null ? null : AccessTools.Property(controller.GetType(), "levelData");
                object levelData = levelDataProperty == null ? null : levelDataProperty.GetValue(controller, null);
                PropertyInfo settingsProperty = levelData == null ? null : AccessTools.Property(levelData.GetType(), "cameraSettings");
                if (!(settingsProperty?.GetValue(levelData, null) is System.Collections.IDictionary settings) || settings.Count == 0)
                {
                    return null;
                }
                var stub = new StubCamera
                {
                    Position = settings.Contains("position") ? (Vector2)settings["position"] : new Vector2(float.NaN, float.NaN),
                    Rotation = settings.Contains("rotation") ? Convert.ToSingle(settings["rotation"], CultureInfo.InvariantCulture) : 0f,
                    Zoom = settings.Contains("zoom") ? Convert.ToSingle(settings["zoom"], CultureInfo.InvariantCulture) : 100f,
                    RelativeTo = settings.Contains("relativeTo") ? settings["relativeTo"]?.ToString() : null,
                    DontDisable = false,
                };
                PropertyInfo lowVfxProperty = AccessTools.Property(levelData.GetType(), "camEnabledOnLowVFX");
                if (lowVfxProperty != null)
                {
                    stub.DontDisable = lowVfxProperty.GetValue(levelData, null) is bool b && b;
                }
                return stub;
            }
            catch (Exception)
            {
                return null;
            }
        }

        private static bool MatchesStub(Component component, StubCamera stub)
        {
            try
            {
                Type type = component.GetType();
                object rawDuration = AccessTools.Field(type, "duration")?.GetValue(component);
                float duration = rawDuration == null ? 0f : Convert.ToSingle(rawDuration, CultureInfo.InvariantCulture);
                if (duration != 0f
                    || !ReadBool(type, "positionUsed", component, true)
                    || !ReadBool(type, "rotationUsed", component, true)
                    || !ReadBool(type, "zoomUsed", component, true)
                    || !ReadBool(type, "movementTypeUsed", component, true))
                {
                    return false;
                }
                object rawEase = AccessTools.Field(type, "ease")?.GetValue(component);
                if (rawEase == null || rawEase.ToString() != "Linear")
                {
                    return false;
                }
                object rawDontDisable = AccessTools.Field(type, "dontDisable")?.GetValue(component);
                if ((rawDontDisable is bool dontDisable && dontDisable) != stub.DontDisable)
                {
                    return false;
                }
                Vector2 targetPos = ReadVector2(type, component, "targetPos");
                float rotation = ReadFloat(type, component, "targetRot");
                float zoom = ReadFloat(type, component, "targetZoom");
                object rawMovement = AccessTools.Field(type, "movementType")?.GetValue(component);
                if (Mathf.Abs(targetPos.x - stub.Position.x) > 0.0001f
                    || Mathf.Abs(targetPos.y - stub.Position.y) > 0.0001f
                    || Mathf.Abs(rotation - stub.Rotation) > 0.0001f
                    || Mathf.Abs(zoom * 100f - stub.Zoom) > 0.0001f
                    || !string.Equals(rawMovement?.ToString(), stub.RelativeTo, StringComparison.Ordinal))
                {
                    return false;
                }
                return true;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static float ReadConductorBpm()
        {
            Type conductorType = AccessTools.TypeByName("scrConductor");
            if (conductorType == null)
            {
                return 120f;
            }
            object instance = null;
            FieldInfo instanceField = AccessTools.Field(conductorType, "instance");
            PropertyInfo instanceProperty = instanceField == null ? AccessTools.Property(conductorType, "instance") : null;
            try
            {
                instance = instanceField != null ? instanceField.GetValue(null) : instanceProperty?.GetValue(null, null);
            }
            catch (Exception)
            {
                instance = null;
            }
            FieldInfo bpmField = AccessTools.Field(conductorType, "bpm");
            if (instance == null || bpmField == null)
            {
                return 120f;
            }
            try
            {
                float bpm = Convert.ToSingle(bpmField.GetValue(instance), CultureInfo.InvariantCulture);
                return bpm > 0f ? bpm : 120f;
            }
            catch (Exception)
            {
                return 120f;
            }
        }

        // v2.50.93：scrCamera.camsizenormal 是「默认正交尺寸」（默认 5f，25736 行）。
        // MoveCamera 事件的 zoom 是倍率百分比，而 ffxJerkCam.size 是**绝对**正交尺寸，
        // 换算 zoom = size / camsizenormal × 100（理论依据 camobj.orthographicSize = camsizenormal × zoomSize）。
        private static float ReadCameraNormalSize()
        {
            try
            {
                Type camType = AccessTools.TypeByName("scrCamera");
                if (camType == null)
                {
                    return 5f;
                }
                object instance = null;
                FieldInfo instanceField = AccessTools.Field(camType, "instance");
                PropertyInfo instanceProperty = instanceField == null ? AccessTools.Property(camType, "instance") : null;
                try
                {
                    instance = instanceField != null ? instanceField.GetValue(null) : instanceProperty?.GetValue(null, null);
                }
                catch (Exception)
                {
                    instance = null;
                }
                FieldInfo normalField = AccessTools.Field(camType, "camsizenormal");
                if (instance == null || normalField == null)
                {
                    return 5f;
                }
                float normal = Convert.ToSingle(normalField.GetValue(instance), CultureInfo.InvariantCulture);
                return normal > 0.01f ? normal : 5f;
            }
            catch (Exception)
            {
                return 5f;
            }
        }

        private static UnityEngine.Color ReadColor(Component component, string fieldName)
        {            object raw = AccessTools.Field(component.GetType(), fieldName)?.GetValue(component);
            return raw is UnityEngine.Color color ? color : UnityEngine.Color.white;
        }

        private static bool ReadBool(Component component, string fieldName, bool fallback)
        {
            return ReadBool(component.GetType(), fieldName, component, fallback);
        }

        private static bool ReadBool(Type type, string fieldName, Component component, bool fallback)
        {
            object raw = AccessTools.Field(type, fieldName)?.GetValue(component);
            return raw is bool value ? value : fallback;
        }

        private static float ReadFloat(Component component, string fieldName)
        {
            return ReadFloat(component.GetType(), component, fieldName);
        }

        private static float ReadFloat(Type type, Component component, string fieldName)
        {
            object raw = AccessTools.Field(type, fieldName)?.GetValue(component);
            return raw == null ? 0f : Convert.ToSingle(raw, CultureInfo.InvariantCulture);
        }

        private static Vector2 ReadVector2(Component component, string fieldName)
        {
            return ReadVector2(component.GetType(), component, fieldName);
        }

        private static Vector2 ReadVector2(Type type, Component component, string fieldName)
        {
            object raw = AccessTools.Field(type, fieldName)?.GetValue(component);
            return raw is Vector2 value ? value : new Vector2(float.NaN, float.NaN);
        }

        private static string EnumName(object value, string fallback)
        {
            string name = value == null ? null : value.ToString();
            return string.IsNullOrEmpty(name) ? fallback : name;
        }

        private static string Hex(UnityEngine.Color color)
        {
            return string.Format(
                CultureInfo.InvariantCulture,
                "{0:x2}{1:x2}{2:x2}",
                Mathf.Clamp(Mathf.RoundToInt(color.r * 255f), 0, 255),
                Mathf.Clamp(Mathf.RoundToInt(color.g * 255f), 0, 255),
                Mathf.Clamp(Mathf.RoundToInt(color.b * 255f), 0, 255));
        }

        private static string Percent(float value)
        {
            return Num(Mathf.Clamp(Mathf.Round(value * 100f * 10000f) / 10000f, 0f, 10000f));
        }

        private static string Num(float value)
        {
            return value.ToString("0.######", CultureInfo.InvariantCulture);
        }
    }
}
