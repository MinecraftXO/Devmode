# v2.50.20 后取证：源谱(2球) vs 成品(3球) 逐格绝对时刻对比（游戏权威口径）
# 换算保墙钟、倍频保拍重铺也保墙钟 ⇒ 两条曲线必须重合；漂移起点 = bug 所在
import json, math, sys

def load(p):
    return json.loads(open(p, encoding='utf-8-sig').read(), strict=False)

SRC = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports\planets_original_20260925_230724_303.adofai"
DST = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai"

def mod360(v): return (v % 360.0 + 360.0) % 360.0

def analyze(d):
    ang = [float(x) for x in d['angleData']]
    n = len(ang)
    acts = d.get('actions', [])
    base_bpm = float(d.get('settings', {}).get('bpm', 120))
    twirls = set(a.get('floor', -1) for a in acts if a.get('eventType') == 'Twirl')
    mp = {}
    for a in acts:
        if a.get('eventType') == 'MultiPlanet':
            p = a.get('planets')
            if isinstance(p, str):
                p = {'TwoPlanets':2,'ThreePlanets':3,'FourPlanets':4}.get(p, 3)
            mp[a.get('floor', -1)] = int(p)
    speeds = []   # (floor, ao, isMult, value)
    pauses = {}   # floor -> total extra beats
    for a in acts:
        et = a.get('eventType')
        f = a.get('floor', -1)
        if et == 'SetSpeed' and 0 <= f < n:
            st = str(a.get('speedType', ''))
            if 'multiplier' in st.lower() or 'Multiplier' in st:
                speeds.append((f, float(a.get('angleOffset', 0)), True, float(a.get('bpmMultiplier', 1))))
            else:
                speeds.append((f, float(a.get('angleOffset', 0)), False, float(a.get('beatsPerMinute', 120))))
        elif et == 'Pause' and 0 <= f < n:
            pauses[f] = pauses.get(f, 0.0) + float(a.get('duration', 0))
    speeds.sort(key=lambda t: (t[0], t[1]))

    # 拍数（游戏口径）
    entry = [0.0]*n; ex = [0.0]*n
    entry[0] = 270.0
    ex[0] = entry[0] if ang[0] >= 998.5 else mod360(90.0 - ang[0])
    for i in range(1, n):
        entry[i] = mod360(ex[i-1] + 180.0)
        ex[i] = entry[i] if ang[i] >= 998.5 else mod360(90.0 - ang[i])
    planets = [2]*n; cur = 2
    for f in range(n):
        if f in mp: cur = mp[f]
        planets[f] = cur
    beats = [0.0]*n
    ccw = False
    for i in range(n):
        if i in twirls: ccw = not ccw
        if ang[i] >= 998.5: continue
        if i == 0:
            num3 = 0.0
        else:
            inv = 180.0*(planets[i]-2)/planets[i]
            num3 = 0.0 if ang[i-1] >= 998.5 else inv*(-1.0 if ccw else 1.0)
        raw = (entry[i] + num3 - ex[i]) if ccw else (ex[i] - entry[i] - num3)
        s = mod360(raw)
        beats[i] = 2.0 if (s < 1e-6 or s > 360-1e-6) else s/180.0

    # 时间轴
    times = [0.0]*(n+1)
    bpm = base_bpm
    si = 0
    for f in range(n):
        while si < len(speeds) and speeds[si][0] == f:
            _, _, isM, v = speeds[si]
            bpm = bpm * v if isM else v
            si += 1
        extra = pauses.get(f, 0.0)
        times[f+1] = times[f] + (beats[f] + extra) * 60.0 / bpm
    return n, times, beats

a = load(SRC); b = load(DST)
n1, t1, b1 = analyze(a)
n2, t2, b2 = analyze(b)
print("源谱格数", n1, " 成品格数", n2, "  bpm src", a['settings'].get('bpm'), "dst", b['settings'].get('bpm'))
n = min(n1, n2) + 1
diffs = [(abs(t2[i]-t1[i]), i, t2[i]-t1[i]) for i in range(n)]
diffs.sort(reverse=True)
print("最差10个 (i, 漂移s):", [(i, round(dd,3)) for dd, i, _ in diffs[:10]])
print("总漂移(末格):", round(t2[n1]-t1[n1], 3), "s" if n1 == n2 else "")
# 漂移起点：第一个 >0.05s 的格
first = next((i for i in range(n) if abs(t2[i]-t1[i]) > 0.05), None)
print("漂移起点 floor:", first)
if first:
    for i in range(max(0, first-3), min(n, first+6)):
        print(f"  i={i} src={t1[i]:.3f} dst={t2[i]:.3f} d={t2[i]-t1[i]:+.3f}")
