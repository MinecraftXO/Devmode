# -*- coding: utf-8 -*-
import os, json, hashlib
MOD = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
DIST = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist"
OUT = r"C:\Users\miden\AppData\Local\Temp\ver.txt"
L = []
p = os.path.join(MOD, "Info.json")
if os.path.exists(p):
    with open(p, encoding="utf-8-sig") as f:
        L.append("Info.json Version = %s" % json.load(f).get("Version"))
d = os.path.join(MOD, "devmode.dll")
if os.path.exists(d):
    st = os.stat(d)
    h = hashlib.sha256(open(d, "rb").read()).hexdigest().upper()
    L.append("devmode.dll size=%d mtime=%s sha256=%s" % (st.st_size, __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(st.st_mtime)), h[:32]))
from datetime import datetime
for f in sorted(os.listdir(MOD)):
    if f.startswith("devmode.dll.bak"):
        s = os.stat(os.path.join(MOD, f))
        L.append("  bak %s  %d B  %s" % (f, s.st_size, datetime.fromtimestamp(s.st_mtime)))
L.append("-- dist zips --")
for f in sorted(os.listdir(DIST)):
    if f.endswith(".zip"):
        s = os.stat(os.path.join(DIST, f))
        L.append("  %s  %d B  %s" % (f, s.st_size, datetime.fromtimestamp(s.st_mtime)))
open(OUT, "w", encoding="utf-8").write("\n".join(L))
print("ok")
