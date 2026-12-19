# -*- coding: utf-8 -*-
"""v2.50.66 校验：UMM 面板打开更快（保守优化）。

校验项：
  ① 版本号已升到 2.50.66（Info.json）。
  ② 主滚动区已关水平滚动条（BeginScrollView 四参重载 alwaysShowHorizontal=false）。
  ③ 控制台页日志滚动区同样处理。
  ④ 页签切换时 modPanelScroll 归零。
  ⑤ Worlds 按钮标签改为缓存（EnsureLoadFolderLabels + 索引越界保护）。
  ⑥ 打开耗时日志拆成「测量趟 / 后续绘制」两条。
  ⑦ 缓存字段与刷新条件齐备（列表实例 + 已显示数）。
  ⑧ 标点/转义无遗留问题。
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))


def read(p):
    with io.open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


main = read("src/Main.cs")
info = json.loads(read("Info.json"))

# ① 版本号
check("Info.json Version == 2.50.66", info.get("Version") == "2.50.66",
      "实际 " + str(info.get("Version")))

# ② 主滚动区关水平滚动条
check("主滚动区 BeginScrollView 四参重载",
      "modPanelScroll = GUILayout.BeginScrollView(modPanelScroll, false, false," in main)

# ③ 控制台日志滚动区
check("日志滚动区关水平滚动条",
      "GUILayout.BeginScrollView(devLogScroll, false, false," in main)

# ④ 页签切换归位
check("切页签时 modPanelScroll 归零",
      re.search(r"panelTab = captured;\s*\n\s*// v2\.50\.66[^\n]*\n(?:\s*//[^\n]*\n)*\s*modPanelScroll = Vector2\.zero;", main) is not None)

# ⑤ 按钮标签缓存
check("存在 EnsureLoadFolderLabels 方法", "private static void EnsureLoadFolderLabels()" in main)
check("存在缓存表字段 loadFolderLabels", "private static List<string> loadFolderLabels = new List<string>();" in main)
check("渲染处使用缓存标签", "string label = (labelIndex < loadFolderLabels.Count)" in main)
check("旧的内联拼接已移除",
      'string label = "加载 " + folder.Name + "\\\\" + System.IO.Path.GetFileName(levelFile)' not in main)

# ⑥ 耗时日志拆分
check("新增 ummOpenMeasureMs 字段", "private static float ummOpenMeasureMs;" in main)
check("日志区分测量趟与后续绘制",
      "UMM 面板打开耗时：测量趟 " in main and "后续 3 次绘制合计" in main)
check("旧的合并日志已移除", "UMM 面板打开前 4 次绘制合计 " not in main)

# ⑦ 缓存刷新条件
check("缓存刷新用 列表实例 + 已显示数 双判据",
      "ReferenceEquals(loadFolderList, loadFolderLabelSource) && loadFolderShown == loadFolderLabelShown" in main)
check("缓存源字段存在", "private static List<LevelAssets.FolderScan> loadFolderLabelSource;" in main)
check("已显示数快照字段存在", "private static int loadFolderLabelShown = -1;" in main)

# ⑧ 编码 / 结构完整性（大括号配平）
check("Main.cs 大括号配平", main.count("{") == main.count("}"),
      "左 %d / 右 %d" % (main.count("{"), main.count("}")))

# 额外：确保没有把 Array.Empty 之类误改
check("Array.Empty<GUILayoutOption>() 仍在用", "Array.Empty<GUILayoutOption>()" in main)

passed = sum(1 for _, ok, _ in results if ok)
print("=" * 60)
for name, ok, detail in results:
    mark = "PASS" if ok else "FAIL"
    line = "[%s] %s" % (mark, name)
    if detail and not ok:
        line += "  → " + detail
    print(line)
print("=" * 60)
print("结果：%d / %d 项通过" % (passed, len(results)))
sys.exit(0 if passed == len(results) else 1)
