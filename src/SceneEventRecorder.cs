using System;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal sealed class SceneEventRecorder
    {
        internal sealed class Snapshot
        {
            internal Vector3 Position;
            internal Vector3 Scale;
            internal float Rotation;
            internal Color Color;
            internal bool Visible;
        }

        internal sealed class Change
        {
            internal int Floor;
            internal Snapshot State;
        }

        private readonly Dictionary<int, Snapshot> initial = new Dictionary<int, Snapshot>();
        private readonly Dictionary<int, Snapshot> latest = new Dictionary<int, Snapshot>();
        private readonly Dictionary<int, List<Change>> changes = new Dictionary<int, List<Change>>();
        private readonly UnityModManager.ModEntry.ModLogger logger;
        private string sceneName;
        private int maxFloor = -1;
        private int lowestObservedFloor = int.MaxValue;
        private int highestObservedFloor = -1;
        private int observedFrames;
        private bool observedFromStart;
        private int completionFrames;
        private bool completionConsumed;        private Type planetType;
        private Type floorType;
        private FieldInfo currentFloorField;
        private FieldInfo sequenceField;

        internal SceneEventRecorder(UnityModManager.ModEntry.ModLogger logger)
        {
            this.logger = logger;
        }

        internal void Observe()
        {
            if (!OfficialEditorService.IsCurrentSceneOfficialCopyCandidate())
            {
                Reset(null);
                return;
            }
            Scene scene = SceneManager.GetActiveScene();
            if (!string.Equals(sceneName, scene.name, StringComparison.Ordinal))
                Reset(scene.name);

            int floor = GetCurrentFloor(scene);
            maxFloor = Math.Max(maxFloor, FindMaxFloor(scene));
            if (floor >= 0)
            {
                observedFrames++;
                lowestObservedFloor = Math.Min(lowestObservedFloor, floor);
                highestObservedFloor = Math.Max(highestObservedFloor, floor);
                observedFromStart = observedFromStart || floor <= Math.Max(3, maxFloor / 20);
            }

            // Some special scenes keep decorative planets near the last tile. Do not
            // export after seeing one of those: wait until a run has begun near tile 0
            // and later advanced to the real final tile.
            bool reachedRealEnd = observedFromStart && maxFloor > 0
                && highestObservedFloor >= maxFloor - 1 && floor >= maxFloor - 1;
            completionFrames = reachedRealEnd ? completionFrames + 1 : 0;            foreach (SpriteRenderer renderer in Resources.FindObjectsOfTypeAll<SpriteRenderer>())
            {
                if (renderer == null || renderer.gameObject.scene != scene || !SceneResourceExporter.IsExportableDecoration(renderer))
                    continue;
                int id = renderer.GetInstanceID();
                Snapshot state = Read(renderer);
                if (!initial.ContainsKey(id))
                {
                    initial.Add(id, state);
                    latest.Add(id, state);
                    continue;
                }
                Snapshot previous = latest[id];
                if (floor >= 0 && Changed(previous, state))
                {
                    List<Change> history;
                    if (!changes.TryGetValue(id, out history))
                    {
                        history = new List<Change>();
                        changes.Add(id, history);
                    }
                    if (history.Count == 0 || history[history.Count - 1].Floor != floor)
                        history.Add(new Change { Floor = floor, State = state });
                    else
                        history[history.Count - 1] = new Change { Floor = floor, State = state };
                }
                latest[id] = state;
            }
        }

        internal bool TryConsumeCompletedSimulation()
        {
            if (completionConsumed || completionFrames < 15)
                return false;
            completionConsumed = true;
            return true;
        }
        internal Snapshot GetInitial(int rendererId)
        {
            Snapshot snapshot;
            return initial.TryGetValue(rendererId, out snapshot) ? snapshot : null;
        }

        internal IList<Change> GetChanges(int rendererId)
        {
            List<Change> history;
            return changes.TryGetValue(rendererId, out history) ? history : (IList<Change>)new Change[0];
        }

        internal void WriteReport(string directory, string prefix)
        {
            var report = new System.Text.StringBuilder();
            report.AppendLine("scene=" + (sceneName ?? string.Empty));
            report.AppendLine("trackedDecorations=" + initial.Count);
            report.AppendLine("observedFrames=" + observedFrames);
            report.AppendLine("lowestObservedFloor=" + (lowestObservedFloor == int.MaxValue ? -1 : lowestObservedFloor));
            report.AppendLine("highestObservedFloor=" + highestObservedFloor);
            report.AppendLine("observedFromStart=" + observedFromStart);
            int count = 0;
            foreach (KeyValuePair<int, List<Change>> entry in changes)
            {
                foreach (Change change in entry.Value)
                {
                    report.Append(entry.Key).Append('\t').Append(change.Floor).Append('\t')
                        .Append(change.State.Position.x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture)).Append(',')
                        .Append(change.State.Position.y.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture)).Append('\t')
                        .Append(change.State.Rotation.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture)).Append('\t')
                        .Append(change.State.Scale.x.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture)).Append(',')
                        .Append(change.State.Scale.y.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture)).Append('\t')
                        .Append(change.State.Visible ? "visible" : "hidden").AppendLine();
                    count++;
                }
            }
            System.IO.File.WriteAllText(System.IO.Path.Combine(directory, prefix + "_detected-events.txt"), report.ToString());
            logger.Log("运行时事件记录：跟踪 " + initial.Count + " 个装饰，识别 " + count + " 次变化。");
        }

        private void Reset(string nextScene)
        {
            if (sceneName == nextScene)
                return;
            sceneName = nextScene;
            initial.Clear();
            latest.Clear();
            changes.Clear();
            maxFloor = -1;
            lowestObservedFloor = int.MaxValue;
            highestObservedFloor = -1;
            observedFrames = 0;
            observedFromStart = false;
            completionFrames = 0;
            completionConsumed = false;        }

        private int FindMaxFloor(Scene scene)
        {
            try
            {
                if (floorType == null)
                    floorType = AccessTools.TypeByName("scrFloor");
                if (sequenceField == null && floorType != null)
                    sequenceField = AccessTools.Field(floorType, "seqID");
                if (floorType == null || sequenceField == null)
                    return -1;
                int maximum = -1;
                foreach (UnityEngine.Object item in Resources.FindObjectsOfTypeAll(floorType))
                {
                    Component floor = item as Component;
                    if (floor != null && floor.gameObject.scene == scene)
                        maximum = Math.Max(maximum, Convert.ToInt32(sequenceField.GetValue(floor)));
                }
                return maximum;
            }
            catch (Exception)
            {
                return -1;
            }
        }
        private int GetCurrentFloor(Scene scene)
        {
            try
            {
                if (planetType == null)
                {
                    planetType = AccessTools.TypeByName("scrPlanet");
                    floorType = AccessTools.TypeByName("scrFloor");
                    currentFloorField = planetType == null ? null : AccessTools.Field(planetType, "currfloor");
                    sequenceField = floorType == null ? null : AccessTools.Field(floorType, "seqID");
                }
                if (planetType == null || currentFloorField == null || sequenceField == null)
                    return -1;
                int minimumFloor = int.MaxValue;
                foreach (UnityEngine.Object item in Resources.FindObjectsOfTypeAll(planetType))
                {
                    Component planet = item as Component;
                    if (planet == null || planet.gameObject.scene != scene || !planet.gameObject.activeInHierarchy)
                        continue;
                    Component floor = currentFloorField.GetValue(planet) as Component;
                    if (floor != null)
                        minimumFloor = Math.Min(minimumFloor, Convert.ToInt32(sequenceField.GetValue(floor)));
                }
                if (minimumFloor != int.MaxValue)
                    return minimumFloor;            }
            catch (Exception)
            {
                // A scene can be rebuilding its planets during a transition.
            }
            return -1;
        }

        private static Snapshot Read(SpriteRenderer renderer)
        {
            return new Snapshot
            {
                Position = renderer.transform.position,
                Scale = renderer.transform.lossyScale,
                Rotation = renderer.transform.eulerAngles.z,
                Color = renderer.color,
                Visible = renderer.enabled && renderer.gameObject.activeInHierarchy && renderer.color.a > 0.001f
            };
        }

        private static bool Changed(Snapshot left, Snapshot right)
        {
            // 记录「位置 / 缩放 / 旋转 / 可见性」四类变化。只记旋转会让场景里拖动的装饰
            // 整段丢失（导出后什么事件都没有，表现为「移动装饰没用」）。
            if (Mathf.Abs(Mathf.DeltaAngle(left.Rotation, right.Rotation)) > 0.1f)
                return true;
            if (Vector3.Distance(left.Position, right.Position) > 0.01f)
                return true;
            if (Mathf.Abs(left.Scale.x - right.Scale.x) > Mathf.Abs(left.Scale.x) * 0.01f + 0.001f
                || Mathf.Abs(left.Scale.y - right.Scale.y) > Mathf.Abs(left.Scale.y) * 0.01f + 0.001f)
                return true;
            return left.Visible != right.Visible;
        }
    }
}