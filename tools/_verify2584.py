# -*- coding: utf-8 -*-
"""v2.50.84 校验：出现提前量「再早一点」—— 长段 10~20 → 16~32 拍、短段 1 → 3 格。

用户诉求（2026-10-18 原话）：
  「再早一点」
澄清（AskUserQuestion）：两块都提前 ——
  ① 长段（> 15 格）的 ahead 由 10~20 拍抬到 **16~32 拍**；
  ② 短段（≤ 15 格）的「直接显示」提前量由 1 格抬到 **3 格**（仍是直接显示，不做聚拢、不拉长淡入）。

为什么长段只抬 1.6 倍而不是再翻倍：
  TilesOfBeats = 拍 / convRate（2→3 球 convRate = 2/3）⇒ 16~32 拍 = **24~48 格**。
  画面高约 10 格、宽约 18 格 ⇒ 24 格以上已出画，再往上加只是「出画更早」，
  观感上不再变化。真正看得见的是**慢段**（取 16 拍 ≈ 24 格，在画面边缘开始淡入）。
  另外短段 3 格 ≈ 2 拍，必须显著小于长段下限 16 拍，否则「直接显示」会追平长段、
  把 v2.50.80 的分层吃掉 —— 本脚本专门钉住这条单调性。

⚠ 光改默认值不够（硬知识 17）：v2.50.82 已把 10 / 20 序列化进用户 Settings.xml，
  1 格也是 v2.50.80 的默认值 ⇒ 反序列化后旧值覆盖新默认。
  因此新增独立的 `TrackAnimAheadMoreMigrated`：只抬「正好等于旧默认」的，
  且**必须排在 v2.50.82 的 `TrackAnimLongSegAheadMigrated` 块之后**，
  这样从 5~10 一步跳过来的老配置能在同一轮里连抬两档、停在 16~32。

断言：
  ① 源码链路 —— 五处默认值 / 新迁移标记 / Near 判据 / 块顺序 / 迁移日志；
  ② 一致性 —— 短段分支优先、分层单调、v2.50.80/81/82 成果未回退、契约纯 ASCII；
  ③ 数值 —— 端点 16/32、匀速退化 24、折 24~48 格、短段 3 格 = 2 拍、分层不重叠；
  ④ 字符集 + 部署产物（版本号 / dll 新文案 UTF-16LE / zip 六件）。

用法： python tools/_verify2584.py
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
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.84-update.zip")
INFO = os.path.join(ROOT, "Info.json")
CONTRACT = os.path.join(ROOT, "tests", "verify-game-contract.ps1")
LEVEL = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3656028222_三球\main.adofai"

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

check("设置：长段默认值已抬到 Min = 16 拍 / Max = 32 拍",
      "public float TrackAnimLongSegAheadMin = 16f;" in settings
      and "public float TrackAnimLongSegAheadMax = 32f;" in settings)
check("设置：短段直接显示提前量已抬到 3 格",
      "public float TrackAnimDirectShowTiles = 3f;" in settings)
check("设置：注释记录了用户口径「再早一点」与折格 24~48 格",
      "再早一点" in settings and "24~48 格" in settings)
check("设置：新一次性迁移标记 TrackAnimAheadMoreMigrated 已声明",
      "public bool TrackAnimAheadMoreMigrated;" in settings)

check("Options：LongAheadBeatsMin/Max 默认同步为 16 / 32",
      "internal float LongAheadBeatsMin = 16f;" in density
      and "internal float LongAheadBeatsMax = 32f;" in density)
check("Options：DirectShowBeats 默认同步为 2 拍（3 格 × 2/3）",
      "internal float DirectShowBeats = 2f;" in density)

migrate82 = main_cs.find("if (!settings.TrackAnimLongSegAheadMigrated)")
migrate84 = main_cs.find("if (!settings.TrackAnimAheadMoreMigrated)")
check("迁移：两个执行块都存在", migrate82 >= 0 and migrate84 >= 0)
check("迁移：v2.50.84 块排在 v2.50.82 块之后（5~10 → 10~20 → 16~32 连抬）",
      migrate82 >= 0 and migrate84 > migrate82)

block = re.search(
    r"if \(!settings\.TrackAnimAheadMoreMigrated\)\s*\{(.*?)\n\t\t\}",
    main_cs, re.S)
check("迁移：存在 TrackAnimAheadMoreMigrated 执行块体", block is not None)
if block is not None:
    body = block.group(1)
    check("迁移：标记先置位（避免重复执行）",
          "settings.TrackAnimAheadMoreMigrated = true;" in body)
    check("迁移：长段只命中「正好等于 10 / 20」的（Near 判据）",
          "Near(settings.TrackAnimLongSegAheadMin, 10f)" in body
          and "Near(settings.TrackAnimLongSegAheadMax, 20f)" in body)
    check("迁移：长段命中后写 16 / 32",
          "settings.TrackAnimLongSegAheadMin = 16f;" in body
          and "settings.TrackAnimLongSegAheadMax = 32f;" in body)
    check("迁移：短段只命中「正好等于 1 格」的（Near 判据）",
          "Near(settings.TrackAnimDirectShowTiles, 1f)" in body)
    check("迁移：短段命中后写 3 格",
          "settings.TrackAnimDirectShowTiles = 3f;" in body)
    check("迁移：写日志说明抬档（用户可自检跑了哪版）",
          "轨道出现提前量再提前一档" in body)

check("源码：AheadBeatsForSpeed 仍按 p10/p90 线性映射（v2.50.81 未回退）",
      "internal static float AheadBeatsForSpeed" in density
      and "PercentileOf(sorted, 0.10f)" in density
      and "PercentileOf(sorted, 0.90f)" in density)
check("源码：匀速谱退化取中值（端点变了，公式未变）",
      "hi <= lo * 1.02f" in density and "return (a + b) * 0.5f;" in density)
check("源码：段循环仍用段首格的生效 BPM",
      "AheadBeatsForSpeed(speedBpm[segS], speedLo, speedHi, options)" in density)
check("源码：短段分支优先（速度逻辑不得覆盖它）",
      re.search(r"if \(shortSeg\)\s*\{\s*ahead = options\.DirectShowBeats;\s*\}", density) is not None)
check("源码：报告文案动态取值（不得硬编码 5 ~ 10 / 10 ~ 20）",
      "options.LongAheadBeatsMin.ToString" in density
      and '"5 ~ 10"' not in density and '"10 ~ 20"' not in density)
check("源码：报告文案不再引用历史口径「显示要 5 拍到 10 拍」",
      '"显示要 5 拍到 10 拍' not in density)
check("源码：Main 把设置接进 Options（长段两端点 + 短段格数 × convRate）",
      "LongAheadBeatsMin = Settings.TrackAnimLongSegAheadMin," in main_cs
      and "LongAheadBeatsMax = Settings.TrackAnimLongSegAheadMax," in main_cs
      and "DirectShowBeats = (float)(Settings.TrackAnimDirectShowTiles * convRate)," in main_cs)
check("面板：两处标题都动态显示数值（改默认值即跟着变）",
      '"长段按速度提前（" + Settings.TrackAnimLongSegAheadMin.ToString("0.#")' in main_cs
      and '+ "球踩到前约 " + Settings.TrackAnimDirectShowTiles.ToString("0.#")' in main_cs)

# ---------------------------------------------------------------- ② 一致性
check("一致性：v2.50.80 短段直显门槛未动（15 格）",
      "public bool TrackDensityShortSegDirectShow = true;" in settings
      and "public float TrackAnimShortSegTiles = 15f;" in settings)
check("一致性：v2.50.80 淡出按密度未回退",
      "public bool TrackDensityFadeOutByDensity = true;" in settings
      and "BeatsForDensity(segOverlap ? float.MaxValue : segPeak, options)" in density)
check("一致性：预隐藏分支仍是唯一的 `if (segAppear == \"Fade\")`",
      density.count('if (segAppear == "Fade")') == 1)
check("一致性：Ahead/Behind 兜底默认未回退（4 格 / 2 格）",
      "public float TrackAnimAheadTiles = 4f;" in settings
      and "public float TrackAnimBehindTiles = 2f;" in settings)
check("一致性：契约 .ps1 保持纯 ASCII（PS 5.1 按 ANSI 解码，汉字会撞引号）",
      all(ord(c) < 0x7f for c in contract))
check("一致性：v2.50.79 成果未回退（ScrubToTime / songposition_minusi / plusEffects）",
      "PrepVfx" in contract and "'get_songposition_minusi'" in contract and "plusEffects" in contract)

# ---------------------------------------------------------------- ③ 数值
BEATS_MIN = 16.0
BEATS_MAX = 32.0
SHORT_TILES = 3.0
RATE = 2.0 / 3.0  # Main.cs: convRate = fromPlanets / toPlanets，2→3 = 2/3


def ahead_for_speed(bpm, lo, hi, a=BEATS_MIN, b=BEATS_MAX):
    if hi <= lo * 1.02:
        return (a + b) * 0.5
    t = (bpm - lo) / (hi - lo)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return a + t * (b - a)


check("数值：慢端 = 16.0 拍、快端 = 32.0 拍（比 v2.50.82 整体 ×1.6）",
      abs(ahead_for_speed(240, 240, 960) - 16.0) < 1e-9
      and abs(ahead_for_speed(960, 240, 960) - 32.0) < 1e-9)
check("数值：匀速谱（p10 == p90）取中值 24.0 拍",
      abs(ahead_for_speed(480, 480, 480) - 24.0) < 1e-9)
check("数值：对速度单调递增",
      ahead_for_speed(240, 240, 960) < ahead_for_speed(480, 240, 960) < ahead_for_speed(960, 240, 960))
check("数值：越界夹紧（低于 p10 → 16 拍；高于 p90 → 32 拍）",
      abs(ahead_for_speed(60, 240, 960) - 16.0) < 1e-9
      and abs(ahead_for_speed(5000, 240, 960) - 32.0) < 1e-9)
check("数值：折格 = 24.0 ~ 48.0 格（TilesOfBeats = 拍 / rate，rate = 2/3）",
      abs(BEATS_MIN / RATE - 24.0) < 1e-9 and abs(BEATS_MAX / RATE - 48.0) < 1e-9)
check("数值：短段 3 格 = 2.0 拍（仍是「直接显示」，远小于长段下限 16 拍）",
      abs(SHORT_TILES * RATE - 2.0) < 1e-9 and SHORT_TILES * RATE < BEATS_MIN * 0.25)
check("数值：分层不重叠（短段提前量 < 长段慢端 < 长段快端）",
      SHORT_TILES * RATE < BEATS_MIN < BEATS_MAX)

# 用真实换算件复核分位定标（读不到就跳过，不算失败）
if os.path.exists(LEVEL):
    try:
        level = json.load(io.open(LEVEL, encoding="utf-8"))
        n = len(level.get("angleData") or [])
        base = float(level.get("settings", {}).get("bpm") or 0)
        marks = {}
        for action in level.get("actions") or []:
            if action.get("eventType") != "SetSpeed":
                continue
            floor = action.get("floor", -1)
            if floor is None or floor < 0:
                continue
            is_mult = "multiplier" in str(action.get("speedType", "")).lower()
            value = float(action.get("bpmMultiplier" if is_mult else "beatsPerMinute", 1.0 if is_mult else 120.0))
            marks.setdefault(floor, []).append((float(action.get("angleOffset", 0.0)), is_mult, value))
        cur = base if base > 1 else 120.0
        eff = []
        for f in range(n):
            for _, is_mult, value in sorted(marks.get(f, []), key=lambda item: item[0]):
                cur = cur * value if is_mult else value
                cur = max(1.0, min(cur, 100000.0))
            eff.append(cur)
        ordered = sorted(eff)
        p10 = ordered[int(round((n - 1) * 0.10))]
        p90 = ordered[int(round((n - 1) * 0.90))]
        check("实测：Nightingale 换算件 p10=%.0f / p90=%.0f BPM（绝对阈值不可用）" % (p10, p90),
              p10 >= 200 and p90 >= 600 and p90 > p10 * 2)
        check("实测：长段提前量落在 [16, 32] 拍内且随段首 BPM 变化",
              abs(ahead_for_speed(p90, p10, p90) - 32.0) < 1e-9
              and abs(ahead_for_speed(p10, p10, p90) - 16.0) < 1e-9)
    except Exception as exc:  # noqa: BLE001
        check("实测：换算件可读", False, str(exc))
else:
    check("实测：换算件存在（跳过则不影响构建）", True, "not found, skipped")

# ---------------------------------------------------------------- ④ 字符集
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
          not missing, "缺 " + "".join(missing[:40]) if missing else "")

# ---------------------------------------------------------------- ⑤ 产物
try:
    with io.open(INFO, encoding="utf-8") as handle:
        info = json.load(handle)
    check("Info.json 版本 = 2.50.84", info.get("Version") == "2.50.84", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if os.path.exists(DLL):
    blob = open(DLL, "rb").read()
    for text in ("轨道出现提前量再提前一档", "长段保持用户设定", "短段保持用户设定",
                 "长段出现提前量已从旧默认 5~10 拍抬到 10~20 拍"):
        check("dll 含新文案：%s" % text, text.encode("utf-16-le") in blob)
else:
    check("devmode.dll 存在", False, DLL)

if os.path.exists(ZIP):
    with zipfile.ZipFile(ZIP) as archive:
        names = set(archive.namelist())
    for name in ("devmode.dll", "Info.json", "README.md", "LICENSE", "NOTICE", "更新说明.md"):
        check("zip 含 %s" % name, name in names)
else:
    check("zip 存在（%s）" % os.path.basename(ZIP), False, ZIP)

passed = sum(1 for ok, _, _ in RESULTS if ok)
total = len(RESULTS)
for index, (ok, name, detail) in enumerate(RESULTS, 1):
    print("%3d %s %s%s" % (index, "OK  " if ok else "FAIL", name, ("  [" + detail + "]") if detail else ""))
print("-" * 70)
print("%d/%d PASS" % (passed, total))
sys.exit(0 if passed == total else 1)
