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

KEYS = ["First Town Of This Journey", "Wild! West! Showdown", "My Piano Is Escaping"]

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
    rows.append(dict(
        id=os.path.basename(d),
        ver=int(ver.group(1)) if ver else -1,
        has_ang=bool(re_ang.search(text)),
        has_path=bool(re_path.search(text)),
        song=(song.group(1) if song else ""),
        size=len(raw),
        mtime=os.path.getmtime(d),
    ))

add("=== 日志里出现的那 3 首曲子对应哪些工坊关卡 ===")
for k in KEYS:
    add("-- song contains %r --" % k)
    hit = [r for r in rows if k.lower() in r["song"].lower()]
    if not hit:
        add("   (没有匹配到 song 字段)")
    for r in hit:
        verdict = "★失败(version<5 旧格式)" if (r["has_path"] and r["ver"] < 5) else ("OK(有angleData)" if r["has_ang"] else "OK(pathData 会迁移)")
        add("   %s  ver=%-3s angKey=%-5s pathKey=%-5s  %s  %s" %
            (r["id"], r["ver"], r["has_ang"], r["has_path"], verdict,
             time.strftime("%m-%d %H:%M", time.localtime(r["mtime"]))))
    add("")

add("=== 全部 124 张：会在换算时报错的（version<5 且只有 pathData）===")
bad = [r for r in rows if r["has_path"] and r["ver"] < 5]
for r in bad:
    add("   %s  ver=%-3s  %s" % (r["id"], r["ver"], r["song"][:50]))
add("   计 %d / %d 张" % (len(bad), len(rows)))
add("")
add("=== 有 pathData 但 version>=5（游戏会自动迁移 → 不影响）===")
ok = [r for r in rows if r["has_path"] and r["ver"] >= 5]
for r in ok:
    add("   %s  ver=%-3s  %s" % (r["id"], r["ver"], r["song"][:50]))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_ws4.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
