# 模拟「源谱 vs 换算成品」的时间轴，验证原生变三球段是否失配
# 瓷砖时长(拍) = swept/180；swept = mod(degree - invAngle, 360)，退化整圈=360，中旋=0
# invAngle: 2球=0, 3球=60
import json, re, sys

def load(p):
    raw = open(p, encoding="utf-8-sig", errors="replace").read()
    txt = raw[raw.index("{"):]
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    return json.loads(txt, strict=False)

def timeline(p):
    d = load(p)
    ad = d.get("angleData") or []
    evs = d.get("actions", [])
    # 每格事件：SetSpeed / MultiPlanet（同格按 angleOffset 排序近似为按类型：先 MultiPlanet 后 SetSpeed? 
    # 游戏按 angleOffset 排序；这里简化：同格时 MultiPlanet 先生效再 SetSpeed（作者习惯如此写）
    mp, sp = {}, {}
    for e in evs:
        t = e.get("eventType"); f = e.get("floor", 0)
        if t == "MultiPlanet":
            pl = e.get("planets")
            if isinstance(pl, str):
                pl = {"TwoPlanets":2,"ThreePlanets":3}.get(pl, 2)
            mp[f] = pl
        elif t == "SetSpeed":
            st = e.get("speedType", "")
            if "Multiplier" in str(st):
                sp[f] = ("M", float(e.get("bpmMultiplier", 1)))
            else:
                sp[f] = ("B", float(e.get("beatsPerMinute", 100)))
    base_bpm = float(d.get("bpm", 100))
    planets = 2
    bpm = base_bpm
    n = len(ad)
    t_sec = 0.0
    marks = {}
    for i in range(1, n):
        if i in mp: planets = mp[i]
        if i in sp:
            kind, v = sp[i]
            bpm = v if kind == "B" else bpm * v
        a = ad[i]
        if a == 999:
            swept = 0.0
        else:
            inv = 0.0 if planets == 2 else (planets - 2) * 180.0 / planets
            prev = ad[i-1]
            degree = (180.0 + prev - a) % 360.0 if prev != 999 else (0.0 - a) % 360.0
            swept = (degree - inv) % 360.0
            if swept < 1e-6 or swept > 360 - 1e-6:
                swept = 360.0
        t_sec += (swept / 180.0) * 60.0 / bpm
        marks.setdefault(i, t_sec)
    return t_sec, marks, n

src = r"D:\steam\steamapps\workshop\content\977950\3540508961\main.adofai"
out = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3540508961_三球\main.adofai"

ts, ms, n = timeline(src)
to, mo, no = timeline(out)
print("源谱格数", n, " 总时长 %.2fs" % ts)
print("成品格数", no, " 总时长 %.2fs" % to)
print()
print("关键换球点（源谱格号 → 源谱时刻 vs 成品时刻, 差值）：")
for f in [372, 483, 680, 719, 1046, 1208, 1237, 1256, 1280, 1302, 1325, 1347, 1432, 1456]:
    if f in ms and f in mo:
        print("  格 %5d: 源 %8.2fs  成品 %8.2fs  差 %+7.2fs" % (f, ms[f], mo[f], mo[f] - ms[f]))
print()
print("中段抽查：")
for f in [100, 300, 500, 600, 900, 1100, 1400]:
    if f in ms and f in mo:
        print("  格 %5d: 源 %8.2fs  成品 %8.2fs  差 %+7.2fs" % (f, ms[f], mo[f], mo[f] - ms[f]))
