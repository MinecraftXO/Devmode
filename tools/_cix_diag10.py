# -*- coding: utf-8 -*-
"""找出 CI-X 里的蜂窝/六边形装饰：列出所有 decorationImage（装饰自带 + MoveDecorations 换图），
并给出 PNG 尺寸。只读。"""
import json, os, sys, collections, struct

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
ROOT_CIX = os.path.join(GAME, "CI-X")
ASSET = r"C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION"
EXPORTS = os.path.join(GAME, r"Mods\devmode\exports")

def png_size(p):
    try:
        with open(p, "rb") as f:
            head = f.read(24)
        if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
            return None
        w, h = struct.unpack(">II", head[16:24])
        return (w, h)
    except Exception:
        return None

def find_img(name):
    for d in (ASSET, EXPORTS, os.path.join(GAME, "CI-X.assets"), GAME):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None

with open(ROOT_CIX, "r", encoding="utf-8") as f:
    lv = json.load(f)
if isinstance(lv, list):
    lv = lv[0]

decos = lv.get("decorations", [])
mds = [a for a in lv.get("actions", []) if a.get("eventType") == "MoveDecorations"]

# 装饰自带的 image
own = collections.Counter(d.get("decorationImage", "") for d in decos)
# MoveDecorations 换的图
swap = collections.Counter(a.get("decorationImage", "") for a in mds if "decorationImage" in a)

print("=== 装饰自带 decorationImage（%d 种）===" % len(own))
for img, c in own.most_common():
    p = find_img(img) if img else None
    sz = png_size(p) if p else None
    print("  %4d  %-40s %s" % (c, img or "(空)", sz if sz else "-"))

print()
print("=== MoveDecorations.decorationImage 换图（%d 种）===" % len(swap))
for img, c in swap.most_common():
    p = find_img(img) if img else None
    sz = png_size(p) if p else None
    print("  %4d  %-40s %s" % (c, img or "(空)", sz if sz else "-"))

print()
print("=== 全量引用集合（自带 ∪ 换图）===")
allimg = sorted(set(list(own) + list(swap)))
for img in allimg:
    if not img:
        continue
    p = find_img(img)
    print("  %-40s %s %s" % (img, png_size(p) if p else "-", "FOUND" if p else "MISSING"))
print("  空名: 自带 %d, 换图 %d" % (own.get("", 0), swap.get("", 0)))

print()
print("=== 素材目录文件数 ===")
if os.path.isdir(ASSET):
    files = os.listdir(ASSET)
    print("  %s -> %d 个文件" % (ASSET, len(files)))
else:
    print("  素材目录不存在: %s" % ASSET)
print("=== exports 目录 png 数 ===")
if os.path.isdir(EXPORTS):
    pngs = [f for f in os.listdir(EXPORTS) if f.lower().endswith(".png")]
    print("  %d 个 png" % len(pngs))
