# -*- coding: utf-8 -*-
"""统计 UMM 面板的字符集规模与字体预热覆盖情况。"""
import re
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()

# 1. 预热字符集实际内容
prewarm = read("src/UmmFontPrewarmChars.cs")
lits = re.findall(r'"((?:[^"\\]|\\.)*)"', prewarm)
body = "".join(lits)
uniq = set(body)
han = [c for c in uniq if "\u4e00" <= c <= "\u9fff"]
print("预热字面量段数:", len(lits))
print("预热总字符(含重复):", len(body))
print("预热去重字符:", len(uniq))
print("其中汉字:", len(han))

# 2. 面板实际会用到的字符集（扫所有 OnGUI 相关源码的字符串字面量）
panel_sources = ["src/Main.cs", "src/IslandManager.cs", "src/UmmSceneExplorer.cs",
                 "src/UnconnectedOverlay.cs", "src/SceneDecorationManager.cs",
                 "src/GlobalManagerOverlay.cs", "src/Settings.cs"]
allchars = set()
for p in panel_sources:
    src = read(p)
    for s in re.findall(r'"((?:[^"\\]|\\.)*)"', src):
        allchars.update(s)
han2 = [c for c in allchars if "\u4e00" <= c <= "\u9fff"]
print("\n面板源码字面量去重字符:", len(allchars), " 汉字:", len(han2))

# 3. 覆盖率：面板用到但预热没覆盖的
missing = sorted(c for c in allchars if c not in uniq and c not in " \t\n")
print("预热未覆盖的字符数:", len(missing))
print("未覆盖样例:", "".join(missing[:80]))

# 4. 当前页签各页的控件数量（粗略：按 panelTab == N 块内 GUILayout 计数）
main = read("src/Main.cs")
for tab in range(5):
    m = re.search(r"if \(panelTab == %d\)(.*?)\n\t\t\}   // if \(panelTab == %d\)" % (tab, tab),
                  main, re.S)
    if m:
        n = len(re.findall(r"GUILayout\.(Label|Toggle|Button|HorizontalSlider|TextField|TextArea)", m.group(1)))
        na = len(re.findall(r"GUILayout\.(Label|Toggle|Button|HorizontalSlider|TextField|TextArea)", m.group(1)))
        print("页签 %d 控件数(近似): %d" % (tab, n))
    else:
        print("页签 %d: 未匹配到块" % tab)
