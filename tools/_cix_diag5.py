# -*- coding: utf-8 -*-
"""找出「巨型白框」嫌疑装饰：列出所有大尺寸装饰 + 强度/可见性 + 控制它的 MoveDecorations。只读。"""
import json, os, math, struct, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"
SRC2 = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
EXTRA = r"C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION"

def load(p): return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))

def png_dim(p):
    try:
        b = open(p, "rb").read(33)
        if b[:8] != b"\x89PNG\r\n\x1a\n": return None
        return struct.unpack(">II", b[16:24])
    except Exception: return None

d = load(SRC2)
decos = d["decorations"]; acts = d["actions"]

def scal(dc, k, dv):
    v = dc.get(k, dv)
    if isinstance(v, list): return v
    return [v, v]

rows = []
for i, dc in enumerate(decos):
    img = dc.get("decorationImage")
    dim = png_dim(os.path.join(EXTRA, img)) if img else None
    sx, sy = scal(dc, "scale", [100, 100])
    try: sx = abs(float(sx)); sy = abs(float(sy))
    except Exception: sx = sy = 100.0
    if dim:
        tw = dim[0] * sx / 10000.0; th = dim[1] * sy / 10000.0
    else:
        tw = th = 0.0
    rows.append((tw * th, i, dc, img, dim, sx, sy, tw, th))

print("=== 按面积排序的前 20 个装饰（源谱）===")
for area, i, dc, img, dim, sx, sy, tw, th in sorted(rows, reverse=True)[:20]:
    tag = dc.get("tag", "")
    print(f"[{i:3}] {img:32} px={dim} scale=[{sx:g},{sy:g}] 尺寸={tw:7.1f}x{th:7.1f}格 "
          f"opacity={dc.get('opacity','缺省')} visible={dc.get('visible','缺省')} tag={tag!r} floor={dc.get('floor')}")

# tag -> 装饰索引
def split_tag(t): return [x for x in str(t).split(" ") if x]

print("\n=== 对这几个大装饰，列出控制它的 MoveDecorations 事件（源谱）===")
big = [i for area, i, *_ in sorted(rows, reverse=True)[:6]]
for i in big:
    dc = decos[i]; tags = set(split_tag(dc.get("tag", "")))
    hits = []
    for a in acts:
        if a.get("eventType") != "MoveDecorations": continue
        dt = a.get("data", {})
        et = set(split_tag(dt.get("tag", ""))) | set(split_tag(dt.get("eventTag", "")))
        if (not et) or (tags & et):
            hits.append((a.get("floor"), {k: dt[k] for k in ("opacity","scale","visible","duration","ease","tag","eventTag") if k in dt}))
    print(f"\n [{i}] {dc.get('decorationImage')} tag={dc.get('tag')!r} 命中事件 {len(hits)} 个，前 8：")
    for f, dd in hits[:8]:
        print(f"    floor={f} {dd}")

# 所有用 sq.png / CT-X_word_* 的装饰
print("\n=== 使用 sq.png 的装饰 ===")
for i, dc in enumerate(decos):
    if dc.get("decorationImage") == "sq.png":
        print(f"  [{i}] {json.dumps(dc, ensure_ascii=False)[:300]}")

print("\n=== 使用 CT-X_word_ 的装饰（前 6 个，看文本框尺寸）===")
n = 0
for i, dc in enumerate(decos):
    if str(dc.get("decorationImage", "")).startswith("CT-X_word_"):
        dim = png_dim(os.path.join(EXTRA, dc["decorationImage"]))
        sx, sy = scal(dc, "scale", [100, 100])
        tw = dim[0] * abs(float(sx)) / 10000.0 if dim else 0
        th = dim[1] * abs(float(sy)) / 10000.0 if dim else 0
        print(f"  [{i}] {dc['decorationImage']:34} px={dim} scale={dc.get('scale')} → {tw:.1f}x{th:.1f}格 "
              f"opacity={dc.get('opacity','缺省')} visible={dc.get('visible','缺省')} floor={dc.get('floor')} tag={dc.get('tag')!r}")
        n += 1
        if n >= 6: break
print("  CT-X_word_ 装饰总数:", sum(1 for dc in decos if str(dc.get("decorationImage","")).startswith("CT-X_word_")))
