# -*- coding: utf-8 -*-
"""把「不吸附」的正确角度写进 Worlds\CETX-X_三球\main.adofai（仅替换 angleData 数组，其余字节不动）。
前提已核实：源谱与成品均无 Hold 事件 → 吸附唯一影响的字段就是 angleData。"""
import os, sys, json, codecs, time, shutil, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _clock import simulate, load as _load
from _port import port

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
SRC = os.path.join(EX, "planets_original_20260924_220155_179.adofai")
PROD = os.path.join(W, "main.adofai")

OUT = []
def add(s=""): OUT.append(str(s))

src = _load(SRC)
with codecs.open(PROD, "r", encoding="utf-8-sig") as f:
    raw = f.read()
prod = json.loads(raw)

newAngles, snapped, guard = port(src, 2, 3, None)
add("移植结果：格数=%d 吸附=%d guard=%d" % (len(newAngles), snapped, guard))
add("角度值范围: min=%.2f max=%.2f" % (min(newAngles), max(newAngles)))

# 校验：替换后总时长必须 = 源谱
lv = dict(prod)
lv["angleData"] = [round(v, 2) for v in newAngles]
r_new = simulate(lv, 3, None)
r_old = simulate(prod, 3, None)
r_src = simulate(src, 2, None)
add("源谱(2球)   : 拍=%9.3f 时长=%8.3f s" % (r_src["beats"], r_src["time"]))
add("现有成品    : 拍=%9.3f 时长=%8.3f s" % (r_old["beats"], r_old["time"]))
add("替换后      : 拍=%9.3f 时长=%8.3f s" % (r_new["beats"], r_new["time"]))
ratio = r_new["beats"] / r_src["beats"]
add("倍率校验    : %.6f （应为 0.666667）" % ratio)

# 仅替换 angleData 数组，保持其余字节不动
m = re.search(r'"angleData"\s*:\s*\[', raw)
if not m:
    add("ERROR: 找不到 angleData")
else:
    start = m.end() - 1          # 指向 '['
    end = raw.index("]", start)  # 数字数组里第一个 ']' 就是闭合
    old_arr = raw[start:end + 1]
    n_old = old_arr.count(",") + 1
    new_arr = "[" + ",".join(("%g" % round(v, 2)) for v in newAngles) + "]"
    add("原数组元素数=%d 新数组元素数=%d" % (n_old, len(newAngles)))
    if n_old != len(newAngles):
        add("ERROR: 元素数不一致，放弃写入")
    else:
        ts = time.strftime("%Y%m%d_%H%M%S")
        bak = os.path.join(W, "main.adofai.bak_%s_before_2496_anglesnapfix" % ts)
        shutil.copy2(PROD, bak)
        add("已备份 -> %s" % os.path.basename(bak))
        out = raw[:start] + new_arr + raw[end + 1:]
        with codecs.open(PROD, "w", encoding="utf-8") as f:
            f.write(out)
        add("已写入 %s （%d B -> %d B）" % (PROD, len(raw.encode("utf-8")), len(out.encode("utf-8"))))

# 回读复核
back = _load(PROD)
r_back = simulate(back, 3, None)
offgrid = sum(1 for v in back["angleData"] if float(v) != 999 and abs((float(v) / 30.0) - round(float(v) / 30.0)) > 1e-6)
add("回读复核    : 拍=%9.3f 时长=%8.3f s  网格外格数=%d  事件数=%d 装饰数=%d"
    % (r_back["beats"], r_back["time"], offgrid, len(back.get("actions") or []), len(back.get("decorations") or [])))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_apply_fix.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("ok")
