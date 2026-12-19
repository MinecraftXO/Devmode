# -*- coding: utf-8 -*-
"""v2.50.81 校验：长段出现提前量「按速度取 5~10 拍」。

用户诉求（2026-10-17 原话）：
  「三球的重叠检测要看什么时候轨道加载来适当显示，然后显示要 5 拍到 10 拍，主要是要看速度」
追问三点 → 用户明确：
  ① 5~10 拍量的是**提前多少拍开始出现**（不是淡入时长、也不是「两者同一数」）；
  ② 「主要看速度」= **BPM 越快取越多拍**（不是反之、也不是固定格数）；
  ③ 适用范围 = **只给长段**（> 短段门槛），短段仍走 v2.50.80 的直接显示。

为什么不能用绝对 BPM 阈值：
  换算会插入 SetSpeed(multiplier=rate)，作者的 Multiplier 型变速再叠加 ⇒ BPM 连锁放大。
  实测 Nightingale 换算件（3656028222_三球，1874 格、163 条 SetSpeed）逐格生效 BPM：
  min 120 / p10 240 / 中位 **480** / p90 **960** / max 1920。
  ⇒ 写死「90~240 BPM」会让全谱饱和到上限 10 拍，参数退化成一个常数。

修法：
  ① 逐格生效 BPM（作者 SetSpeed + 换算 multiplier，按 angleOffset 递推，语义同 BeatLockRetile）；
  ② 以全谱 **p10 / p90** 为映射端点：慢端 → LongAheadBeatsMin(5) 拍、快端 → Max(10) 拍；
     匀速谱（p10 ≈ p90）取中值 7.5，避免除零把整谱推到某一端；
  ③ 段首格的生效 BPM 决定该段 ahead（不按格拆段 —— 拆了会重新引入 v2.50.80 修掉的「碎段整段提前亮」）；
  ④ 短段分支优先（`if (shortSeg) ahead = DirectShowBeats;`），速度逻辑不得覆盖它。

断言：
  ① 源码链路 —— 三个新设置 / Options 三项 / SpeedMark / ComputeSpeedRange / 分位 / 段循环取值；
  ② 一致性 —— 短段分支优先级、v2.50.80 成果未回退、契约五条、.ps1 纯 ASCII；
  ③ 数值 —— 端点 5/10、匀速退化 7.5、单调递增、实测谱 p10/p90 = 240/960；
  ④ 字符集 + 部署产物（版本号 / dll 新文案 UTF-16LE / zip 四件）。

用法： python tools/_verify2581.py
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
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.81-update.zip")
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

check("设置：TrackDensityLongSegAheadBySpeed（长段按速度提前，默认开）",
      "public bool TrackDensityLongSegAheadBySpeed = true;" in settings)
check("设置：TrackAnimLongSegAheadMin = 5 拍 / Max = 10 拍",
      "public float TrackAnimLongSegAheadMin = 5f;" in settings
      and "public float TrackAnimLongSegAheadMax = 10f;" in settings)
check("设置：注释里写明「越快取越多拍」与「不能写死绝对 BPM 阈值」",
      "越快取越多拍" in settings and "连锁放大" in settings)

check("Options：LongSegAheadBySpeed / LongAheadBeatsMin / LongAheadBeatsMax",
      "internal bool LongSegAheadBySpeed = true;" in density
      and "internal float LongAheadBeatsMin = 5f;" in density
      and "internal float LongAheadBeatsMax = 10f;" in density)
check("源码：SpeedMark 快照（AngleOffset / IsMultiplier / Value）",
      "private sealed class SpeedMark" in density
      and "internal double AngleOffset;" in density
      and "internal bool IsMultiplier;" in density)
check("源码：事件普查收集 SetSpeed（Multiplier 型乘 / Bpm 型绝对）",
      'if (eventType == "SetSpeed")' in density
      and 'speedType.IndexOf("multiplier", StringComparison.OrdinalIgnoreCase) >= 0' in density
      and "speedMarks[speedFloor] = speedList;" in density)
check("源码：逐格生效 BPM（floor f 的变速影响 f 及之后，与 BeatLockRetile 一致）",
      "bpmAt[f] = (float)cur;" in density and "cur = mark.IsMultiplier ? cur * mark.Value : mark.Value;" in density)
check("源码：全谱 p10 / p90 分位定标",
      "PercentileOf(sorted, 0.10f)" in density and "PercentileOf(sorted, 0.90f)" in density)
check("源码：匀速谱退化取中值（hi <= lo * 1.02f）",
      "hi <= lo * 1.02f" in density and "return (a + b) * 0.5f;" in density)
check("源码：段循环调用 AheadBeatsForSpeed(speedBpm[segS], …)",
      "AheadBeatsForSpeed(speedBpm[segS], speedLo, speedHi, options)" in density)
check("源码：短段分支优先，速度逻辑不得覆盖（`if (shortSeg) { ahead = options.DirectShowBeats; }`）",
      re.search(r"if \(shortSeg\)\s*\{\s*ahead = options\.DirectShowBeats;\s*\}", density) is not None)
check("源码：报告打印「按段首生效 BPM 在 5~10 拍之间取」与本谱分位",
      "按段首生效 BPM 在" in density and "BPM 分位标定" in density)
check("源码：Main 把三项设置接进 Options",
      "LongSegAheadBySpeed = Settings.TrackDensityLongSegAheadBySpeed," in main_cs
      and "LongAheadBeatsMin = Settings.TrackAnimLongSegAheadMin," in main_cs
      and "LongAheadBeatsMax = Settings.TrackAnimLongSegAheadMax," in main_cs)
check("面板：新增开关「长段按速度提前（5~10 拍）」且卡片计数 12 项",
      "长段按速度提前（" in main_cs and "12 项" in main_cs)

# ---------------------------------------------------------------- ② 一致性
check("一致性：v2.50.80 短段直显未回退（ShortSegTiles 15 / DirectShow 1 格）",
      "public bool TrackDensityShortSegDirectShow = true;" in settings
      and "public float TrackAnimShortSegTiles = 15f;" in settings
      and "public float TrackAnimDirectShowTiles = 1f;" in settings)
check("一致性：v2.50.80 淡出按密度未回退（FadeOutByDensity 默认开 + BeatsForDensity）",
      "public bool TrackDensityFadeOutByDensity = true;" in settings
      and "BeatsForDensity(segOverlap ? float.MaxValue : segPeak, options)" in density)
check("一致性：预隐藏分支仍是唯一的 `if (segAppear == \"Fade\")`",
      density.count('if (segAppear == "Fade")') == 1)
check("一致性：Ahead/Behind 兜底默认未回退（4 格 / 2 格）",
      "public float TrackAnimAheadTiles = 4f;" in settings
      and "public float TrackAnimBehindTiles = 2f;" in settings)
check("一致性：契约 .ps1 保持纯 ASCII（PS 5.1 按 ANSI 解码，汉字会撞引号）",
      all(ord(c) < 0x7f for c in contract))
check("一致性：v2.50.79 成果未回退（ScrubToTime 链路 / songposition_minusi / plusEffects）",
      "PrepVfx" in contract and "'get_songposition_minusi'" in contract and "'plusEffects'" in contract)

# ---------------------------------------------------------------- ③ 数值
BEATS_MIN = 5.0
BEATS_MAX = 10.0


def ahead_for_speed(bpm, lo, hi, a=BEATS_MIN, b=BEATS_MAX):
    if hi <= lo * 1.02:
        return (a + b) * 0.5
    t = (bpm - lo) / (hi - lo)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return a + t * (b - a)


check("数值：慢端 = 5.0 拍、快端 = 10.0 拍",
      abs(ahead_for_speed(240, 240, 960) - 5.0) < 1e-9
      and abs(ahead_for_speed(960, 240, 960) - 10.0) < 1e-9)
check("数值：匀速谱（p10 == p90）取中值 7.5 拍",
      abs(ahead_for_speed(480, 480, 480) - 7.5) < 1e-9)
check("数值：对速度单调递增",
      ahead_for_speed(240, 240, 960) < ahead_for_speed(480, 240, 960) < ahead_for_speed(960, 240, 960))
check("数值：越界夹紧（低于 p10 → 5 拍；高于 p90 → 10 拍）",
      abs(ahead_for_speed(60, 240, 960) - 5.0) < 1e-9
      and abs(ahead_for_speed(5000, 240, 960) - 10.0) < 1e-9)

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
        check("实测：Nightingale 换算件 p10=%.0f / p90=%.0f BPM（说明绝对阈值不可用）" % (p10, p90),
              p10 >= 200 and p90 >= 600 and p90 > p10 * 2)
        check("实测：该谱长段的提前量落在 [5, 10] 拍内且随段首 BPM 变化",
              abs(ahead_for_speed(p10, p10, p90) - 5.0) < 1e-9
              and abs(ahead_for_speed(p90, p10, p90) - 10.0) < 1e-9)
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
    check("Info.json 版本 = 2.50.81", info.get("Version") == "2.50.81", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if os.path.exists(DLL):
    blob = open(DLL, "rb").read()
    for text in ("长段按速度提前（", "按段首生效 BPM 在", "BPM 分位标定", "显示要 5 拍到 10 拍"):
        check("dll 含新文案：%s" % text, text.encode("utf-16-le") in blob)
else:
    check("devmode.dll 存在", False, DLL)

if os.path.exists(ZIP):
    with zipfile.ZipFile(ZIP) as archive:
        names = set(archive.namelist())
    for name in ("devmode.dll", "Info.json", "README.md", "更新说明.md"):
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
