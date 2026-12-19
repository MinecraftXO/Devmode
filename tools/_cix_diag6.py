# -*- coding: utf-8 -*-
"""CT-X_word_* 等图片由哪种事件引用？+ 全字段键普查。只读。"""
import json, os, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
SRC2 = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"

def load(p): return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))

s = load(SRC2); p = load(PROD)

def walk(o, path, out):
    if isinstance(o, dict):
        for k, v in o.items(): walk(v, path + [k], out)
    elif isinstance(o, list):
        for i, v in enumerate(o): walk(v, path + [(i if path[-1:] != ["decorations"] else i)], out)
    else:
        out.append((path, o))

print("=== 1) 哪个事件引用 CT-X_word_on.png ===")
for a in s["actions"]:
    txt = json.dumps(a, ensure_ascii=False)
    if "CT-X_word_on.png" in txt:
        print("  eventType:", a.get("eventType"), "floor:", a.get("floor"))
        print("  ", txt[:400])

print("\n=== 2) 引用 .png 的事件类型统计（sanity）===")
cnt = collections.Counter()
for a in s["actions"]:
    t = json.dumps(a.get("data", a), ensure_ascii=False)
    if ".png" in t:
        cnt[a.get("eventType")] += 1
print("  ", dict(cnt))

print("\n=== 3) 全 action 的 data 键普查 ===")
keys = collections.Counter()
for a in s["actions"]:
    if isinstance(a.get("data"), dict):
        for k in a["data"]: keys[k] += 1
print("  ", dict(sorted(keys.items(), key=lambda x: -x[1])))

print("\n=== 4) 每个非 AddDecoration/MoveDecorations 事件类型各来一条完整样本 ===")
seen = set()
for a in s["actions"]:
    et = a.get("eventType")
    if et in ("AddDecoration", "MoveDecorations", "MoveCamera", "MoveTrack", "PositionTrack"): continue
    if et in seen: continue
    seen.add(et)
    print(f"\n  --- {et} (floor {a.get('floor')}) ---")
    print("  ", json.dumps(a, ensure_ascii=False)[:600])

print("\n=== 5) 装饰[12] / [91] / [26] 全文（sq.png，相对相机）===")
for i in (12, 26, 91):
    print(f"\n  [{i}]", json.dumps(s["decorations"][i], ensure_ascii=False))
print("\n=== 6) 装饰里 relativeTo 分布 ===")
c = collections.Counter(d.get("relativeTo", "缺省") for d in s["decorations"])
print("  源谱:", dict(c))
c2 = collections.Counter(d.get("relativeTo", "缺省") for d in p["decorations"])
print("  成品:", dict(c2))
print("\n=== 7) 装饰里带 tile / color / opacity / depth 的数量 ===")
for k in ("tile", "color", "opacity", "depth", "parallax", "parallaxOffset", "positionOffset", "maskingType"):
    print(f"  {k:16} 源谱 {sum(1 for d in s['decorations'] if k in d):3}   成品 {sum(1 for d in p['decorations'] if k in d):3}")
