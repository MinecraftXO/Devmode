# -*- coding: utf-8 -*-
import os, re, glob, json, time

WS = r"D:\steam\steamapps\workshop\content\977950"
L = []
def add(s=""):
    L.append(str(s))

re_ver = re.compile(r'"version"\s*:\s*(\d+)')
re_angkey = re.compile(r'"angleData"\s*:')
re_pathkey = re.compile(r'"pathData"\s*:')

rows = []
for d in sorted(glob.glob(os.path.join(WS, "*"))):
    if not os.path.isdir(d):
        continue
    files = glob.glob(os.path.join(d, "*.adofai"))
    mains = [f for f in files if os.path.basename(f).lower() == "main.adofai"]
    target = mains[0] if mains else (files[0] if files else None)
    if not target:
        continue
    raw = open(target, "rb").read()
    text = raw.decode("utf-8-sig", errors="replace")
    m = re_ver.search(text)
    ver = int(m.group(1)) if m else -1
    has_ang = bool(re_angkey.search(text))
    has_path = bool(re_pathkey.search(text))
    # angleData 长度（括号配平计数逗号）——只在有该键时做
    n_ang = -1
    if has_ang:
        i = re_angkey.search(text).end()
        # 找到 '['
        j = text.find("[", i)
        if j >= 0:
            depth = 0
            k = j
            commas = 0
            anynum = False
            while k < len(text):
                ch = text[k]
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        break
                elif ch == "," and depth == 1:
                    commas += 1
                elif ch.isdigit() and depth == 1:
                    anynum = True
                k += 1
            n_ang = 0 if (commas == 0 and not anynum) else commas + 1
    rows.append(dict(id=os.path.basename(d), file=os.path.basename(target), size=len(raw),
                     ver=ver, has_ang=has_ang, has_path=has_path, n_ang=n_ang,
                     mtime=os.path.getmtime(d)))

add("total = %d" % len(rows))
add("")
add("=== 按 (有angleData, 有pathData, version) 分类 ===")
from collections import Counter
c = Counter((r["has_ang"], r["has_path"], r["ver"]) for r in rows)
for k, n in sorted(c.items(), key=lambda kv: -kv[1]):
    add("  angleKey=%-5s pathKey=%-5s version=%-4s  x%d" % (k[0], k[1], k[2], n))

def will_fail(r):
    """游戏侧：有 pathData 且 isOldLevel(version<5) → angleData 被清空 → 报错"""
    if r["has_path"] and r["ver"] != -1 and r["ver"] < 5:
        return True
    if not r["has_ang"] and not r["has_path"]:
        return True
    return False

fails = [r for r in rows if will_fail(r)]
add("")
add("=== 判定会在游戏里报「无法读取 angleData」的：%d 张 ===" % len(fails))
for r in sorted(fails, key=lambda x: -x["mtime"]):
    add("  %s  ver=%s  size=%d  angKey=%s pathKey=%s  %s" %
        (r["id"], r["ver"], r["size"], r["has_ang"], r["has_path"],
         time.strftime("%m-%d %H:%M", time.localtime(r["mtime"]))))

add("")
add("=== version 分布（全部）===")
cv = Counter(r["ver"] for r in rows)
for k, n in sorted(cv.items(), key=lambda kv: -kv[1]):
    add("  version=%-6s x%d" % (k, n))

add("")
add("=== 有 pathData 且 version>=5（应能自动迁移）===")
ok = [r for r in rows if r["has_path"] and r["ver"] >= 5]
add("  count=%d" % len(ok))
for r in ok[:20]:
    add("  %s  ver=%s  angLen=%d  size=%d" % (r["id"], r["ver"], r["n_ang"], r["size"]))

add("")
add("=== angleData 长度 = 0 / -1 的 ===")
for r in rows:
    if r["has_ang"] and r["n_ang"] in (0, -1):
        add("  %s  ver=%s  n_ang=%s" % (r["id"], r["ver"], r["n_ang"]))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_ws3.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
