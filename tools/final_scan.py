# -*- coding: utf-8 -*-
"""复查：所有 Worlds 关卡的 repetitions 是否还有小数 / interval 是否已按拍换算；
另外对指定关卡探测是否含 SetSpeed bpmMultiplier≈2/3（换算产物特征）。"""
import os, io, json, time

ROOT = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
lines = []
for name in sorted(os.listdir(ROOT)):
    f = os.path.join(ROOT, name, "main.adofai")
    if not os.path.isfile(f):
        continue
    with io.open(f, "r", encoding="utf-8-sig") as fh:
        d = json.load(fh)
    acts = d.get("actions", [])
    frac = [a for a in acts if a.get("eventType") == "RepeatEvents"
            and isinstance(a.get("repetitions"), float) and abs(a["repetitions"] - round(a["repetitions"])) > 1e-9]
    tw = sum(1 for a in acts if a.get("eventType") == "Twirl")
    reps = sum(1 for a in acts if a.get("eventType") == "RepeatEvents")
    mult = [a.get("bpmMultiplier") for a in acts if a.get("eventType") == "SetSpeed"]
    mult = [m for m in mult if isinstance(m, (int, float))]
    near = [m for m in mult if abs(m - 2.0 / 3.0) < 1e-6]
    baks = [x for x in os.listdir(os.path.join(ROOT, name)) if ".bak_" in x]
    lines.append("%-30s floors=%5d repeat=%4d frac=%3d twirl=%4d setSpeed=%3d(x2/3=%d) mtime=%s baks=%d"
                 % (name, len(d.get("pathData", [])), reps, len(frac), tw, len(mult), len(near),
                    time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(f))), len(baks)))

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_final_scan.txt", "w", encoding="utf-8").write("\n".join(lines))
print("done")
