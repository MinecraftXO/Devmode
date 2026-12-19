using System;
using System.Collections;
using System.Collections.Generic;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 独立叠加层：
    //   - 延迟自动校准向导：内置节拍器（程序生成 click）+ 敲击采样，算出偏移并写入 Persistence/currentPreset
    //   - 谱面内笔记图层：游玩时把笔记显示在对应楼层上方
    internal sealed class UnconnectedOverlay : MonoBehaviour
    {
        internal static UnconnectedOverlay Instance;

        internal bool IsOpen => calibOpen;

        // ---- 校准 ----
        private bool calibOpen;
        private bool calibRunning;
        private AudioSource calibSource;
        private AudioClip calibClip;
        private double calibStartDsp;
        private double nextBeatDsp;
        private double interval = 0.5;
        private readonly List<double> tapOffsets = new List<double>();
        private Rect calibWindow = new Rect(320f, 90f, 430f, 330f);

        // ---- 反射 ----
        private static bool bound;
        private static PropertyInfo scInstance;
        private static FieldInfo scGameworld;
        private static FieldInfo scCurrentFloor;
        private static PropertyInfo lmInstance;
        private static FieldInfo lmListFloors;

        private static bool notesDirty = true;
        private static string lastNotesRaw;
        private static readonly Dictionary<int, string> notes = new Dictionary<int, string>();

        private void Awake()
        {
            Instance = this;
        }

        private void OnDestroy()
        {
            if (Instance == this)
                Instance = null;
            StopCalib();
        }

        internal void ToggleCalibration()
        {
            calibOpen = !calibOpen;
            if (!calibOpen)
                StopCalib();
        }

        private static void Bind()
        {
            if (bound)
                return;
            bound = true;
            Type scType = AccessTools.TypeByName("scrController");
            if (scType != null)
            {
                scInstance = AccessTools.Property(scType, "instance");
                scGameworld = AccessTools.Field(scType, "gameworld");
                scCurrentFloor = AccessTools.Field(scType, "currentFloorID");
            }
            Type lmType = AccessTools.TypeByName("scrLevelMaker");
            if (lmType != null)
            {
                lmInstance = AccessTools.Property(lmType, "instance");
                lmListFloors = AccessTools.Field(lmType, "listFloors");
            }
        }

        private void Update()
        {
            if (!Main.Enabled)
                return;
            if (calibRunning)
                UpdateCalib();
        }

        private void OnGUI()
        {
            if (!Main.Enabled)
                return;
            Settings s = Main.Settings;
            if (s == null)
                return;
            if (s.EnableAccessibility && s.EnableLevelNotes)
                DrawNotesOverlay();
            if (calibOpen)
                calibWindow = GUI.Window(GetInstanceID() ^ 0x51ab, calibWindow, DrawCalibWindow, "延迟自动校准向导");
        }

        // ---------------- 校准 ----------------

        private void StartCalib()
        {
            if (calibSource == null)
            {
                calibSource = gameObject.AddComponent<AudioSource>();
                calibSource.playOnAwake = false;
                calibSource.spatialBlend = 0f;
                calibSource.volume = 0.6f;
            }
            if (calibClip == null)
                calibClip = MakeClick();
            calibSource.clip = calibClip;
            interval = 60.0 / Mathf.Clamp(Main.Settings.CalibrationBpm, 40f, 300f);
            tapOffsets.Clear();
            calibStartDsp = AudioSettings.dspTime + 0.6;
            nextBeatDsp = calibStartDsp;
            calibRunning = true;
        }

        private void StopCalib()
        {
            calibRunning = false;
            if (calibSource != null && calibSource.isPlaying)
                calibSource.Stop();
        }

        private void UpdateCalib()
        {
            double dsp = AudioSettings.dspTime;
            if (dsp + 0.08 >= nextBeatDsp)
            {
                try
                {
                    calibSource.PlayScheduled(nextBeatDsp);
                }
                catch (Exception)
                {
                }
                nextBeatDsp += interval;
            }

            if (Input.GetKeyDown(KeyCode.Space) && dsp >= calibStartDsp - 0.05)
            {
                double n = Math.Round((dsp - calibStartDsp) / interval);
                double beat = calibStartDsp + n * interval;
                if (n >= 0 && Math.Abs(dsp - beat) < interval * 0.5)
                    tapOffsets.Add(dsp - beat);
            }
        }

        private static AudioClip MakeClick()
        {
            const int sr = 44100;
            int n = sr / 40;
            float[] data = new float[n];
            for (int i = 0; i < n; i++)
            {
                float t = (float)i / sr;
                float env = (float)Math.Exp(-t * 160f);
                data[i] = env * 0.7f * Mathf.Sin(2f * Mathf.PI * 1760f * t);
            }
            AudioClip clip = AudioClip.Create("devmode_calib_click", n, 1, sr, false);
            MethodInfo setData = typeof(AudioClip).GetMethod("SetData", new[] { typeof(float[]), typeof(int) });
            if (setData != null)
                setData.Invoke(clip, new object[] { data, 0 });
            return clip;
        }

        private void DrawCalibWindow(int id)
        {
            Settings s = Main.Settings;
            GUILayout.BeginVertical();

            GUILayout.Label("说明：先测「敲击/视觉」延迟。开始后每拍会响一声，");
            GUILayout.Label("请跟着节拍按【空格】，多按几次再取平均。");
            GUILayout.Space(4f);

            GUILayout.BeginHorizontal();
            GUILayout.Label("节拍 BPM");
            s.CalibrationBpm = GUILayout.HorizontalSlider(s.CalibrationBpm, 60f, 240f);
            GUILayout.Label(((int)s.CalibrationBpm).ToString());
            GUILayout.EndHorizontal();

            GUILayout.BeginHorizontal();
            if (!calibRunning)
            {
                if (GUILayout.Button("开始校准"))
                    StartCalib();
            }
            else
            {
                if (GUILayout.Button("停止"))
                    StopCalib();
            }
            if (GUILayout.Button("清空采样"))
                tapOffsets.Clear();
            GUILayout.EndHorizontal();

            double mean = 0.0;
            double sd = 0.0;
            int count = tapOffsets.Count;
            if (count > 0)
            {
                for (int i = 0; i < count; i++)
                    mean += tapOffsets[i];
                mean /= count;
                for (int i = 0; i < count; i++)
                {
                    double d = tapOffsets[i] - mean;
                    sd += d * d;
                }
                sd = Math.Sqrt(sd / count);
            }

            GUILayout.Label("采样数：" + count);
            GUILayout.Label("平均偏移：" + (mean * 1000.0).ToString("0.0") + " ms");
            GUILayout.Label("标准差：" + (sd * 1000.0).ToString("0.0") + " ms");

            GUILayout.Space(4f);
            GUILayout.Label("当前写入值——输入延迟：" + s.CalibrationInputOffsetMs + " ms  视觉延迟：" + s.CalibrationVisualOffsetMs + " ms");
            s.CalibrationInputOffsetMs = (int)GUILayout.HorizontalSlider(s.CalibrationInputOffsetMs, -300f, 300f);
            s.CalibrationVisualOffsetMs = (int)GUILayout.HorizontalSlider(s.CalibrationVisualOffsetMs, -300f, 300f);

            GUILayout.BeginHorizontal();
            if (GUILayout.Button("采用平均偏移（输入）") && count > 0)
                s.CalibrationInputOffsetMs = (int)Math.Round(mean * 1000.0);
            if (GUILayout.Button("清零"))
            {
                s.CalibrationInputOffsetMs = 0;
                s.CalibrationVisualOffsetMs = 0;
            }
            GUILayout.EndHorizontal();

            GUILayout.Label("提示：需勾选上方『延迟校准』开关才会写入游戏。");
            if (GUILayout.Button("关闭窗口"))
            {
                calibOpen = false;
                StopCalib();
            }

            GUILayout.EndVertical();
            GUI.DragWindow(new Rect(0f, 0f, 10000f, 22f));
        }

        // ---------------- 笔记图层 ----------------

        private static readonly Dictionary<int, string> emptyNotes = new Dictionary<int, string>();

        private Dictionary<int, string> GetNotes()
        {
            string raw = Main.Settings.LevelNotesData ?? string.Empty;
            if (raw == lastNotesRaw && !notesDirty)
                return notes;
            lastNotesRaw = raw;
            notesDirty = false;
            notes.Clear();
            string[] lines = raw.Split(new char[] { '\n', '\r' }, StringSplitOptions.RemoveEmptyEntries);
            foreach (string line in lines)
            {
                int bar = line.IndexOf('|');
                if (bar <= 0)
                    continue;
                int floor;
                if (!int.TryParse(line.Substring(0, bar).Trim(), out floor))
                    continue;
                string text = line.Substring(bar + 1).Trim();
                if (text.Length > 0)
                    notes[floor] = text;
            }
            return notes;
        }

        private void DrawNotesOverlay()
        {
            Bind();
            if (scInstance == null || scGameworld == null || scCurrentFloor == null || lmInstance == null || lmListFloors == null)
                return;
            object ctrl = scInstance.GetValue(null, null);
            if (ctrl == null || (ctrl is UnityEngine.Object co && co == null))
                return;
            if (!Convert.ToBoolean(scGameworld.GetValue(ctrl)))
                return;

            Dictionary<int, string> map = GetNotes();
            if (map.Count == 0)
                return;

            object lm = lmInstance.GetValue(null, null);
            if (lm == null || (lm is UnityEngine.Object lo && lo == null))
                return;
            IList floors = lmListFloors.GetValue(lm) as IList;
            if (floors == null || floors.Count == 0)
                return;

            Camera cam = Camera.main;
            if (cam == null)
                return;

            int cur = Convert.ToInt32(scCurrentFloor.GetValue(ctrl));
            int from = Math.Max(0, cur - 2);
            int to = Math.Min(floors.Count - 1, cur + 14);
            GUIStyle style = null;
            for (int i = from; i <= to; i++)
            {
                string text;
                if (!map.TryGetValue(i, out text) || string.IsNullOrEmpty(text))
                    continue;
                object floor = floors[i];
                Component comp = floor as Component;
                if (comp == null)
                    continue;
                Vector3 sp = cam.WorldToScreenPoint(comp.transform.position);
                if (sp.z < 0f)
                    continue;
                float gx = sp.x;
                float gy = Screen.height - sp.y;
                if (style == null)
                {
                    style = new GUIStyle(GUI.skin.label);
                    style.alignment = TextAnchor.MiddleCenter;
                    style.normal.textColor = Color.yellow;
                }
                GUI.Label(new Rect(gx - 100f, gy - 46f, 200f, 22f), text, style);
            }
        }
    }
}
