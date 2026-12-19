# -*- coding: utf-8 -*-
import json, os, glob, time
L=[]
def add(s=""): L.append(str(s))
ex = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
add("=== exports (last 25) ===")
fs = sorted(glob.glob(os.path.join(ex,"*")), key=os.path.getmtime)
for f in fs[-25:]:
    add("  %-60s %9d  %s" % (os.path.basename(f), os.path.getsize(f), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(f)))))
src = os.path.join(ex, "planets_original_20260924_220155_179.adofai")
add("")
add("=== source exists: %s" % os.path.exists(src))
if os.path.exists(src):
    j = json.load(open(src, encoding="utf-8"))
    add("top keys: %s" % list(j.keys()))
    ad = j.get("angleData")
    add("angleData len=%d" % (len(ad) if ad else -1))
    add("settings=%s" % json.dumps(j.get("settings",{}), ensure_ascii=False)[:600])
    # hist
    from collections import Counter
    c = Counter()
    mid = 0
    for v in ad:
        if v == 999 or v == "999": mid += 1
        else: c[round(float(v),4)] += 1
    add("midspin(999)=%d" % mid)
    add("angle histogram (top 20):")
    for k,n in sorted(c.items(), key=lambda kv:-kv[1])[:20]:
        add("   %8.3f  x%d" % (k,n))
    add("non-90-multiple count = %d" % sum(n for k,n in c.items() if abs((k/90.0)-round(k/90.0))>1e-6))
open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_src1.txt","w",encoding="utf-8").write("\n".join(L))
print("ok")
