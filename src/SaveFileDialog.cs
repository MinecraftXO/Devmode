using System;
using System.Runtime.InteropServices;
using System.Text;

namespace ADOFAIMemorySwitches
{
    // Windows「另存为」对话框（comdlg32 的 GetSaveFileNameW）。
    // 游戏是 Windows 程序 → 直接 P/Invoke；对话框以当前活动窗口（游戏）为 owner，
    // 保证弹在最前、并且阻塞到用户选完（模组面板的按钮回调在主线程，符合模态用法）。
    // 非 Windows / 调用异常时 Available=false 或返回 null，调用方退回原来的自动路径。
    internal static class SaveFileDialog
    {
        internal static bool Available
        {
            get
            {
                try
                {
                    return Environment.OSVersion.Platform == PlatformID.Win32NT
                        || Environment.OSVersion.Platform == PlatformID.Win32Windows;
                }
                catch (Exception)
                {
                    return false;
                }
            }
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct OPENFILENAMEW
        {
            internal int lStructSize;
            internal IntPtr hwndOwner;
            internal IntPtr hInstance;
            internal IntPtr lpstrFilter;
            internal IntPtr lpstrCustomFilter;
            internal int nMaxCustFilter;
            internal int nFilterIndex;
            internal IntPtr lpstrFile;
            internal int nMaxFile;
            internal IntPtr lpstrFileTitle;
            internal int nMaxFileTitle;
            internal IntPtr lpstrInitialDir;
            internal IntPtr lpstrTitle;
            internal int Flags;
            internal ushort nFileOffset;
            internal ushort nFileExtension;
            internal IntPtr lpstrDefExt;
            internal IntPtr lCustData;
            internal IntPtr lpfnHook;
            internal IntPtr lpTemplateName;
            internal IntPtr pvReserved;
            internal int dwReserved;
            internal int FlagsEx;
        }

        private const int OFN_OVERWRITEPROMPT = 0x2;
        private const int OFN_PATHMUSTEXIST = 0x800;
        private const int OFN_NOCHANGEDIR = 0x8;

        [DllImport("comdlg32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetSaveFileNameW(ref OPENFILENAMEW lpofn);

        [DllImport("user32.dll")]
        private static extern IntPtr GetActiveWindow();

        /// <summary>弹出「另存为」。返回所选完整路径；取消返回 null。</summary>
        /// <param name="title">对话框标题。</param>
        /// <param name="defaultName">默认文件名（含扩展名）。</param>
        /// <param name="filter">如 "关卡包 zip (*.zip)|*.zip"（'|' 分隔对，内部转 \0）。</param>
        internal static string Ask(string title, string defaultName, string filter)
        {
            try
            {
                if (!Available)
                {
                    return null;
                }

                string filterNul = (filter ?? "所有文件 (*.*)|*.*").Replace('|', '\0') + "\0";
                // lpstrFile 是入出共用缓冲：进去放默认名，出来是用户选的完整路径
                StringBuilder file = new StringBuilder(defaultName ?? "export.zip", 512);
                file.Append('\0');
                file.Capacity = 512;

                IntPtr filterPtr = Marshal.StringToHGlobalUni(filterNul);
                IntPtr titlePtr = string.IsNullOrEmpty(title) ? IntPtr.Zero : Marshal.StringToHGlobalUni(title);
                try
                {
                    OPENFILENAMEW ofn = new OPENFILENAMEW();
                    ofn.lStructSize = Marshal.SizeOf(typeof(OPENFILENAMEW));
                    ofn.hwndOwner = GetActiveWindow();
                    ofn.lpstrFilter = filterPtr;
                    ofn.lpstrFile = Marshal.AllocHGlobal(file.Capacity * 2);
                    ofn.nMaxFile = file.Capacity;
                    ofn.lpstrTitle = titlePtr;
                    ofn.Flags = OFN_OVERWRITEPROMPT | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
                    // 默认名写进缓冲
                    byte[] nameBytes = Encoding.Unicode.GetBytes(defaultName ?? "export.zip");
                    Marshal.Copy(nameBytes, 0, ofn.lpstrFile, nameBytes.Length);
                    Marshal.WriteInt16(ofn.lpstrFile, nameBytes.Length, 0);

                    bool ok = GetSaveFileNameW(ref ofn);
                    string result = null;
                    if (ok)
                    {
                        result = Marshal.PtrToStringUni(ofn.lpstrFile);
                        // 缓冲里可能带双 \0 结尾，PtrToStringUni 取到第一个 \0 为止，正是路径
                    }

                    Marshal.FreeHGlobal(ofn.lpstrFile);
                    return ok ? result : null;
                }
                finally
                {
                    Marshal.FreeHGlobal(filterPtr);
                    if (titlePtr != IntPtr.Zero)
                    {
                        Marshal.FreeHGlobal(titlePtr);
                    }
                }
            }
            catch (Exception)
            {
                // 对话框打不开（异常环境）→ 返回 null，调用方退回自动路径
                return null;
            }
        }
    }
}
