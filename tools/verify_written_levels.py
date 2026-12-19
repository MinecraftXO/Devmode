# -*- coding: utf-8 -*-
"""写回后的确定性校验（每张关卡逐项过）：
  1. JSON 可解析、angleData 长度与备份一致
  2. 除 angleData 外**其余全部键值必须与备份逐字一致**（证明确实只换了角度数组）
  3. 角度必须落在 3 球网格（180/3 = 60°？→ 实际合法步长 = 90/球数 = 30°）上，或为 midspin 999
  4. dup（完全重合）/ tangle（近距缠绕）统计
用法：python tools/verify_written_levels.py
"""
import glob
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import untangle  # noqa: E402

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
NAMES = ["CE-X_三球", "CETX-X_三球", "CE-TX Dramatic Entrance!_三球", "CI-X_三球", "XS-X_三球"]


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def newest_bak(d):
    b = sorted(glob.glob(os.path.join(d, "main.adofai.bak_*")))
    return b[-1] if b else None


lines = []
for n in NAMES:
    d = os.path.join(WORLDS, n)
    cur_p = os.path.join(d, "main.adofai")
    cur = load(cur_p)
    a = [float(v) for v in cur["angleData"]]
    m = untangle.metrics(a)
    step = 30.0
    off = sorted({round(abs(v / step - round(v / step)) % 1.0, 6) for v in a if v != 999.0})
    bad = [v for v in a if v != 999.0 and abs(v / step - round(v / step)) > 1e-6]
    lines.append("%s" % n)
    lines.append("  格数=%d  dup=%d  tangle=%d  外接=%dx%d  density=%.2f%%"
                 % (m["n"], m["dup"], m["tangle"], round(m["w"]), round(m["h"]), m["density"]))
    lines.append("  3 球网格(30°步长)：网格外格数=%d %s" % (len(bad), ("" if not bad else "示例 %s" % bad[:5])))
    bak = newest_bak(d)
    if bak:
        old = load(bak)
        same_len = len(old["angleData"]) == len(cur["angleData"])
        diff_keys = [k for k in set(old) | set(cur)
                     if k != "angleData" and json.dumps(old.get(k), sort_keys=True, ensure_ascii=False)
                     != json.dumps(cur.get(k), sort_keys=True, ensure_ascii=False)]
        chg = sum(1 for x, y in zip(old["angleData"], cur["angleData"]) if abs(float(x) - float(y)) > 1e-6)
        lines.append("  备份=%s" % os.path.basename(bak))
        lines.append("  长度一致=%s；除 angleData 外有差异的顶层键=%s；角度改动格数=%d"
                     % (same_len, (diff_keys if diff_keys else "无"), chg))
    else:
        lines.append("  （无可比备份）")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_written_verify.txt", "w", encoding="utf-8").write("\n".join(lines))
print("done")
