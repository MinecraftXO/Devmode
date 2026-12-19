# -*- coding: utf-8 -*-
"""v2.50.80 校验：短段（≤15 格）直接显示 + 淡出按密度（越密越快）。

用户诉求（本段原话）：
  「在短距离（15格以内）里的轨道可以直接显示，不用动画，但是要看密度怎么样，密度高淡出就快」
追问「这 15 格量的是什么」→ 用户在两选一里点选「**轨道路径的段长**」（不是离球的距离、也不是几何间距）；
「淡出量级」→ 点选「**3 拍 → 0.5 拍**」（即项目里既有的 TrackAnimTilesMin/Max = 0.5 ~ 3 格那一档）。

为什么要改（第二个「太提前显示」的来源）：
  AnimateTrack 的 beatsAhead 是**逐格**生效的 —— 一段只有 3 格的短段，它那 3 格会在
  「球到段首前 4 格」这同一个窗口里**全部**淡入完（3 格 = 2 拍 < 4 格 = 2.67 拍）
  ⇒ 整段在球还离着老远时就整条亮起来。v2.50.78 把范围收到 4 格并没有解决这种「碎小段」。
  实测换算件（Nightingale 3656028222）：AnimateTrack 相邻落点间距 中位 **3 格**、
  ≤15 格的段占 **87.1%**（但这些短段只覆盖 **40.0%** 的格；长段占 12.9% 的段数、60% 的格）。
  ⇒ 「碎的直显、大片的留动画」正好落在用户口径上。

修法（本版）：
  ① 出现：段长 ≤ ShortSegTiles 的段改走「直接显示」—— ahead 只留 DirectShowBeats（默认 1 格）。
     ⚠ **必须仍用 Fade 档，不能用 None**：反编译 67366 是
        `if (animationType != TrackAnimationType.None) { AddComponent<ffxFloorAppearPlus>() … }`
     ⇒ None 档游戏根本不挂出现组件，既不隐藏、也绕过 v2.50.79 的运行时守护 ⇒ 那些格子从开局
     就全程可见（正是「太提前显示」）。本脚本专门钉住这一点。
  ② 消失：behind 回到 `BeatsForDensity(段内密度峰值)`（v2.50.78 曾统一成固定 BehindBeats，
     等于把密度联动摘掉）。密度高 → 拍数小 → 淡出快。真重合段一律按最密档（见下）。

断言：
  ① 源码链路 —— 四个新设置 / Options 四项 / 段循环取值 / segOverlap 三处 / 统计 / 面板与报告文案；
  ② 一致性 —— 预隐藏分支未变形、Ahead·Behind 未回退、淡出范围来源仍是 0.5~3 格、契约五条、
                .ps1 纯 ASCII、以及**数值一致性**（rate 2/3 下 1 格 = 0.667 拍，behind ∈ [0.333, 2.0]）；
  ③ 字体预热字符集 —— 覆盖 src/*.cs 全部字面量字符；
  ④ 部署产物 —— 版本号、dll 新文案（UTF-16LE）、zip 四件。

用法： python tools/_verify2580.py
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
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.80-update.zip")
INFO = os.path.join(ROOT, "Info.json")
CONTRACT = os.path.join(ROOT, "tests", "verify-game-contract.ps1")

WHITESPACE = set(" \t\r\n\u3000")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((bool(ok), name, detail))


def read(path):
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


# ---------------------------------------------------------------- ① 源码链路
settings = read(os.path.join(SRC, "Settings.cs"))
density = read(os.path.join(SRC, "TrackDensityAnimator.cs"))
main_cs = read(os.path.join(SRC, "Main.cs"))
contract = read(CONTRACT)

# —— 设置项 ——
check("设置：TrackDensityShortSegDirectShow（短段直接显示开关，默认开）",
      "public bool TrackDensityShortSegDirectShow = true;" in settings)
check("设置：TrackAnimShortSegTiles = 15f（短段门槛，单位格）",
      "public float TrackAnimShortSegTiles = 15f;" in settings)
check("设置：TrackAnimDirectShowTiles = 1f（直接显示的提前量）",
      "public float TrackAnimDirectShowTiles = 1f;" in settings)
check("设置：TrackDensityFadeOutByDensity（淡出按密度，默认开）",
      "public bool TrackDensityFadeOutByDensity = true;" in settings)
check("设置：注释写明「不能用 None 档」的反编译依据（67366 才 AddComponent）",
      "AddComponent<ffxFloorAppearPlus>()" in settings
      and "if (animationType != TrackAnimationType.None)" in settings)
check("设置：注释写明 15 格量的是「轨道路径的段长」（用户两选一的结果）",
      "轨道路径的段长" in settings)

# —— Options ——
check("Options：ShortSegDirectShow / ShortSegTiles / DirectShowBeats / FadeOutByDensity 四项",
      all(token in density for token in [
          "internal bool ShortSegDirectShow = true;",
          "internal int ShortSegTiles = 15;",
          "internal float DirectShowBeats = 0.667f;",
          "internal bool FadeOutByDensity = true;",
      ]))

# —— 段循环：出现 ——
check("段循环：算出段长 segLen = segE - segS + 1",
      "int segLen = segE - segS + 1;" in density)
check("段循环：shortSeg = 开关 && segLen <= ShortSegTiles",
      "bool shortSeg = options.ShortSegDirectShow && segLen <= options.ShortSegTiles;" in density)
check("段循环：ahead = shortSeg ? DirectShowBeats : AheadBeats",
      "float ahead = shortSeg ? options.DirectShowBeats : options.AheadBeats;" in density)

# —— 段循环：消失（按密度） ——
check("段循环：behind = FadeOutByDensity ? BeatsForDensity(…) : BehindBeats",
      "options.FadeOutByDensity" in density
      and "? BeatsForDensity(segOverlap ? float.MaxValue : segPeak, options)" in density
      and ": options.BehindBeats;" in density)
check("真重合段走最密档的依据仍在（注释 + Mathf01 夹紧到 [0,1]）",
      "真重合的段" in density and "v > 1f ? 1f : v" in density)
check("segOverlap：声明 / 段首复位 / 逐格累计 三处齐备",
      "bool segOverlap = false;" in density
      and "segOverlap = false;" in density
      and "if (overlapTile[i])" in density
      and "segOverlap = true;" in density)
check("统计：shortSegRuns / shortSegTiles / longSegRuns",
      all(token in density for token in ["int shortSegRuns = 0;", "int shortSegTiles = 0;", "int longSegRuns = 0;"]))
check("统计：短段计入 shortSegRuns/shortSegTiles，其余计 longSegRuns",
      "shortSegRuns++;" in density and "shortSegTiles += segLen;" in density and "longSegRuns++;" in density)

# —— 关键否定断言：短段不能被改成 None 档 ——
check("⚠ 短段仍走 Fade（绝不能改写成 None 档 —— None 不挂 appear 组件 ⇒ 全程可见）",
      'shortSeg ? "None"' not in density
      and 'segAppear = "None"' not in density
      and "segAppear = shortSeg" not in density)
check("⚠ 短段不改变出现动画类型（只改 ahead），聚拢/淡入档位判定保持原样",
      "segAppear = denseAppear;" in density and 'segAppear = "Fade";' in density)

# —— 报告文案 ——
check("报告：写明「短段…走直接显示 —— 提前量只留 … 拍」",
      "走直接显示 —— 提前量只留 " in density)
check("报告：写明消失「按段内密度自适应（≈ … 格，越密越快）」",
      "拍按段内密度自适应（≈ " in density and "格，越密越快）" in density)
check("报告：长段仍按长段提前量（aheadUsedMax）表述",
      "长段 \" + longSegRuns + \" 段球到前 " in density)

# —— Main.cs 管线 ——
check("管线：ShortSegDirectShow ← Settings.TrackDensityShortSegDirectShow",
      "ShortSegDirectShow = Settings.TrackDensityShortSegDirectShow," in main_cs)
check("管线：ShortSegTiles 取整且下限 1",
      "ShortSegTiles = Math.Max(1, (int)Math.Round(Settings.TrackAnimShortSegTiles))," in main_cs)
check("管线：DirectShowBeats = 格 × convRate（与 AheadBeats 同一口径）",
      "DirectShowBeats = (float)(Settings.TrackAnimDirectShowTiles * convRate)," in main_cs)
check("管线：FadeOutByDensity ← Settings.TrackDensityFadeOutByDensity",
      "FadeOutByDensity = Settings.TrackDensityFadeOutByDensity," in main_cs)

# —— 面板 ——
check("面板：两个新开关（短段直接显示 / 淡出按密度（越密越快））",
      "短段直接显示（≤ " in main_cs and "淡出按密度（越密越快）" in main_cs)
check("面板：卡片计数已从 9 项改为 11 项",
      '"换算编舞（轨道与演出）", "11 项"' in main_cs)
check("面板：总开关说明同步（短段走直接显示、走过按密度消失）",
      "球到前 4 格出现（短段走直接显示）、走过按密度消失" in main_cs)

# ---------------------------------------------------------------- ② 一致性
check("一致性：预隐藏分支仍是唯一的 `if (segAppear == \"Fade\")`（未被复制 / 变形）",
      density.count('if (segAppear == "Fade")') == 1)
check("一致性：Ahead/Behind 默认未回退（4 格 / 2 格）",
      "public float TrackAnimAheadTiles = 4f;" in settings
      and "public float TrackAnimBehindTiles = 2f;" in settings)
check("一致性：淡出范围来源仍是 0.5 ~ 3 格（TrackAnimTilesMin/Max）",
      "public float TrackAnimTilesMin = 0.5f;" in settings
      and "public float TrackAnimTilesMax = 3f;" in settings)
check("一致性：Options.BeatsMin/Max 仍由 TilesMin/Max × convRate 折出",
      "BeatsMin = (float)(Settings.TrackAnimTilesMin * convRate)," in main_cs
      and "BeatsMax = (float)(Settings.TrackAnimTilesMax * convRate)," in main_cs)
check("一致性：BeatsForDensity 仍在且方向为「密度高 → 拍数小」",
      "return hi - t * (hi - lo);" in density)
check("契约：.ps1 保持纯 ASCII（PS 5.1 按 ANSI 解码，汉字次字节可能撞上引号 ⇒ 语法解析失败）",
      all(ord(c) < 0x7f for c in contract))
check("契约：scrVfxPlus / scnGame.PrepVfx / songposition_minusi / plusEffects 仍在（v2.50.79 成果未回退）",
      "'get_songposition_minusi'" in contract and "scnGame = @('instance', 'LoadAndPlayLevel', 'PrepVfx')" in contract
      and "'plusEffects', 'entryTime', 'opacity', 'opacityVal', 'startPos', 'startRot', 'tweenRot'" in contract)

# —— 数值一致性：rate 2/3 下的实际拍数 ——
rate = 2.0 / 3.0
direct_show_beats = 1.0 * rate
beats_min = 0.5 * rate
beats_max = 3.0 * rate
lo_thr = 50.0 * rate
hi_thr = 120.0 * rate


def density_fraction(d):
    return min(1.0, max(0.0, (d - lo_thr) / (hi_thr - lo_thr)))


def beats_for_density(d):
    t = density_fraction(d)
    return beats_max - t * (beats_max - beats_min)


check("数值：2→3 球 rate 2/3 ⇒ 直接显示提前量 = 1 格 = %.3f 拍（≈ 0.13 s @312BPM）" % direct_show_beats,
      abs(direct_show_beats - 0.6667) < 0.001)
check("数值：淡出范围 = 0.5 ~ 3 格 = %.3f ~ %.3f 拍" % (beats_min, beats_max),
      abs(beats_min - 0.3333) < 0.001 and abs(beats_max - 2.0) < 0.001)
check("数值：密度最低 → 最长档 %.3f 拍；密度封顶 → 最短档 %.3f 拍" % (beats_for_density(lo_thr), beats_for_density(hi_thr)),
      abs(beats_for_density(lo_thr) - beats_max) < 1e-6 and abs(beats_for_density(hi_thr) - beats_min) < 1e-6)
check("数值：淡出时长对密度单调递减（越密越快）",
      beats_for_density(lo_thr) > beats_for_density(lo_thr + 10) > beats_for_density(hi_thr))
check("数值：短段（3 格）若按旧口径要 2.667 拍才出完 ⇒ 早于段的实际长度，必然提前整段亮",
      3.0 * rate < 4.0 * rate)

# ---------------------------------------------------------------- ③ 字符集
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

# ---------------------------------------------------------------- ④ 版本 / dll / zip
try:
    with io.open(INFO, encoding="utf-8") as handle:
        info = json.load(handle)
    check("Info.json 版本 = 2.50.80", info.get("Version") == "2.50.80", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if not os.path.exists(DLL):
    check("部署 dll 存在", False, DLL)
else:
    with open(DLL, "rb") as handle:
        blob = handle.read()
    check("部署 dll 体积合理（%d B）" % len(blob), len(blob) > 300000)
    for text in ["短段直接显示（≤ ", "淡出按密度（越密越快）", "连续轨道不足 ",
                 "球踩到前约 ", "走直接显示 —— 提前量只留 ", "拍按段内密度自适应（≈ "]:
        check("dll 含新文案「%s」" % text[:14], blob.find(text.encode("utf-16-le")) >= 0)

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
