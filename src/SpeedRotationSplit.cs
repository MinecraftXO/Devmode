using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Reflection;

namespace ADOFAIMemorySwitches
{
	// v2.50.65：把同一格上的「速度(SetSpeed)」与「轨道旋转(MoveTrack 带 rotationOffset)」拆到不同格子上，
	// **绝对时刻（节奏）保持不变**。用户口径：「设置如果速度和旋转在一个格子上，就想办法把他们分在
	// 不同的格子上，节奏不变」「自动挑相邻最空的格子」。
	//
	// 为什么编辑器里挤一格难受：事件指示器是按 angleOffset 沿 EventCircle 逐个 Instantiate 的
	// （反编译 41213-41225，同格事件竖排堆在圆环上），一格同时挤着「速度 + 轨道旋转 + 变色」时
	// 图标叠在一起，既难点又难看。
	//
	// 为什么只能挪 MoveTrack、SetSpeed 必须留在原格（全部反编译坐实）：
	//   ① SetSpeed 的 angleOffset 有硬门槛 —— ApplyCoreEventsToFloors 23422
	//      `bool num51 = angleOffset > 0f && angleOffset <= num42`（num42 = 该格角度跨度）。
	//      不在 (0, 跨度] 内的 SetSpeed 在该格**不生效**；编辑器写值时也硬 clamp 到 [0, 跨度]
	//      （175913-175920 `Mathf.Clamp(obj, 0f, num3)`）。跨格必然要负 ao 或超跨度 ao ⇒ 一挪就失效。
	//   ② MoveTrack 的 angleOffset 毫无限制：ApplyEvent 23524-23525 统一
	//      `SetStartTime(bpm, angleOffset + offset)`，SetStartTime（71141-71145）=
	//      `所在格 entryTime + ao/180 × 60/(bpm × 该格 speed)`，线性、无 clamp，负值 = 提前生效。
	//
	// 时刻补偿（用游戏自己的公式）：T = entry(格) + ao/180 × beatSec(格)，
	//   beatSec(格) = 60/(levelData.bpm × 该格 speed)（ApplyEvent 的 bpm 实参就是 levelData.bpm，22451）。
	//   事件从 N 挪到 M ⇒ ao' = (T − entry(M)) / beatSec(M) × 180。
	//   entry/beatSec 都得逐格递推（speed 受 SetSpeed 影响），所以下面自建时间轴，
	//   递推口径与 BeatLockRetile.ComputeEntryTimes（换算自检已验证）**逐行一致**。
	//
	// 作用格不变：MoveTrack 靠 startTile/endTile 定位轨道，格式 `[偏移, "Start"]` 是**绝对格号**
	//   （IDFromTile：`Start => tile.Item1`，23560），与事件所在格无关 ⇒ 挪格天然安全。
	//   写成 "ThisTile"（相对本格，缺省值）时挪格会改作用目标 ⇒ **跳过不拆**（保守：
	//   宁可少拆也不改作者演出）。实测自制谱全是 Start 形式。
	//
	// 选格（用户口径「自动挑相邻最空的格子」）：N±1、N±2 里挑当前事件数最少的；
	//   |ao'| > MaxAngleOffset 的候选弃用（避免指示器被甩到圆盘外）；并列时按 +1 → −1 → +2 → −2。
	//   涉及「格内分段变速」的格（该格有 0 < ao ≤ 跨度的 SetSpeed，23422 的 flag14）一律跳过 ——
	//   那种情况下 floor.speed ≠ 累积 ratio，beatSec 对不上，补了也漂。
	internal static class SpeedRotationSplit
	{
		internal sealed class Options
		{
			internal bool Enabled = true;

			// 候选邻格搜索半径（±1、±2）。±2 是为了让「隔一格」的空位也能用上。
			internal int SearchRange = 2;

			// 补偿后的 |angleOffset| 上限（度）。超过就别搬——指示器位置会跑出圆盘。
			internal double MaxAngleOffset = 360.0;
		}

		internal sealed class Result
		{
			internal bool Ok;
			internal string Message = string.Empty;
			internal int Candidates;
			internal int Split;
			internal int SkippedRelativeTile;
			internal int SkippedSegmented;
			internal int SkippedNoSlot;
			internal int ConvertedTiles;
			internal double MaxDriftSeconds;
		}

		private sealed class SpeedInfo
		{
			internal double AngleOffset;
			internal bool IsMultiplier;
			internal double Value;
		}

		private sealed class Axis
		{
			internal int Count;
			internal double[] Beats;
			internal double[] Entry;      // Entry[f] = 第 f 格进入时刻（秒）
			internal double[] CurBpm;     // 第 f 格入口处的有效 BPM
			internal bool[] Segmented;    // 该格是否有「格内分段」SetSpeed（flag14）

			internal double BeatSec(int f)
			{
				return 60.0 / CurBpm[f];
			}
		}

		internal static Result Run(object levelData, List<float> angleList, Options options)
		{
			Result result = new Result();
			if (options == null || !options.Enabled)
			{
				result.Ok = true;
				result.Message = "速度/旋转拆格：已关闭。";
				return result;
			}

			if (levelData == null || angleList == null || angleList.Count < 2)
			{
				result.Ok = true;
				result.Message = "速度/旋转拆格：没有可拆的谱面。";
				return result;
			}

			int n = angleList.Count;
			IList events = GameBindings.GetLevelEvents(levelData);
			if (events == null)
			{
				result.Ok = false;
				result.Message = "速度/旋转拆格：读不到事件表。";
				return result;
			}

			// ---- 事件普查（与 BeatLockRetile.Run 同口径）----
			HashSet<int> twirls = new HashSet<int>();
			Dictionary<int, List<SpeedInfo>> speeds = new Dictionary<int, List<SpeedInfo>>();
			Dictionary<int, List<object>> pauses = new Dictionary<int, List<object>>();
			Dictionary<int, List<object>> byFloor = new Dictionary<int, List<object>>();
			Dictionary<int, int> planetAt = new Dictionary<int, int>();
			foreach (object action in events)
			{
				string type = GameBindings.GetActionEventType(action);
				int floor = GameBindings.GetActionFloor(action);
				if (type == "Twirl")
				{
					twirls.Add(floor);
				}
				else if (type == "MultiPlanet")
				{
					planetAt[floor] = ParsePlanets(GameBindings.GetActionValue(action, "planets"));
				}
				else if (type == "SetSpeed" && InRange(floor, n))
				{
					if (!speeds.TryGetValue(floor, out List<SpeedInfo> list))
					{
						list = new List<SpeedInfo>();
						speeds[floor] = list;
					}

					string speedType = (GameBindings.GetActionValue(action, "speedType") ?? string.Empty).ToString();
					bool isMult = speedType.IndexOf("multiplier", StringComparison.OrdinalIgnoreCase) >= 0;
					double value = isMult
						? GameBindings.GetActionDouble(action, "bpmMultiplier", 1.0)
						: GameBindings.GetActionDouble(action, "beatsPerMinute", 120.0);
					list.Add(new SpeedInfo
					{
						AngleOffset = GameBindings.GetActionDouble(action, "angleOffset", 0.0),
						IsMultiplier = isMult,
						Value = value
					});
				}
				else if (type == "Pause" && InRange(floor, n))
				{
					if (!pauses.TryGetValue(floor, out List<object> list))
					{
						list = new List<object>();
						pauses[floor] = list;
					}

					list.Add(action);
				}

				if (!InRange(floor, n))
				{
					continue;
				}

				if (!byFloor.TryGetValue(floor, out List<object> floorEvents))
				{
					floorEvents = new List<object>();
					byFloor[floor] = floorEvents;
				}

				floorEvents.Add(action);
			}

			Axis axis = BuildAxis(angleList, twirls, planetAt, speeds, pauses, levelData);

			// ---- 逐格找「速度 + 轨道旋转」并拆 ----
			int range = Math.Max(1, options.SearchRange);
			List<int> order = new List<int>();
			for (int k = 1; k <= range; k++)
			{
				order.Add(k);      // 往后优先（ao' 为负，指示器仍在圆环上）
				order.Add(-k);
			}

			List<int> floors = new List<int>(byFloor.Keys);
			floors.Sort();
			foreach (int f in floors)
			{
				List<object> floorEvents = byFloor[f];
				bool hasSpeed = false;
				object moveEvent = null;
				bool moveIsRelative = false;
				foreach (object ev in floorEvents)
				{
					string type = GameBindings.GetActionEventType(ev);
					if (type == "SetSpeed")
					{
						hasSpeed = true;
						continue;
					}

					if (type != "MoveTrack" || !GameBindings.ActionHasKey(ev, "rotationOffset") || moveEvent != null)
					{
						continue;
					}

					// 模组自己插入的事件（搬格 devmode-reloc 等）不拆 —— 那是功能的一部分，
					// 不是「作者把速度和旋转放一格」的问题。
					string tag = GameBindings.GetActionText(ev, "eventTag");
					if (!string.IsNullOrEmpty(tag) && tag.StartsWith("devmode", StringComparison.OrdinalIgnoreCase))
					{
						continue;
					}

					moveEvent = ev;
					moveIsRelative = !TileIsAbsolute(ev, "startTile") || !TileIsAbsolute(ev, "endTile");
				}

				if (!hasSpeed || moveEvent == null)
				{
					continue;
				}

				result.Candidates++;

				if (axis.Segmented[f])
				{
					result.SkippedSegmented++;
					continue;
				}

				double aoOld = GameBindings.GetActionDouble(moveEvent, "angleOffset", 0.0);
				double beatOld = axis.BeatSec(f);
				double timeOld = axis.Entry[f] + aoOld / 180.0 * beatOld;

				int bestFloor = -1;
				int bestCount = int.MaxValue;
				double bestAo = 0.0;
				foreach (int delta in order)
				{
					int m = f + delta;
					if (!InRange(m, n) || axis.Segmented[m])
					{
						continue;
					}

					double aoNew = (timeOld - axis.Entry[m]) / axis.BeatSec(m) * 180.0;
					if (Math.Abs(aoNew) > options.MaxAngleOffset)
					{
						continue;
					}

					int count = byFloor.TryGetValue(m, out List<object> list) ? list.Count : 0;
					if (count >= bestCount)
					{
						continue;
					}

					bestCount = count;
					bestFloor = m;
					bestAo = aoNew;
				}

				if (bestFloor < 0)
				{
					result.SkippedNoSlot++;
					continue;
				}

				// 相对本格（ThisTile / 缺省）写法：先把 startTile/endTile 固化成**绝对格号**
				// （偏移 + 原所在格 f），这样事件挪到 bestFloor 之后轨道作用格仍然是原来那几格 ——
				// 等价变换（IDFromTile 的 `Start => tile.Item1` 分支，23560）。转换失败就不拆。
				if (moveIsRelative)
				{
					if (!TryPinTilesAbsolute(moveEvent, f))
					{
						result.SkippedRelativeTile++;
						continue;
					}

					result.ConvertedTiles++;
				}

				if (!GameBindings.SetActionFloor(moveEvent, bestFloor))
				{
					result.SkippedNoSlot++;
					continue;
				}

				GameBindings.SetActionValue(moveEvent, "angleOffset", (float)bestAo);
				floorEvents.Remove(moveEvent);
				if (!byFloor.TryGetValue(bestFloor, out List<object> target))
				{
					target = new List<object>();
					byFloor[bestFloor] = target;
				}

				target.Add(moveEvent);
				result.Split++;

				double timeNew = axis.Entry[bestFloor] + bestAo / 180.0 * axis.BeatSec(bestFloor);
				double drift = Math.Abs(timeNew - timeOld);
				if (drift > result.MaxDriftSeconds)
				{
					result.MaxDriftSeconds = drift;
				}
			}

			result.Ok = true;
			result.Message = "速度/旋转拆格：同格 " + result.Candidates + " 处 → 拆开 " + result.Split
				+ " 处（相对本格轨道已固化绝对格号 " + result.ConvertedTiles
				+ "；跳过 转换失败 " + result.SkippedRelativeTile
				+ " / 格内分段变速 " + result.SkippedSegmented
				+ " / 无合适邻格 " + result.SkippedNoSlot + "），时刻偏差 ≤ "
				+ result.MaxDriftSeconds.ToString("0.00e+0", CultureInfo.InvariantCulture) + " s。";
			return result;
		}

		// ---- 时间轴：entry 时刻 + 每格有效 BPM（beatSec = 60 / 有效 BPM）----
		// 递推口径与 BeatLockRetile.ComputeEntryTimes 逐行一致（那边被换算自检验过偏差 0.00%）。
		private static Axis BuildAxis(List<float> angleList, HashSet<int> twirls, Dictionary<int, int> planetAt,
			Dictionary<int, List<SpeedInfo>> speeds, Dictionary<int, List<object>> pauses, object levelData)
		{
			Axis axis = new Axis();
			int n = angleList.Count;
			axis.Count = n;
			axis.Beats = BeatLockRetile.ComputeBeats(angleList.ToArray(), twirls, BuildPlanetsAt(planetAt, n));
			axis.Entry = new double[n + 1];
			axis.CurBpm = new double[n];
			axis.Segmented = new bool[n];

			double baseBpm = GameBindings.GetSongBpm(levelData);
			double curBpm = baseBpm <= 0.0 ? 120.0 : baseBpm;
			double t = 0.0;
			axis.Entry[0] = 0.0;
			for (int f = 0; f < n; f++)
			{
				List<SpeedInfo> items = new List<SpeedInfo>();
				if (speeds.TryGetValue(f, out List<SpeedInfo> here))
				{
					items.AddRange(here);
				}

				// 同格事件按 angleOffset 稳定排序后依序生效（游戏 / BeatLockRetile 同口径：
				// 同一 ao 的先后会决定 BPM 连乘次序，所以必须稳定，不能用 List.Sort）。
				items.SortStable((a, b) => a.AngleOffset.CompareTo(b.AngleOffset));
				foreach (SpeedInfo si in items)
				{
					curBpm = si.IsMultiplier ? curBpm * si.Value : si.Value;
				}

				double extra = 0.0;
				if (pauses.TryGetValue(f, out List<object> pauseList))
				{
					foreach (object pa in pauseList)
					{
						extra += GameBindings.GetActionDouble(pa, "duration", 0.0);
					}
				}

				// 格内分段变速（游戏 23422 的 flag14：0 < ao ≤ 该格跨度 ⇒ floor.speed ≠ 累积 ratio）。
				double span = angleList[f] >= 998.5f ? 360.0 : axis.Beats[f] * 180.0;
				foreach (SpeedInfo si in items)
				{
					if (si.AngleOffset > 0.0 && si.AngleOffset <= span)
					{
						axis.Segmented[f] = true;
						break;
					}
				}

				axis.CurBpm[f] = curBpm;
				t += (axis.Beats[f] + extra) * 60.0 / curBpm;
				axis.Entry[f + 1] = t;
			}

			return axis;
		}

		private static int[] BuildPlanetsAt(Dictionary<int, int> planetAt, int n)
		{
			int[] planetsAt = new int[n];
			int cur = 2;
			for (int f = 0; f < n; f++)
			{
				if (planetAt.TryGetValue(f, out int p))
				{
					cur = p;
				}

				planetsAt[f] = cur;
			}

			return planetsAt;
		}

		// startTile / endTile 是否已经是「绝对格号」写法（[N, "Start"]）。
		// 运行时 data 里存的是 System.Tuple<int, TileRelativeTo>（LevelEvent.GetTile 走 Get<T>），
		// 缺省键 ≡ [0, "ThisTile"] = 相对本格。
		private static bool TileIsAbsolute(object action, string key)
		{
			object raw = GameBindings.GetActionValue(action, key);
			if (raw == null)
			{
				return false;
			}

			FieldInfo item2 = raw.GetType().GetField("Item2");
			object relativeTo = item2?.GetValue(raw);
			return relativeTo != null
				&& string.Equals(relativeTo.ToString(), "Start", StringComparison.Ordinal);
		}

		// 把 startTile / endTile 从「相对本格」固化成「绝对格号」：[偏移, ThisTile] → [偏移 + 原格号, Start]。
		// 事件挪到别的格子后轨道作用格不变（IDFromTile：`ThisTile => tileID + 偏移`，
		// `Start => 格号`，23557-23562），是严格等价变换。写回同一种 Tuple 类型，
		// 编码器照样输出 [N, "Start"]（既有成品谱里全是这个形状）。
		private static bool TryPinTilesAbsolute(object action, int floor)
		{
			return TryPinOneTile(action, "startTile", floor) && TryPinOneTile(action, "endTile", floor);
		}

		private static bool TryPinOneTile(object action, string key, int floor)
		{
			object raw = GameBindings.GetActionValue(action, key);
			int offset = 0;
			if (raw != null)
			{
				if (TileIsAbsolute(action, key))
				{
					return true;    // 本来就是绝对格号
				}

				FieldInfo item1 = raw.GetType().GetField("Item1");
				object value = item1?.GetValue(raw);
				if (value == null)
				{
					return false;
				}

				try
				{
					offset = Convert.ToInt32(value, CultureInfo.InvariantCulture);
				}
				catch (Exception)
				{
					return false;
				}
			}

			object absolute = MakeTileValue(offset + floor, TileRelativeToStart);
			if (absolute == null)
			{
				return false;
			}

			GameBindings.SetActionValue(action, key, absolute);
			return true;
		}

		// TileRelativeTo { ThisTile = 0, Start = 1, End = 2 }（反编译 36445-36450）
		private const int TileRelativeToStart = 1;

		private static object MakeTileValue(int absolute, int relativeToOrdinal)
		{
			try
			{
				Type relativeToType = HarmonyLib.AccessTools.TypeByName("TileRelativeTo");
				if (relativeToType == null)
				{
					return null;
				}

				Type tupleType = typeof(Tuple<,>).MakeGenericType(typeof(int), relativeToType);
				return Activator.CreateInstance(tupleType, absolute, Enum.ToObject(relativeToType, relativeToOrdinal));
			}
			catch (Exception)
			{
				return null;
			}
		}

		private static int ParsePlanets(object raw)
		{
			if (raw == null)
			{
				return 2;
			}

			try
			{
				return Convert.ToInt32(raw, CultureInfo.InvariantCulture);
			}
			catch (Exception)
			{
				return 2;
			}
		}

		private static bool InRange(int floor, int n)
		{
			return floor >= 0 && floor < n;
		}

		// 稳定插入排序：同 angleOffset 的事件必须保持原有先后（游戏对同 ao 的连乘次序敏感）。
		private static void SortStable<T>(this List<T> list, Comparison<T> comparison)
		{
			for (int i = 1; i < list.Count; i++)
			{
				T item = list[i];
				int j = i - 1;
				while (j >= 0 && comparison(item, list[j]) < 0)
				{
					list[j + 1] = list[j];
					j--;
				}

				list[j + 1] = item;
			}
		}
	}
}
