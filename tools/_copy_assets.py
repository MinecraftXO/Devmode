# -*- coding: utf-8 -*-
"""把成品引用到、但成品夹里没有的贴图，从 Worlds\CE-TX（这张谱自己的素材夹）补进 Worlds\CETX-X_三球。
只新增缺失文件，绝不覆盖已有文件。"""
import os, re, shutil, codecs
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
DST = os.path.join(W, "CETX-X_三球")
SRCS = [os.path.join(W, "CE-TX"), os.path.join(W, "level")]
PROD = os.path.join(DST, "main.adofai")

OUT = []
def add(s=""): OUT.append(str(s))

raw = codecs.open(PROD, "r", encoding="utf-8-sig").read()
refs = set(re.findall(r'"[^"\\/]*\.(?:png|jpg|jpeg|ogg|wav|mp3)"', raw))
refs = {r[1:-1] for r in refs}
add("成品引用的资源名 %d 个" % len(refs))

have = set(os.listdir(DST))
add("成品夹现有文件 %d 个" % len(have))

missing = sorted(n for n in refs if n not in have)
add("缺 %d 个：%s" % (len(missing), missing))

copied, still = [], []
for n in missing:
    got = None
    for s in SRCS:
        p = os.path.join(s, n)
        if os.path.isfile(p):
            got = p
            break
    if got:
        shutil.copy2(got, os.path.join(DST, n))
        copied.append((n, got))
    else:
        still.append(n)

add("")
add("已补 %d 个：" % len(copied))
for n, g in copied:
    add("   %-24s <- %s" % (n, g))
add("")
add("仍找不到 %d 个：%s" % (len(still), still))
add("")
add("补完后成品夹 %d 个文件" % len(os.listdir(DST)))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_copy_assets.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("ok")
