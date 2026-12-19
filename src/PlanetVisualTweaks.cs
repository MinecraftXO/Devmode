using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // v2.50.111：玩家侧视觉调节 —— 去球环 / 球大小 / 球+粒子透明度 / 拖尾透明度。
    //
    // 【为什么用 Harmony Postfix 而不是「每帧守护写倍率」】
    // 游戏每帧/每次演出都会重写这些属性：
    //   - scrPlanet.Update() 每帧 scrMisc.ScaleSymmetric2D(transform, 0.9f*planetScale)，planetScale 还被
    //     ffxScalePlanetsPlus 的 DOTween 持续写 ⇒ 守护写倍率会被覆盖，且读回自身值再乘会累积。
    //   - PlanetRenderer.LateUpdate() 彩虹分支每帧重写 sprite/ring/tail/core/face 颜色；
    //     SetPlanetColor/SetTailColor/SetCoreColor 在换色/复活时也会写。
    //   - PlanetRenderer.Revive() 会在选球/复活时重新打开 ring。
    // 因此 patch 这些「写入点」的 Postfix，在游戏写完的**当帧结果**上乘一次倍率，天然不累积。
    //
    // 【让位与还原】四项都默认原样（开关关 / 倍率 1）。Postfix 里先判断是否处于原样，是则直接 return，
    // 完全不碰游戏写入值 —— 作者彩虹球、金色/ overseer 球、死亡演出一律不受影响。
    // 不 SetActive(false)、不 Destroy、不改判定：去球环只关 LineRenderer.enabled。
    //
    // 【v2.50.111 自检修复】
    // 1) 面板文案写「关掉立刻还原」，旧实现关掉时只 return：普通球游戏不每帧重写颜色 ⇒ 永久停在半透明，
    //    ring.enabled 也停在 false。修 = 每槽保存 Original + Write 闭包，开关从 ON→OFF 全量 RestoreAll。
    // 2) 粒子 startColor 旧实现先改装箱 MinMaxGradient 的 color 再写回 MainModule，依赖 struct 副本 setter
    //    落原生层；改为直接构造新的 MinMaxGradient(Color) 传给 startColor 的 setter（与游戏本体写法一致）。
    // 3) colorOverLifetime 游戏用 TwoGradients（gradientMin + gradientMax），旧实现只摸 gradient/gradientMax；
    //    改为明确处理 gradientMin/gradientMax，并用「原始 alpha 数组」重算，避免除回旧倍率的浮点累积。
    // 4) 状态字典按对象常驻，旧实现从不清空 ⇒ 换关/多球累积旧 renderer。RestoreAll 与 Reset 会清空。
    internal static class PlanetVisualTweaks
    {
        private const float Eps = 0.0005f;

        internal static string LastStatus { get; private set; } = "未绑定；进入关卡后自动生效。";

        private static bool ballScaleOn;
        private static float ballScaleMul = 1f;
        private static bool ballAlphaOn;
        private static float ballAlpha = 1f;
        private static float particleAlpha = 1f;
        private static bool trailAlphaOn;
        private static float trailAlpha = 1f;
        private static bool ringHidden;

        // v2.50.112：自定义球主体贴图。游戏 PlanetSprite.sprite 写的是材质 _PlanetTex，
        // 原生贴图是 11 帧横向图集（PlanetSprite.frameCount=11）；单张 PNG 会被复制成 11 帧，
        // 已经是宽 ≥ 高×11 的图则原样使用。关掉开关时 RestoreAll 写回游戏原 Texture。
        private const int PlanetFrames = 11;
        private static readonly MethodInfo imageLoadImage = typeof(ImageConversion).GetMethod("LoadImage", new[] { typeof(Texture2D), typeof(byte[]), typeof(bool) });
        private static bool customTextureOn;
        private static string customTexturePath = "";
        private static string customLoadedPath = "";
        private static string customTextureNote = "";
        private static Texture2D customAtlas;
        private static bool prevCustomTextureOn;
        private static readonly Dictionary<object, Texture> textureOriginals = new Dictionary<object, Texture>();
        private static readonly Dictionary<object, Action<Texture>> textureWriters = new Dictionary<object, Action<Texture>>();

        // 上帧的四个开关，用于检测 ON→OFF 跳变后触发还原（倍率变化走 Track 内部的 AppliedAlpha，不触发）。
        private static bool prevRingHidden;
        private static bool prevBallScaleOn;
        private static bool prevBallAlphaOn;
        private static bool prevTrailAlphaOn;
        private static bool configInitialized;

        internal static void Configure(Settings s)
        {
            bool newRing = s.HideBallRing;
            bool newScale = s.EnableBallVisualScale;
            bool newBall = s.EnableBallVisualAlpha;
            bool newTrail = s.EnableTrailAlpha;
            bool newTexture = s.EnableCustomBallTexture;

            // 任一开关从开变关 ⇒ 全量还原一次。仍开着的通道下一帧字典为空，会重新采纳「已还原的游戏值」作基准，
            // 不会复用旧基准，也不会把还原值再当外部改动叠加。
            if (configInitialized
                && ((prevRingHidden && !newRing) || (prevBallScaleOn && !newScale)
                    || (prevBallAlphaOn && !newBall) || (prevTrailAlphaOn && !newTrail)
                    || (prevCustomTextureOn && !newTexture)))
            {
                RestoreAll();
            }
            configInitialized = true;
            prevRingHidden = newRing;
            prevBallScaleOn = newScale;
            prevBallAlphaOn = newBall;
            prevTrailAlphaOn = newTrail;
            prevCustomTextureOn = newTexture;

            ballScaleOn = newScale;
            ballScaleMul = ballScaleOn ? Mathf.Max(0.1f, s.BallVisualScale) : 1f;
            ballAlphaOn = newBall;
            ballAlpha = ballAlphaOn ? Mathf.Clamp01(s.BallVisualAlpha) : 1f;
            particleAlpha = ballAlphaOn ? Mathf.Clamp01(s.BallParticleAlpha) : 1f;
            trailAlphaOn = newTrail;
            trailAlpha = trailAlphaOn ? Mathf.Clamp01(s.TrailAlpha) : 1f;
            ringHidden = newRing;
            customTextureOn = newTexture;
            customTexturePath = s.CustomBallTexturePath ?? "";
            if (customTextureOn && !string.Equals(customLoadedPath, customTexturePath, StringComparison.Ordinal))
            {
                LoadCustomAtlas();
            }
            if (!customTextureOn)
            {
                customTextureNote = "";
            }

            bool any = ringHidden || ballScaleOn || ballAlphaOn || trailAlphaOn || customTextureOn;
            LastStatus = any
                ? "生效中（每帧乘算）：" + (ringHidden ? "去球环 " : "")
                    + (ballScaleOn ? "球大小×" + ballScaleMul.ToString("0.##") + " " : "")
                    + (ballAlphaOn ? "球α" + ballAlpha.ToString("0.##") + " / 粒子α" + particleAlpha.ToString("0.##") + " " : "")
                    + (trailAlphaOn ? "拖尾α" + trailAlpha.ToString("0.##") + " " : "")
                    + (customTextureOn ? "球贴图[" + (string.IsNullOrEmpty(customTextureNote) ? customTexturePath : customTextureNote) + "]" : "")
                : "五项均为原样；不接管任何游戏写入。";
        }

        internal static void Reset()
        {
            RestoreAll();
            ballScaleOn = false;
            ballScaleMul = 1f;
            ballAlphaOn = false;
            ballAlpha = 1f;
            particleAlpha = 1f;
            trailAlphaOn = false;
            trailAlpha = 1f;
            ringHidden = false;
            configInitialized = false;
            prevRingHidden = prevBallScaleOn = prevBallAlphaOn = prevTrailAlphaOn = prevCustomTextureOn = false;
            customTextureOn = false;
            customTexturePath = "";
            customLoadedPath = "";
            customTextureNote = "";
            if (customAtlas != null)
            {
                UnityEngine.Object.Destroy(customAtlas);
                customAtlas = null;
            }
            LastStatus = "已还原游戏默认外观。";
        }

        private static Color WithAlpha(Color c, float a)
        {
            c.a = a;
            return c;
        }

        // ---- scrPlanet.Update Postfix：球大小 + 去球环（二者都作用在 planet 对象上） ----
        internal static void AfterPlanetUpdate(object planet)
        {
            if (!ballScaleOn && !ringHidden)
            {
                return;
            }
            if (planet == null)
            {
                return;
            }
            try
            {
                if (ballScaleOn)
                {
                    // scrPlanet 继承 MonoBehaviour，__instance 本身就是 Component，直接取它的 transform。
                    Component comp = planet as Component;
                    Transform t = comp == null ? null : comp.transform;
                    // scrPlanet.Update 每帧先把 transform 设回 0.9f*planetScale（基准），这里对该帧结果乘倍率，
                    // 下一帧又被重置回基准 ⇒ 不累积。
                    if (t != null)
                    {
                        Vector3 s = t.localScale;
                        t.localScale = new Vector3(s.x * ballScaleMul, s.y * ballScaleMul, s.z);
                        scaleApplied[t] = ballScaleMul; // 记录本次倍率，关闭时据此除回
                    }
                }
                if (ringHidden)
                {
                    ApplyRingHidden(planet);
                }
            }
            catch (Exception e)
            {
                Main.LogDev("[球视觉] AfterPlanetUpdate 异常：" + e.GetType().Name + " " + e.Message);
            }
        }

        private static readonly Dictionary<LineRenderer, bool> ringOriginals = new Dictionary<LineRenderer, bool>();
        private static readonly Dictionary<Transform, float> scaleApplied = new Dictionary<Transform, float>();

        private static void ApplyRingHidden(object planet)
        {
            FieldInfo prField = AccessTools.Field(planet.GetType(), "planetRenderer");
            object pr = prField == null ? null : prField.GetValue(planet);
            if (pr == null)
            {
                return;
            }
            FieldInfo ringField = AccessTools.Field(pr.GetType(), "ring");
            if (ringField == null)
            {
                return;
            }
            LineRenderer ring = ringField.GetValue(pr) as LineRenderer;
            if (ring != null)
            {
                // 只记录第一次的原始值：Revive() 每帧可能重新打开，不能被覆盖成 false 当基准。
                if (!ringOriginals.ContainsKey(ring))
                {
                    ringOriginals[ring] = ring.enabled;
                }
                ring.enabled = false;
            }
            // scrRing 组件本身保留（判定/演出逻辑还在），只压 ring 的 LineRenderer。
        }

        // ---- PlanetRenderer.LateUpdate Postfix：球/粒子/拖尾透明度 ----
        // 双记录：每个槽位记住「游戏上次写入值(Original)」和「模组上次写入值(LastWritten)」。
        // 当前值 == LastWritten ⇒ 游戏没动，跳过（绝不读自身值再乘）。
        // 当前值 != LastWritten ⇒ 游戏（换色/彩虹/愚人节）改了，采纳为新基准再乘倍率。
        private sealed class ColorSlot
        {
            internal Color Original;
            internal Color LastWritten;
            internal float AppliedAlpha;
            internal Action<Color> Write;
            internal float[] OriginalAlphas;
            internal float[] LastAlphas;
            internal Action<float[]> WriteAlphas;
            internal bool Has;
        }
        private sealed class RendererState
        {
            internal readonly Dictionary<string, ColorSlot> Slots = new Dictionary<string, ColorSlot>();
        }
        private static readonly Dictionary<object, RendererState> rendererStates = new Dictionary<object, RendererState>();

        internal static void AfterPlanetRendererLate(object renderer)
        {
            if (!ballAlphaOn && !trailAlphaOn && !customTextureOn)
            {
                return;
            }
            if (renderer == null)
            {
                return;
            }
            try
            {
                Type t = renderer.GetType();
                if (ballAlphaOn)
                {
                    ApplySpriteChannel(renderer, t, "ball_sprite", "sprite", "meshRenderer", ballAlpha);
                    ApplySpriteChannel(renderer, t, "ball_glow", "glow", null, ballAlpha);
                    ApplySpriteChannel(renderer, t, "ball_face", "faceSprite", null, ballAlpha);
                    ApplySpriteChannel(renderer, t, "ball_face_details", "faceDetails", null, ballAlpha);
                    ApplySpriteChannel(renderer, t, "ball_samurai", "samuraiSprite", null, ballAlpha);
                    ApplyParticleChannel(renderer, t, "ball_core", "coreParticles", particleAlpha);
                    ApplyParticleChannel(renderer, t, "ball_sparks", "sparks", particleAlpha);
                }
                if (trailAlphaOn)
                {
                    ApplyParticleChannel(renderer, t, "trail", "tailParticles", trailAlpha);
                }
                if (customTextureOn)
                {
                    ApplyCustomTexture(renderer, t);
                }
            }
            catch (Exception e)
            {
                Main.LogDev("[球视觉] AfterPlanetRendererLate 异常：" + e.GetType().Name + " " + e.Message);
            }
        }

        private static RendererState StateOf(object renderer)
        {
            if (!rendererStates.TryGetValue(renderer, out RendererState st))
            {
                st = new RendererState();
                rendererStates[renderer] = st;
            }
            return st;
        }

        private static ColorSlot SlotOf(object renderer, string key)
        {
            RendererState st = StateOf(renderer);
            if (!st.Slots.TryGetValue(key, out ColorSlot slot))
            {
                slot = new ColorSlot();
                st.Slots[key] = slot;
            }
            return slot;
        }

        private static bool SameColor(Color a, Color b)
        {
            return Mathf.Abs(a.r - b.r) < Eps && Mathf.Abs(a.g - b.g) < Eps
                && Mathf.Abs(a.b - b.b) < Eps && Mathf.Abs(a.a - b.a) < Eps;
        }

        private static bool SameAlphas(float[] a, float[] b)
        {
            if (a == null || b == null || a.Length != b.Length)
            {
                return false;
            }
            for (int i = 0; i < a.Length; i++)
            {
                if (Mathf.Abs(a[i] - b[i]) >= Eps)
                {
                    return false;
                }
            }
            return true;
        }

        // 通用双记录：读当前 → 与 LastWritten 比 → 相同跳过 / 不同采纳为 Original 并写 Original×alpha。
        private static Color Track(object renderer, string key, Color current, float alpha, Action<Color> write)
        {
            ColorSlot slot = SlotOf(renderer, key);
            slot.Write = write; // 保存写入器：开关关闭时据此写回 Original
            if (!slot.Has)
            {
                // 首次：当前值就是游戏基准
                slot.Original = current;
                Color first = WithAlpha(current, current.a * alpha);
                write(first);
                slot.LastWritten = first;
                slot.AppliedAlpha = alpha;
                slot.Has = true;
                return first;
            }
            if (Mathf.Abs(alpha - slot.AppliedAlpha) > Eps)
            {
                // 用户改了倍率：以游戏基准重算，绝不读自身值再乘
                Color rebased = WithAlpha(slot.Original, slot.Original.a * alpha);
                write(rebased);
                slot.LastWritten = rebased;
                slot.AppliedAlpha = alpha;
                return rebased;
            }
            if (SameColor(current, slot.LastWritten))
            {
                return current; // 模组上次写的值，游戏没动 ⇒ 跳过
            }
            // 游戏重写了颜色（换色 / 彩虹 / 愚人节）：采纳为新基准
            slot.Original = current;
            Color adjusted = WithAlpha(current, current.a * alpha);
            write(adjusted);
            slot.LastWritten = adjusted;
            return adjusted;
        }

        private static void ApplySpriteChannel(object renderer, Type rendererType, string key, string fieldName, string nestedField, float alpha)
        {
            FieldInfo field = AccessTools.Field(rendererType, fieldName);
            object obj = field == null ? null : field.GetValue(renderer);
            if (obj == null)
            {
                return;
            }
            SpriteRenderer sr;
            if (nestedField != null)
            {
                FieldInfo nested = AccessTools.Field(obj.GetType(), nestedField);
                sr = nested == null ? null : nested.GetValue(obj) as SpriteRenderer;
            }
            else
            {
                sr = obj as SpriteRenderer;
            }
            if (sr == null)
            {
                return;
            }
            Color current = sr.color;
            Track(renderer, key, current, alpha, c => sr.color = c);
        }

        private static void ApplyParticleChannel(object renderer, Type rendererType, string key, string fieldName, float alpha)
        {
            FieldInfo field = AccessTools.Field(rendererType, fieldName);
            object ps = field == null ? null : field.GetValue(renderer);
            if (ps == null)
            {
                return;
            }
            Type psType = ps.GetType();

            // 1) startColor（纯色模式）：与游戏本体 `main.startColor = new MinMaxGradient(color)` 同一写法。
            //    不先改装箱 MinMaxGradient 的 color（struct 副本 setter 是否落原生层依赖 Unity 内部实现）。
            PropertyInfo mainProp = psType.GetProperty("main");
            object main = mainProp == null ? null : mainProp.GetValue(ps, null);
            PropertyInfo scProp = main == null ? null : main.GetType().GetProperty("startColor");
            object startMmg = scProp == null ? null : scProp.GetValue(main, null);
            PropertyInfo colorValueProp = startMmg == null ? null : startMmg.GetType().GetProperty("color");
            if (colorValueProp != null && colorValueProp.GetValue(startMmg, null) is Color sc)
            {
                Track(renderer, key + "_start", sc, alpha, c =>
                {
                    // 反射调用 MinMaxGradient(Color) 构造，避开工程未引用粒子程序集的问题。
                    object fresh = Activator.CreateInstance(startMmg.GetType(), new object[] { c });
                    scProp.SetValue(main, fresh, null);
                    mainProp.SetValue(ps, main, null);
                });
            }

            // 2) colorOverLifetime：游戏用 TwoGradients(gradientMin, gradientMax)，两条渐变都要压 alpha。
            PropertyInfo colProp = psType.GetProperty("colorOverLifetime");
            object colModule = colProp == null ? null : colProp.GetValue(ps, null);
            PropertyInfo colorProp = colModule == null ? null : colModule.GetType().GetProperty("color");
            object mmg = colorProp == null ? null : colorProp.GetValue(colModule, null);
            if (mmg == null)
            {
                return;
            }
            Type mmgTypeObj = mmg.GetType();
            PropertyInfo gradMinProp = mmgTypeObj.GetProperty("gradientMin") ?? mmgTypeObj.GetProperty("gradient");
            PropertyInfo gradMaxProp = mmgTypeObj.GetProperty("gradientMax");
            // 某些 mode 下 MinMaxGradient 的渐变 getter 会抛异常；不能让它中断后续通道。
            try
            {
                TrackGradient(renderer, key + "_gmin", gradMinProp, mmg, alpha, mmgVal => colorProp.SetValue(colModule, mmgVal, null));
            }
            catch (Exception)
            {
                // 该渐变在此模式不可用，忽略
            }
            try
            {
                TrackGradient(renderer, key + "_gmax", gradMaxProp, mmg, alpha, mmgVal => colorProp.SetValue(colModule, mmgVal, null));
            }
            catch (Exception)
            {
                // 同上
            }
        }

        // 渐变的双记录：以「整条 alpha 数组」为基准，倍率变化用 Original 重算，游戏重建渐变则采纳新基准。
        private static void TrackGradient(object renderer, string key, PropertyInfo gradProp, object mmg, float alpha, Action<object> writeMmg)
        {
            if (gradProp == null)
            {
                return;
            }
            Gradient g = gradProp.GetValue(mmg, null) as Gradient;
            if (g == null)
            {
                return;
            }
            GradientAlphaKey[] ak = g.alphaKeys;
            float[] current = new float[ak.Length];
            for (int i = 0; i < ak.Length; i++)
            {
                current[i] = ak[i].alpha;
            }
            ColorSlot slot = SlotOf(renderer, key);
            bool alphaChanged = slot.Has && Mathf.Abs(alpha - slot.AppliedAlpha) > Eps;
            bool gameChanged = slot.Has && !SameAlphas(current, slot.LastAlphas);
            if (slot.Has && !alphaChanged && !gameChanged)
            {
                return;
            }

            float[] baseAlphas;
            if (!slot.Has || gameChanged)
            {
                baseAlphas = (float[])current.Clone(); // 游戏写的原始 alpha
            }
            else
            {
                baseAlphas = slot.OriginalAlphas;      // 仅倍率变化：用保存的原始 alpha 重算
            }
            float[] applied = new float[baseAlphas.Length];
            for (int i = 0; i < baseAlphas.Length; i++)
            {
                applied[i] = Mathf.Clamp01(baseAlphas[i] * alpha);
            }
            Action<float[]> write = values =>
            {
                GradientAlphaKey[] keys = g.alphaKeys;
                for (int i = 0; i < keys.Length && i < values.Length; i++)
                {
                    keys[i].alpha = values[i];
                }
                g.alphaKeys = keys;
                gradProp.SetValue(mmg, g, null);
                writeMmg(mmg); // 整包写回 ColorOverLifetimeModule.color
            };
            slot.WriteAlphas = write;
            write(applied);
            slot.OriginalAlphas = baseAlphas;
            slot.LastAlphas = applied;
            slot.AppliedAlpha = alpha;
            slot.Has = true;
        }

        // v2.50.112：加载 PNG → _PlanetTex 图集。单帧图横向复制 11 份，匹配游戏的帧选择器；
        // 已是宽 ≥ 11×高的图集原样使用。纹理 hideFlags=HideAndDontSave，避免切场景被回收成白块。
        private static void LoadCustomAtlas()
        {
            if (customAtlas != null)
            {
                UnityEngine.Object.Destroy(customAtlas);
                customAtlas = null;
            }
            customLoadedPath = customTexturePath ?? "";
            customTextureNote = "";
            string path = customLoadedPath;
            if (string.IsNullOrEmpty(path))
            {
                customTextureNote = "未填写 PNG 路径";
                return;
            }
            try
            {
                if (!Path.IsPathRooted(path))
                {
                    string modDir = Path.GetDirectoryName(typeof(Main).Assembly.Location);
                    path = string.IsNullOrEmpty(modDir) ? path : Path.Combine(modDir, path);
                }
                if (!File.Exists(path))
                {
                    customTextureNote = "PNG 不存在";
                    return;
                }
                Texture2D src = new Texture2D(2, 2, TextureFormat.RGBA32, false);
                bool loaded = imageLoadImage != null && (bool)imageLoadImage.Invoke(null, new object[] { src, File.ReadAllBytes(path), false });
                if (!loaded)
                {
                    UnityEngine.Object.Destroy(src);
                    customTextureNote = "PNG 解码失败";
                    return;
                }
                if (src.width >= src.height * PlanetFrames)
                {
                    src.filterMode = FilterMode.Bilinear;
                    src.wrapMode = TextureWrapMode.Clamp;
                    src.Apply(false, true);
                    src.hideFlags = HideFlags.HideAndDontSave;
                    customAtlas = src;
                }
                else
                {
                    Color32[] px = src.GetPixels32();
                    Texture2D atlas = new Texture2D(src.width * PlanetFrames, src.height, TextureFormat.RGBA32, false);
                    Color32[] dst = new Color32[px.Length * PlanetFrames];
                    for (int f = 0; f < PlanetFrames; f++)
                    {
                        Array.Copy(px, 0, dst, f * px.Length, px.Length);
                    }
                    atlas.SetPixels32(dst);
                    atlas.Apply(false, true);
                    atlas.filterMode = FilterMode.Bilinear;
                    atlas.wrapMode = TextureWrapMode.Clamp;
                    atlas.hideFlags = HideFlags.HideAndDontSave;
                    customAtlas = atlas;
                    UnityEngine.Object.Destroy(src);
                }
                customTextureNote = "已加载 " + customAtlas.width + "×" + customAtlas.height;
            }
            catch (Exception e)
            {
                if (customAtlas != null)
                {
                    UnityEngine.Object.Destroy(customAtlas);
                    customAtlas = null;
                }
                customTextureNote = "加载失败：" + e.GetType().Name;
            }
        }

        private static void ApplyCustomTexture(object renderer, Type t)
        {
            if (customAtlas == null)
            {
                return;
            }
            FieldInfo spriteField = AccessTools.Field(t, "sprite");
            if (spriteField == null)
            {
                return;
            }
            object spriteObj = spriteField.GetValue(renderer);
            if (spriteObj == null)
            {
                return;
            }
            PropertyInfo texProp = AccessTools.Property(spriteObj.GetType(), "sprite");
            if (texProp == null || texProp.PropertyType != typeof(Texture))
            {
                return;
            }
            Texture current = texProp.GetValue(spriteObj, null) as Texture;
            if (!textureOriginals.ContainsKey(spriteObj))
            {
                textureOriginals[spriteObj] = current;
                textureWriters[spriteObj] = value => texProp.SetValue(spriteObj, value, null);
            }
            if (current != customAtlas)
            {
                texProp.SetValue(spriteObj, customAtlas, null);
            }
        }

        // 全量还原：把每个槽位写回游戏基准，并清空缓存。开关从 ON→OFF、Reset、卸载时调用。
        private static void RestoreAll()
        {
            foreach (KeyValuePair<object, RendererState> kv in rendererStates)
            {
                foreach (KeyValuePair<string, ColorSlot> skv in kv.Value.Slots)
                {
                    ColorSlot slot = skv.Value;
                    if (!slot.Has)
                    {
                        continue;
                    }
                    try
                    {
                        if (slot.Write != null)
                        {
                            slot.Write(slot.Original);
                        }
                        if (slot.WriteAlphas != null && slot.OriginalAlphas != null)
                        {
                            slot.WriteAlphas(slot.OriginalAlphas);
                        }
                    }
                    catch (Exception e)
                    {
                        Main.LogDev("[球视觉] 还原异常 " + skv.Key + "：" + e.GetType().Name + " " + e.Message);
                    }
                }
            }
            rendererStates.Clear();

            foreach (KeyValuePair<object, Action<Texture>> kv in textureWriters)
            {
                try
                {
                    if (kv.Key != null && textureOriginals.TryGetValue(kv.Key, out Texture original))
                    {
                        kv.Value(original);
                    }
                }
                catch (Exception e)
                {
                    Main.LogDev("[球视觉] 贴图还原异常：" + e.GetType().Name + " " + e.Message);
                }
            }
            textureWriters.Clear();
            textureOriginals.Clear();

            foreach (KeyValuePair<LineRenderer, bool> kv in ringOriginals)
            {
                try
                {
                    if (kv.Key != null)
                    {
                        kv.Key.enabled = kv.Value;
                    }
                }
                catch (Exception)
                {
                    // 场景销毁后 Unity 对象可能已失效，忽略
                }
            }
            ringOriginals.Clear();

            foreach (KeyValuePair<Transform, float> kv in scaleApplied)
            {
                try
                {
                    if (kv.Key != null && Mathf.Abs(kv.Value) > Eps)
                    {
                        Vector3 s = kv.Key.localScale;
                        kv.Key.localScale = new Vector3(s.x / kv.Value, s.y / kv.Value, s.z);
                    }
                }
                catch (Exception)
                {
                    // 同上
                }
            }
            scaleApplied.Clear();
        }
    }

    // scrPlanet.Update 是 private，用 HarmonyTargetMethod 按名字定位（反射类照抄，避免静默打不上）。
    [HarmonyPatch]
    internal static class PlanetVisualPlanetUpdatePatch
    {
        [HarmonyTargetMethod]
        private static MethodBase Target()
        {
            Type t = AccessTools.TypeByName("scrPlanet");
            return t == null ? null : AccessTools.Method(t, "Update", Type.EmptyTypes);
        }

        [HarmonyPostfix]
        private static void Postfix(object __instance)
        {
            PlanetVisualTweaks.AfterPlanetUpdate(__instance);
        }
    }

    [HarmonyPatch]
    internal static class PlanetVisualRendererLatePatch
    {
        [HarmonyTargetMethod]
        private static MethodBase Target()
        {
            Type t = AccessTools.TypeByName("PlanetRenderer");
            return t == null ? null : AccessTools.Method(t, "LateUpdate", Type.EmptyTypes);
        }

        [HarmonyPostfix]
        private static void Postfix(object __instance)
        {
            PlanetVisualTweaks.AfterPlanetRendererLate(__instance);
        }
    }
}
