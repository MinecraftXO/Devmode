# -*- coding: utf-8 -*-
"""盘点模组 exports\\ 里的转换产物，并与 5 张当前三球成品对照，找出「纯第一个版本」的来源。

- planets_original_*.adofai       = 换算前的原谱（2 球）
- planets_from2to3_*.adofai       = 换算输出（**纯第一个版本**，未整理）
- planets_from2to3_*.untangled.*  = 整理后的版本（第二个版本）
- tripleball_*.adofai             = 另一处导出的副本
"""
import io
import json
import os
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import untangle  # noqa: E402

NAMES = ["CI-X_三球", "CE-X_三球", "CETX-X_三球", "XS-X_三球", "CE-TX Dramatic Entrance!_三球"]


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def ang(d):
    return [float(x) for x in (d.get("angleData") or [])]


def describe(p):
    try:
        d = load(p)
    except Exception as e:
        return None, "LOAD-FAIL %s" % e
    a = ang(d)
    acts = d.get("actions") or []
    cam = sum(1 for x in acts if isinstance(x, dict) and x.get("eventType") == "MoveCamera")
    m = untangle.metrics(a) if a else {"n": 0, "dup": 0, "tangle": 0}
    return {"n": m["n"], "dup": m["dup"], "tangle": m["tangle"], "cam": cam,
            "acts": len(acts), "size": os.path.getsize(p), "angles": a, "d": d}, None


out = []
out.append("### 当前 5 张成品")
cur = {}
for nm in NAMES:
    p = os.path.join(WORLDS, nm, "main.adofai")
    if not os.path.isfile(p):
        out.append("  %-32s 缺失" % nm)
        continue
    r, err = describe(p)
    cur[nm] = r
    out.append("  %-32s n=%4d dup=%3d tangle=%3d MoveCamera=%3d 事件=%4d %8dB"
               % (nm, r["n"], r["dup"], r["tangle"], r["cam"], r["acts"], r["size"]))

out.append("")
out.append("### exports 里的产物（只看 3 球相关的）")
files = sorted(os.listdir(EXPORTS))
info = {}
for f in files:
    low = f.lower()
    if not low.endswith(".adofai"):
        continue
    if not (low.startswith("planets_") or low.startswith("tripleball_")):
        continue
    p = os.path.join(EXPORTS, f)
    r, err = describe(p)
    if r is None:
        out.append("  %-52s %s" % (f, err))
        continue
    info[f] = r
    kind = "原始2球" if "_original_" in low else ("整理后" if "untangled" in low else "纯输出")
    out.append("  %-52s [%s] n=%4d dup=%3d tangle=%3d MoveCamera=%3d 事件=%4d %8dB"
               % (f, kind, r["n"], r["dup"], r["tangle"], r["cam"], r["acts"], r["size"]))

out.append("")
out.append("### 匹配：每张成品最像哪个 exports 产物（按 格数+事件数）")
for nm in NAMES:
    if nm not in cur:
        continue
    c = cur[nm]
    cands = []
    for f, r in info.items():
        if r["n"] != c["n"]:
            continue
        score = abs(r["cam"] - c["cam"]) + abs(r["acts"] - c["acts"])
        cands.append((score, f, r))
    cands.sort()
    out.append("  == %s  (n=%d cam=%d 事件=%d)" % (nm, c["n"], c["cam"], c["acts"]))
    if not cands:
        out.append("     无同格数候选")
    for score, f, r in cands[:4]:
        same = ""
        if len(r["angles"]) == len(c["angles"]):
            k = sum(1 for x, y in zip(r["angles"], c["angles"]) if abs(x - y) > 1e-6)
            same = "角度差=%d" % k
        out.append("     %-52s [%s] dup=%3d tangle=%3d cam=%3d 差距分=%d %s"
                   % (f, "整理后" if "untangled" in f else ("原始2球" if "_original_" in f else "纯输出"),
                      r["dup"], r["tangle"], r["cam"], score, same))
    out.append("")

io.open(os.path.join(ROOT, ".workbuddy", "_exports_survey.txt"), "w", encoding="utf-8").write("\n".join(out))
print("written")
