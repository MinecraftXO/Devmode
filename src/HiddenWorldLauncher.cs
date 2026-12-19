using System;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
	// v2.50.108：WorldMetadata 里三个「非常规世界」的可玩入口。
	//
	// WorldMetadata（与 9/12 快照逐字节相同）里有 3 个被排除/未构建/未安装的条目：
	//   T6  index=106, levelCount=1, island=Taro, exclude=true  → levelSource 默认 Scenes，
	//       但 Addressables 目录里没有 T6-1 场景，硬进只会白屏。
	//   XP  index=57,  levelCount=1, doNotBuild=true, Mixed     → 需要 InternalLevels/XP/sub1。
	//   1EX index=201, levelCount=1, isDLC(Vega), Files        → 需要 DLC 里的 InternalLevels/1EX/sub1。
	// 它们不是「藏起来的新官谱」：159 份内嵌谱面指纹与 9/12 快照完全一致，本地化也没有对应标题。
	//
	// 因此入口的策略是：先按游戏的原生路径探测谱面是否真的存在；存在就玩真关，
	// 不存在就用一张现成官谱当替身，并在面板与日志里明确标注「替身谱面」，绝不伪装成新官谱。
	// 探测只在点击时做，不在加载/每帧做；任何异常都 fail open，绝不让面板崩。
	internal static class HiddenWorldLauncher
	{
		internal sealed class Target
		{
			internal readonly string Id;
			internal readonly string World;
			internal readonly string Reason;

			internal Target(string id, string world, string reason)
			{
				Id = id;
				World = world;
				Reason = reason;
			}
		}

		internal static readonly Target[] Targets =
		{
			new Target("T6-1", "T6", "exclude=true，目录无 T6-1 场景"),
			new Target("XP-1", "XP", "doNotBuild=true，需 InternalLevels/XP/sub1"),
			new Target("1EX-1", "1EX", "DLC(Vega)，需 InternalLevels/1EX/sub1")
		};

		// 替身必须选一个「确确实实能用同样路径加载」的官谱：世界 1 是 Mixed，sub1 存在。
		private const string FallbackId = "1-1";

		private static MethodInfo enterLevelMethod;
		private static Type controllerType;

		internal static string Status { get; private set; } = "未启动；点任一按钮探测并进入。";

		// 面板每帧都会问一次「有没有真谱面」，Resources.Load 绝不能每帧跑：结果缓存，
		// 只在点「重新探测」时失效。控件数恒定，符合 IMGUI 两趟一致的要求。
		private static readonly bool?[] probeCache = new bool?[Targets.Length];

		internal static void RefreshProbe()
		{
			for (int i = 0; i < probeCache.Length; i++)
			{
				probeCache[i] = null;
			}
			Status = "已重新探测三个世界的谱面可用性。";
		}

		internal static bool HasRealChartCached(int index)
		{
			if (index < 0 || index >= Targets.Length)
			{
				return false;
			}
			if (!probeCache[index].HasValue)
			{
				probeCache[index] = HasRealChart(Targets[index]);
			}
			return probeCache[index].Value;
		}

		internal static bool HasRealChart(Target target)
		{
			if (target == null)
			{
				return false;
			}
			bool previous = HiddenWorldResourceRedirect.Suppressed;
			HiddenWorldResourceRedirect.Suppressed = true;
			try
			{
				TextAsset asset = Resources.Load<TextAsset>("InternalLevels/" + target.World + "/sub1");
				return asset != null && !string.IsNullOrEmpty(asset.text) && asset.text.Contains("angleData");
			}
			catch (Exception)
			{
				return false;
			}
			finally
			{
				HiddenWorldResourceRedirect.Suppressed = previous;
			}
		}

		internal static string Launch(int index)
		{
			if (index < 0 || index >= Targets.Length)
			{
				return Status;
			}
			Target target = Targets[index];
			if (target.World == HiddenWorldResourceRedirect.VirtualWorld)
			{
				try
				{
					if (!HiddenWorldResourceRedirect.Installed)
					{
						Status = "进入失败：XP 资源重定向未安装，原生入口会因缺少 XP 资源而崩溃。";
					}
					else if (!CallEnterLevel(target.Id))
					{
						Status = "进入失败：找不到 scrController.EnterLevel（游戏版本不匹配）。";
					}
					else
					{
						Status = "XP-1：已启用资源重定向（谱面/音乐/贴图取 " + HiddenWorldResourceRedirect.DonorWorld
							+ "），以 XP 关卡 ID 进入；这不是原始 XP 官谱。";
					}
				}
				catch (Exception e)
				{
					Status = "进入异常：" + e.GetType().Name + " " + e.Message;
				}
				Main.LogDev("[隐藏世界入口] " + Status);
				return Status;
			}
			bool real = HasRealChart(target);
			string actual = real ? target.Id : FallbackId;
			try
			{
				if (!CallEnterLevel(actual))
				{
					Status = "进入失败：找不到 scrController.EnterLevel（游戏版本不匹配）。";
				}
				else if (real)
				{
					Status = target.Id + "：探测到真谱面（" + target.World + "/sub1），已请求进入。";
				}
				else
				{
					Status = "替身谱面：" + target.Id + " 无可用谱面（" + target.Reason + "），改玩 " + FallbackId
						+ "。这不是新官谱。";
				}
			}
			catch (Exception e)
			{
				Status = "进入异常：" + e.GetType().Name + " " + e.Message;
			}
			Main.LogDev("[隐藏世界入口] " + Status);
			return Status;
		}

		private static bool CallEnterLevel(string worldAndLevel)
		{
			if (enterLevelMethod == null || controllerType == null)
			{
				controllerType = AccessTools.TypeByName("scrController");
				if (controllerType == null)
				{
					return false;
				}
				enterLevelMethod = AccessTools.Method(controllerType, "EnterLevel", new[] { typeof(string), typeof(bool) });
				if (enterLevelMethod == null)
				{
					return false;
				}
			}
			object controller = GetController();
			if (controller == null)
			{
				return false;
			}
			enterLevelMethod.Invoke(controller, new object[] { worldAndLevel, false });
			return true;
		}

		private static object GetController()
		{
			try
			{
				Type adoBase = AccessTools.TypeByName("ADOBase");
				PropertyInfo prop = adoBase?.GetProperty("controller", BindingFlags.Public | BindingFlags.Static);
				if (prop != null)
				{
					return prop.GetValue(null);
				}
				FieldInfo field = adoBase?.GetField("controller", BindingFlags.Public | BindingFlags.Static);
				if (field != null)
				{
					return field.GetValue(null);
				}
			}
			catch (Exception)
			{
				// 落到下面的按类型查找
			}
			UnityEngine.Object found = UnityEngine.Object.FindObjectOfType(controllerType);
			return found;
		}
	}
}
