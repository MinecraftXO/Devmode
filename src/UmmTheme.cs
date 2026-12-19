using System;
using System.Collections.Generic;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
	// v2.50.75：UMM 面板「全新升级」的皮肤层。
	//
	// 为什么单独一个文件：面板的视觉（配色、圆角卡片、分组条、胶囊开关）全部集中在这里，
	// Main.cs 只负责「哪个开关放进哪个分组」。以后调样式只改这一个文件，不碰业务代码。
	//
	// 【为什么必须惰性构造】Unity 的 GUI 皮肤只在 OnGUI 上下文里有意义：
	//   在别处 new GUIStyle() / 访问 GUI.skin 会报「You can only call GUI functions from
	//   inside OnGUI」。所以全部样式在 Ensure() 里现造，而 Ensure() 只由面板自己的 OnGUI 调。
	//
	// 【为什么贴图要 HideFlags.HideAndDontSave】贴图是运行时 new 出来的，不设这个标志
	//   会在切场景 / Resources.UnloadUnusedAssets 时被回收 ⇒ 面板背景突然全白。
	//
	// 【为什么每帧都要判 GUI.skin 有没有换】UMM 允许用户换皮肤 / 改 UI 缩放，那会重建
	//   GUI.skin（字体、文字色、控件尺寸全变）。判据只是一次引用比较，开销可忽略；
	//   绑定过就不再重建 ⇒ 正常情况每帧只花这一次比较。
	//
	// 【深浅主题自适应】不硬编码「UMM 是深色皮肤还是浅色皮肤」，而是读 GUI.skin.label 的
	//   文字色亮度来判 —— 文字亮说明底色深，反之亦然。用户在 UMM 里换肤色，本模组跟着走。
	//
	// 【为什么开关是自绘的】Unity 的 GUILayout.Toggle 把「勾选框 + 文字」画成一整条
	//   由 skin 控制的贴图，想让勾选框变成胶囊形就得替换整条贴图并精确控制 padding，
	//   在不同 UMM 皮肤/缩放下必错。自绘一个矩形 + 两次 DrawTexture 反而稳定，而且
	//   一行只占 1 个 layout rect（原生是 Toggle + Label 两个控件），面板打开更快。
	internal static class UmmTheme
	{
		private const int CardRadius = 6;
		private const int ChipRadius = 6;

		private static bool ready;
		private static GUISkin boundSkin;
		private static readonly List<Texture2D> owned = new List<Texture2D>();

		internal static bool Dark { get; private set; }
		internal static Color Accent { get; private set; }
		internal static Color DimColor { get; private set; }
		internal static Color OkColor { get; private set; }
		internal static Color WarnColor { get; private set; }

		// 一行控件的高度（跟着 UMM 的字体行高走，用户改 UI 缩放 / 字体时自动适配）。
		internal static float SwitchWidth { get; private set; }
		internal static float SwitchHeight { get; private set; }

		internal static GUIStyle Card;         // 卡片（圆角 + 浅底 + 描边）
		internal static GUIStyle Body;         // 卡片内容的内边距
		internal static GUIStyle GroupTitle;   // 分组标题
		internal static GUIStyle GroupCount;   // 分组右侧的「N 项 · M 开」
		internal static GUIStyle Arrow;        // 折叠三角
		internal static GUIStyle RowTitle;     // 开关行的主文字
		internal static GUIStyle Hint;         // 开关行的说明（小一号、弱化）
		internal static GUIStyle Chip;         // 徽章（中性）
		internal static GUIStyle ChipAccent;   // 徽章（强调）
		internal static GUIStyle TabOn;        // 页签（选中）
		internal static GUIStyle TabOff;       // 页签（未选）
		internal static GUIStyle Btn;          // 普通按钮
		internal static GUIStyle BtnPrimary;   // 主按钮

		private static Texture2D texSwitchOn;
		private static Texture2D texSwitchOff;
		private static Texture2D texKnob;
		private static Texture2D texCard;
		private static Texture2D texChip;
		private static Texture2D texChipAccent;
		private static Texture2D texBarOn;
		private static Texture2D texBarOff;
		private static Texture2D texAccent;
		private static Texture2D texDivider;
		private static Texture2D texTabOn;

		private static Color rowColor;

		// ==================== 生命周期 ====================

		/// <summary>面板每次 OnGUI 开头调一次。皮肤没换时只是一次引用比较。</summary>
		internal static void Ensure()
		{
			GUISkin skin = GUI.skin;
			if (skin == null)
			{
				return;
			}

			if (ready && ReferenceEquals(skin, boundSkin))
			{
				return;
			}

			Rebuild(skin);
		}

		internal static void Dispose()
		{
			for (int i = 0; i < owned.Count; i++)
			{
				if (owned[i] != null)
				{
					UnityEngine.Object.Destroy(owned[i]);
				}
			}

			owned.Clear();
			ready = false;
			boundSkin = null;
		}

		private static void Rebuild(GUISkin skin)
		{
			// 换皮肤了：先把上一轮生成的贴图销毁，避免每换一次漏一批。
			for (int i = 0; i < owned.Count; i++)
			{
				if (owned[i] != null)
				{
					UnityEngine.Object.Destroy(owned[i]);
				}
			}

			owned.Clear();

			// —— 深浅判定：读基准文字色的亮度。文字亮 = 底色深。——
			Color baseText = (skin.label != null) ? skin.label.normal.textColor : Color.black;
			Dark = (baseText.r + baseText.g + baseText.b) / 3f > 0.5f;

			// 配色：浅色主题用「白卡片 + 深字」，深色主题用「浅一档的灰卡片 + 亮字」。
			Color cardBg = Dark ? new Color(1f, 1f, 1f, 0.055f) : new Color(0.30f, 0.36f, 0.46f, 0.055f);
			Color cardBorder = Dark ? new Color(1f, 1f, 1f, 0.10f) : new Color(0.12f, 0.16f, 0.22f, 0.13f);
			Accent = Dark ? new Color(0.42f, 0.65f, 0.99f, 1f) : new Color(0.20f, 0.47f, 0.92f, 1f);
			DimColor = Dark ? new Color(1f, 1f, 1f, 0.52f) : new Color(0.12f, 0.16f, 0.22f, 0.52f);
			OkColor = Dark ? new Color(0.42f, 0.85f, 0.62f, 1f) : new Color(0.08f, 0.60f, 0.36f, 1f);
			WarnColor = Dark ? new Color(0.98f, 0.75f, 0.35f, 1f) : new Color(0.72f, 0.45f, 0.03f, 1f);
			rowColor = Dark ? new Color(1f, 1f, 1f, 0.90f) : new Color(0.09f, 0.12f, 0.17f, 0.95f);

			Color divider = Dark ? new Color(1f, 1f, 1f, 0.09f) : new Color(0.12f, 0.16f, 0.22f, 0.10f);
			Color chipBg = Dark ? new Color(1f, 1f, 1f, 0.10f) : new Color(0.12f, 0.16f, 0.22f, 0.07f);
			Color chipFg = Dark ? new Color(1f, 1f, 1f, 0.72f) : new Color(0.20f, 0.25f, 0.32f, 0.85f);
			Color accentSoft = new Color(Accent.r, Accent.g, Accent.b, Dark ? 0.26f : 0.16f);

			// —— 贴图 ——
			Color switchOffFill = Dark ? new Color(1f, 1f, 1f, 0.17f) : new Color(0.12f, 0.16f, 0.22f, 0.20f);
			texCard = RoundedBordered(CardRadius, cardBg, cardBorder, 1f);
			texChip = Rounded(ChipRadius, chipBg);
			texChipAccent = Rounded(ChipRadius, accentSoft);
			texBarOn = Solid(Accent);
			texBarOff = Solid(Dark ? new Color(1f, 1f, 1f, 0.22f) : new Color(0.12f, 0.16f, 0.22f, 0.20f));
			texAccent = Solid(Accent);
			texDivider = Solid(divider);
			texTabOn = Rounded(ChipRadius, Accent);
			// 开关走「等比拉伸」而不是九宫格：贴图按 2:1 出，绘制目标的宽高也是 2:1
			// ⇒ 圆头比例天然一致，不会因为拉伸被压扁成椭圆。
			texSwitchOn = Capsule(Accent);
			texSwitchOff = Capsule(switchOffFill);
			texKnob = Circle(Dark ? new Color(0.97f, 0.98f, 1f, 1f) : Color.white);
			// 尺寸跟着字体行高走：UMM 改 UI 缩放 / 字体时这一行也跟着变。
			float line = Mathf.Max(14f, (skin.label != null) ? skin.label.lineHeight : 16f);
			SwitchHeight = Mathf.Round(line * 1.15f);
			SwitchWidth = Mathf.Round(SwitchHeight * 2f);

			// —— 样式 ——
			Card = NewStyle(skin.box);
			Card.normal.background = texCard;
			Card.border = new RectOffset(CardRadius, CardRadius, CardRadius, CardRadius);
			Card.margin = new RectOffset(0, 0, 2, 4);
			Card.padding = new RectOffset(0, 0, 2, 4);
			Card.overflow = new RectOffset(0, 0, 0, 3);

			Body = NewStyle(skin.box);
			Body.normal.background = null;
			Body.border = new RectOffset(0, 0, 0, 0);
			Body.margin = new RectOffset(0, 0, 0, 0);
			Body.padding = new RectOffset(10, 10, 2, 6);

			GroupTitle = NewStyle(skin.label);
			GroupTitle.fontStyle = FontStyle.Bold;
			GroupTitle.padding = new RectOffset(0, 0, 0, 0);
			GroupTitle.margin = new RectOffset(0, 0, 0, 0);
			GroupTitle.alignment = TextAnchor.MiddleLeft;

			GroupCount = NewStyle(skin.label);
			GroupCount.fontSize = Mathf.Max(9, GroupTitle.fontSize > 0 ? GroupTitle.fontSize - 1 : 11);
			GroupCount.normal.textColor = DimColor;
			GroupCount.alignment = TextAnchor.MiddleRight;
			GroupCount.padding = new RectOffset(0, 0, 0, 0);
			GroupCount.margin = new RectOffset(0, 0, 0, 0);

			Arrow = NewStyle(skin.label);
			Arrow.alignment = TextAnchor.MiddleCenter;
			Arrow.normal.textColor = DimColor;
			Arrow.padding = new RectOffset(0, 0, 0, 0);
			Arrow.margin = new RectOffset(0, 0, 0, 0);

			RowTitle = NewStyle(skin.label);
			RowTitle.normal.textColor = rowColor;
			RowTitle.wordWrap = true;
			RowTitle.padding = new RectOffset(0, 0, 0, 0);
			RowTitle.margin = new RectOffset(0, 0, 0, 0);

			Hint = NewStyle(skin.label);
			Hint.fontSize = Mathf.Max(9, RowTitle.fontSize > 0 ? RowTitle.fontSize - 1 : 11);
			Hint.normal.textColor = DimColor;
			Hint.wordWrap = true;
			Hint.padding = new RectOffset(0, 0, 0, 0);
			Hint.margin = new RectOffset(0, 0, 0, 0);

			Chip = NewStyle(skin.label);
			Chip.normal.background = texChip;
			Chip.border = new RectOffset(ChipRadius, ChipRadius, ChipRadius, ChipRadius);
			Chip.normal.textColor = chipFg;
			Chip.alignment = TextAnchor.MiddleCenter;
			Chip.padding = new RectOffset(9, 9, 2, 3);
			Chip.margin = new RectOffset(0, 0, 0, 0);

			ChipAccent = NewStyle(Chip);
			ChipAccent.normal.background = texChipAccent;
			ChipAccent.normal.textColor = Accent;

			// 页签用 GUILayout.Toggle 实现（选中态 = value true），所以 on* 那几组也必须
			// 一并设成同一张贴图，否则选中时会被画成 UMM 皮肤默认的勾选框底。
			TabOn = NewStyle(skin.button);
			TabOn.normal.background = texTabOn;
			TabOn.hover.background = texTabOn;
			TabOn.active.background = texTabOn;
			TabOn.onNormal.background = texTabOn;
			TabOn.onHover.background = texTabOn;
			TabOn.onActive.background = texTabOn;
			TabOn.border = new RectOffset(ChipRadius, ChipRadius, ChipRadius, ChipRadius);
			TabOn.normal.textColor = Color.white;
			TabOn.hover.textColor = Color.white;
			TabOn.active.textColor = Color.white;
			TabOn.onNormal.textColor = Color.white;
			TabOn.onHover.textColor = Color.white;
			TabOn.onActive.textColor = Color.white;
			TabOn.fontStyle = FontStyle.Bold;
			TabOn.padding = new RectOffset(13, 13, 4, 5);
			TabOn.margin = new RectOffset(0, 0, 0, 0);
			TabOn.alignment = TextAnchor.MiddleCenter;

			TabOff = NewStyle(skin.button);
			TabOff.normal.background = null;
			TabOff.hover.background = texChip;
			TabOff.active.background = texChip;
			TabOff.border = new RectOffset(ChipRadius, ChipRadius, ChipRadius, ChipRadius);
			TabOff.normal.textColor = DimColor;
			TabOff.hover.textColor = rowColor;
			TabOff.active.textColor = rowColor;
			TabOff.padding = new RectOffset(13, 13, 4, 5);
			TabOff.margin = new RectOffset(0, 0, 0, 0);
			TabOff.alignment = TextAnchor.MiddleCenter;

			Btn = NewStyle(skin.button);
			Btn.padding = new RectOffset(11, 11, 4, 5);

			BtnPrimary = NewStyle(skin.button);
			BtnPrimary.normal.background = texTabOn;
			BtnPrimary.hover.background = texTabOn;
			BtnPrimary.active.background = texTabOn;
			BtnPrimary.border = new RectOffset(ChipRadius, ChipRadius, ChipRadius, ChipRadius);
			BtnPrimary.normal.textColor = Color.white;
			BtnPrimary.hover.textColor = Color.white;
			BtnPrimary.active.textColor = Color.white;
			BtnPrimary.fontStyle = FontStyle.Bold;
			BtnPrimary.padding = new RectOffset(13, 13, 4, 5);

			ready = true;
			boundSkin = skin;
		}

		private static GUIStyle NewStyle(GUIStyle basedOn)
		{
			GUIStyle style = (basedOn != null) ? new GUIStyle(basedOn) : new GUIStyle();
			style.richText = false;
			style.wordWrap = false;
			style.clipping = TextClipping.Clip;
			return style;
		}

		// ==================== 结构：卡片 / 分组 ====================

		// v2.50.100：分组层数。OnGUI 里抛异常时，Main 靠这个数字把没关的分组收回去，
		// 否则 GUIClip 会留在栈上，Unity 报「pushing more GUIClips than popping」，
		// 游戏本体再把它当致命错误弹框。BeginCard / BeginBody / 水平分组都记在这里。
		internal static int OpenGroupCount;

		internal static void BeginCard()
		{
			Ensure();
			GUILayout.BeginVertical(Card);
			OpenGroupCount++;
		}

		internal static void EndCard()
		{
			if (OpenGroupCount > 0)
			{
				OpenGroupCount--;
			}
			GUILayout.EndVertical();
		}

		internal static void BeginBody()
		{
			GUILayout.BeginVertical(Body);
			OpenGroupCount++;
		}

		internal static void EndBody()
		{
			if (OpenGroupCount > 0)
			{
				OpenGroupCount--;
			}
			GUILayout.EndVertical();
		}

		/// <summary>
		/// 分组标题条。整条可点（点一下折叠 / 展开），返回点击后的展开状态。
		/// 自绘：只占 1 个 layout rect，比「Button + Label」省一个控件。
		/// </summary>
		internal static bool GroupHeader(string title, string countText, bool expanded)
		{
			Ensure();
			float height = Mathf.Max(22f, SwitchHeight + 8f);
			Rect row = GUILayoutUtility.GetRect(1f, height, GUILayout.ExpandWidth(true));
			Event current = Event.current;
			bool hover = (current != null) && row.Contains(current.mousePosition);
			if (hover && current.type == EventType.MouseDown && current.button == 0)
			{
				expanded = !expanded;
				current.Use();
			}

			// 左侧强调色条：展开时用强调色，收起时退成中性灰 —— 一眼看出哪组有内容。
			float barH = Mathf.Max(11f, height * 0.5f);
			GUI.DrawTexture(new Rect(row.x + 7f, row.y + (height - barH) * 0.5f, 3f, barH),
				expanded ? texBarOn : texBarOff, ScaleMode.StretchToFill);

			GUI.Label(new Rect(row.x + 14f, row.y, 14f, height), expanded ? "v" : ">", Arrow);
			float rightWidth = string.IsNullOrEmpty(countText) ? 0f : (Mathf.Min(110f, row.width * 0.34f) + 6f);
			GUI.Label(new Rect(row.x + 28f, row.y, Mathf.Max(40f, row.width - 28f - rightWidth), height),
				title, GroupTitle);
			if (rightWidth > 0f)
			{
				GUI.Label(new Rect(row.xMax - rightWidth, row.y, rightWidth - 6f, height), countText, GroupCount);
			}

			return expanded;
		}

		/// <summary>一条细分隔线（分组内容里的小节之间用）。</summary>
		internal static void Divider()
		{
			Ensure();
			Rect row = GUILayoutUtility.GetRect(1f, 7f, GUILayout.ExpandWidth(true));
			GUI.DrawTexture(new Rect(row.x, row.y + 3f, row.width, 1f), texDivider, ScaleMode.StretchToFill);
		}

		internal static void Space(float pixels)
		{
			GUILayout.Space(pixels);
		}

		// ==================== 控件 ====================

		/// <summary>
		/// 一行「胶囊开关 + 标题 + 说明」。
		/// 自绘：整行只占 1 个 layout rect（原生 Toggle + Label 是 2 个控件），
		/// 文字用 GUI.Label 直接画，不进布局系统 —— 面板打开更快，样式也完全可控。
		/// </summary>
		internal static bool Switch(bool value, string title, string hint)
		{
			return Switch(value, title, hint, true);
		}

		internal static bool Switch(bool value, string title, string hint, bool interactive)
		{
			Ensure();
			bool hasHint = !string.IsNullOrEmpty(hint);
			float titleH = Mathf.Max(SwitchHeight, (RowTitle != null) ? RowTitle.lineHeight : 16f) + 2f;
			float hintH = hasHint ? ((Hint != null) ? Hint.lineHeight : 14f) + 1f : 0f;
			float height = Mathf.Max(SwitchHeight + 6f, titleH + hintH);

			Rect row = GUILayoutUtility.GetRect(1f, height, GUILayout.ExpandWidth(true));
			float indent = Mathf.Min(60f, row.width * 0.12f);
			Rect sw = new Rect(row.x + indent, row.y + (height - SwitchHeight) * 0.5f, SwitchWidth, SwitchHeight);

			Event current = Event.current;
			if (interactive && current != null && current.type == EventType.MouseDown && current.button == 0
				&& sw.Contains(current.mousePosition))
			{
				value = !value;
				current.Use();
			}

			Color previous = GUI.color;
			if (!interactive)
			{
				GUI.color = new Color(1f, 1f, 1f, 0.45f);
			}

			GUI.DrawTexture(sw, value ? texSwitchOn : texSwitchOff, ScaleMode.StretchToFill);
			float knobSize = SwitchHeight - 4f;
			GUI.DrawTexture(new Rect(value ? (sw.xMax - knobSize - 2f) : (sw.x + 2f), sw.y + 2f, knobSize, knobSize),
				texKnob, ScaleMode.StretchToFill);

			float textX = sw.xMax + 8f;
			float textW = Mathf.Max(40f, row.xMax - textX - 8f);
			if (hasHint)
			{
				GUI.Label(new Rect(textX, row.y + 1f, textW, titleH), title, RowTitle);
				GUI.Label(new Rect(textX, row.y + titleH, textW, hintH), hint, Hint);
			}
			else
			{
				GUI.Label(new Rect(textX, row.y, textW, height), title, RowTitle);
			}

			GUI.color = previous;
			return value;
		}

		/// <summary>带标题与数值的滑块（滑块本体仍是原生控件，只是配了更好的标题层级）。</summary>
		internal static float Slider(float value, float min, float max, string title, string valueText)
		{
			Ensure();
			GUILayout.Label(title + (string.IsNullOrEmpty(valueText) ? string.Empty : "：" + valueText), RowTitle);
			float result = GUILayout.HorizontalSlider(value, min, max);
			return result;
		}

		/// <summary>小节标题（卡片内再分组时用，比如「—— 导出 ——」）。</summary>
		internal static void SectionLabel(string text)
		{
			Ensure();
			Rect row = GUILayoutUtility.GetRect(1f, Mathf.Max(20f, SwitchHeight + 6f), GUILayout.ExpandWidth(true));
			float barH = Mathf.Max(10f, row.height * 0.5f);
			GUI.DrawTexture(new Rect(row.x + 7f, row.y + (row.height - barH) * 0.5f, 2f, barH),
				texAccent, ScaleMode.StretchToFill);
			GUI.Label(new Rect(row.x + 15f, row.y, row.width - 15f, row.height), text, GroupTitle);
		}

		/// <summary>徽章（顶栏状态用）。</summary>
		internal static void ChipLabel(string text, bool accent)
		{
			Ensure();
			GUILayout.Label(text, accent ? ChipAccent : Chip);
		}

		/// <summary>
		/// 横向一排徽章（顶栏状态栏）。
		/// 自绘成一行，避免为每个徽章开一个 GUILayout 组。
		/// </summary>
		internal static void ChipRow(string[] texts, bool[] accents)
		{
			Ensure();
			if (texts == null || texts.Length == 0)
			{
				return;
			}

			float height = Mathf.Max(18f, SwitchHeight);
			Rect row = GUILayoutUtility.GetRect(1f, height, GUILayout.ExpandWidth(true));
			float x = row.xMax;
			for (int i = texts.Length - 1; i >= 0; i--)
			{
				if (string.IsNullOrEmpty(texts[i]))
				{
					continue;
				}

				GUIStyle style = ((accents != null) && (i < accents.Length) && accents[i]) ? ChipAccent : Chip;
				Vector2 size = style.CalcSize(new GUIContent(texts[i]));
				size.x = Mathf.Min(size.x, row.width * 0.5f);
				x -= size.x;
				Rect chip = new Rect(x, row.y + (row.height - size.y) * 0.5f, size.x, size.y);
				style.Draw(chip, new GUIContent(texts[i]), false, false, false, false);
				x -= 5f;
			}
		}

		/// <summary>
		/// 一行分段选择器（如「聚拢（近）/ 聚拢（远）/ 淡入」），返回选中的索引。
		/// 自绘：标题 + 整排分段只占 1 个 layout rect（原生要 N 个 Toggle）。
		/// 选中档用强调色实底（TabOn），未选用中性（TabOff）——沿用页签的两套样式。
		/// </summary>
		internal static int Segmented(string title, string[] labels, int selected)
		{
			Ensure();
			if (labels == null || labels.Length == 0)
			{
				return selected;
			}

			bool hasTitle = !string.IsNullOrEmpty(title);
			float titleH = hasTitle ? (Mathf.Max(SwitchHeight, (RowTitle != null) ? RowTitle.lineHeight : 16f) + 2f) : 0f;
			float segH = Mathf.Max(22f, SwitchHeight + 6f);
			Rect row = GUILayoutUtility.GetRect(1f, titleH + segH, GUILayout.ExpandWidth(true));
			if (hasTitle)
			{
				GUI.Label(new Rect(row.x, row.y, row.width, titleH), title, RowTitle);
			}

			const float gap = 4f;
			float segW = (row.width - gap * (labels.Length - 1)) / labels.Length;
			Event current = Event.current;
			for (int i = 0; i < labels.Length; i++)
			{
				Rect seg = new Rect(row.x + i * (segW + gap), row.y + titleH, segW, segH);
				bool on = (i == selected);
				bool hover = (current != null) && seg.Contains(current.mousePosition);
				if (hover && current.type == EventType.MouseDown && current.button == 0)
				{
					selected = i;
					current.Use();
				}

				GUIStyle style = on ? TabOn : TabOff;
				style.Draw(seg, new GUIContent(labels[i]), hover, hover, on, false);
			}

			return selected;
		}

		/// <summary>一行说明文字（不缩进）。</summary>
		internal static void Hint_Label(string text)
		{
			Ensure();
			GUILayout.Label(text, Hint);
		}

		// ==================== 贴图生成 ====================

		private static Texture2D NewTex(int width, int height)
		{
			Texture2D tex = new Texture2D(width, height, TextureFormat.RGBA32, false);
			tex.hideFlags = HideFlags.HideAndDontSave;
			tex.filterMode = FilterMode.Bilinear;
			tex.wrapMode = TextureWrapMode.Clamp;
			tex.anisoLevel = 0;
			owned.Add(tex);
			return tex;
		}

		private static Texture2D Solid(Color color)
		{
			Texture2D tex = NewTex(1, 1);
			tex.SetPixel(0, 0, color);
			tex.Apply();
			return tex;
		}

		/// <summary>
		/// 圆角矩形（九宫格）：size = 2r+4，四角是半径 r 的圆，中间 4px 供拉伸。
		/// 抗锯齿靠圆边 1px 的覆盖率过渡（IMGUI 没有 MSAA 可用）。
		/// </summary>
		private static Texture2D Rounded(int radius, Color fill)
		{
			int size = radius * 2 + 4;
			Texture2D tex = NewTex(size, size);
			Color32[] pixels = new Color32[size * size];
			for (int y = 0; y < size; y++)
			{
				for (int x = 0; x < size; x++)
				{
					float dx = Mathf.Max(radius - (x + 0.5f), (x + 0.5f) - (size - radius), 0f);
					float dy = Mathf.Max(radius - (y + 0.5f), (y + 0.5f) - (size - radius), 0f);
					float dist = Mathf.Sqrt(dx * dx + dy * dy);
					Color color = fill;
					color.a *= Mathf.Clamp01(radius - dist + 0.5f);
					pixels[y * size + x] = color;
				}
			}

			tex.SetPixels32(pixels);
			tex.Apply();
			return tex;
		}

		/// <summary>圆角矩形 + 1px 描边（卡片用）。</summary>
		private static Texture2D RoundedBordered(int radius, Color fill, Color border, float borderWidth)
		{
			int size = radius * 2 + 4;
			Texture2D tex = NewTex(size, size);
			Color32[] pixels = new Color32[size * size];
			for (int y = 0; y < size; y++)
			{
				for (int x = 0; x < size; x++)
				{
					float dx = Mathf.Max(radius - (x + 0.5f), (x + 0.5f) - (size - radius), 0f);
					float dy = Mathf.Max(radius - (y + 0.5f), (y + 0.5f) - (size - radius), 0f);
					float dist = Mathf.Sqrt(dx * dx + dy * dy);
					// 四条直边也要描边（那里 dist 恒为 0）。
					float edge = Mathf.Min(
						Mathf.Min(x + 0.5f, size - (x + 0.5f)),
						Mathf.Min(y + 0.5f, size - (y + 0.5f)));
					bool isBorder = (dist > radius - borderWidth) || (edge <= borderWidth);
					Color color = isBorder ? border : fill;
					color.a *= Mathf.Clamp01(radius - dist + 0.5f);
					pixels[y * size + x] = color;
				}
			}

			tex.SetPixels32(pixels);
			tex.Apply();
			return tex;
		}

		/// <summary>
		/// 胶囊（开关轨道）。固定按 2:1 出图，绘制时目标也是 2:1 ⇒ 等比拉伸不变形。
		/// 之所以不做九宫格：开关高度就是「字体行高的 1.15 倍」，UMM 改 UI 缩放后
		/// 目标尺寸会变，而九宫格的 border 是固定像素数，很容易超过目标尺寸的一半
		/// （Unity 在那种情况下会退化成直角），等比拉伸没有这个问题。
		/// </summary>
		private static Texture2D Capsule(Color fill)
		{
			const int height = 32;
			const int width = 64;
			const float radius = height * 0.5f;
			Texture2D tex = NewTex(width, height);
			Color32[] pixels = new Color32[width * height];
			for (int y = 0; y < height; y++)
			{
				for (int x = 0; x < width; x++)
				{
					float dx = Mathf.Max(radius - (x + 0.5f), (x + 0.5f) - (width - radius), 0f);
					float dy = radius - (y + 0.5f);
					float dist = Mathf.Sqrt(dx * dx + dy * dy);
					Color color = fill;
					color.a *= Mathf.Clamp01(radius - dist + 0.5f);
					pixels[y * width + x] = color;
				}
			}

			tex.SetPixels32(pixels);
			tex.Apply();
			return tex;
		}

		/// <summary>实心圆（开关上的小球）。32px 够大，绘制时按行高缩放仍平滑。</summary>
		private static Texture2D Circle(Color fill)
		{
			const int size = 32;
			const float radius = size * 0.5f;
			Texture2D tex = NewTex(size, size);
			Color32[] pixels = new Color32[size * size];
			for (int y = 0; y < size; y++)
			{
				for (int x = 0; x < size; x++)
				{
					float dx = x + 0.5f - radius;
					float dy = y + 0.5f - radius;
					float dist = Mathf.Sqrt(dx * dx + dy * dy);
					Color color = fill;
					color.a *= Mathf.Clamp01(radius - dist + 0.5f);
					pixels[y * size + x] = color;
				}
			}

			tex.SetPixels32(pixels);
			tex.Apply();
			return tex;
		}
	}
}
