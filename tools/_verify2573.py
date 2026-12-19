# -*- coding: utf-8 -*-
"""v2.50.73 校验：聚合（聚拢）只在真重合时用 —— 不重叠的密格段改走淡入淡出。

用户口径：「这个要适当，有淡出的话就 不必要聚拢了，如果重叠才聚拢」。

两层校验：
  1) 源码静态断言（TrackDensityAnimator / Settings / Main / Info.json）；
  2) 部署到游戏目录的 devmode.dll 里查「仅真重合」等 UTF-16LE 运行时字符串，
     并核对 built == deployed 的 SHA256（证明改动真的进了游戏）。
"""
import hashlib
import io
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
PASS, FAIL = [], []


def check(name, cond):
    (PASS if cond else FAIL).append(name)


def read(rel):
    return io.open(os.path.join(ROOT, rel), encoding="utf-8").read()


ta = read("src/TrackDensityAnimator.cs")
st = read("src/Settings.cs")
mn = read("src/Main.cs")
info = json.loads(read("Info.json"))

# --- Options 新开关 ---
check("Options 有 AssembleOnlyWhenOverlap（默认 true）",
      "internal bool AssembleOnlyWhenOverlap = true;" in ta)

# --- 真重合判别数据（DenseRun.Overlap -> overlapTile 平行数组）---
check("新增 overlapTile 平行数组", "bool[] overlapTile = new bool[n];" in ta)
check("按段写入 overlapTile（runs[r].Overlap 门控）",
      "if (runs[r].Overlap)" in ta and "overlapTile[t] = true;" in ta)
check("段级累积 segOverlap 声明", "bool segOverlap = false;" in ta)
check("段首带入 overlapTile", "segOverlap = overlapTile[i];" in ta)
check("段内任一格真重合即算重叠段", "if (overlapTile[i])\n                    {\n                        segOverlap = true;\n                    }" in ta
      or "if (overlapTile[i])" in ta)

# --- 出现动画分支 ---
check("密格段聚合受 AssembleOnlyWhenOverlap || segOverlap 门控",
      "if (!options.AssembleOnlyWhenOverlap || segOverlap)" in ta)
check("聚合段计数 assembleSegments", "int assembleSegments = 0;" in ta and "assembleSegments++;" in ta)
check("不重叠密格段改走 Fade（ahead 走 FadeInAheadForDensity）",
      "segAppear = \"Fade\";" in ta)
check("淡出仍按密度自适应（BeatsForDensity 仍在密集分支）",
      "behind = BeatsForDensity(segPeak, options);" in ta)

# --- 报告文案 ---
check("报告带「聚合（聚拢）… 仅真重合」", "聚合（聚拢）" in ta and "**仅真重合**" in ta)
check("报告带「不重合，走 Fade」", "不重合，走 Fade" in ta)
check("报告把其它段与不重合密格段并列", "其它段 / 不重合的密格段 = Fade 淡入到达前 " in ta)

# --- Settings ---
check("Settings 有 TrackDensityAssembleOnlyWhenOverlap",
      "public bool TrackDensityAssembleOnlyWhenOverlap = true;" in st)

# --- Main 接线 ---
check("Main 接 AssembleOnlyWhenOverlap",
      "AssembleOnlyWhenOverlap = Settings.TrackDensityAssembleOnlyWhenOverlap," in mn)

# --- 版本 ---
check("Info.json 版本 = 2.50.73", info.get("Version") == "2.50.73")

# --- 部署 dll 运行时字符串 + 哈希一致 ---
built = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
if os.path.isfile(GAME_DLL) and os.path.isfile(built):
    with open(GAME_DLL, "rb") as f:
        raw = f.read()
    with open(built, "rb") as f:
        raw_built = f.read()

    def has_u16(s):
        return s.encode("utf-16-le") in raw

    check("dll 含 UTF-16LE「仅真重合」", has_u16("仅真重合"))
    check("dll 含 UTF-16LE「聚合（聚拢）」", has_u16("聚合（聚拢）"))
    check("dll 含 UTF-16LE「不重合，走 Fade」", has_u16("不重合，走 Fade"))
    check("built == deployed 的 SHA256",
          hashlib.sha256(raw).hexdigest() == hashlib.sha256(raw_built).hexdigest())
    check("dll 体量正常（> 300KB）", len(raw) > 300 * 1024)
else:
    check("找到 deployed/built devmode.dll", False)

print("v2.50.73 校验：%d 项通过, %d 项失败" % (len(PASS), len(FAIL)))
for name in PASS:
    print("  PASS  " + name)
for name in FAIL:
    print("  FAIL  " + name)
sys.exit(1 if FAIL else 0)
