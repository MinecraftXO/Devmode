# -*- coding: utf-8 -*-
"""只读体检：对所有 Worlds 关卡（及配对的源谱副本）算出
  n        格数
  dup      完全重合的格数（轨道重复 —— 一格不差地压在旧轨道上）
  tangle   近距缠绕数（与索引差 > 2 的旧格间距 < 0.95）
  density  占位密度 %（= 格数 / 外接矩形面积，越小越舒展）
指标定义直接复用 tools/untangle.py 的 metrics()/flags_of()，不另起一套。
"""
import io, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import untangle  # noqa: E402

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXP = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"

PAIRS = [
    ("CE-X_三球", "planets_original_20260922_235752_054.adofai"),
    ("CETX-X_三球", "planets_original_20260922_235026_444.adofai"),
    ("CI-X_三球", "planets_original_20260923_003808_243.adofai"),
    ("CE-TX Dramatic Entrance!_三球", "planets_original_20260922_235603_445.adofai"),
    ("XS-X_三球", "planets_original_20260923_012942_808.adofai"),
]


def angles_of(path):
    with io.open(path, "r", encoding="utf-8-sig") as f:
        d = json.load(f)
    return [float(v) for v in d["angleData"]]


def line(tag, path):
    try:
        a = angles_of(path)
    except Exception as e:
        return "%-32s READ-ERR %s" % (tag, e)
    m = untangle.metrics(a)
    return ("%-32s n=%5d  dup=%4d  tangle=%4d  外接=%dx%d  density=%6.2f%%"
            % (tag, m["n"], m["dup"], m["tangle"], round(m["w"]), round(m["h"]), m["density"]))


out = ["== 三球成品（换算 + 整理后）=="]
for name, src in PAIRS:
    out.append(line(name, os.path.join(WORLDS, name, "main.adofai")))
out.append("")
out.append("== 对应源谱副本（2 球原谱）==")
for name, src in PAIRS:
    out.append(line("  " + src.replace("planets_original_", "").replace(".adofai", ""), os.path.join(EXP, src)))
out.append("")
out.append("== 其它关卡（非换算产物，仅参考）==")
for name in ("CE", "CE-TX", "level"):
    p = os.path.join(WORLDS, name, "main.adofai")
    if os.path.isfile(p):
        out.append(line(name, p))

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_overlap_audit.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
