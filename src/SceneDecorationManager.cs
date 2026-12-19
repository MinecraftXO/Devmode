using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.SceneManagement;
using HarmonyLib;

namespace ADOFAIMemorySwitches
{
    internal static class SceneDecorationManager
    {
        private static readonly Dictionary<int, bool> originalEnabled = new Dictionary<int, bool>();
        private static string status = string.Empty;

        internal static string Status => status;

        internal static void DrawGUI()
        {
            GUILayout.Label("当前场景 Unity 照片 / 装饰");
            GUILayout.Label("可编辑对象数：" + FindDecorations().Count);
            GUILayout.BeginHorizontal();
            if (GUILayout.Button("隐藏全部")) HideAll();
            if (GUILayout.Button("恢复显示")) RestoreAll();
            if (GUILayout.Button("删除全部")) DeleteAll();
            GUILayout.EndHorizontal();
            GUILayout.Label("删除会直接移除当前场景对象，建议先备份或使用隐藏。", GUI.skin.label);
            if (!string.IsNullOrEmpty(status)) GUILayout.Label(status);
        }

        internal static void RestoreAll()
        {
            foreach (KeyValuePair<int, bool> pair in originalEnabled)
            {
                SpriteRenderer renderer = FindRenderer(pair.Key);
                if (renderer != null) renderer.enabled = pair.Value;
            }
            originalEnabled.Clear();
            status = "已恢复当前场景照片显示。";
        }

        private static void HideAll()
        {
            int count = 0;
            foreach (SpriteRenderer renderer in FindDecorations())
            {
                if (!originalEnabled.ContainsKey(renderer.GetInstanceID()))
                    originalEnabled[renderer.GetInstanceID()] = renderer.enabled;
                renderer.enabled = false;
                count++;
            }
            status = "已隐藏 " + count + " 个照片/装饰。";
        }

        private static void DeleteAll()
        {
            int count = 0;
            foreach (SpriteRenderer renderer in FindDecorations())
            {
                if (renderer != null)
                {
                    UnityEngine.Object.Destroy(renderer.gameObject);
                    count++;
                }
            }
            originalEnabled.Clear();
            status = "已删除 " + count + " 个照片/装饰；该操作不会自动恢复。";
        }

        private static List<SpriteRenderer> FindDecorations()
        {
            var result = new List<SpriteRenderer>();
            Scene scene = SceneManager.GetActiveScene();
            Type floorType = AccessTools.TypeByName("scrFloor");
            Type planetType = AccessTools.TypeByName("scrPlanet");
            foreach (SpriteRenderer renderer in UnityEngine.Object.FindObjectsOfType<SpriteRenderer>())
            {
                if (renderer == null || renderer.gameObject.scene != scene)
                    continue;
                if (floorType != null && renderer.GetComponentInParent(floorType) != null)
                    continue;
                if (planetType != null && renderer.GetComponentInParent(planetType) != null)
                    continue;
                if (renderer.GetComponentInParent<Canvas>() != null)
                    continue;
                result.Add(renderer);
            }
            return result;
        }

        private static SpriteRenderer FindRenderer(int id)
        {
            foreach (SpriteRenderer renderer in UnityEngine.Object.FindObjectsOfType<SpriteRenderer>())
                if (renderer != null && renderer.GetInstanceID() == id) return renderer;
            return null;
        }
    }
}