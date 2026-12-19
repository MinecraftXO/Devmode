# -*- coding: utf-8 -*-
import os, glob, time
L = []
def add(s=""): L.append(str(s))

log = os.path.join(os.environ.get("USERPROFILE", r"C:\Users\miden"),
                   r"AppData\LocalLow\fizzd\A Dance of Fire and Ice\Player.log")
add("=== Player.log exists: %s size=%s ===" % (os.path.exists(log), os.path.getsize(log) if os.path.exists(log) else -1))
if os.path.exists(log):
    txt = open(log, "r", encoding="utf-8", errors="replace").read().splitlines()
    add("total_lines=%d" % len(txt))
    add("--- first 5 ---")
    for l in txt[:5]: add(l)
    add("--- last 150 ---")
    for l in txt[-150:]: add(l)

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
add("")
add("=== Worlds ===")
if os.path.isdir(W):
    for d in sorted(os.listdir(W)):
        p = os.path.join(W, d)
        if os.path.isdir(p):
            fs = os.listdir(p)
            mt = max(os.path.getmtime(os.path.join(p, f)) for f in fs) if fs else os.path.getmtime(p)
            add("%-40s files=%-4d  %s" % (d, len(fs), time.strftime("%m-%d %H:%M:%S", time.localtime(mt))))
        else:
            add("%-40s FILE  %s" % (d, time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))))
else:
    add("Worlds not found")

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_now1.txt","w",encoding="utf-8").write("\n".join(L))
print("ok")
