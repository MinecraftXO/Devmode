# -*- coding: utf-8 -*-
"""忠实重放（含 invAngle 与 turnaround），对比 源谱(2球) 与 成品(3球) 的真实时长。
直接复用 _clock.py 的 simulate()。"""
import json, os, math
from collections import Counter
import importlib.util

spec = importlib.util.spec_from_file_location("clock", r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_clock.py")
clock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clock)
simulate = clock.simulate
load = clock.load

EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"

OUT = []
def add(s=""):
    OUT.append(str(s))

pairs = [
    ("CI-X", os.path.join(EX, "planets_original_20260924_224106_753.adofai"), 2,
     os.path.join(W, "CI-X_三球", "main.adofai"), 3),
    ("CETX-X", os.path.join(EX, "planets_original_20260924_223948_145.adofai"), 2,
     os.path.join(W, "CETX-X_三球", "main.adofai"), 3),
]

for name, sp, spn, pp, ppn in pairs:
    add("=" * 78)
    add("### %s" % name)
    add("-" * 78)
    for tag, path, planets in ((("源谱(%d球)" % spn), sp, spn), (("成品(%d球)" % ppn), pp, ppn)):
        if not os.path.exists(path):
            add("  %-14s NOT FOUND %s" % (tag, path)); continue
        L = load(path)
        r = simulate(L, planets, None)
        add("  %-14s 格=%-5d 拍=%9.3f  时长=%8.3f s  turnaround=%4d" %
            (tag, r["n"], r["beats"], r["time"], r["turnarounds"]))
        add("       swept(度) 分布 top8: " + ", ".join("%g°x%d" % (k, n) for k, n in
            sorted(r["hist"].items(), key=lambda kv: -kv[1])[:8]))
        # 关键事件
        mp = [(e.get("floor"), e.get("planets")) for e in (L.get("actions") or []) if e.get("eventType") == "MultiPlanet"]
        ss = [(e.get("floor"), e.get("speedType"), e.get("bpmMultiplier"), e.get("beatsPerMinute"))
              for e in (L.get("actions") or []) if e.get("eventType") == "SetSpeed"]
        add("       MultiPlanet: %s" % mp)
        add("       SetSpeed   : %s" % ss)
        add("       settings bpm=%s offset=%s" % (L["settings"].get("bpm"), L["settings"].get("offset")))

add("")
add("### 判据")
add("  同一首歌 → 源谱时长与成品时长应当相等（成品靠 floor1 的 bpmMultiplier=2/3 补偿）。")
add("  偏差 = 成品 - 源谱。")

with open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_clock2.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(OUT))
print("ok")
