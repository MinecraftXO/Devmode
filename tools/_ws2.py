# -*- coding: utf-8 -*-
import os, json, glob, collections

WS = r"D:\steam\steamapps\workshop\content\977950"
L = []
def add(s=""):
    L.append(str(s))

rows = []
bad = 0
for d in sorted(glob.glob(os.path.join(WS, "*"))):
    if not os.path.isdir(d):
        continue
    files = glob.glob(os.path.join(d, "*.adofai"))
    mains = [f for f in files if os.path.basename(f).lower() == "main.adofai"]
    target = mains[0] if mains else (files[0] if files else None)
    if not target:
        continue
    raw = open(target, "rb").read()
    info = {"id": os.path.basename(d), "file": os.path.basename(target), "size": len(raw)}
    # BOM / first bytes
    info["head"] = raw[:12]
    try:
        text = raw.decode("utf-8-sig", errors="replace")
    except Exception as e:
        text = ""
    info["textlen"] = len(text)
    try:
        j = json.loads(text)
        info["json"] = True
        info["keys"] = list(j.keys())
        ad = j.get("angleData")
        pd = j.get("pathData")
        info["angleData"] = (len(ad) if isinstance(ad, list) else ("MISSING" if ad is None else type(ad).__name__))
        info["pathData"] = (("len=%d" % len(pd)) if isinstance(pd, str) else ("MISSING" if pd is None else type(pd).__name__))
        st = j.get("settings", {})
        info["settings_keys"] = list(st.keys()) if isinstance(st, dict) else type(st).__name__
        info["song"] = str(j.get("song", ""))[:40]
        info["isOldLevel"] = j.get("isOldLevel", "<absent>")
        info["planetCount"] = st.get("planetCount") if isinstance(st, dict) else None
    except Exception as e:
        info["json"] = False
        info["err"] = "%s: %s" % (type(e).__name__, str(e)[:120])
        bad += 1
    rows.append(info)

add("total adofai-main files scanned = %d ; JSON parse failed = %d" % (len(rows), bad))

# classify
has_angle = [r for r in rows if r.get("json") and isinstance(r.get("angleData"), int)]
miss_angle = [r for r in rows if r.get("json") and r.get("angleData") == "MISSING"]
has_path = [r for r in rows if r.get("json") and isinstance(r.get("pathData"), str) and "len=" in r.get("pathData", "")]
broken = [r for r in rows if not r.get("json")]

add("")
add("=== 分类 ===")
add("有 angleData 数组      : %d" % len(has_angle))
add("缺 angleData 键        : %d" % len(miss_angle))
add("有 pathData 字符串     : %d" % len(has_path))
add("JSON 解析失败          : %d" % len(broken))

add("")
add("=== 缺 angleData 的关卡 ===")
for r in miss_angle:
    add("  %s  %s  size=%d  keys=%s  pathData=%s  isOldLevel=%s" %
        (r["id"], r["file"], r["size"], ",".join(r.get("keys", [])[:12]), r.get("pathData"), r.get("isOldLevel")))

add("")
add("=== JSON 解析失败的关卡 ===")
for r in broken:
    add("  %s  %s  size=%d  head=%r  err=%s" % (r["id"], r["file"], r["size"], r.get("head"), r.get("err")))
    add("     keys-ish: %s" % r.get("keys"))

add("")
add("=== angleData 长度分布（前 30 短）===")
for r in sorted(has_angle, key=lambda x: x["angleData"])[:30]:
    add("  %s  ang=%d  size=%d" % (r["id"], r["angleData"], r["size"]))

add("")
add("=== 最近的关卡（按 mtime）===")
mt = []
for d in glob.glob(os.path.join(WS, "*")):
    if os.path.isdir(d):
        mt.append((os.path.getmtime(d), os.path.basename(d)))
mt.sort()
import time
for m, n in mt[-8:]:
    add("  %s  %s" % (time.strftime("%m-%d %H:%M:%S", time.localtime(m)), n))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_ws2.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
