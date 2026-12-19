# -*- coding: utf-8 -*-
"""v2.50.70 静态校验：ColorTrack 的 Color.clear 哨兵回退 + defaultsOk 健壮化。

校验目标（源码层面）：
  1. SceneFloorEventExporter.cs
     · 新增 IsColorClear(Color) 辅助
     · 新增 ReadFloorRendererColor(...) 辅助
     · 新增 TryReadProperty(...) 辅助
     · AppendTrackColorEvents 里绑定 floorRenderer 字段 + FloorRenderer.color 属性
     · 采样循环里对 c1/c2 做 IsColorClear 回退
     · defaultsOk 读取改为逐个 TryReadProperty（不再一步全废）
     · 日志含 clearColorFallbacks
  2. 版本号 2.50.70（Info.json / dist/devmode/Info.json）
  3. 更新说明.md / README.md 提及 2.50.70
"""
import json, os, sys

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
check("IsColorClear 辅助存在", "private static bool IsColorClear(Color c)" in src)
check("ReadFloorRendererColor 辅助存在", "private static Color ReadFloorRendererColor(" in src)
check("TryReadProperty 辅助存在", "private static bool TryReadProperty(Type type, object instance, string name, out object value)" in src)
check("绑定 floorRenderer 字段", 'AccessTools.Field(floorType, "floorRenderer")' in src)
check("绑定 FloorRenderer.color 属性", 'AccessTools.Property(floorRendererF.FieldType, "color")' in src)
check("采样循环 c1/c2 哨兵回退", "if (IsColorClear(c1) || IsColorClear(c2))" in src)
check("回退计数 clearColorFallbacks 声明", "int clearColorFallbacks = 0;" in src)
check("回退计数递增", "clearColorFallbacks++;" in src)
check("日志含 clearColorFallbacks", "clearColorFallbacks + \" 格颜色来自 floorRenderer" in src)

# defaultsOk 健壮化
check("trackColor 用 TryReadProperty", 'TryReadProperty(ldType, levelData, "trackColor", out object rawColor1)' in src)
check("trackStyle 用 TryReadProperty", 'TryReadProperty(ldType, levelData, "trackStyle", out object rawStyle)' in src)
check("旧的整块 try 读法已移除", '(Color)AccessTools.Property(ldType, "trackColor")?.GetValue' not in src)

# 旧 bug 特征不应再存在
check("旧「直接读 color1F.GetValue 无回退」已不复现", src.count("Color c1 = (Color)color1F.GetValue(change);") == 1)

print("== 版本号 ==")
info = json.load(open(os.path.join(ROOT, "Info.json"), encoding="utf-8"))
check("Info.json = 2.50.70", info.get("Version") == "2.50.70", f"实为 {info.get('Version')}")
dist = os.path.join(ROOT, "dist/devmode/Info.json")
if os.path.exists(dist):
    check("dist/devmode/Info.json = 2.50.70", json.load(open(dist, encoding="utf-8")).get("Version") == "2.50.70")
else:
    check("dist/devmode/Info.json 存在", False, "构建后生成")

print("== 文档 ==")
upd = os.path.join(ROOT, "dist/devmode/更新说明.md")
if os.path.exists(upd):
    check("更新说明提及 2.50.70", "2.50.70" in open(upd, encoding="utf-8").read())
check("README 提及 2.50.70", "2.50.70" in open(os.path.join(ROOT, "README.md"), encoding="utf-8").read())

print()
if fails:
    print(f"校验失败 {len(fails)} 项: {fails}")
    sys.exit(1)
print("全部校验 PASS")
sys.exit(0)
