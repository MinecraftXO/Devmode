# -*- coding: utf-8 -*-
"""找 CETX-X 缺失的 22 张装饰贴图。"""
import os, glob
OUT = []
def add(s=""): OUT.append(str(s))

WANT = ["gradient.png", "box.png", "alter_city1.png", "alter_city2.png", "alter_city3.png",
        "alter_city1-2.png", "alter_city2-2.png", "alter_city3-2.png", "circlegradient-h.png"]

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
add("=== Worlds\\level 里是否有这些图 ===")
lv = os.path.join(W, "level")
if os.path.isdir(lv):
    files = os.listdir(lv)
    add("  level 目录文件数=%d" % len(files))
    for w in WANT:
        add("    %-24s %s" % (w, "有" if w in files else "无"))
    add("  前 30 个文件: %s" % sorted(files)[:30])

add("")
add("=== Worlds\\CE-TX / CE-TX Dramatic Entrance!_三球 ===")
for d in ("CE-TX", "CE-TX Dramatic Entrance!_三球", "CETX-X_三球"):
    p = os.path.join(W, d)
    if os.path.isdir(p):
        fs = sorted(os.listdir(p))
        add("  %s (%d):" % (d, len(fs)))
        for f in fs[:40]:
            add("     %s" % f)

add("")
add("=== 在常见位置按文件名搜索 ===")
roots = [r"C:\Users\miden\Downloads", r"C:\Users\miden\Desktop", r"C:\Users\miden\Documents",
         r"D:\自制谱", r"D:\\"]
hits = {w: [] for w in WANT}
for root in roots:
    if not os.path.isdir(root):
        continue
    for dp, dn, fn in os.walk(root):
        depth = dp[len(root):].count(os.sep)
        if depth > 4:
            dn[:] = []
            continue
        dn[:] = [d for d in dn if d.lower() not in ("steamapps", "node_modules", "appdata", ".git", "windows")]
        for w in WANT:
            if w in fn and len(hits[w]) < 4:
                hits[w].append(os.path.join(dp, w))
for w in WANT:
    add("  %-24s %s" % (w, hits[w] if hits[w] else "（没找到）"))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_findimg.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("ok")
