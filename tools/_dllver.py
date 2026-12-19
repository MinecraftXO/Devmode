# -*- coding: utf-8 -*-
"""看看每个 devmode.dll.bak_* 里能不能读出它自己的版本号（决定能否精确重建被误删的发布包）。"""
import glob, io, os, re

GD = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
lines = []
for p in sorted(glob.glob(os.path.join(GD, "devmode.dll*"))):
    b = open(p, "rb").read()
    hits = set()
    for m in re.finditer(rb"2\.\d\d\.\d", b):
        hits.add(m.group(0).decode())
    # UTF-16 版本串（日志里可能出现）
    for m in re.finditer((u"2.").encode("utf-16-le") + rb"\x00\d\x00\d\x00.\x00\d", b):
        try:
            hits.add(m.group(0).decode("utf-16-le"))
        except Exception:
            pass
    lines.append("%-40s %8d  versions=%s" % (os.path.basename(p), len(b), sorted(hits)))
io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_dllver.txt", "w", encoding="utf-8").write("\n".join(lines))
print("\n".join(lines))
