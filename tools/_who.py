# -*- coding: utf-8 -*-
"""搞清 CI-X 这条线上一共有几个版本、各自是什么球数、角度落在哪个网格上。"""
import json, os, time
from collections import Counter

L = []
def add(s=""):
    L.append(str(s))

CAND = [
    ("GAMEROOT 裸文件 CI-X", r"D:\steam\steamapps\common\A Dance of Fire and Ice\CI-X"),
    ("GAMEROOT 裸文件 CETX-X", r"D:\steam\steamapps\common\A Dance of Fire and Ice\CETX-X"),
    ("PROD Worlds\\CI-X_三球\\main.adofai", r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"),
    ("PROD Worlds\\CETX-X_三球\\main.adofai", r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球\main.adofai"),
    ("EXPORT 224106 (22:41 源快照)", r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260924_224106_753.adofai"),
    ("EXPORT 195128", r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260924_195128_003.adofai"),
    ("EXPORT 193548", r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260924_193548_000.adofai"),
]

def grid_of(vals):
    """看角度落在哪个网格：全部是 90 的倍数？60 的倍数？30 的倍数？"""
    out = []
    def allmul(k):
        return all(abs((v / k) - round(v / k)) < 1e-6 for v in vals)
    for k in (90, 60, 45, 30, 22.5):
        if allmul(k):
            out.append("%g-倍数" % k)
    if not out:
        out.append("非规则网格")
    return out

for name, p in CAND:
    add("=" * 78)
    add("## %s" % name)
    if not os.path.exists(p):
        add("   !! 不存在: %s" % p)
        continue
    add("   路径: %s" % p)
    add("   大小: %d  修改: %s" % (os.path.getsize(p), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))))
    try:
        j = json.load(open(p, encoding="utf-8-sig"))
    except Exception as e:
        add("   解析失败: %r" % (e,))
        continue
    st = j.get("settings", {})
    add("   曲名: %r" % st.get("song", "")[:60])
    add("   bpm=%s offset=%s" % (st.get("bpm"), st.get("offset")))
    ad = j.get("angleData")
    if ad is None:
        add("   angleData: 无字段（可能是 pathData 旧格式）")
        ad = []
    vals = [float(v) for v in ad if v != 999 and str(v) != "999"]
    mid = len(ad) - len(vals)
    add("   格数=%d  中旋=%d" % (len(ad), mid))
    c = Counter(round(v, 4) for v in vals)
    add("   角度分布 top12: %s" % ", ".join("%g x%d" % (k, n) for k, n in sorted(c.items(), key=lambda kv: -kv[1])[:12]))
    add("   网格判定: %s" % ", ".join(grid_of(vals)))
    # 事件
    acts = j.get("actions", [])
    kinds = Counter(a.get("eventType") for a in acts)
    add("   事件数=%d" % len(acts))
    add("   事件类型: %s" % ", ".join("%s x%d" % (k, v) for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])))
    for a in acts:
        if a.get("eventType") in ("MultiPlanet", "ScalePlanets"):
            add("     %-14s floor %-5s %s" % (a.get("eventType"), a.get("floor"), json.dumps({k: v for k, v in a.items() if k not in ("floor", "eventType")}, ensure_ascii=False)))
    # 轨道足迹（游戏模型：步长 1，方向 = 90 - angle）
    import math
    x = y = 0.0
    xs = [0.0]
    ys = [0.0]
    for v in ad:
        if v == 999 or str(v) == "999":
            continue
        d = math.radians(90.0 - float(v))
        x += math.cos(d)
        y += math.sin(d)
        xs.append(x)
        ys.append(y)
    add("   足迹 %.2f x %.2f  终点(%.2f,%.2f)" % (max(xs) - min(xs), max(ys) - min(ys), x, y))
    add("   decorations=%d" % len(j.get("decorations", [])))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_who.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
