# -*- coding: utf-8 -*-
"""判定：现在的三球成品是「纯第一个版本（未整理）」还是「整理过的版本」。

做法：用第三方参考实现（refcore）把 2 球原谱转成 3 球（它不做任何整理），
拿它的 angleData 当「纯第一个版本」的基准，和当前成品比。
"""
import importlib.util
import io
import json
import os
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import untangle  # noqa: E402

REF = os.path.join(ROOT, ".workbuddy", "ref", "refcore.py")
spec = importlib.util.spec_from_file_location("refcore", REF)
refcore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refcore)

PAIRS = [
    ("CI-X", None, "CI-X_三球"),
    ("CE-X", os.path.join(WORLDS, "CE", "main.adofai"), "CE-X_三球"),
    ("CE-TX", os.path.join(WORLDS, "CE-TX", "main.adofai"), "CE-TX Dramatic Entrance!_三球"),
    ("CETX-X", os.path.join(WORLDS, "CE-TX", "main.adofai"), "CETX-X_三球"),
    ("XS-X", os.path.join(ROOT, ".workbuddy", "_ref_xsx.adofai"), "XS-X_三球"),
]


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def ang(d):
    return [float(x) for x in (d.get("angleData") or [])]


def cam(d):
    return sum(1 for a in (d.get("actions") or [])
               if isinstance(a, dict) and a.get("eventType") == "MoveCamera")


out = []
for tag, src, folder in PAIRS:
    out.append("=" * 74)
    out.append("### %s   (2球原谱: %s)" % (tag, os.path.basename(src) if src else "未找到"))
    cur_path = os.path.join(WORLDS, folder, "main.adofai")
    if not os.path.isfile(cur_path):
        out.append("  成品缺失: " + cur_path)
        continue
    cur = load(cur_path)
    ca = ang(cur)
    m_cur = untangle.metrics(ca)
    out.append("  当前成品 : n=%d dup=%d tangle=%d MoveCamera=%d"
               % (m_cur["n"], m_cur["dup"], m_cur["tangle"], cam(cur)))
    if not src or not os.path.isfile(src):
        out.append("  -> 找不到 2 球原谱，无法算基准（跳过判定）")
        continue
    s = load(src)
    lv = refcore.Level(s)
    lv.loadLevelFromMain()
    lv.setPlanets(1, lv.length, 3)
    lv.convertByPlanets()
    raw = [float(x) for x in lv.main["angleData"]]
    m_raw = untangle.metrics(raw)
    out.append("  纯转换基准: n=%d dup=%d tangle=%d  (第三方参考实现，不整理)"
               % (m_raw["n"], m_raw["dup"], m_raw["tangle"]))
    if len(raw) != len(ca):
        out.append("  格数不同（%d vs %d），无法逐格比" % (len(raw), len(ca)))
        continue
    diff = sum(1 for x, y in zip(raw, ca) if abs(x - y) > 1e-6)
    maxdev = max(abs(x - y) for x, y in zip(raw, ca))
    out.append("  逐格角度差 = %d / %d 格（最大偏差 %.3f°）" % (diff, len(raw), maxdev))
    if diff == 0:
        out.append("  判定：**就是纯第一个版本**（与参考实现逐格一致）")
    else:
        out.append("  判定：**当前成品已被整理过**（%d 格角度被改）" % diff)

text = "\n".join(out)
io.open(os.path.join(ROOT, ".workbuddy", "_rawcheck.txt"), "w", encoding="utf-8").write(text)
print("written")
