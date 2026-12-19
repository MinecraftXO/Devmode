# -*- coding: utf-8 -*-
"""为每个 Worlds 三球产物在 exports 里找「分组键集合完全一致」的源谱副本，
并报告 repetitions / interval 差异概况（判断是否仍是旧 dll 产物）。"""
import os, io, json

EXP = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def gkey(a):
    return (a["floor"], a.get("floorCount"), a.get("repeatType"))


def gmap(d):
    out = {}
    for a in d.get("actions", []):
        if a.get("eventType") == "RepeatEvents":
            out.setdefault(gkey(a), []).append(a)
    return out


def is_floor(a):
    return "floor" in str(a.get("repeatType", "")).lower()


sources = {}
for n in sorted(os.listdir(EXP)):
    if n.startswith("planets_original_") and n.endswith(".adofai"):
        p = os.path.join(EXP, n)
        try:
            sources[n] = gmap(load(p))
        except Exception as e:
            sources[n] = {"__err__": str(e)}

lines = []
for name in sorted(os.listdir(WORLDS)):
    d = os.path.join(WORLDS, name, "main.adofai")
    if not os.path.isfile(d):
        continue
    prod = gmap(load(d))
    pks = set(prod)
    cands = []
    for sn, sm in sources.items():
        if not isinstance(sm, dict):
            continue
        sk = set(sm)
        if sk and sk == pks:
            cands.append(sn)
    lines.append("%s  产物分组=%d" % (name, len(pks)))
    if len(cands) == 1:
        sn = cands[0]
        sm = sources[sn]
        # 差异统计
        bad_rep = bad_iv = 0
        for k in pks:
            s_reps = sorted(int(float(x.get("repetitions", 1))) for x in sm[k])
            p_reps = sorted(int(float(x.get("repetitions", 1))) for x in prod[k])
            if s_reps != p_reps:
                bad_rep += 1
            if not is_floor(sm[k][0]):
                s_iv = sorted(round(float(x.get("interval", 1) or 1), 6) for x in sm[k])
                p_iv = sorted(round(float(x.get("interval", 1) or 1), 6) for x in prod[k])
                want = [round(v * 2.0 / 3.0, 6) for v in s_iv]
                if any(abs(a - b) > 1e-3 for a, b in zip(p_iv, want)) or len(p_iv) != len(want):
                    bad_iv += 1
        lines.append("    -> 唯一匹配源谱: %s" % sn)
        lines.append("       repetitions 不一致分组=%d   Beat型 interval 不符预期分组=%d" % (bad_rep, bad_iv))
        lines.append("       判定: %s" % ("需修正（旧 dll 产物）" if (bad_rep or bad_iv) else "已是 v2.44.0 口径"))
    elif len(cands) == 0:
        lines.append("    -> 无匹配源谱（可能源谱副本已不在 exports）")
    else:
        lines.append("    -> 多个候选: %s" % ", ".join(cands))

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_pair_report.txt", "w", encoding="utf-8").write("\n".join(lines))
print("done")
