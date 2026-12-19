# -*- coding: utf-8 -*-
import os, re, glob, json, time

WS = r"D:\steam\steamapps\workshop\content\977950"
L = []
def add(s=""):
    L.append(str(s))

re_ver = re.compile(r'"version"\s*:\s*(\d+)')
re_ang = re.compile(r'"angleData"\s*:')
re_path = re.compile(r'"pathData"\s*:')
re_song = re.compile(r'"song"\s*:\s*"((?:[^"\\]|\\.)*)"')
re_leg = re.compile(r'"legacySpriteTiles"\s*:\s*(true|false)')
re_legkey = re.compile(r'"legacySpriteTiles"\s*:')

rows = []
for d in sorted(glob.glob(os.path.join(WS, "*"))):
    if not os.path.isdir(d):
        continue
    files = glob.glob(os.path.join(d, "*.adofai"))
    mains = [f for f in files if os.path.basename(f).lower() == "main.adofai"]
    if not mains:
        continue
    raw = open(mains[0], "rb").read()
    text = raw.decode("utf-8-sig", errors="replace")
    ver = re_ver.search(text)
    song = re_song.search(text)
    leg = re_leg.search(text)
    rows.append(dict(
        id=os.path.basename(d),
        ver=int(ver.group(1)) if ver else -1,
        has_ang=bool(re_ang.search(text)),
        has_path=bool(re_path.search(text)),
        leg=(leg.group(1) if leg else ("KEY_MISSING" if re_legkey.search(text) else "-")),
        song=(song.group(1) if song else ""),
        mtime=os.path.getmtime(d),
    ))

def is_old(r):
    """复刻游戏判定：version<5 → old；否则看 legacySpriteTiles"""
    if r["ver"] >= 0 and r["ver"] < 5:
        return True
    return r["leg"] == "true"

def will_fail(r):
    """isOldLevel=true 且文件里是 pathData → angleData 被清空 → 报错"""
    return r["has_path"] and not r["has_ang"] and is_old(r)

fails = [r for r in rows if will_fail(r)]
add("=== 会在游戏里被判成旧格式、angleData 为空 → 换算必然报错：%d / %d 张 ===" % (len(fails), len(rows)))
for r in sorted(fails, key=lambda x: -x["mtime"]):
    add("   %s  ver=%-3s legacySpriteTiles=%-12s  %s" % (r["id"], r["ver"], r["leg"], r["song"][:44]))

add("")
add("=== legacySpriteTiles 出现情况统计 ===")
from collections import Counter
add("  " + str(Counter(r["leg"] for r in rows)))

add("")
add("=== 命中 legacySpriteTiles=true 的全部关卡 ===")
for r in sorted(rows, key=lambda x: -x["mtime"]):
    if r["leg"] == "true":
        add("   %s  ver=%-3s angKey=%-5s pathKey=%-5s  %s" % (r["id"], r["ver"], r["has_ang"], r["has_path"], r["song"][:44]))

add("")
add("=== 有 pathData 但确实能自动迁移（ver>=5 且 legacySpriteTiles 非 true）===")
ok = [r for r in rows if r["has_path"] and not r["has_ang"] and not is_old(r)]
for r in ok:
    add("   %s  ver=%-3s leg=%-12s %s" % (r["id"], r["ver"], r["leg"], r["song"][:44]))
add("   计 %d 张" % len(ok))

add("")
add("=== 各失败/正常占比 ===")
add("  总 %d ；失败 %d ；其余可正常换算 %d" % (len(rows), len(fails), len(rows) - len(fails)))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_ws5.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
