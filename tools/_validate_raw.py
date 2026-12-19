# -*- coding: utf-8 -*-
"""只读验证：用参考实现从「换算前原谱」重算 3 球，能否逐格复原模组自己的「纯输出」。

模组 exports\\ 里成对留了证据：
  planets_original_20260922_232357_542.adofai  （换算前输入）
  planets_from2to3_20260922_232359_047.adofai  （模组自己的纯输出，4/233）
先拿这一对做对拍；一致才允许把同样的方法用到别的关卡。
"""
import importlib.util
import io
import json
import os
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import untangle  # noqa: E402

spec = importlib.util.spec_from_file_location("refcore", os.path.join(ROOT, ".workbuddy", "ref", "refcore.py"))
refcore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refcore)


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def angles(d):
    return [float(x) for x in (d.get("angleData") or [])]


def derive(src_path):
    """用参考实现把原谱转成 3 球，返回 angleData。"""
    lv = refcore.Level(load(src_path))
    lv.loadLevelFromMain()
    lv.setPlanets(1, lv.length, 3)
    lv.convertByPlanets()
    return [float(x) for x in lv.main["angleData"]]


out = []
out.append("=== A. 对拍：参考实现 vs 模组自己的纯输出 ===")
src = os.path.join(EXPORTS, "planets_original_20260922_232357_542.adofai")
mod = os.path.join(EXPORTS, "planets_from2to3_20260922_232359_047.adofai")
mine = derive(src)
theirs = angles(load(mod))
out.append("  输入格数=%d  参考输出=%d  模组输出=%d" % (len(angles(load(src))), len(mine), len(theirs)))
ok = len(mine) == len(theirs)
if ok:
    diff = sum(1 for x, y in zip(mine, theirs) if abs(x - y) > 1e-6)
    maxdev = max(abs(x - y) for x, y in zip(mine, theirs))
    out.append("  逐格角度差 = %d / %d（最大偏差 %.3f°）" % (diff, len(mine), maxdev))
    out.append("  参考输出指标 = %s" % untangle.metrics(mine))
    out.append("  模组输出指标 = %s" % untangle.metrics(theirs))
    out.append("  结论：%s" % ("**逐格一致，方法可用**" if diff == 0 else "不一致 → 不能用这个方法"))
else:
    out.append("  格数不同 → 不能用这个方法")

out.append("")
out.append("=== B. 各关卡「纯第一个版本」来源盘点 ===")
out.append("  (raw 指标用 untangle.metrics：dup=完全重合格 tangle=近距缠绕)")

# B1 CE-X：用它自己的 backup.adofai（同相机/事件数，raw 32/208）
p = os.path.join(WORLDS, "CE-X_三球", "backup.adofai")
d = load(p)
out.append("  CE-X     来源=CE-X_三球\\backup.adofai      n=%d dup=%d tangle=%d MoveCamera=%d 事件=%d"
           % (untangle.metrics(angles(d))["n"], untangle.metrics(angles(d))["dup"],
              untangle.metrics(angles(d))["tangle"],
              sum(1 for a in d["actions"] if a.get("eventType") == "MoveCamera"), len(d["actions"])))

# B2/B3 CETX-X / CE-TX：模组自己的纯输出
p = os.path.join(EXPORTS, "planets_from2to3_20260922_232359_047.adofai")
d = load(p)
m = untangle.metrics(angles(d))
out.append("  CETX-X   来源=planets_from2to3_..._232359_047  n=%d dup=%d tangle=%d MoveCamera=%d 事件=%d"
           % (m["n"], m["dup"], m["tangle"],
              sum(1 for a in d["actions"] if a.get("eventType") == "MoveCamera"), len(d["actions"])))
# 另外两个 4/233 的本地备份，看角度是否与模组纯输出一致
for f in ("main.adofai.bak_20260923_013543", "main.adofai.bak_20260923_014447"):
    fp = os.path.join(WORLDS, "CETX-X_三球", f)
    if os.path.isfile(fp):
        dd = load(fp)
        aa = angles(dd)
        dd2 = sum(1 for x, y in zip(aa, angles(d)) if abs(x - y) > 1e-6) if len(aa) == len(angles(d)) else -1
        mm = untangle.metrics(aa)
        out.append("           本地备份 %-34s n=%d dup=%d tangle=%d 与模组纯输出角度差=%s"
                   % (f, mm["n"], mm["dup"], mm["tangle"], dd2))

# B4 XS-X：从模组记录的换算前输入重算
p = os.path.join(EXPORTS, "planets_original_20260923_004127_450.adofai")
mine = derive(p)
m = untangle.metrics(mine)
out.append("  XS-X     来源=planets_original_20260923_004127_450（重算）  n=%d dup=%d tangle=%d"
           % (m["n"], m["dup"], m["tangle"]))
out.append("           当前成品 XS-X_三球 = n=%d dup=%d tangle=%d"
           % (untangle.metrics(angles(load(os.path.join(WORLDS, "XS-X_三球", "main.adofai"))))["n"],
              untangle.metrics(angles(load(os.path.join(WORLDS, "XS-X_三球", "main.adofai"))))["dup"],
              untangle.metrics(angles(load(os.path.join(WORLDS, "XS-X_三球", "main.adofai"))))["tangle"]))

text = "\n".join(out)
io.open(os.path.join(ROOT, ".workbuddy", "_validate_raw.txt"), "w", encoding="utf-8").write(text)
print("written; derivation_ok=%s" % ok)
