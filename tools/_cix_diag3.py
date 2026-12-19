# -*- coding: utf-8 -*-
"""两球源谱 vs 三球成品：settings / 事件 / 装饰 全量结构化 diff。只读。"""
import json, os, math, time, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"
SRC2 = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
ROOT = os.path.join(GAME, "CI-X")

def load(p):
    return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))

def footprint(angles, use_true=True):
    x = y = 0.0; xs = [0.0]; ys = [0.0]
    for a in angles:
        r = math.radians(float(a))
        if use_true:  # 游戏: exitangle=(90-a)deg, vectorFromAngle=(sin,cos)
            th = math.radians(90.0 - float(a)); dx, dy = math.sin(th), math.cos(th)
        else:
            dx, dy = math.sin(r), math.cos(r)
        x += dx; y += dy; xs.append(x); ys.append(y)
    return (max(xs) - min(xs)), (max(ys) - min(ys))

def head(t):
    print("\n" + "=" * 74); print(t); print("=" * 74)

s = load(SRC2); p = load(PROD); r = load(ROOT)

head("A) 三者规模 + 足迹（游戏口径）")
for tag, d in (("两球源谱(011202)", s), ("三球成品", p), ("根目录 CI-X", r)):
    w, h = footprint(d["angleData"])
    print(f"  {tag:16} actions={len(d['actions']):5} deco={len(d['decorations']):4} ang={len(d['angleData']):4} 足迹={w:7.2f} x {h:7.2f}")

head("B) settings 差异（两球源谱 -> 成品）")
sa, pa = s.get("settings", {}), p.get("settings", {})
keys = sorted(set(sa) | set(pa))
for k in keys:
    if sa.get(k) != pa.get(k):
        print(f"  {k}: src={sa.get(k)!r}  ->  prod={pa.get(k)!r}")
print("  (根目录 CI-X 对照) 同样差异:")
for k in keys:
    if sa.get(k) != r.get("settings", {}).get(k):
        print(f"    {k}: src={sa.get(k)!r}  ->  root={r.get('settings', {}).get(k)!r}")

head("C) 事件类型计数 diff（两球源谱 -> 成品）")
ca = collections.Counter(a.get("eventType") for a in s["actions"])
cp = collections.Counter(a.get("eventType") for a in p["actions"])
allk = sorted(set(ca) | set(cp))
for k in allk:
    if ca.get(k, 0) != cp.get(k, 0):
        print(f"  {k:24} src={ca.get(k,0):5}  prod={cp.get(k,0):5}  Δ={cp.get(k,0)-ca.get(k,0):+d}")

head("D) 逐事件对齐后字段差异（按 floor+eventType 配对；只报字段级）")
def keyof(a):
    return (a.get("floor"), a.get("eventType"))
src_map = collections.defaultdict(list); prod_map = collections.defaultdict(list)
for a in s["actions"]: src_map[keyof(a)].append(a)
for a in p["actions"]: prod_map[keyof(a)].append(a)

only_src = {k: len(v) for k, v in src_map.items() if k not in prod_map}
only_prod = {k: len(v) for k, v in prod_map.items() if k not in src_map}
print("  只在源谱出现的事件 (floor,type)->条数:", dict(sorted((str(k), v) for k, v in only_src.items())))
print("  只在成品出现的事件 (floor,type)->条数:", dict(sorted((str(k), v) for k, v in only_prod.items())))

fielddiff = collections.Counter()
samples = collections.defaultdict(list)
for k in src_map:
    if k not in prod_map: continue
    A, B = src_map[k], prod_map[k]
    for i in range(min(len(A), len(B))):
        ka, kb = set(A[i].get("data", {})), set(B[i].get("data", {}))
        for f in ka ^ kb:
            fielddiff[k[1] + "|keyonly:" + f] += 1
        for f in ka & kb:
            if A[i]["data"][f] != B[i]["data"][f]:
                tag = k[1] + "|" + f
                fielddiff[tag] += 1
                if len(samples[tag]) < 3:
                    samples[tag].append((k[0], A[i]["data"][f], B[i]["data"][f]))
for tag, n in fielddiff.most_common(40):
    print(f"  {tag:44} x{n}   例{samples.get(tag)}")

head("E) 装饰 diff（两球源谱 vs 成品）")
da, db = s["decorations"], p["decorations"]
print("  数量", len(da), len(db))
dc = collections.Counter()
for i in range(min(len(da), len(db))):
    ka, kb = set(da[i]), set(db[i])
    if ka != kb:
        print(f"   [{i}] key 差异 only-src={ka-kb} only-prod={kb-ka}")
    for f in ka & kb:
        if da[i][f] != db[i][f]:
            dc[f] += 1
            if dc[f] <= 4:
                print(f"   [{i}] {f}: src={da[i][f]!r} -> prod={db[i][f]!r}")
print("  差异字段:", dict(dc))

head("F) 成品 settings 全文（关键渲染项）")
for k in ("bgImage", "backgroundColor", "bgVideo", "songFilename", "previewImage", "version",
          "relativeTo", "stickToFloors", "legacySpriteTiles", "levelDesc", "artist", "specialArtistType",
          "separateCountdownTime", "planetEase", "zoom", "song", "author"):
    if k in pa:
        print(f"  {k} = {pa[k]!r}")
print("  成品 settings 全部 key:", sorted(pa))

head("G) 源谱 settings 全文（对比）")
for k in sorted(sa):
    print(f"  {k} = {sa[k]!r}")
