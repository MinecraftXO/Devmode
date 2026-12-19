using System;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
	// v2.50.64：让 UMM 设置面板「打开更快」——把中文字形提前栅格化。
	//
	// 现象：按 Ctrl+F12 第一次打开 UMM 面板（尤其第一次展开 devmode 设置页）会卡一下。
	//
	// 根因（反编译 UnityModManager.dll 坐实）：UMM 的界面字体是 UI.ScaleGUI 里现造的动态字体——
	//     GUI.skin.font = Font.CreateDynamicFontFromOSFont(Params.UIFont, Scale(globalFontSize));
	//   Params.UIFont 默认 "Arial"（UI.mDefaultFont），globalFontSize 默认 13。
	//   Arial 里没有汉字 ⇒ 界面上每个汉字都要现场向系统字体回退取形、栅格化、写进字体图集
	//   （图集满了还要扩容 + 重传 GPU 纹理）。本模组的面板是满屏中文（五个页签 + 几十行说明），
	//   第一次打开要一口气栅格化近千个字形 ⇒ 那一两帧肉眼可见地卡。
	//
	// 做法：UMM 把字体设成了**全局** GUI.skin.font，我们在自己的 OnGUI 里读到的就是同一个
	//   Font 实例；把面板会用到的字符（UmmFontPrewarmText.Characters，由
	//   tools/_gen_umm_prewarm_chars.py 从源码字符串字面量扫出来）**分帧**提前
	//   RequestCharactersInTexture 进去。字形先在图集里躺好，打开时就没有那笔集中开销。
	//   分帧（每帧 CharsPerFrame 个）而不是一次性做完，是为了把开销摊到打开面板之前的
	//   空闲帧上，避免预热本身又制造一次卡顿。
	//
	// 边界情况：
	//   · UMM 的 UI 还没 Init（GUI.skin.font 还是内置 Arial）时也可能预热一次；UMM Init 换了
	//     新 Font 后 ReferenceEquals 判据会发现，自动重新预热一遍（代价只有几十毫秒，摊在分帧里）。
	//   · 用户在 UMM 设置里换字体、或改 UI 缩放 → 新 Font 实例 → 同样自动重来。
	//   · 预热期间用户已经把面板打开了 → 让位（这次的栅格化该花在用户眼前），面板关掉后继续。
	//   · 预热失败不打扰用户：游戏渲染时自己会补字形，顶多还是原来那点卡。
	internal sealed class UmmFontPrewarmer : MonoBehaviour
	{
		// 每帧预热多少个字符。833 个字符 → 18 帧（约 0.3 秒）做完，
		// 单帧栅格化开销压在几毫秒量级，玩家感觉不到。
		private const int CharsPerFrame = 48;

		// 加载后先等一会儿：UMM 自己的 UI 比我们早 Init，但留点余量，别和游戏启动抢帧。
		private const float StartDelaySeconds = 1.5f;

		// 距上次面板绘制小于这个时间 = 面板正开着，预热让位。
		private const float PanelActiveSeconds = 0.6f;

		private Font prewarmedFont;
		private int nextIndex;
		private int frames;
		private float readyAt;
		private bool logged;

		private void Awake()
		{
			readyAt = Time.realtimeSinceStartup + StartDelaySeconds;
		}

		private void OnGUI()
		{
			Event current = Event.current;
			if (current == null || current.type != EventType.Repaint)
			{
				// Layout 阶段不做（真正的栅格化在 Repaint 时才有意义）
				return;
			}

			Font font = (GUI.skin != null) ? GUI.skin.font : null;
			if (font == null)
			{
				return;
			}

			string chars = UmmFontPrewarmText.Characters;
			if (string.IsNullOrEmpty(chars))
			{
				return;
			}

			if (ReferenceEquals(font, prewarmedFont) && nextIndex >= chars.Length)
			{
				// 当前字体已经全部预热过，且字体没被换掉 —— 只剩一次引用比较的开销
				return;
			}

			if (Time.realtimeSinceStartup < readyAt)
			{
				return;
			}

			if (!Main.Enabled)
			{
				return;
			}

			if (Time.realtimeSinceStartup - Main.LastUmmGuiRealtime < PanelActiveSeconds)
			{
				// 面板开着：不抢帧
				return;
			}

			if (!ReferenceEquals(font, prewarmedFont))
			{
				// UMM Init 换了字体 / 用户改了字体或 UI 缩放：针对新实例从头再来
				prewarmedFont = font;
				nextIndex = 0;
				frames = 0;
				logged = false;
			}

			int count = Mathf.Min(CharsPerFrame, chars.Length - nextIndex);
			string chunk = chars.Substring(nextIndex, count);
			nextIndex += count;
			frames++;

			try
			{
				// size 传 0 = 用字体默认字号，与 GUI.skin.label / button（fontSize 都是 0）
				// 渲染时的取值一致，字形能直接命中。
				font.RequestCharactersInTexture(chunk, 0, FontStyle.Normal);
			}
			catch (Exception)
			{
				// 预热不是关键路径：失败就放弃，渲染时游戏自己会补
				nextIndex = chars.Length;
				return;
			}

			if (nextIndex >= chars.Length && !logged)
			{
				logged = true;
				string fontName = (font.fontNames != null && font.fontNames.Length > 0) ? font.fontNames[0] : "?";
				Main.LogDev("UMM 面板字体预热完成：" + chars.Length + " 个字符 / " + frames + " 帧（字体 " + fontName + "）→ 打开面板不再现场栅格化字形");
			}
		}
	}
}
