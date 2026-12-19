# -*- coding: utf-8 -*-
"""v2.50.74 静态校验：聚合（聚拢）门控从「段级」收紧到「格级」。

断言源码结构 + Settings 接线 + 版本号 + 部署 dll 的运行时字符串 + dist/游戏目录一致性。
"""
import hashlib
import io
import os
import struct
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

PASS = []
FAIL = []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, ("  <- " + detail) if detail and not ok else ""))


def read(path):
    return io.open(path, "rb").read().decode("utf-8")


anim = read(os.path.join(ROOT, "src", "TrackDensityAnimator.cs"))
settings = read(os.path.join(ROOT, "src", "Settings.cs"))
main = read(os.path.join(ROOT, "src", "Main.cs"))
info = read(os.path.join(ROOT, "Info.json"))
upd = read(os.path.join(ROOT, "dist", "devmode", "更新说明.md"))
readme = read(os.path.join(ROOT, "README.md"))

# ---- 1. 逐格档位判定 ----
check("TrackDensityAnimator.cs 含逐格 TierAt", "int TierAt(int idx)" in anim)
check("TierAt 以「该格自身 overlapTile」判聚合", "return options.AssembleOnlyWhenOverlap && !overlapTile[idx] ? 1 : 0;" in anim)
check("分档按 TierAt 切段", "bool tierSwitch = inSeg && segS >= 0 && TierAt(i) != segTier;" in anim)
check("段首重置为 segTier", "segTier = TierAt(i);" in anim)
check("档 0 = 聚合分支存在", "if (segTier == 0)" in anim)
check("档 1 = 密格但淡入分支存在", "else if (segTier == 1)" in anim)
check("档 1 淡出仍按密度（BeatsForDensity）", anim.count("behind = BeatsForDensity(segPeak, options);") == 2)
check("档 1 淡入用 FadeInAheadForDensity", "denseFadeSegments++;" in anim)
check("旧 segDense 已彻底移除", "segDense" not in anim)
check("旧 overlapTile 段级来源已移除", "if (runs[r].Overlap)\n                    {\n                        overlapTile[t] = true;" not in anim)
check("新增 denseFadeSegments 统计", "int denseFadeSegments = 0;" in anim)
check("报告文案含「聚合门控收到格级」", "v2.50.74 聚合门控收到格级" in anim)
check("报告文案含「仅真重合的格」", "**仅真重合的格**" in anim)

# ---- 2. ComputeProximity 抽取 ----
check("新增 ComputeProximity 静态方法", "internal static void ComputeProximity(double[] xs, double[] ys, Options options," in anim)
check("ComputeProximity 返回三个数组",
      "out int[] crowd, out bool[] overlap, out int[] overlapNeighbors)" in anim)
check("FindDenseRuns 改调 ComputeProximity", "ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors);" in anim)
check("Run 逐格取 overlapTile", "ComputeProximity(tileXs, tileYs, options, out tileCrowd, out overlapTile, out tileNeighbors);" in anim)
check("Run 里逐格算几何（ComputeTiles）", "LevelUntangler.ComputeTiles(angles, out tileXs, out tileYs);" in anim)

# ---- 3. Settings / Main 接线 ----
check("Settings 含 TrackDensityAssembleOnlyWhenOverlap", "public bool TrackDensityAssembleOnlyWhenOverlap = true;" in settings)
check("Settings 注释标 v2.50.74 收到格级", "v2.50.74 收到格级" in settings)
check("Main 接线 AssembleOnlyWhenOverlap", "AssembleOnlyWhenOverlap = Settings.TrackDensityAssembleOnlyWhenOverlap," in main)

# ---- 4. 版本号 ----
check("Info.json Version = 2.50.74", '"Version": "2.50.74"' in info)
check("更新说明标题 v2.50.74", "# devmode 更新说明（最新 v2.50.74）" in upd)
check("更新说明含 v2.50.74 章节", "## v2.50.74 修复" in upd)
check("README 含条目 104", "\n104. 聚合（聚拢）门控从段级收紧到格级修复" in readme)
check("README 旧条目 103 仍在", "\n103. 聚合（聚拢）只在真重合时用修复" in readme)

# ---- 5. 部署产物 ----
dist_dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
game_dll = os.path.join(GAME, "devmode.dll")
if os.path.isfile(dist_dll) and os.path.isfile(game_dll):
    h1 = hashlib.sha256(open(dist_dll, "rb").read()).hexdigest()
    h2 = hashlib.sha256(open(game_dll, "rb").read()).hexdigest()
    check("dist dll == 游戏目录 dll", h1 == h2, "%s vs %s" % (h1[:16], h2[:16]))
    check("dist Info.json == 游戏目录 Info.json",
          open(os.path.join(ROOT, "dist", "devmode", "Info.json"), "rb").read()
          == open(os.path.join(GAME, "Info.json"), "rb").read())

    # dll 里的中文字符串是 .NET #US 堆（UTF-16LE），必须按字节搜
    blob = open(dist_dll, "rb").read()
    for needle in ("聚合门控收到格级", "仅真重合的格", "不重合，走 Fade"):
        check("dll 含运行时字符串「%s」" % needle,
              blob.find(needle.encode("utf-16-le")) >= 0)
else:
    check("dist/devmode/devmode.dll 存在", False, dist_dll)

print("\n%d/%d PASS" % (len(PASS), len(PASS) + len(FAIL)))
if FAIL:
    print("FAILED:", "; ".join(FAIL))
    sys.exit(1)
