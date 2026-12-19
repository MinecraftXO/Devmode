using UnityEngine;

namespace ADOFAIMemorySwitches
{
    // 拦输入但不冻结游戏：只置一个标志，由 Patches.cs 里的 RDInput 补丁读取。
    // 这样打开设置面板时音乐/场景继续运行（不整关暂停），但玩法读不到按键，
    // 鼠标/键盘只进 IMGUI 面板。Ctrl+Shift+M 走 Input.GetKeyDown，不受 RDInput 拦截影响。
    internal static class GameInputBlocker
    {
        internal static bool IsBlocked { get; private set; }

        internal static void SetBlocked(bool blocked)
        {
            IsBlocked = blocked;
        }

        internal static void Restore()
        {
            IsBlocked = false;
        }
    }
}
