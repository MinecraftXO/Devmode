# -*- coding: utf-8 -*-
import os, json, glob, time
from collections import Counter

L = []
def add(s=""):
    L.append(str(s))

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"

add("=== Worlds ===")
if os.path.isdir(W):
    for d in sorted(os.listdir(W)):
        p = os.path.join(W, d)
        if not os.path.isdir(p):
            add("FILE %-46s %9d  %s" % (d, os.path.getsize(p),
                time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))))
            continue
        fs = os.listdir(p)
        mt = max(os.path.getmtime(os.path.join(p, f)) for f in fs) if fs else 0
        add("DIR  %-46s files=%-4d %s" % (d, len(fs), time.strftime("%m-%d %H:%M:%S", time.localtime(mt))))
else:
    add("Worlds NOT FOUND")

def dump(path, tag):
    add("")
    add("########## %s" % tag)
    add("path=%s" % path)
    if not os.path.exists(path):
        add("NOT FOUND")
        return
    add("size=%d  mtime=%s" % (os.path.getsize(path),
        time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path)))))
    try:
        j = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        add("JSON PARSE FAIL: %r" % (e,))
        return
    add("top keys = %s" % list(j.keys()))
    st = j.get("settings", {}) or {}
    add("settings:")
    for k in sorted(st.keys()):
        v = st[k]
        add("   %-28s = %s" % (k, json.dumps(v, ensure_ascii=False)))
    ad = j.get("angleData") or []
    acts = j.get("actions") or []
    decs = j.get("decorations") or []
    add("angleData=%d  actions=%d  decorations=%d" % (len(ad), len(acts), len(decs)))
    add("action type histogram:")
    ca = Counter(a.get("eventType") for a in acts if isinstance(a, dict))
    for k, n in sorted(ca.items(), key=lambda kv: -kv[1]):
        add("   %-32s x%d" % (k, n))
    add("decoration scale histogram (top 20):")
    cs = Counter()
    for dec in decs:
        if not isinstance(dec, dict):
            continue
        sc = dec.get("scale")
        if isinstance(sc, list) and len(sc) == 2:
            cs[(round(float(sc[0]), 4), round(float(sc[1]), 4))] += 1
        else:
            cs[("NO-SCALE",)] += 1
    for k, n in sorted(cs.items(), key=lambda kv: -kv[1])[:20]:
        add("   %-28s x%d" % (str(k), n))
    add("first 4 decorations verbatim:")
    for dec in decs[:4]:
        add("   " + json.dumps(dec, ensure_ascii=False))
    # position extent
    xs, ys = [], []
    for dec in decs:
        if isinstance(dec, dict):
            pos = dec.get("position")
            if isinstance(pos, list) and len(pos) == 2:
                xs.append(float(pos[0])); ys.append(float(pos[1]))
    if xs:
        add("position extent: x[%.2f, %.2f]  y[%.2f, %.2f]" % (min(xs), max(xs), min(ys), max(ys)))

# products
for d in sorted(os.listdir(W)) if os.path.isdir(W) else []:
    mp = os.path.join(W, d, "main.adofai")
    if os.path.exists(mp):
        dump(mp, "PRODUCT " + d)

# official bare files in game root
G = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
for name in ("CI-X", "CETX-X", "CI-X.adofai", "CETX-X.adofai"):
    p = os.path.join(G, name)
    if os.path.exists(p):
        dump(p, "OFFICIAL-BARE " + name)

# exports
EX = os.path.join(G, "Mods", "devmode", "exports")
add("")
add("=== exports (last 30) ===")
if os.path.isdir(EX):
    fs = sorted(glob.glob(os.path.join(EX, "*")), key=os.path.getmtime)
    for f in fs[-30:]:
        add("  %-64s %9d  %s" % (os.path.basename(f), os.path.getsize(f),
            time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(f)))))
else:
    add("exports NOT FOUND")

# CI-X source folder with assets
for cand in (r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X",
             r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-TX_REINCARNATION"):
    add("")
    add("=== asset folder %s exists=%s ===" % (cand, os.path.isdir(cand)))
    if os.path.isdir(cand):
        for f in sorted(os.listdir(cand)):
            fp = os.path.join(cand, f)
            add("   %-40s %9d" % (f, os.path.getsize(fp)))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_scale1.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
