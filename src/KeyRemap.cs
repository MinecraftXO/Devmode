using System;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 完整按键重映射。
    // 引擎的键盘输入（RDInputType_Keyboard）走 Unity 传统 Input + 硬编码按键数组，
    // 不走 Rewired。这里直接 Harmony 拦截它的按键判定方法：
    //   Main(ButtonState)    -> 主键（游戏内“任意键命中”判定用这个计数）
    //   Action1/Action2(...) -> 左右手键（2P 分键用）
    //   Confirm(...)         -> 确认键
    // 仅当“可访问性总开关 + 按键重映射”同时开启时生效，关闭即还原为原版行为。
    internal static class KeyRemap
    {
        internal static bool Enabled;

        internal static KeyCode[] LeftKeys = new KeyCode[0];
        internal static KeyCode[] RightKeys = new KeyCode[0];
        internal static KeyCode[] ConfirmKeys = new KeyCode[0];

        private static string lastSig;

        internal static void Apply(Settings s)
        {
            Enabled = s.EnableAccessibility && s.EnableKeyRemap;
            string sig = (s.RemapLeftKeys ?? "") + "|" + (s.RemapRightKeys ?? "") + "|" + (s.RemapConfirmKeys ?? "");
            if (sig == lastSig)
                return;
            lastSig = sig;
            LeftKeys = Parse(s.RemapLeftKeys);
            RightKeys = Parse(s.RemapRightKeys);
            ConfirmKeys = Parse(s.RemapConfirmKeys);
        }

        internal static void Restore()
        {
            Enabled = false;
        }

        private static KeyCode[] Parse(string csv)
        {
            if (string.IsNullOrEmpty(csv))
                return new KeyCode[0];
            string[] parts = csv.Split(new char[] { ',', ';', ' ', '|', '\n', '\r', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            var list = new System.Collections.Generic.List<KeyCode>(parts.Length);
            foreach (string raw in parts)
            {
                KeyCode kc;
                if (Enum.TryParse<KeyCode>(raw.Trim(), true, out kc))
                    list.Add(kc);
            }
            return list.ToArray();
        }

        // state: 0=WentDown, 1=WentUp, 2=IsDown, 3=IsUp（对应引擎 ButtonState 枚举顺序）
        private static bool Check(KeyCode k, int state)
        {
            switch (state)
            {
                case 2: return Input.GetKey(k);
                case 1: return Input.GetKeyUp(k);
                case 3: return !Input.GetKey(k);
                default: return Input.GetKeyDown(k);
            }
        }

        internal static bool AnyKey(KeyCode[] keys, int state)
        {
            if (keys == null)
                return false;
            for (int i = 0; i < keys.Length; i++)
            {
                if (Check(keys[i], state))
                    return true;
            }
            return false;
        }

        private static int CountKeys(KeyCode[] keys, int state)
        {
            if (keys == null)
                return 0;
            int n = 0;
            for (int i = 0; i < keys.Length; i++)
            {
                if (Check(keys[i], state))
                    n++;
            }
            return n;
        }

        // 游戏内主键 = 左手键 ∪ 右手键
        internal static int MainCount(int state)
        {
            return CountKeys(LeftKeys, state) + CountKeys(RightKeys, state);
        }
    }

    // Main(ButtonState) -> int
    [HarmonyPatch]
    internal static class KeyRemapMainPatch
    {
        [HarmonyTargetMethod]
        private static MethodBase Target()
        {
            Type t = AccessTools.TypeByName("RDInputType_Keyboard");
            return t == null ? null : AccessTools.Method(t, "Main");
        }

        [HarmonyPrefix]
        private static bool Prefix(object state, ref int __result)
        {
            if (!KeyRemap.Enabled || state == null)
                return true;
            __result = KeyRemap.MainCount(Convert.ToInt32(state));
            return false;
        }
    }

    // Action1(ButtonState) -> bool
    [HarmonyPatch]
    internal static class KeyRemapAction1Patch
    {
        [HarmonyTargetMethod]
        private static MethodBase Target()
        {
            Type t = AccessTools.TypeByName("RDInputType_Keyboard");
            return t == null ? null : AccessTools.Method(t, "Action1");
        }

        [HarmonyPrefix]
        private static bool Prefix(object state, ref bool __result)
        {
            if (!KeyRemap.Enabled || state == null)
                return true;
            __result = KeyRemap.AnyKey(KeyRemap.LeftKeys, Convert.ToInt32(state));
            return false;
        }
    }

    // Action2(ButtonState) -> bool
    [HarmonyPatch]
    internal static class KeyRemapAction2Patch
    {
        [HarmonyTargetMethod]
        private static MethodBase Target()
        {
            Type t = AccessTools.TypeByName("RDInputType_Keyboard");
            return t == null ? null : AccessTools.Method(t, "Action2");
        }

        [HarmonyPrefix]
        private static bool Prefix(object state, ref bool __result)
        {
            if (!KeyRemap.Enabled || state == null)
                return true;
            __result = KeyRemap.AnyKey(KeyRemap.RightKeys, Convert.ToInt32(state));
            return false;
        }
    }

    // Confirm(ButtonState) -> bool
    [HarmonyPatch]
    internal static class KeyRemapConfirmPatch
    {
        [HarmonyTargetMethod]
        private static MethodBase Target()
        {
            Type t = AccessTools.TypeByName("RDInputType_Keyboard");
            return t == null ? null : AccessTools.Method(t, "Confirm");
        }

        [HarmonyPrefix]
        private static bool Prefix(object state, ref bool __result)
        {
            if (!KeyRemap.Enabled || state == null)
                return true;
            __result = KeyRemap.AnyKey(KeyRemap.ConfirmKeys, Convert.ToInt32(state));
            return false;
        }
    }
}
