using System;
using System.Reflection;
using HarmonyLib;

namespace ADOFAIMemorySwitches
{
	// v2.50.109：XP 世界的谱面/音乐/贴图没有随游戏发布，原生 EnterLevel("XP-1") 会在
	// LevelData.LoadLevel() 里对 Resources.Load<TextAsset>("InternalLevels/XP/sub1").text
	// 空引用。这里按「调用点」把 XP 的资源请求转到同属 Crown 岛、levelSource=Mixed 的 XO：
	//   scnGame.LoadAndPlayLevel   → 局部 levelPath  XP-1 -> XO-1（谱面 + 地面材质）
	//   AudioManager.FindOrLoad... → 局部 internalLevelName XP -> XO（歌曲）
	//   TextureManager.LoadTexture / scnGame.UpdateVideo → 调用期间临时切 GCS.internalLevelName
	// 全局 GCS.internalLevelName 始终是 XP-1，所以关卡 ID、进度仍算 XP。
	//
	// 这不是「恢复原版 XP 官谱」：原谱数据不存在。只改运行期局部变量，不碰磁盘、WorldMetadata、
	// 谱面文件和游戏本体。旧版 Harmony 无法 patch 泛型 Resources.Load<T>，故走非泛型调用点。
	internal static class HiddenWorldResourceRedirect
	{
		internal const string VirtualWorld = "XP";
		internal const string DonorWorld = "XO";

		private static readonly BindingFlags PublicStatic = BindingFlags.Public | BindingFlags.Static;

		private static bool installed;
		private static int patchedMethods;
		private static FieldInfo internalLevelNameField;
		private static string savedInternalName;
		private static int swapDepth;

		// 探测「XP 原生数据是否存在」时必须绕开重定向，否则会把 XO 的谱面误判成 XP 真谱。
		internal static bool Suppressed;

		internal static bool Installed => installed;

		private static bool IsVirtual(string key)
		{
			return !string.IsNullOrEmpty(key) && key.StartsWith(VirtualWorld + "-", StringComparison.Ordinal);
		}

		private static string ToDonor(string key)
		{
			return DonorWorld + key.Substring(VirtualWorld.Length);
		}

		private static MethodInfo FindMethod(string typeName, string methodName, int parameterCount)
		{
			Type type = AccessTools.TypeByName(typeName);
			if (type == null)
			{
				return null;
			}
			foreach (MethodInfo method in type.GetMethods(PublicStatic | BindingFlags.NonPublic | BindingFlags.Instance))
			{
				if (method.Name == methodName && method.GetParameters().Length == parameterCount)
				{
					return method;
				}
			}
			return null;
		}

		private static int Patch(Harmony harmony, MethodInfo target, string prefixName, string postfixName)
		{
			if (target == null)
			{
				return 0;
			}
			try
			{
				HarmonyMethod prefix = prefixName == null ? null : new HarmonyMethod(typeof(HiddenWorldResourceRedirect), prefixName);
				HarmonyMethod postfix = postfixName == null ? null : new HarmonyMethod(typeof(HiddenWorldResourceRedirect), postfixName);
				harmony.Patch(target, prefix: prefix, postfix: postfix);
				return 1;
			}
			catch (Exception e)
			{
				Main.LogDev("[XP 资源] 补丁 " + target.Name + " 失败：" + e.GetType().Name);
				return 0;
			}
		}

		internal static void Install(Harmony harmony)
		{
			if (installed || harmony == null)
			{
				return;
			}
			try
			{
				int count = 0;
				count += Patch(harmony, FindMethod("scnGame", "LoadAndPlayLevel", 1), "LoadAndPlayLevelPrefix", null);
				count += Patch(harmony, FindMethod("AudioManager", "FindOrLoadAudioClip", 3), "AudioPrefix", null);
				count += Patch(harmony, FindMethod("TextureManager", "LoadTexture", 3), "GlobalSwapPrefix", "GlobalSwapPostfix");
				count += Patch(harmony, FindMethod("scnGame", "UpdateVideo", 0), "GlobalSwapPrefix", "GlobalSwapPostfix");
				patchedMethods = count;
				installed = count >= 2;
				Main.LogDev("[XP 资源] 已安装 " + patchedMethods + "/4 个调用点重定向；XP -> " + DonorWorld
					+ "（仅运行期局部变量，不改文件）" + (installed ? "。" : "；少于 2 个，XP 入口禁用。"));
			}
			catch (Exception e)
			{
				installed = false;
				Main.LogDev("[XP 资源] 安装异常：" + e.GetType().Name + " " + e.Message + "；XP 入口禁用。");
			}
		}

		private static void LoadAndPlayLevelPrefix(ref string levelPath)
		{
			if (Suppressed || !IsVirtual(levelPath))
			{
				return;
			}
			string redirected = ToDonor(levelPath);
			Main.LogDev("[XP 资源] 关卡数据 " + levelPath + " -> " + redirected);
			levelPath = redirected;
		}

		private static void AudioPrefix(ref string internalLevelName)
		{
			if (Suppressed || !IsVirtual(internalLevelName))
			{
				return;
			}
			string redirected = ToDonor(internalLevelName);
			if (redirectsLogged < 4)
			{
				redirectsLogged++;
				Main.LogDev("[XP 资源] 音频世界 " + internalLevelName + " -> " + redirected);
			}
			internalLevelName = redirected;
		}

		private static int redirectsLogged;

		private static FieldInfo InternalLevelNameField
		{
			get
			{
				if (internalLevelNameField == null)
				{
					Type gcs = AccessTools.TypeByName("GCS");
					if (gcs != null)
					{
						internalLevelNameField = gcs.GetField("internalLevelName", PublicStatic);
					}
				}
				return internalLevelNameField;
			}
		}

		private static string CurrentInternalName
		{
			get
			{
				FieldInfo fieldInfo = InternalLevelNameField;
				return fieldInfo == null ? null : fieldInfo.GetValue(null) as string;
			}
			set
			{
				FieldInfo fieldInfo = InternalLevelNameField;
				if (fieldInfo != null)
				{
					fieldInfo.SetValue(null, value);
				}
			}
		}

		private static void GlobalSwapPrefix()
		{
			if (Suppressed)
			{
				return;
			}
			string current = CurrentInternalName;
			if (!IsVirtual(current))
			{
				return;
			}
			if (swapDepth == 0)
			{
				savedInternalName = current;
			}
			swapDepth++;
			CurrentInternalName = ToDonor(current);
		}

		private static void GlobalSwapPostfix()
		{
			if (swapDepth == 0)
			{
				return;
			}
			swapDepth--;
			if (swapDepth == 0)
			{
				CurrentInternalName = savedInternalName;
				savedInternalName = null;
			}
		}
	}
}
