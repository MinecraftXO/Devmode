# -*- coding: utf-8 -*-
"""普查 Worlds 下所有三球关卡：统计带小数 repetitions 的 RepeatEvents 数量、
Twirl 数量、格数，用于判断哪些成品仍是旧 dll 换算的遗留产物。"""
import os, json, io, sys

ROOT = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
out = []
for name in sorted(os.listdir(ROOT)):
    d = os.path.join(ROOT, name)
    if not os.path.isdir(d):
        continue
    f = os.path.join(d, "main.adofai")
    if not os.path.isfile(f):
        continue
    size = os.path.getsize(f)
    try:
        data = json.load(io.open(f, "r", encoding="utf-8-sig"))
    except Exception as e:
        out.append("%-34s  READ-ERR %s" % (name, e))
        continue
    actions = data.get("actions", [])
    frac_reps = 0
    tot_reps = 0
    twirl = 0
    for a in actions:
        ev = a.get("eventType", "")
        if ev == "RepeatEvents":
            tot_reps += 1
            v = a.get("repetitions", None)
            if isinstance(v, float) and abs(v - round(v)) > 1e-9:
                frac_reps += 1
            if isinstance(v, int):
                pass
        if ev == "Twirl":
            twirl += 1
    out.append("%-34s floors=%5d  repeatBlocks=%4d  fracReps=%4d  twirl=%4d  mtime=%s"
               % (name, len(data.get("pathData", "")), tot_reps, frac_reps, twirl,
                  __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(f)))))

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_worlds_status.txt", "w", encoding="utf-8").write("\n".join(out))
print("done", len(out))
