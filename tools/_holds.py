# -*- coding: utf-8 -*-
import os, sys, json, codecs
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
def L(p):
    with codecs.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)

for tag, p in (("源谱(2球)", os.path.join(EX, "planets_original_20260924_220155_179.adofai")),
               ("成品(3球)", os.path.join(W, "main.adofai"))):
    j = L(p)
    c = Counter(ev.get("eventType") for ev in (j.get("actions") or []))
    print("%s  actions=%d  %s" % (tag, len(j.get("actions") or []), dict(c)))
    # 关键字段
    print("   keys=%s  decorations=%d" % (list(j.keys()), len(j.get("decorations") or [])))
    for k in ("angleData", "pathData"):
        if k in j:
            print("   %s len=%d" % (k, len(j[k])))
    print("   settings.bpm=%s song=%s" % (j["settings"].get("bpm"), j["settings"].get("songFilename")))
