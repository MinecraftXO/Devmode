# -*- coding: utf-8 -*-
"""真正的事件逐字段 diff（事件是扁平结构，无 data 层）。只读。"""
import json, os, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
SRC2 = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
PROD = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"

def load(p): return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))
s = load(SRC2); p = load(PROD)

def norm(ev):
    return {k: v for k, v in ev.items()}

def key(ev):
    t = ev.get("eventType")
    if t == "MoveDecorations":
        return (t, ev.get("floor"), str(ev.get("tag", "")), str(ev.get("decorationImage", "")), str(ev.get("eventTag", "")))
    return (t, ev.get("floor"), str(ev.get("eventTag", "")))

sa = [norm(a) for a in s["actions"]]
pa = [norm(a) for a in p["actions"]]

print("=== 1) 顶层键集合的差异 ===")
ks = collections.Counter(); kp = collections.Counter()
for a in sa: ks.update(a.keys())
for a in pa: kp.update(a.keys())
for k in sorted(set(ks) | set(kp)):
    if ks.get(k, 0) != kp.get(k, 0):
        print(f"  {k:24} src={ks.get(k,0):5} prod={kp.get(k,0):5}")

print("\n=== 2) 逐字段差异统计（按 (type,floor,tag,...,字段) 聚合）===")
# 用多集配对，避免顺序问题
sm = collections.defaultdict(list); pm = collections.defaultdict(list)
for a in sa: sm[key(a)].append(a)
for a in pa: pm[key(a)].append(a)

field_diffs = collections.Counter()
samples = collections.defaultdict(list)
for k in sm:
    A = sm[k]; B = pm.get(k, [])
    for i in range(min(len(A), len(B))):
        for f in set(A[i]) | set(B[i]):
            va, vb = A[i].get(f, "<缺>"), B[i].get(f, "<缺>")
            if va != vb:
                tag = f"{k[0]}|{f}"
                field_diffs[tag] += 1
                if len(samples[tag]) < 4:
                    samples[tag].append((k[1], va, vb))
for tag, n in field_diffs.most_common(60):
    print(f"  {tag:46} x{n:5}  例{samples.get(tag)}")

print("\n=== 3) MoveDecorations 里被换图的 tag（文本框 = stagesigntext 等）===")
tg = collections.Counter()
for a in sa:
    if a.get("eventType") == "MoveDecorations" and a.get("decorationImage"):
        tg[a.get("tag")] += 1
print("  ", dict(tg))

print("\n=== 4) 找到这些 tag 的 AddDecoration 定义（看框的基准尺寸）===")
for want in tg:
    for i, d in enumerate(s["decorations"]):
        if d.get("tag") == want:
            print(f"  tag={want!r} [{i}] img={d.get('decorationImage')} scale={d.get('scale')} "
                  f"relativeTo={d.get('relativeTo')} color={d.get('color')} opacity={d.get('opacity','缺省')} "
                  f"depth={d.get('depth')} position={d.get('position')} stickToFloor={d.get('stickToFloor')}")
            break
    else:
        print(f"  tag={want!r} 没有对应 AddDecoration")

print("\n=== 5) stagesigntext 相关事件全量（源谱 vs 成品）===")
def dump(d, label):
    print(f"  --- {label} ---")
    for a in d["actions"]:
        if a.get("eventType") in ("AddDecoration", "MoveDecorations") and a.get("tag") == "stagesigntext":
            print("   ", json.dumps(a, ensure_ascii=False)[:260])
dump(s, "源谱"); dump(p, "成品")
