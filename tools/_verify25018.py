# -*- coding: utf-8 -*-
# v2.50.18 校验：密区规整化（RegionRegularizer）
import os, struct, hashlib

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_BUILT = os.path.join(ROOT, "bin", "Release", "devmode.dll")
DLL_DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")

results = []
def check(name, ok):
    results.append((name, bool(ok)))
    print(("PASS " if ok else "FAIL ") + name)

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

# 1) dll 新鲜度（今天构建）
import time
fresh = time.time() - os.path.getmtime(DLL_BUILT) < 3600
check("built dll 1 小时内新鲜", fresh)

# 2) built == deployed
check("built == deployed (SHA256)", sha(DLL_BUILT) == sha(DLL_DEPLOYED))

# 3) 源码断言（符号级：局部变量不进元数据、注释不进 dll —— 别再踩）
src_rr = open(os.path.join(ROOT, "src", "RegionRegularizer.cs"), encoding="utf-8").read()
check("RegionRegularizer: SolveChunk/SolveSplit/Forward 齐全",
      all(s in src_rr for s in ("SolveChunk", "SolveSplit", "private static void Forward", "MergeIntoChunks")))
check("RegionRegularizer: 绕数搜索与转角上限",
      "2.0 * Math.PI" in src_rr and "MaxTurnDeg" in src_rr)
check("RegionRegularizer: 倍频进/出事件",
      '"SetSpeed"' in src_rr and '"Multiplier"' in src_rr and "bpmMultiplier" in src_rr)
check("RegionRegularizer: midspin 块跳过重铺", "998.5f" in src_rr)

src_tda = open(os.path.join(ROOT, "src", "TrackDensityAnimator.cs"), encoding="utf-8").read()
check("TrackDensityAnimator: MergeIntoChunks 抽出且 Run 调用",
      "internal static List<DenseRun> MergeIntoChunks" in src_tda and "MergeIntoChunks(runs, options, n)" in src_tda)

src_main = open(os.path.join(ROOT, "src", "Main.cs"), encoding="utf-8").read()
check("Main: 规整化在密度动画之前接线",
      src_main.find("RegionRegularizer.Run") < src_main.find("TrackDensityAnimator.Run(liveLevelData")
      and "EnableRegionRegularize" in src_main and "RegionSpeedMultiplier" in src_main)

src_set = open(os.path.join(ROOT, "src", "Settings.cs"), encoding="utf-8").read()
check("Settings: 四个新键", all(k in src_set for k in
      ("EnableRegionRegularize", "RegionRegularizeMaxTurn", "EnableRegionSpeedUp", "RegionSpeedMultiplier")))

# 4) Info.json 版本
import json
info = json.load(open(os.path.join(ROOT, "Info.json"), encoding="utf-8-sig"))
check("Info.json == 2.50.18", info.get("Version") == "2.50.18")

# 5) dll 内验证：UTF-16LE 字面量（面板文案进 dll）
raw = open(DLL_BUILT, "rb").read()
def utf16(s):
    return s.encode("utf-16-le")
for lit in ("密区规整化", "三段圆弧重铺成规整图形", "整段统一变速快速走出"):
    check("dll UTF-16LE 字面量: " + lit, utf16(lit) in raw)
# UTF-8 符号（#Strings 堆）
for sym in ("RegionRegularizer", "SolveChunk", "MergeIntoChunks", "EnableRegionRegularize"):
    check("dll UTF-8 符号: " + sym, sym.encode("utf-8") in raw)

fails = [n for n, ok in results if not ok]
print("=" * 40)
print(("ALL PASS (" + str(len(results)) + ")") if not fails else ("FAILED: " + str(len(fails))))
raise SystemExit(0 if not fails else 1)
