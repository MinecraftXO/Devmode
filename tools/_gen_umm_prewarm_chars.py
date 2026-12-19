# -*- coding: utf-8 -*-
"""从 src/*.cs 的字符串字面量里扫出 UMM 面板会用到的字符，生成 src/UmmFontPrewarmChars.cs。

背景（v2.50.64）：UMM 的面板字体是 UI.ScaleGUI 里现造的动态字体
    GUI.skin.font = Font.CreateDynamicFontFromOSFont(Params.UIFont, Scale(globalFontSize))
默认 UIFont = "Arial"，不含汉字 ⇒ 每个汉字都要现场向系统字体回退取形、栅格化、
写进字体图集（图集还会扩容 + 重传 GPU 纹理）。本模组面板是满屏中文，第一次打开
要一口气栅格化近千个字形 = 肉眼可见的卡顿。

UmmFontPrewarmer 会把这份字符集分帧提前 RequestCharactersInTexture 进去，把那次
集中开销摊到打开面板之前的空闲帧上。改了面板文案后重跑本脚本刷新字符集即可。

用法： python tools/_gen_umm_prewarm_chars.py
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
OUT = os.path.join(SRC, "UmmFontPrewarmChars.cs")
SELF = "UmmFontPrewarmChars.cs"

# C# 字符串字面量（不含逐字字符串 @"..."，本项目面板文案都是普通字面量 + 拼接）
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')

WHITESPACE = set(" \t\r\n\u3000")


def unescape(raw):
    """只处理面板会出现的转义，其余字符原样保留（中文在 Python3 str 里已经是字面量）。"""
    out = []
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if c == "\\" and i + 1 < n:
            nxt = raw[i + 1]
            if nxt in ("n", "r", "t", "0"):
                i += 2
                continue
            if nxt in ('"', "\\", "'"):
                out.append(nxt)
                i += 2
                continue
            if nxt == "u" and i + 5 < n:
                try:
                    out.append(chr(int(raw[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            out.append(nxt)
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def main():
    chars = set()
    files = 0
    for path in sorted(glob.glob(os.path.join(SRC, "*.cs"))):
        if os.path.basename(path) == SELF:
            continue
        files += 1
        text = open(path, encoding="utf-8", errors="replace").read()
        for m in LITERAL.finditer(text):
            for ch in unescape(m.group(1)):
                if ch in WHITESPACE:
                    continue
                o = ord(ch)
                if o < 0x20:
                    continue
                chars.add(ch)

    ordered = sorted(chars, key=ord)
    payload = "".join(ordered)
    escaped = payload.replace("\\", "\\\\").replace('"', '\\"')

    body = (
        "namespace ADOFAIMemorySwitches\r\n"
        "{\r\n"
        "\t// 由 tools/_gen_umm_prewarm_chars.py 自动生成（扫 src/*.cs 的字符串字面量）。\r\n"
        "\t// 内容 = UMM 面板可能出现过的全部字符（汉字 + 标点 + 可见 ASCII）。\r\n"
        "\t// 改了面板文案就重跑：python tools/_gen_umm_prewarm_chars.py\r\n"
        "\t// 作用见 UmmFontPrewarmer.cs —— 把动态字体首次栅格化汉字的那笔集中开销提前摊掉，\r\n"
        "\t// 让按 Ctrl+F12 打开设置面板不再卡一下。\r\n"
        "\tinternal static class UmmFontPrewarmText\r\n"
        "\t{\r\n"
        "\t\tinternal const string Characters =\r\n"
        '\t\t\t"' + escaped + '";\r\n'
        "\t}\r\n"
        "}\r\n"
    )

    old = None
    if os.path.exists(OUT):
        old = open(OUT, encoding="utf-8", errors="replace").read()

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        f.write(body)

    print("扫描 %d 个源文件，收集去重字符 %d 个" % (files, len(payload)))
    print("写出", OUT)
    print("是否变化：", "是" if old != body else "否（内容一致）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
