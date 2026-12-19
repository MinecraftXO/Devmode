# -*- coding: utf-8 -*-
"""v2.50.69 静态校验：位置轨道与移动轨道去重（MoveTrackAccumulator 链式判据）。

校验目标（源码层面）：
  1. SceneFloorEventExporter.cs 里
     · MoveTrackWave 不再有 BaseDelta / BaseValid（旧单波判据已删）
     · MoveTrackAccumulator 类存在，含 Sum / WindowEnd / WindowStart / HasAny / Reset / Add / Matches
     · FindMatchingMoveTrackWave 已删除
     · 主循环里 moveTrackAccum.Add / .Matches / .Reset 调用齐全
     · 波按 TriggerSeq 升序排序
     · MoveTrackWave 有 Consumed 字段
  2. FloorPerSample 仍保留 EntryBeats / Speed
  3. 构建产物版本号 2.50.69（Info.json / dist/Info.json）
  4. 更新说明.md 提到 v2.50.69
"""
import json, os, re, sys

ROOT = r"C:/Users/miden/Documents/ChatGPT/冰与火devmod"
fails = []
def check(name, cond, detail=""):
    if cond:
        print(f"  [PASS] {name}")
    else:
        print(f"  [FAIL] {name}  {detail}")
        fails.append(name)

src = open(os.path.join(ROOT, "src/SceneFloorEventExporter.cs"), encoding="utf-8").read()

print("== SceneFloorEventExporter.cs ==")
check("MoveTrackAccumulator 类存在", "private sealed class MoveTrackAccumulator" in src)
check("累计器 Sum 字段", "internal Vector2 Sum;" in src)
check("累计器 WindowStart/WindowEnd", "internal float WindowStart;" in src and "internal float WindowEnd;" in src)
check("累计器 HasAny 字段", "internal bool HasAny;" in src)
check("累计器 Reset()", "internal void Reset()" in src)
check("累计器 Add()", "internal void Add(MoveTrackWave wave)" in src)
check("累计器 Matches()", "internal bool Matches(Vector2 incSteps, float sampleEntryBeats)" in src)

check("旧单波判据 FindMatchingMoveTrackWave 已删除", "FindMatchingMoveTrackWave" not in src)
check("MoveTrackWave 不再有 BaseDelta 字段", "internal Vector2 BaseDelta;" not in src)
check("MoveTrackWave 不再有 BaseValid 字段", "internal bool BaseValid;" not in src)
check("MoveTrackWave 有 Consumed 字段", "internal bool Consumed;" in src)

check("主循环 Add 调用", "moveTrackAccum.Add(wave);" in src)
check("主循环 Matches 调用", "moveTrackAccum.Matches(diffSteps, s.EntryBeats)" in src)
check("主循环 Reset 调用（跳过分支持）", "moveTrackAccum.Reset();   // 被跳过的这条" in src)
check("主循环 Reset 调用（写入分支持）", "moveTrackAccum.Reset();   // 新的增量基准" in src)
check("波按 TriggerSeq 升序排序", "moveTrackWaves.Sort((a, b) => a.TriggerSeq.CompareTo(b.TriggerSeq));" in src)
check("累计器实例声明", "var moveTrackAccum = new MoveTrackAccumulator();" in src)

check("FloorPerSample 保留 EntryBeats", "public float EntryBeats;" in src)
check("FloorPerSample 保留 Speed", "public float Speed;" in src)
check("CollectMoveTrackWaves 仍从组件采集", "CollectMoveTrackWaves(float tileSize," in src)
check("FindFieldInHierarchy 沿继承链", "current = current.BaseType" in src)

# ---- 版本号 ----
print("== 版本号 ==")
info = json.load(open(os.path.join(ROOT, "Info.json"), encoding="utf-8"))
check("Info.json = 2.50.69", info.get("Version") == "2.50.69", f"实为 {info.get('Version')}")

dist_info_path = os.path.join(ROOT, "dist/devmode/Info.json")
if os.path.exists(dist_info_path):
    dinfo = json.load(open(dist_info_path, encoding="utf-8"))
    check("dist/devmode/Info.json = 2.50.69", dinfo.get("Version") == "2.50.69", f"实为 {dinfo.get('Version')}")
else:
    check("dist/devmode/Info.json 存在", False, "未找到（构建后生成）")

# ---- 更新说明 ----
print("== 文档 ==")
upd_path = os.path.join(ROOT, "dist/devmode/更新说明.md")
if os.path.exists(upd_path):
    upd = open(upd_path, encoding="utf-8").read()
    check("更新说明提及 v2.50.69", "v2.50.69" in upd or "2.50.69" in upd)
else:
    check("更新说明.md 存在", False)

readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("README 提及 2.50.69", "2.50.69" in readme)

print()
if fails:
    print(f"校验失败 {len(fails)} 项: {fails}")
    sys.exit(1)
print("全部校验 PASS")
sys.exit(0)
