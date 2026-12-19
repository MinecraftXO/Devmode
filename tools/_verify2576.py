# -*- coding: utf-8 -*-
"""v2.50.76 校验：三球密集处出现方式可选（聚拢·近 / 聚拢·远 / 淡入）。

断言：
  ① 源码链路 —— 设置字段 → Options → 密格段分支 → 面板分段选择 → 写回，五段都在；
  ② 字体预热字符集 —— UmmFontPrewarmChars.cs 必须覆盖 src/*.cs 里出现的全部字符
     （沿用 v2.50.64/75 口径：漏字会让新文案的首次栅格化吃掉提速成果）；
  ③ 部署产物 —— dll 含三档新文案（UTF-16LE 二进制查找）、版本号已升、zip 含四件。

用法： python tools/_verify2576.py
"""
import io
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
DLL = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.76-update.zip")
INFO = os.path.join(ROOT, "Info.json")

WHITESPACE = set(" \t\r\n\u3000")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))


def read(path):
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


# ---------------------------------------------------------------- ① 源码链路
settings = read(os.path.join(SRC, "Settings.cs"))
animator = read(os.path.join(SRC, "TrackDensityAnimator.cs"))
main_cs = read(os.path.join(SRC, "Main.cs"))
theme_cs = read(os.path.join(SRC, "UmmTheme.cs"))

check("Settings 新增 TrackDensityDenseAppear（默认 Assemble）",
      'public string TrackDensityDenseAppear = "Assemble";' in settings)
check("Options 新增 DenseAppearAnimation（默认 Assemble）",
      'internal string DenseAppearAnimation = "Assemble";' in animator)
check("密格段（tier0）按 DenseAppearAnimation 分支",
      "string denseAppear = string.IsNullOrEmpty(options.DenseAppearAnimation)" in animator)
check("tier0 出现动画取所选档（segAppear = denseAppear）",
      "segAppear = denseAppear;" in animator)
check("tier0 淡入档走 FadeInAheadForDensity",
      "if (denseAppear == \"Fade\")" in animator)
check("Main 把设置传进 Options",
      "DenseAppearAnimation = Settings.TrackDensityDenseAppear," in main_cs)
check("UmmTheme 新增分段选择器 Segmented()",
      "internal static int Segmented(string title, string[] labels, int selected)" in theme_cs)
check("面板三档标签齐备",
      all(t in main_cs for t in ['"聚拢（近）"', '"聚拢（远）"', '"淡入"']))
check("面板分段写回设置",
      'Settings.TrackDensityDenseAppear = denseAppearNew == 1 ? "Assemble_Far"' in main_cs)
check("日志能用「聚拢·远」描述当前档", '"聚拢·远"' in animator)
check("三档取值 = Assemble / Assemble_Far / Fade",
      all(('"%s"' % v) in main_cs for v in ("Assemble", "Assemble_Far", "Fade")))

# 三档索引映射与设置值必须互为逆运算（0↔Assemble / 1↔Assemble_Far / 2↔Fade）
check("索引 0 → Assemble（默认分支）",
      'int denseAppearSel = Settings.TrackDensityDenseAppear == "Assemble_Far"' in main_cs)
check("索引 2 → Fade（读）",
      ': (Settings.TrackDensityDenseAppear == "Fade" ? 2 : 0);' in main_cs)
check("索引 2 → Fade（写）",
      ': (denseAppearNew == 2 ? "Fade" : "Assemble");' in main_cs)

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

# ---------------------------------------------------------------- ③ 版本 / dll / zip
try:
    with io.open(INFO, encoding="utf-8") as handle:
        info = json.load(handle)
    check("Info.json 版本 = 2.50.76", info.get("Version") == "2.50.76",
          str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if not os.path.exists(DLL):
    check("部署 dll 存在", False, DLL)
else:
    with open(DLL, "rb") as handle:
        blob = handle.read()
    check("部署 dll 体积合理（%d B）" % len(blob), len(blob) > 300000)
    for text in ["密集处出现方式（重叠格）", "聚拢（近）", "聚拢（远）", "淡入"]:
        check("dll 含新文案「%s」" % text, blob.find(text.encode("utf-16-le")) >= 0)

if not os.path.exists(ZIP):
    check("zip 存在（%s）" % os.path.basename(ZIP), False, ZIP)
else:
    with zipfile.ZipFile(ZIP) as handle:
        names = set(handle.namelist())
    for need in ["devmode.dll", "Info.json", "README.md", "更新说明.md"]:
        check("zip 含 %s" % need, need in names)

# ---------------------------------------------------------------- 汇总
passed = sum(1 for ok, _, _ in RESULTS if ok)
total = len(RESULTS)
for ok, name, detail in RESULTS:
    if not ok:
        print("FAIL  %s%s" % (name, ("  <- " + detail) if detail else ""))
print("-" * 60)
print("%d / %d PASS" % (passed, total))
sys.exit(0 if passed == total else 1)
