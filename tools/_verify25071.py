# -*- coding: utf-8 -*-
# v2.50.71 校验：版本号、源码回归断言（计时位移排除 —— transform−startPos 非零 ⇒ 不写 PositionTrack）、
# v2.50.69/70/62 断言仍在、部署一致性、zip、UMM 缓存。
import hashlib, json, os, re, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.71-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.71", info.get("Version") == "2.50.71", info.get("Version"))
check("Info.json 无误加小写 version 键", "version" not in info)

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) dll 一致性
check("dist/devmode.dll 与游戏目录一致", hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest())
check("dll 非空", len(proj_dll) > 300000, str(len(proj_dll)))

# 3) #Strings UTF-8 符号（历史功能仍编入）
for sym in ("MoveTrackAccumulator",      # v2.50.69 仍在
            "EnsureRuntimeRelocTags",    # v2.50.56 仍在
            "CameraMotionGuard",         # v2.50.58 仍在
            "AppendTrackColorEvents",   # 轨道颜色（v2.50.70 相关）在
            "ReadFloorRendererColor",    # v2.50.70 哨兵回退辅助仍在
            ):
    check("#Strings 含 %s" % sym, sym.encode("utf-8") in proj_dll)

# 4) 源码回归断言 —— v2.50.71 计时位移排除
fe = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("绑定 startPos 字段", 'FieldInfo startPosF = F("startPos");' in fe)
check("样本带 StartPos", "public Vector3 StartPos;" in fe)
check("回填 StartPos", "s.StartPos = sp;" in fe)
check("计时位移判据（transform − startPos）",
      "Vector2 timingStepsPre = new Vector2(" in fe
      and "(s.FloorPos.x - s.StartPos.x) / tileSize" in fe
      and "(s.FloorPos.y - s.StartPos.y) / tileSize" in fe)
check("阈值 1/4 格（0.0625f）", "timingStepsPre.sqrMagnitude > 0.0625f" in fe)
check("重锚计数器 positionTrackSkippedTiming", "positionTrackSkippedTiming++" in fe)
check("walk 基准重锚（covered ∨ timing 时 walkPrev = here）",
      "walkPrev = here;      // 被搬动的格" in fe
      and "walkPrev = walkHere;  // 普通格" in fe)
check("重锚条件含 moveTrackCovered",
      "if (moveTrackCovered.Contains(s.SeqID) || timingDisplacedPre)" in fe)
check("旧的 diffSteps=zero 短路已移除",
      "diffSteps = Vector2.zero;   // 本格的位移是动画" not in fe)
check("汇总日志带「动画格重锚 walk 基准」", "动画格重锚 walk 基准" in fe)

# 5) v2.50.69 判据仍在（累计器）
check("累计器类仍在", "private sealed class MoveTrackAccumulator" in fe)
check("累计器 Matches 仍在", "internal bool Matches(Vector2 incSteps, float sampleEntryBeats)" in fe)
check("波并入主循环仍在", "moveTrackAccum.Add(wave);" in fe)
check("累计器 Reset 仍在", "moveTrackAccum.Reset();" in fe)
check("moveTrackCovered 仍在", "moveTrackCovered.Contains(s.SeqID)" in fe)

# 6) v2.50.62 断言仍在
check("MoveTrack 覆盖扫描", 'AccessTools.TypeByName("ffxMoveFloorPlus")' in fe and "moveTrackCovered.Add(i);" in fe)
check("非整齐偏移丢弃", "positionTrackSkippedUntidy++" in fe and "float qx = diffSteps.x * 4f;" in fe)
check("伴随字段不再触发", "posScaleState" not in fe and "posStickState" not in fe)
check("positionOffset 仍写增量", "Num(diffSteps.x)" in fe)
check("walk 步进公式仍在",
      "new Vector2(-Mathf.Sin(s.EntryAngle), -Mathf.Cos(s.EntryAngle)) * tileSize" in fe)

# 7) v2.50.70 哨兵值回退仍在
check("Color.clear 哨兵回退仍在", "IsColorClear" in fe and "clearColorFallbacks" in fe)

# 8) 部署一致性（Info.json / README / 更新说明）
for rel in ("Info.json", "README.md", "更新说明.md"):
    a = os.path.join(PROJ, "dist", "devmode", rel)
    b = os.path.join(GAME, "Mods", "devmode", rel)
    if os.path.exists(a) and os.path.exists(b):
        check("%s 部署一致" % rel, hashlib.sha256(open(a,'rb').read()).hexdigest() == hashlib.sha256(open(b,'rb').read()).hexdigest())

# 9) zip 存在且非空
check("zip 存在", os.path.exists(ZIP), ZIP)
if os.path.exists(ZIP):
    check("zip 非空", os.path.getsize(ZIP) > 100000, str(os.path.getsize(ZIP)))

# 10) UMM 缓存清理（不得残留 .cache）
import glob
caches = glob.glob(os.path.join(GAME, "Mods", "devmode", "devmode.dll.*.cache"))
check("无残留 dll 缓存", len(caches) == 0, str(caches))

print()
print("FAILS =", len(fails))
sys.exit(1 if fails else 0)
