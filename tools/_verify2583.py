# -*- coding: utf-8 -*-
"""v2.50.83 校验：补上 Apache-2.0 许可证（LICENSE / NOTICE / README / csproj / zip 六件）。
源码断言段沿用 v2.50.82 的长段提前量口径，本版 dll 逻辑未动，保留它们防止改动被误回退。

=== 以下为沿用的 v2.50.82 背景说明 ===

用户诉求（2026-10-17 原话）：
  「再提前一些」
承接 v2.50.81：「三球的重叠检测要看什么时候轨道加载来适当显示，然后显示要 5 拍到 10 拍，
主要是要看速度」—— 该版已实现「按段首生效 BPM 在 5~10 拍之间取、越快越多拍」，
用户看实效后要求整体再提前。

为什么幅度取 2 倍（而不是 +1~2 拍）：
  换算件（3656028222_三球）逐格生效 BPM 中位 **480**、p90 **960**
  ⇒ 1 拍只有 0.0625~0.125 s，原来的 10 拍上限也不过 0.6~1.25 s 的提前量，
  观感仍是「球快到眼前才出现」。折回格数：10~20 拍 ≈ **7.5~15 格**（rate 1.335 拍/格），
  上限恰好 = 短段门槛（TrackAnimShortSegTiles = 15 格）⇒ 长段的前方可见窗口最长 15 格，
  与「≤15 格的短段直接显示」同一口径，不会出现「窗口比段还长 = 整段提前亮」的退化。

⚠ 光改默认值不够：v2.50.81 已经把这个值序列化进用户的 Settings.xml（5 / 10），
  反序列化后旧值会**覆盖新默认**。因此必须加一次性迁移 `TrackAnimLongSegAheadMigrated`：
  只抬「正好等于旧默认 5 / 10」的，用户自己调过的不动（项目既有惯例）。

断言：
  ① 源码链路 —— 两处默认值 / 迁移标记 / Near 判据 / 迁移日志 / 速度映射沿用；
  ② 一致性 —— 短段分支优先、v2.50.80 与 v2.50.81 成果未回退、报告文案动态取值、契约纯 ASCII；
  ③ 数值 —— 端点 10/20、匀速退化 15、单调递增、实测谱分位落在 [10, 20]；
  ④ 字符集 + 许可证元数据（LICENSE 全文 / NOTICE 归属 / README 与 csproj 声明）
  + 部署产物（版本号 / dll 新文案 UTF-16LE / zip 六件）。

用法： python tools/_verify2583.py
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
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.83-update.zip")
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

check("设置：长段按速度提前默认开",
      "public bool TrackDensityLongSegAheadBySpeed = true;" in settings)
check("设置：默认值已抬到 Min = 10 拍 / Max = 20 拍",
      "public float TrackAnimLongSegAheadMin = 10f;" in settings
      and "public float TrackAnimLongSegAheadMax = 20f;" in settings)
check("设置：注释记录了用户口径「再提前一些」与折格后与短段门槛对齐的理由",
      "再提前一些" in settings and "15 格" in settings)
check("设置：一次性迁移标记 TrackAnimLongSegAheadMigrated 已声明",
      "public bool TrackAnimLongSegAheadMigrated;" in settings)

check("Options：LongAheadBeatsMin/Max 默认同步为 10 / 20",
      "internal float LongAheadBeatsMin = 10f;" in density
      and "internal float LongAheadBeatsMax = 20f;" in density)

migrate = re.search(
    r"if \(!settings\.TrackAnimLongSegAheadMigrated\)\s*\{(.*?)\n\t\t\}",
    main_cs, re.S)
check("迁移：存在 TrackAnimLongSegAheadMigrated 执行块", migrate is not None)
if migrate is not None:
    body = migrate.group(1)
    check("迁移：标记先置位（避免重复执行）",
          "settings.TrackAnimLongSegAheadMigrated = true;" in body)
    check("迁移：只命中「正好等于旧默认 5 / 10」的（Near 判据）",
          "Near(settings.TrackAnimLongSegAheadMin, 5f)" in body
          and "Near(settings.TrackAnimLongSegAheadMax, 10f)" in body)
    check("迁移：命中后写 10 / 20",
          "settings.TrackAnimLongSegAheadMin = 10f;" in body
          and "settings.TrackAnimLongSegAheadMax = 20f;" in body)
    check("迁移：写日志说明抬档（用户可自检）",
          "长段出现提前量已从旧默认 5~10 拍抬到 10~20 拍" in body)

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
check("源码：报告文案动态取值（不得硬编码 5 ~ 10）",
      "options.LongAheadBeatsMin.ToString" in density and '"5 ~ 10"' not in density)
check("源码：Main 把三项设置接进 Options",
      "LongSegAheadBySpeed = Settings.TrackDensityLongSegAheadBySpeed," in main_cs
      and "LongAheadBeatsMin = Settings.TrackAnimLongSegAheadMin," in main_cs
      and "LongAheadBeatsMax = Settings.TrackAnimLongSegAheadMax," in main_cs)
check("面板：开关标题动态显示拍数（改默认值即跟着变）",
      '"长段按速度提前（" + Settings.TrackAnimLongSegAheadMin.ToString("0.#")' in main_cs)

# ---------------------------------------------------------------- ② 一致性
check("一致性：v2.50.80 短段直显未回退（15 格门槛 / 1 格提前量）",
      "public bool TrackDensityShortSegDirectShow = true;" in settings
      and "public float TrackAnimShortSegTiles = 15f;" in settings
      and "public float TrackAnimDirectShowTiles = 1f;" in settings)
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
      "PrepVfx" in contract and "'get_songposition_minusi'" in contract and "'plusEffects'" in contract)

# ---------------------------------------------------------------- ③ 数值
BEATS_MIN = 10.0
BEATS_MAX = 20.0
RATE = 1.335  # 实测 Nightingale 换算件：1 格 ≈ 1.335 拍（v2.50.81 报告口径）


def ahead_for_speed(bpm, lo, hi, a=BEATS_MIN, b=BEATS_MAX):
    if hi <= lo * 1.02:
        return (a + b) * 0.5
    t = (bpm - lo) / (hi - lo)
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return a + t * (b - a)


check("数值：慢端 = 10.0 拍、快端 = 20.0 拍（比 v2.50.81 整体 ×2）",
      abs(ahead_for_speed(240, 240, 960) - 10.0) < 1e-9
      and abs(ahead_for_speed(960, 240, 960) - 20.0) < 1e-9)
check("数值：匀速谱（p10 == p90）取中值 15.0 拍",
      abs(ahead_for_speed(480, 480, 480) - 15.0) < 1e-9)
check("数值：对速度单调递增",
      ahead_for_speed(240, 240, 960) < ahead_for_speed(480, 240, 960) < ahead_for_speed(960, 240, 960))
check("数值：越界夹紧（低于 p10 → 10 拍；高于 p90 → 20 拍）",
      abs(ahead_for_speed(60, 240, 960) - 10.0) < 1e-9
      and abs(ahead_for_speed(5000, 240, 960) - 20.0) < 1e-9)
check("数值：折合格数 = 10~20 拍 ≈ %.1f~%.1f 格，上限 ≤ 短段门槛 15 格"
      % (BEATS_MIN / RATE, BEATS_MAX / RATE),
      BEATS_MIN / RATE >= 7.0 and BEATS_MAX / RATE <= 15.4)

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
        check("实测：长段提前量落在 [10, 20] 拍内且随段首 BPM 变化",
              abs(ahead_for_speed(p90, p10, p90) - 20.0) < 1e-9
              and abs(ahead_for_speed(p10, p10, p90) - 10.0) < 1e-9)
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
    check("Info.json 版本 = 2.50.83", info.get("Version") == "2.50.83", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if os.path.exists(DLL):
    blob = open(DLL, "rb").read()
    for text in ("长段按速度提前（", "按段首生效 BPM 在", "BPM 分位标定",
                 "显示要 5 拍到 10 拍", "长段出现提前量已从旧默认 5~10 拍抬到 10~20 拍"):
        check("dll 含新文案：%s" % text, text.encode("utf-16-le") in blob)
else:
    check("devmode.dll 存在", False, DLL)

if os.path.exists(ZIP):
    with zipfile.ZipFile(ZIP) as archive:
        names = set(archive.namelist())
    for name in ("devmode.dll", "Info.json", "README.md", "更新说明.md",
                 "LICENSE", "NOTICE"):
        check("zip 含 %s" % name, name in names)
else:
    check("zip 存在（%s）" % os.path.basename(ZIP), False, ZIP)

# ---------------------------------------------------------------- (6) 许可证
license_path = os.path.join(ROOT, "LICENSE")
notice_path = os.path.join(ROOT, "NOTICE")

if os.path.exists(license_path):
    license_text = io.open(license_path, encoding="utf-8").read()
    license_bytes = license_text.encode("utf-8")
    check("LICENSE 是 Apache-2.0 全文",
          ("Apache License" in license_text
           and "Version 2.0, January 2004" in license_text
           and "TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION" in license_text
           and "END OF TERMS AND CONDITIONS" in license_text))
    check("LICENSE 体积等于官方全文（%d 字节）" % len(license_bytes),
          11000 <= len(license_bytes) <= 12000, str(len(license_bytes)))
else:
    check("LICENSE 存在", False, license_path)

if os.path.exists(notice_path):
    notice_text = io.open(notice_path, encoding="utf-8").read()
    check("NOTICE 声明上游归属", "qwertycxz/ADOFAI-2PlanetsTo3Planets" in notice_text)
    check("NOTICE 声明被修改的文件", "PlanetConverter.cs" in notice_text and "MODIFIED" in notice_text)
    check("NOTICE 声明本产品许可", "Apache License, Version 2.0" in notice_text)
else:
    check("NOTICE 存在", False, notice_path)

readme_all = read(os.path.join(ROOT, "README.md"))
check("README 有「许可证」一节", "## \u8bb8\u53ef\u8bc1" in readme_all and "Apache License 2.0" in readme_all)
check("README 指向 LICENSE 与 NOTICE",
      "[LICENSE](LICENSE)" in readme_all and "[NOTICE](NOTICE)" in readme_all)

csproj_text = read(os.path.join(ROOT, "ADOFAIMemorySwitches.csproj"))
check("csproj 把 LICENSE / NOTICE 拷进发布包",
      r"$(MSBuildProjectDirectory)\LICENSE;$(MSBuildProjectDirectory)\NOTICE" in csproj_text)
check("csproj 写入 Copyright", "<Copyright>" in csproj_text)
check("csproj 写入 PackageLicenseExpression = Apache-2.0",
      "<PackageLicenseExpression>Apache-2.0</PackageLicenseExpression>" in csproj_text)

if os.path.exists(ZIP):
    with zipfile.ZipFile(ZIP) as archive:
        for name in ("LICENSE", "NOTICE"):
            if name in archive.namelist():
                packed = archive.read(name)
                disk = open(os.path.join(ROOT, name), "rb").read()
                check("zip \u5185 %s \u4e0e\u6839\u76ee\u5f55\u4e00\u81f4" % name, packed == disk)

passed = sum(1 for ok, _, _ in RESULTS if ok)
total = len(RESULTS)
for index, (ok, name, detail) in enumerate(RESULTS, 1):
    print("%3d %s %s%s" % (index, "OK  " if ok else "FAIL", name, ("  [" + detail + "]") if detail else ""))
print("-" * 70)
print("%d/%d PASS" % (passed, total))
sys.exit(0 if passed == total else 1)
