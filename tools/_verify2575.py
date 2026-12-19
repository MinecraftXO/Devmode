# -*- coding: utf-8 -*-
"""v2.50.75 校验：UMM 面板全新升级（皮肤层 + 卡片分组 + 可折叠）。

三类断言：
  ① 源码静态结构 —— 皮肤 API 齐不齐、五个页签的分派编号对不对、
     每页的卡片/内边距 begin-end 是否配平（配平不对会在运行时抛
     "You are pushing more GUIClips than you are popping" 之类，而且很难看出来）；
  ② 字体预热字符集 —— UmmFontPrewarmChars.cs 必须覆盖 src/*.cs 里出现的全部字符，
     否则新文案的汉字没预热，打开面板又会有一次集中栅格化（v2.50.64 的成果白费）；
  ③ 部署的 dll —— 新文案真的编进去了（防止只改了源码没重新构建就发版）。

用法： python tools/_verify2575.py
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
DLL = os.path.join(ROOT, "dist", "devmode", "devmode.dll")

WHITESPACE = set(" \t\r\n\u3000")

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def count(text, needle):
    return text.count(needle)


# ---------------------------------------------------------------- ① 源码
main_cs = read(os.path.join(SRC, "Main.cs"))
theme_path = os.path.join(SRC, "UmmTheme.cs")

check("src/UmmTheme.cs 存在", os.path.exists(theme_path))
theme_cs = read(theme_path) if os.path.exists(theme_path) else ""

for needle, label in [
    ("internal static void Ensure()", "皮肤 Ensure()（惰性构造入口）"),
    ("internal static void Dispose()", "皮肤 Dispose()（卸载时销毁贴图）"),
    ("internal static bool Switch(bool value, string title, string hint", "自绘胶囊开关 Switch()"),
    ("internal static bool GroupHeader(", "可折叠分组标题条 GroupHeader()"),
    ("internal static void BeginCard()", "卡片容器 BeginCard()"),
    ("internal static void ChipRow(", "顶栏徽章行 ChipRow()"),
    ("HideFlags.HideAndDontSave", "贴图防回收标志"),
    ("private static Texture2D RoundedBordered(", "圆角描边贴图生成"),
    ("private static Texture2D Capsule(", "胶囊贴图生成"),
    ("private static Texture2D Circle(", "圆点贴图生成"),
    ("ReferenceEquals(skin, boundSkin)", "换皮肤自动重建的判据"),
]:
    check("UmmTheme.cs：" + label, needle in theme_cs)

check("Main.cs 调 UmmTheme.Ensure()", "UmmTheme.Ensure();" in main_cs)
check("Main.cs 调 UmmTheme.Dispose()", "UmmTheme.Dispose();" in main_cs)

# 页签顺序与分派编号必须一一对应（用户看到的是数组顺序，跳转的是编号）
check("PanelTabs 顺序 = 基础/三球/其他/控制台/设置",
      'private static readonly string[] PanelTabs = { "基础", "三球", "其他", "控制台", "设置" };' in main_cs)

for index, label in enumerate(["基础", "三球", "其他", "控制台", "设置"]):
    check("存在 if (panelTab == %d) 分派（%s）" % (index, label),
          ("if (panelTab == %d)" % index) in main_cs)
    check("存在 // if (panelTab == %d) 收尾标记" % index,
          ("// if (panelTab == %d)" % index) in main_cs)

# 逐块 begin/end 配平
blocks = re.split(r"// if \(panelTab == (\d)\)", main_cs)
for i in range(1, len(blocks) - 1, 2):
    index = blocks[i]
    body = blocks[i + 1]
    pairs = [
        ("UmmTheme.BeginCard()", "UmmTheme.EndCard()", "卡片"),
        ("UmmTheme.BeginBody()", "UmmTheme.EndBody()", "内容内边距"),
    ]
    for begin, end, label in pairs:
        opened = count(body, begin)
        closed = count(body, end)
        check("页签 %s 的%s begin/end 配平（%d/%d）" % (index, label, opened, closed),
              opened == closed,
              "%d != %d" % (opened, closed) if opened != closed else "")

switches = count(main_cs, "UmmTheme.Switch(")
check("UmmTheme.Switch 覆盖全部开关（实际 %d 处）" % switches, switches >= 40)

groups = count(main_cs, "CardGroup(")
check("CardGroup 分组数量合理（实际 %d 个）" % groups, groups >= 12)

# 顺带守一条 v2.50.75 的行为修正：素材目录不该再嵌在玩法总开关里
check("素材目录已移出「自定义玩法总开关」块",
      main_cs.index('Settings.ExtraAssetFolder = GUILayout.TextField')
      < main_cs.index('if (panelTab == 1)'),   # 素材目录应该出现在三球页之前的基础页
      "顺序异常")

# ---------------------------------------------------------------- ② 字符集
LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')


def unescape(raw):
    out = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            if nxt in ("n", "r", "t", "0"):
                i += 2
                continue
            if nxt in ('"', "\\", "'"):
                out.append(nxt)
                i += 2
                continue
            if nxt == "u" and i + 5 < len(raw):
                try:
                    out.append(chr(int(raw[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            out.append(nxt)
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


needed = set()
for name in sorted(os.listdir(SRC)):
    if not name.endswith(".cs") or name == "UmmFontPrewarmChars.cs":
        continue
    for match in LITERAL.finditer(read(os.path.join(SRC, name))):
        for ch in unescape(match.group(1)):
            if ch in WHITESPACE or ord(ch) < 0x20:
                continue
            needed.add(ch)

chars_cs = read(os.path.join(SRC, "UmmFontPrewarmChars.cs"))
payload_match = re.search(r'Characters\s*=\s*\n\s*"((?:[^"\\]|\\.)*)";', chars_cs)
if not payload_match:
    check("UmmFontPrewarmChars.cs 可解析", False)
else:
    prewarmed = set(unescape(payload_match.group(1)))
    missing = sorted(needed - prewarmed)
    check("字体预热字符集覆盖全部面板文案（共 %d 字）" % len(needed),
          not missing,
          "缺 " + "".join(missing[:40]) if missing else "")

# ---------------------------------------------------------------- ③ dll
if not os.path.exists(DLL):
    check("部署 dll 存在", False, DLL)
else:
    with open(DLL, "rb") as handle:
        blob = handle.read()
    check("部署 dll 体积合理（%d B）" % len(blob), len(blob) > 300000)
    for text in [
        "入口与显示",
        "帧率与标题栏",
        "官谱与编辑器",
        "玩法覆盖（倍速 / BPM / 球数）",
        "关卡加载与素材",
        "提取内置官谱",
        "球颜色 / 判定区间 / 判定文字",
        "球数换算",
        "换算编舞（轨道与演出）",
        "可访问性 & 练习",
        "毫秒判定（手机版）",
        "文件与当前生效值",
        "面板说明",
        "适配游戏 3.3.1",
    ]:
        check("dll 含新文案「%s」" % text, blob.find(text.encode("utf-16-le")) >= 0)

# ---------------------------------------------------------------- 汇总
passed = sum(1 for ok, _, _ in RESULTS if ok)
total = len(RESULTS)
for ok, name, detail in RESULTS:
    if not ok:
        print("FAIL  %s%s" % (name, ("  <- " + detail) if detail else ""))
print("-" * 60)
print("%d / %d PASS" % (passed, total))
sys.exit(0 if passed == total else 1)
