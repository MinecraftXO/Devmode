using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace ADOFAIMemorySwitches
{
    internal static class EditorPhotoOverlay
    {
        private static string pendingManifest;
        private static string activeManifest;
        private static OverlayBehaviour behaviour;
        private static readonly MethodInfo textureLoadImage = typeof(ImageConversion).GetMethod("LoadImage", new[] { typeof(Texture2D), typeof(byte[]), typeof(bool) });

        internal static int Configure(string manifestPath)
        {
            pendingManifest = manifestPath;
            EnsureHost();
            return CountEntries(manifestPath);
        }

        internal static void Update()
        {
            if (behaviour == null)
                return;
            behaviour.SetVisible(SceneManager.GetActiveScene().name == "scnEditor" ? pendingManifest : null);
        }

        internal static void Dispose()
        {
            pendingManifest = null;
            activeManifest = null;
            if (behaviour != null)
                UnityEngine.Object.Destroy(behaviour.gameObject);
            behaviour = null;
        }

        private static void EnsureHost()
        {
            if (behaviour != null)
                return;
            var host = new GameObject("devmode.EditorPhotoOverlay");
            UnityEngine.Object.DontDestroyOnLoad(host);
            behaviour = host.AddComponent<OverlayBehaviour>();
        }

        private static int CountEntries(string manifestPath)
        {
            return File.Exists(manifestPath) ? File.ReadAllLines(manifestPath).Length : 0;
        }

        private sealed class OverlayBehaviour : MonoBehaviour
        {
            private readonly List<Entry> entries = new List<Entry>();
            private bool visible;

            internal void SetVisible(string manifestPath)
            {
                visible = !string.IsNullOrEmpty(manifestPath);
                if (visible && !string.Equals(activeManifest, manifestPath, StringComparison.Ordinal))
                {
                    activeManifest = manifestPath;
                    LoadEntries(manifestPath);
                }
            }

            private void LoadEntries(string manifestPath)
            {
                GUI.depth = -1000;
                foreach (Entry entry in entries)
                    UnityEngine.Object.Destroy(entry.Texture);
                entries.Clear();
                if (!File.Exists(manifestPath))
                    return;
                string directory = Path.GetDirectoryName(manifestPath);
                foreach (string line in File.ReadAllLines(manifestPath))
                {
                    string[] fields = line.Split('\t');
                    if (fields.Length < 7 || string.IsNullOrWhiteSpace(fields[2]))
                        continue;
                    string path = Path.Combine(directory, fields[2]);
                    if (!File.Exists(path))
                        continue;
                    var texture = new Texture2D(2, 2, TextureFormat.RGBA32, false);
                    if (!LoadImage(texture, File.ReadAllBytes(path)))
                    {
                        UnityEngine.Object.Destroy(texture);
                        continue;
                    }
                    entries.Add(new Entry
                    {
                        Texture = texture,
                        X = ReadNumber(fields, 3),
                        Y = ReadNumber(fields, 4),
                        Width = Mathf.Clamp(texture.width * ReadNumber(fields, 5, 100f) / 100f, 8f, Screen.width * 2f),
                        Height = Mathf.Clamp(texture.height * ReadNumber(fields, 6, 100f) / 100f, 8f, Screen.height * 2f),
                        Rotation = ReadNumber(fields, 7)
                    });
                }
            }

            private static bool LoadImage(Texture2D texture, byte[] bytes)
            {
                if (textureLoadImage == null)
                    return false;
                return (bool)textureLoadImage.Invoke(null, new object[] { texture, bytes, false });
            }

            private void OnGUI()
            {
                if (!visible || Event.current.type != EventType.Repaint)
                    return;
                GUI.depth = -1000;
                foreach (Entry entry in entries)
                {
                    float x = Screen.width * 0.5f + entry.X - entry.Width * 0.5f;
                    float y = Screen.height * 0.5f - entry.Y - entry.Height * 0.5f;
                    Matrix4x4 previous = GUI.matrix;
                    GUIUtility.RotateAroundPivot(entry.Rotation, new Vector2(x + entry.Width * 0.5f, y + entry.Height * 0.5f));
                    GUI.DrawTexture(new Rect(x, y, entry.Width, entry.Height), entry.Texture);
                    GUI.matrix = previous;
                }
            }

            private static float ReadNumber(string[] fields, int index, float fallback = 0f)
            {
                float value;
                return index < fields.Length && float.TryParse(fields[index], NumberStyles.Float, CultureInfo.InvariantCulture, out value) ? value : fallback;
            }
        }

        private sealed class Entry
        {
            internal Texture2D Texture;
            internal float X;
            internal float Y;
            internal float Width;
            internal float Height;
            internal float Rotation;
        }
    }
}
