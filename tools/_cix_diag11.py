# -*- coding: utf-8 -*-
"""按 tag 统计「作者覆盖度」：哪些装饰作者从未用任何 MoveDecorations 碰过（=没设消失），
以及它们的面积。用于决定「自己弄显示消失」的范围。只读。"""
import json, os, sys, collections, struct

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
ROOT_CIX = os.path.join(GAME, "CI-X")
ASSET = r"C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION"
EXPORTS = os.path.join(GAME, r"Mods\devmode\exports")

def png_size(name):
    for d in (ASSET, EXPORTS):
        p = os.path.join(d, name)
        if os.path.exists(p):
            try:
                with open(p, "rb") as f:
                    head = f.read(24)
                if head[:8] == b"\x89PNG\r\n\x1a\n":
                    return struct.unpack(">II", head[16:24])
            except Exception:
                pass
    return None

with open(ROOT_CIX, "r", encoding="utf-8") as f:
    lv = json.load(f)
if isinstance(lv, list):
    lv = lv[0]

decos = lv.get("decorations", [])
mds = [a for a in lv.get("actions", []) if a.get("eventType") == "MoveDecorations"]

# tag -> 事件列表（游戏按空格 Split 建索引；空 tag = 对所有装饰生效）
tag_events = collections.defaultdict(list)
for a in mds:
    t = a.get("tag") or ""
    if t == "":
        tag_events["*"].append(a)
        continue
    for tok in t.split(" "):
        if tok:
            tag_events[tok].append(a)

def touched(tag):
    if not tag:
        return bool(tag_events.get("*"))
    toks = [t for t in (tag or "").split(" ") if t]
    return any(tok in tag_events for tok in toks) or bool(tag_events.get("*"))

def hides(tag):
    """作者是否对这个 tag 设过消失（visible=false 或 opacity 目标 0）"""
    evs = []
    if tag:
        for tok in tag.split(" "):
            evs += tag_events.get(tok, [])
    evs += tag_events.get("*", [])
    n = 0
    for a in evs:
        if a.get("visible") is False:
            n += 1
        elif "opacity" in a and a.get("opacity") == 0:
            n += 1
    return n

print("=== 装饰（%d 个）===" % len(decos))
print("idx  tag%-28s img%-30s scale            area   visible  touched  hides")
rows = []
for i, d in enumerate(decos):
    tag = d.get("tag", "") or ""
    img = d.get("decorationImage", "") or ""
    sc = d.get("scale", [100, 100])
    vis = d.get("visible", True)
    sz = png_size(img) if img else None
    area = 0.0
    if sz:
        sx = abs(sc[0]) if isinstance(sc, list) and sc[0] else 0
        sy = abs(sc[1]) if isinstance(sc, list) and sc[1] else 0
        area = sz[0] * sz[1] * sx * sy / 1e8
    rows.append((i, tag, img, sc, area, vis, touched(tag), hides(tag)))

# 作者从没碰过 + 初始可见 + 面积大
print()
print("--- A. 作者完全没碰过 且 初始可见 的装饰 ---")
n = 0
for r in rows:
    if not r[6] and r[5]:
        n += 1
        print("  #%-3d tag=%-26r img=%-28s area=%.1f" % (r[0], r[1], r[2] or "(空)", r[4]))
print("  合计 %d" % n)

print()
print("--- B. 作者没设过消失（hides==0） 且 初始可见 的装饰 ---")
n = 0
for r in rows:
    if r[7] == 0 and r[5]:
        n += 1
        if n <= 40:
            print("  #%-3d tag=%-26r img=%-28s area=%.1f touched=%s" % (r[0], r[1], r[2] or "(空)", r[4], r[6]))
print("  合计 %d" % n)

print()
print("--- C. 面积 Top 20（不论可见性）---")
for r in sorted(rows, key=lambda x: -x[4])[:20]:
    print("  #%-3d tag=%-26r img=%-28s area=%8.1f vis=%s touched=%s hides=%d"
          % (r[0], r[1], r[2] or "(空)", r[4], r[5], r[6], r[7]))

print()
print("--- D. 初始 visible=false 的装饰：作者给它们设的「显示」事件数 ---")
n = 0
for r in rows:
    if r[5] is False:
        n += 1
print("  合计 %d 个（这些是作者主动藏起来、之后按时间显形的）" % n)

print()
print("--- E. 空 decorationImage 的装饰（运行时由 MoveDecorations 换图）---")
n = 0
for r in rows:
    if not r[2]:
        n += 1
print("  合计 %d 个；它们全都被作者事件碰过吗？ 没碰过: %d"
      % (n, sum(1 for r in rows if not r[2] and not r[6])))
