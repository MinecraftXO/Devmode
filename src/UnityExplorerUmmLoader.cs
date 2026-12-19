using System;
using System.IO;
using System.Reflection;
using UnityEngine;
using UnityModManagerNet;

namespace ADOFAIMemorySwitches
{
    internal sealed class UnityExplorerUmmLoader
    {
        private readonly UnityModManager.ModEntry modEntry;
        private object instance;

        internal UnityExplorerUmmLoader(UnityModManager.ModEntry modEntry) { this.modEntry = modEntry; }

        internal void Initialize()
        {
            string path = Path.Combine(modEntry.Path, "UnityExplorer.STANDALONE.Mono.dll");
            if (!File.Exists(path))
            {
                modEntry.Logger.Warning("未找到 UnityExplorer.STANDALONE.Mono.dll，已跳过 UnityExplorer 初始化。");
                return;
            }
            Assembly assembly = Assembly.LoadFrom(path);
            Type loader = assembly.GetType("UnityExplorer.ExplorerStandalone", true);
            MethodInfo create = loader.GetMethod("CreateInstance", new[] { typeof(Action<string, LogType>), typeof(string) });
            string managed = Path.Combine(Path.GetDirectoryName(Application.dataPath) ?? string.Empty,
                Path.GetFileName(Application.dataPath) + "_Data", "Managed");
            instance = create.Invoke(null, new object[] { (Action<string, LogType>)Log, managed });
            Log("UnityExplorer 已通过 UMM 入口初始化。", LogType.Log);
        }

        internal void Update() { }
        internal void Shutdown() { instance = null; }

        private void Log(string message, LogType type)
        {
            if (type == LogType.Error || type == LogType.Exception) modEntry.Logger.Error("[UnityExplorer] " + message);
            else if (type == LogType.Warning) modEntry.Logger.Warning("[UnityExplorer] " + message);
            else modEntry.Logger.Log("[UnityExplorer] " + message);
        }
    }
}
