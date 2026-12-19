# -*- coding: utf-8 -*-
"""v2.50.72 校验：判密阈值随换算倍率缩放 + 真重合判密（「轨道都挤在一起」根因修复）。

断言对 src/TrackDensityAnimator.cs / src/Settings.cs / src/Main.cs / Info.json 的静态检查。
"""
import io, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS, FAIL = [], []


def check(name, cond):
    (PASS if cond else FAIL).append(name)


def read(rel):
    return io.open(os.path.join(ROOT, rel), encoding="utf-8").read()


ta = read("src/TrackDensityAnimator.cs")
st = read("src/Settings.cs")
mn = read("src/Main.cs")
info = json.loads(read("Info.json"))

# --- Options 新增开关 ---
check("Options 有 RateScaleAngleDensity（默认 true）",
      "internal bool RateScaleAngleDensity = true;" in ta)
check("Options 有 OverlapCountsAsDense（默认 true）",
      "internal bool OverlapCountsAsDense = true;" in ta)
check("Options 有 Clone()（供规整化隔离口径）",
      "internal Options Clone()" in ta and "MemberwiseClone()" in ta)

# --- 阈值缩放 ---
check("新增 AngleThreshold 帮手", "internal static float AngleThreshold(Options options)" in ta)
check("新增 AngleCapThreshold 帮手", "internal static float AngleCapThreshold(Options options)" in ta)
check("缩放按 ConvRate 相乘", "value = (float)(value * rate);" in ta)
check("倍率合理性夹紧（0.01 < rate < 100）",
      "options.ConvRate > 0.01 && options.ConvRate < 100.0" in ta)
check("FindDenseRuns 用 AngleThreshold（不再写死 50）",
      "float angleThreshold = AngleThreshold(options);" in ta)
check("旧的写死阈值已移除",
      "float angleThreshold = options.AngleDensity > 1f ? options.AngleDensity : 50f;" not in ta)
check("DensityFraction 走缩放后的上下限",
      "float loD = AngleThreshold(options);" in ta and "float hiD = AngleCapThreshold(options);" in ta)

# --- 真重合判密 ---
check("isDense 含真重合分支",
      "bool isDense = i < n && (density[i] >= angleThreshold\n                    || (options.OverlapCountsAsDense && overlap[i]));" in ta
      or "options.OverlapCountsAsDense && overlap[i]" in ta)
check("旧的纯角度判密已移除", "bool isDense = i < n && density[i] >= angleThreshold;" not in ta)

# --- 报告文案 ---
check("报告带判密口径", "判密口径：角度密度 ≥ " in ta)
check("报告带「真重合」说明", "或 真重合（非相邻中心距 < " in ta)

# --- Settings ---
check("Settings 有 TrackDensityRateScaleAngleDensity",
      "public bool TrackDensityRateScaleAngleDensity = true;" in st)
check("Settings 有 TrackDensityOverlapCountsAsDense",
      "public bool TrackDensityOverlapCountsAsDense = true;" in st)

# --- Main 接线 ---
check("Main 接 RateScaleAngleDensity",
      "RateScaleAngleDensity = Settings.TrackDensityRateScaleAngleDensity," in mn)
check("Main 接 OverlapCountsAsDense",
      "OverlapCountsAsDense = Settings.TrackDensityOverlapCountsAsDense," in mn)
check("规整化用 Clone + 关掉两项新口径",
      "regularizeDensityOptions.RateScaleAngleDensity = false;" in mn
      and "regularizeDensityOptions.OverlapCountsAsDense = false;" in mn
      and "RegionRegularizer.Run(liveLevelData, regularizeDensityOptions" in mn)

# --- 版本 ---
check("Info.json 版本 = 2.50.72", info.get("Version") == "2.50.72")

print("v2.50.72 校验：%d 项通过, %d 项失败" % (len(PASS), len(FAIL)))
for name in PASS:
    print("  PASS  " + name)
for name in FAIL:
    print("  FAIL  " + name)
sys.exit(1 if FAIL else 0)
