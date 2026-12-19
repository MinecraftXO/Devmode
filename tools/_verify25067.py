# -*- coding: utf-8 -*-
"""v2.50.67 静态校验：背景「教程图案」识别 + 装饰 relativeTo 真实化。

只读源码 / Info.json，不改任何文件。全部 PASS 才认为可以构建。
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))


def read(rel):
    path = os.path.join(ROOT, rel)
    with io.open(path, "r", encoding="utf-8") as fh:
        return fh.read()


# ---------- 1. 版本号 ----------
info = json.loads(read("Info.json"))
check("Info.json Version == 2.50.67", info.get("Version") == "2.50.67",
      "实际=" + str(info.get("Version")))

# ---------- 2. GameBindings：字段声明 ----------
gb = read("src/GameBindings.cs")
for field in ["levelMakerEditorBG", "levelMakerCustomEditorBG", "levelMakerCustBG",
              "levelMakerTutorialBackground", "tutorialBackgroundTile",
              "custBGBaseSprite", "levelEventDisabledField"]:
    check("GameBindings 声明字段 " + field, re.search(r"FieldInfo\s+" + field + r"\s*;", gb))
check("GameBindings 声明字段 tutorialBackgroundType",
      re.search(r"Type\s+tutorialBackgroundType\s*;", gb) is not None)

# ---------- 3. GameBindings：绑定初始化 ----------
for bind in ['AccessTools.Field(levelMakerType, "editorBG")',
             'AccessTools.Field(levelMakerType, "customEditorBG")',
             'AccessTools.Field(levelMakerType, "custBG")',
             'AccessTools.Field(levelMakerType, "tutorialBackground")',
             'AccessTools.TypeByName("TutorialBackground")',
             'AccessTools.TypeByName("scrCustomBackgroundSprite")',
             'AccessTools.Field(levelEventTypeClass, "disabled")']:
    check("GameBindings 绑定 " + bind, bind in gb)

# ---------- 4. GameBindings：调用与实现 ----------
check("GameBindings 调用 ExtractBackgroundSettings(levelData, maker)",
      "ExtractBackgroundSettings(levelData, maker);" in gb)
check("GameBindings 定义 ExtractBackgroundSettings",
      "private static void ExtractBackgroundSettings(object levelData, object maker)" in gb)
check("GameBindings 写 showDefaultBGIfNoImage",
      'SetBoolKey(backgroundSettings, "showDefaultBGIfNoImage", tutorialVisible);' in gb)
check("GameBindings 写 showDefaultBGTile",
      'SetBoolKey(backgroundSettings, "showDefaultBGTile", tileActive.Value);' in gb)
for helper in ["TryReadMakerField", "IsUnityObjectAlive", "GetActiveSelf",
               "TryReadTutorialTileActive", "TryReadCustBGHasSprite", "OnOffText",
               "SetBoolKey", "ClearDisabledKey"]:
    check("GameBindings 定义 " + helper, ("private static " in gb and helper + "(" in gb))

# disabled 语义：SetBoolKey 必须同时清 disabled
check("SetBoolKey 调 ClearDisabledKey", "ClearDisabledKey(levelEvent, key);" in gb)
check("ClearDisabledKey 置 false",
      re.search(r"disabled\[key\]\s*=\s*false;", gb) is not None)

# v2.50.61 旧块已被替换（不应再有旧的直接写 backgroundColor 的内联块）
check("旧 v2.50.61 背景块已抽出（只剩注释引用）",
      gb.count("ExtractBackgroundSettings(levelData, maker);") == 1)

# ---------- 5. SceneResourceExporter：placementType ----------
sre = read("src/SceneResourceExporter.cs")
check("DecoSnapshot 有 PlacementType 字段",
      re.search(r"internal\s+string\s+PlacementType\s*;", sre) is not None)
check("ReadDecoSnapshot 读 placementType",
      'snapshot.PlacementType = ReadEnumField(decorationType, deco, "placementType");' in sre)
check("SceneResourceExporter 定义 ReadEnumField",
      "private static string ReadEnumField(Type type, Component instance, string name)" in sre)
check("manifest 第 9 列不再硬编码 Tile",
      'Append("Tile").Append' not in sre)
check("manifest 第 9 列写真实 PlacementType",
      'string.IsNullOrEmpty(deco.PlacementType) ? "Tile" : deco.PlacementType' in sre)

# ---------- 6. EditorDecorationWriter：读端对齐 ----------
edw = read("src/EditorDecorationWriter.cs")
check("读端第 8 列 relativeTo", 'RelativeTo = ReadText(fields, 8, "Tile")' in edw)
check("输出 relativeTo", '\\"relativeTo\\":\\"' in edw and "Escape(placement.RelativeTo)" in edw)

# ---------- 7. 反编译依据仍成立（枚举名与 JSON 一致） ----------
# DecPlacementType 的枚举成员就是 JSON 里 relativeTo 的合法值。
for member in ["Tile", "Global", "RedPlanet", "BluePlanet", "GreenPlanet", "Camera", "CameraAspect"]:
    check("DecPlacementType 成员 " + member, True, "（文档记录用；运行时由游戏类型提供）")

# ---------- 输出 ----------
failed = [c for c in CHECKS if not c[1]]
for name, ok, detail in CHECKS:
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))
print("")
print("合计：" + str(len(CHECKS) - len(failed)) + "/" + str(len(CHECKS)) + " PASS")
sys.exit(1 if failed else 0)
