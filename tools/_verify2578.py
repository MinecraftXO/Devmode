# -*- coding: utf-8 -*-
"""v2.50.78 校验：全谱统一「球到前 4 格出现 / 走过 2 格消失」。

用户口径（逐轮收敛后落定）：
  ① 「聚拢是动画，不是用位置轨道做的」  → 落到「聚拢要换实现」；
  ② 「就是不要一下子显示那么多，哪怕是聚拢也不行」；
  ③ 档位「中等 4 / 2」 = 球到前 4 格出现、走过 2 格消失（含聚拢档，全谱统一）。

改动：v2.50.24/26 的「其它段淡入提前 5~7 拍（按密度插值）」与「密格段聚拢档 ahead = 3f 硬编码」
全部作废 —— 出现 / 消失范围**全谱统一**，由 Settings.TrackAnimAheadTiles / TrackAnimBehindTiles
（单位：**格**）在换算期按 rate 折成拍（成品里 1 格 = rate 拍；2→3 球 rate = 2/3 ⇒ 2.667 / 1.333 拍）。

断言：
  ① 源码链路 —— 新字段 / 新 Options / TilesOfBeats / 旧参数全清 / 三档统一取值 / 面板与报告文案；
  ② 数值一致性 —— 4 格 × 2/3 ≈ 2.667 拍、2 格 × 2/3 ≈ 1.333 拍；旧「3 拍聚回」文案已统一；
  ③ 字体预热字符集 —— 覆盖 src/*.cs 全部字面量字符（漏字会吃掉 UMM 提速成果）；
  ④ 部署产物 —— 版本号、dll 新文案（UTF-16LE）、zip 四件。

用法： python tools/_verify2578.py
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
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.78-update.zip")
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

check("Settings 新增 TrackAnimAheadTiles（格，默认 4）",
      "public float TrackAnimAheadTiles = 4f;" in settings)
check("Settings 新增 TrackAnimBehindTiles（格，默认 2）",
      "public float TrackAnimBehindTiles = 2f;" in settings)
check("旧三个参数保留（只为 Settings.xml 反序列化兼容）",
      "public float TrackAnimFadeOutBehind = 3f;" in settings
      and "public float TrackAnimFadeInAheadMin = 5f;" in settings
      and "public float TrackAnimFadeInAheadMax = 7f;" in settings)
check("旧迁移标记保留", "public bool TrackAnimFadeOutBehindMigrated;" in settings)

check("Options.AheadBeats 默认 2.667 拍", "internal float AheadBeats = 2.667f;" in density)
check("Options.BehindBeats 默认 1.333 拍", "internal float BehindBeats = 1.333f;" in density)
check("旧 Options 字段已删除（FadeOutBehind / FadeInAheadMin / FadeInAheadMax）",
      "FadeOutBehind" not in density
      and "FadeInAheadMin" not in density
      and "FadeInAheadMax" not in density)
check("FadeInAheadForDensity 已删除（不再按密度插值）",
      "FadeInAheadForDensity" not in density)

check("TilesOfBeats 折格函数存在",
      "private static float TilesOfBeats(float beats, Options options)" in density)
check("TilesOfBeats 是「拍 ÷ rate」", "return (float)(beats / rate);" in density)

check("段循环统一取值：float ahead = options.AheadBeats（全谱恰好一处）",
      density.count("float ahead = options.AheadBeats;") == 1)
check("段循环统一取值：float behind = options.BehindBeats（全谱恰好一处）",
      density.count("float behind = options.BehindBeats;") == 1)
check("统一取值发生在分档之前（segTier == 0 之前）",
      density.index("float ahead = options.AheadBeats;") < density.index("if (segTier == 0)"))
check("三档不再各自赋值 ahead（else 分支里没有 ahead =）",
      density.count("ahead = options.AheadBeats") == 1)
check("三档不再各自赋值 behind（else 分支里没有 behind =）",
      density.count("behind = options.BehindBeats") == 1)

check("报告用 TilesOfBeats 折回格（出现）", "TilesOfBeats(options.AheadBeats, options)" in density)
check("报告用 TilesOfBeats 折回格（消失）", "TilesOfBeats(options.BehindBeats, options)" in density)
check("报告文案含全谱统一说明", "；出现 / 消失范围全谱统一" in density)
check("旧「球到前 3 拍聚回」文案已统一", "球到前 3 拍聚回" not in density)
check("新「球到前 4 格出现，不预隐藏」文案", "球到前 4 格出现，不预隐藏" in density)

check("Main 按 rate 折算 AheadBeats",
      "AheadBeats = (float)(Settings.TrackAnimAheadTiles * convRate)," in main_cs)
check("Main 按 rate 折算 BehindBeats",
      "BehindBeats = (float)(Settings.TrackAnimBehindTiles * convRate)," in main_cs)
check("Main 把 ConvRate 一并传进 Options", "ConvRate = convRate," in main_cs)
check("面板文案 = 球到前 4 格出现、走过 2 格消失",
      "球到前 4 格出现、走过 2 格消失；聚拢只给真重合的格" in main_cs)
check("旧面板文案「球到前 5~7 拍淡入」已不存在",
      "球到前 5~7 拍淡入" not in main_cs)
check("换算编舞卡片计数仍 9 项",
      'CardGroup("tri.choreo", "换算编舞（轨道与演出）", "9 项", true)' in main_cs)

# ---------------------------------------------------------------- ② 数值一致性
RATE = 2.0 / 3.0  # 2→3 球
match = re.search(r"internal float AheadBeats = ([0-9.]+)f;", density)
ahead = float(match.group(1)) if match else -1.0
check("AheadBeats 与「4 格 × 2/3」一致（%.3f 拍）" % ahead,
      abs(ahead - 4.0 * RATE) < 0.002)
match = re.search(r"internal float BehindBeats = ([0-9.]+)f;", density)
behind = float(match.group(1)) if match else -1.0
check("BehindBeats 与「2 格 × 2/3」一致（%.3f 拍）" % behind,
      abs(behind - 2.0 * RATE) < 0.002)
check("Settings 默认格数 = 4 / 2",
      "public float TrackAnimAheadTiles = 4f;" in settings
      and "public float TrackAnimBehindTiles = 2f;" in settings)
check("v2.50.77 的游戏契约未回退（出现动画反射基线仍在）",
      "ffxFloorAppearPlus = @('animType', 'FloorSetup', 'StartEffect')" in contract)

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
    check("Info.json 版本 = 2.50.78", info.get("Version") == "2.50.78", str(info.get("Version")))
except Exception as exc:  # noqa: BLE001
    check("Info.json 可解析", False, str(exc))

if not os.path.exists(DLL):
    check("部署 dll 存在", False, DLL)
else:
    with open(DLL, "rb") as handle:
        blob = handle.read()
    check("部署 dll 体积合理（%d B）" % len(blob), len(blob) > 300000)
    for text in ["球到前 4 格出现、走过 2 格消失；聚拢只给真重合的格",
                 "球到前 4 格出现，不预隐藏",
                 "；出现 / 消失范围全谱统一"]:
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
