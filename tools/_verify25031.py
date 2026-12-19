# v2.50.31 离线镜像验证：
# 1) 3540508961（两球般的谱，自带 7 个原生变三球段）2→3 换算后时间轴漂移应 ≈0（旧算法 +52.6s）
# 2) CI-X（纯 2 球，无 MultiPlanet）新旧算法产物应完全一致（无回归）
# 3) 对三球成品再换算应零改动（v2.49.2 守卫被新公式自然吸收）
import json, re, math

MIDSPIN = 999.0

def load(p):
    raw = open(p, encoding="utf-8-sig", errors="replace").read()
    txt = raw[raw.index("{"):]
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    return json.loads(txt, strict=False)

def parse_planets(v):
    if isinstance(v, str):
        return {"TwoPlanets":2,"ThreePlanets":3,"FourPlanets":4}.get(v, 2)
    return int(v) if v is not None else 2

class Conv:
    def __init__(self, data, from_p, to_p, new_algo=True):
        self.d = data
        self.ad = [float(a) for a in data.get("angleData", [])]
        self.actions = data.get("actions", [])
        self.from_p, self.to_p = from_p, to_p
        self.new_algo = new_algo
        self.n = len(self.ad)
        self.twirls, self.holds, self.acc, self.mp = set(), {}, {}, {}
        self.orig_mp = []
        for a in self.actions:
            t, f = a.get("eventType"), a.get("floor", -1)
            if t == "Twirl": self.twirls.add(f)
            elif t == "Hold": self.holds[f] = float(a.get("duration", 0)) * 360.0
            elif t == "MultiPlanet":
                self.mp[f] = parse_planets(a.get("planets")); self.orig_mp.append(f)
            elif t == "SetSpeed":
                self.acc[f] = str(a.get("speedType", ""))
        self.inserted, self.removed, self.native_fixes = 0, 0, 0

    def run(self):
        n = self.n
        # BuildPlanetMap
        pf = [0]*(n+1); cur = self.from_p
        for i in range(n+1):
            if i in self.mp and self.mp[i] >= 2: cur = self.mp[i]
            pf[i] = cur
        pt = [pf[i] for i in range(n+1)]
        for i in range(1, n+1): pt[i] = self.to_p   # 整谱转换
        self.pf, self.pt = pf, pt
        # ScaleEventMultipliers（angleOffset 等，这里只关心影响时间轴的 duration 类；bpmMultiplier 不在表内）
        keys = ["beatsAhead","beatsBehind","beatsPerMinute","duration","holdMidSoundDelay","angleOffset"]
        for a in self.actions:
            f = a.get("floor", -1)
            if f < 0 or f > n: continue
            rate = pf[f]/pt[f] if pf[f] != pt[f] else 1.0
            if abs(rate-1) < 1e-9: continue
            for k in keys:
                if k in a and isinstance(a[k], (int, float)):
                    a[k] = a[k] * rate
        # ConvertAngles
        ad = self.ad; self.src_ad = ad[:]
        clockwise = True; old_angle = MIDSPIN; old_planets = self.from_p
        new_inserts = []   # (floor, type, data)
        for i in range(n):
            if i in self.twirls: clockwise = not clockwise
            ang = ad[i]
            if ang == MIDSPIN: continue
            if i > 0:
                self.compute(i, ang, clockwise, old_angle, old_planets, new_inserts)
            old_angle = ang
            old_planets = pt[i]
        # CleanupEvents
        keep = []
        for a in self.actions:
            t, f = a.get("eventType"), a.get("floor", -1)
            if t == "MultiPlanet" and f in self.orig_mp:
                if 0 <= f <= n and pf[f] != pt[f]:
                    self.removed += 1; continue
            if t == "SetSpeed" and "Multiplier" in str(a.get("speedType","")):
                if 0 <= f <= n and abs(float(a.get("bpmMultiplier",1)) - 1.0) < 1e-9:
                    self.removed += 1; continue
            keep.append(a)
        self.actions = keep
        self.d["actions"] = keep + [
            {"floor": f, "eventType": t, **dat} for (f, t, dat) in new_inserts]
        self.d["angleData"] = self.ad      # 换算后的角度必须写回（此前漏了，模拟读到的是源角度）
        self.inserted = len(new_inserts)
        return self.d

    def compute(self, index, angle, clockwise, old_angle, old_planets, inserts):
        ad = self.ad; pf, pt, n = self.pf, self.pt, self.n
        midspin = ad[index-1] == MIDSPIN
        base_angle = old_angle if midspin else old_angle + 180.0
        degree = math.fmod(round((base_angle - angle) if clockwise else (angle - base_angle), 2), 360.0)
        if degree < 0: degree += 360.0
        if degree == 0.0: degree = 360.0
        f_, t_ = pf[index], pt[index]
        if f_ != t_:
            fd = (f_-2)*180.0/f_; td = (t_-2)*180.0/t_; rate = f_/t_
            degree = degree*rate if midspin else (degree-fd)*rate+td
            if index in self.holds:
                hd = degree + (self.holds[index] + (360.0 if degree <= fd else 0.0))*rate
                degree = math.fmod(hd, 360.0)
                if degree < 0: degree += 360.0
                dur = math.floor(hd - (360.0 if degree <= td else 0.0))
                for a in self.actions:
                    if a.get("eventType")=="Hold" and a.get("floor")==index:
                        a["duration"] = int(dur)
        # —— v2.50.31 统一速度衔接 ——
        mp_ = midspin and index >= 2
        prev_to = pt[index-2] if mp_ else pt[index-1]
        prev_from = pf[index-2] if mp_ else pf[index-1]
        c_now = 1.0 if pf[index] == t_ else pf[index]/t_
        c_prev = 1.0 if prev_from == prev_to else prev_from/prev_to
        if self.new_algo:
            rate = c_now/c_prev
        else:
            rate = prev_to/t_      # 旧算法口径
        if self.new_algo:
            rate = c_now/c_prev
            product_switch = (t_ != old_planets) and (pf[index] != t_)
            speed_change = abs(rate-1.0) > 1e-9
            run_block = product_switch or speed_change
        else:
            # 忠实复刻旧 C#：整个块只在「成品换球」时执行，rate = previousTo/to
            rate = prev_to/t_
            product_switch = (t_ != old_planets) and (pf[index] != t_)
            speed_change = True
            run_block = product_switch
        if run_block:
            if speed_change and index in self.acc and "Multiplier" in self.acc[index]:
                for a in self.actions:
                    if a.get("eventType")=="SetSpeed" and a.get("floor")==index \
                       and "Multiplier" in str(a.get("speedType","")):
                        a["bpmMultiplier"] = float(a.get("bpmMultiplier",1.0)) * rate
            elif speed_change and index not in self.acc:
                inserts.append((index, "SetSpeed", {"speedType":"Multiplier","bpmMultiplier":rate,"beatsPerMinute":100}))
                self.acc[index] = "Multiplier"
            if product_switch:
                inserts.append((index, "MultiPlanet", {"planets": t_}))
            if speed_change and prev_from != pf[index]:
                self.native_fixes += 1
        last = (ad[index-2] if (midspin and index >= 2) else ad[index-1]) + 180.0
        new_angle = math.fmod(round((last - degree) if clockwise else (degree + last), 2), 360.0)
        if new_angle < 0: new_angle += 360.0
        ad[index] = round(new_angle, 2)

def timeline(d):
    ad = [float(a) for a in d.get("angleData", [])]
    mp, sp = {}, {}
    for e in d.get("actions", []):
        t, f = e.get("eventType"), e.get("floor", -1)
        if t == "MultiPlanet": mp[f] = parse_planets(e.get("planets"))
        elif t == "SetSpeed":
            sp[f] = ("B", float(e.get("beatsPerMinute",100))) if "Multiplier" not in str(e.get("speedType","")) \
                    else ("M", float(e.get("bpmMultiplier",1)))
    bpm = float(d.get("bpm", 100)); planets = 2; t_sec = 0.0; marks = {}
    for i in range(1, len(ad)):
        if i in mp: planets = mp[i]
        if i in sp:
            k, v = sp[i]; bpm = v if k=="B" else bpm*v
        a = ad[i]
        if a == MIDSPIN: swept = 0.0
        else:
            inv = 0.0 if planets == 2 else (planets-2)*180.0/planets
            prev = ad[i-1]
            degree = math.fmod((180.0 + prev - a) if prev != MIDSPIN else (-a), 360.0)
            if degree < 0: degree += 360.0
            swept = math.fmod(degree - inv, 360.0)
            if swept < 0: swept += 360.0
            if swept < 1e-6 or swept > 360-1e-6: swept = 360.0
        t_sec += (swept/180.0)*60.0/bpm
        marks[i] = t_sec
    return t_sec, marks

SRC = r"D:\steam\steamapps\workshop\content\977950\3540508961\main.adofai"
CIX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\CI-X"

print("=" * 72)
print("【1】3540508961  2→3 新算法")
d = load(SRC)
c = Conv(d, 2, 3, new_algo=True); out_new = c.run()
print("  原生换球衔接:", c.native_fixes, "处   插入:", c.inserted, " 清理:", c.removed)
ts, ms = timeline(load(SRC)); to, mo = timeline(out_new)
print("  源谱总时长 %.2fs   新算法成品 %.2fs" % (ts, to))
worst = max(abs(mo[i]-ms[i]) for i in ms)
print("  全谱最大漂移: %.2fs   (旧算法成品实测 +52.57s)" % worst)
for f in [372, 483, 680, 719, 1046, 1208, 1456]:
    print("    格 %5d: 源 %8.2fs  新成品 %8.2fs  差 %+6.2fs" % (f, ms[f], mo[f], mo[f]-ms[f]))

# —— 调试：逐段时长 & 各换球点后首格的有效 BPM ——
def bpm_at(d, floors):
    ad = [float(a) for a in d.get("angleData", [])]
    mp, sp = {}, {}
    for e in d.get("actions", []):
        t, f = e.get("eventType"), e.get("floor", -1)
        if t == "MultiPlanet": mp[f] = parse_planets(e.get("planets"))
        elif t == "SetSpeed":
            sp[f] = ("B", float(e.get("beatsPerMinute",100))) if "Multiplier" not in str(e.get("speedType","")) \
                    else ("M", float(e.get("bpmMultiplier",1)))
    bpm = float(d.get("bpm", 100)); planets = 2; out = {}
    for i in range(1, len(ad)):
        if i in mp: planets = mp[i]
        if i in sp:
            k, v = sp[i]; bpm = v if k=="B" else bpm*v
        if i in floors: out[i] = (round(bpm,2), planets)
    return out

floors = [1, 372, 483, 680, 719, 1046, 1208, 1237, 1256, 1280, 1302, 1325, 1347, 1432, 1456]
bs = bpm_at(load(SRC), floors)
bn = bpm_at(out_new, floors)
print("  换球点 (源: BPM/球数) vs (新成品): ")
for f in floors:
    print("    格 %5d: 源 %s   成品 %s" % (f, bs.get(f), bn.get(f)))
sw = [372, 483, 680, 719, 1046, 1208, 1237, 1256, 1280, 1302, 1325, 1347, 1432, 1456]
print("  逐段时长（源 → 新成品，比值应=1）：")
bounds = [1] + sw + [len(load(SRC)["angleData"])]
for a, b in zip(bounds, bounds[1:]):
    if b <= a: continue
    ds = ms.get(b, ts) - ms.get(a, 0) if b in ms else ts - ms[a]
    dn = mo.get(b, to) - mo.get(a, 0) if b in mo else to - mo[a]
    print("    段 %5d~%5d: 源 %8.2fs  成品 %8.2fs  比 %.3f" % (a, b, ds, dn, dn/ds if ds else 0))

print("=" * 72)
print("【2】CI-X（纯 2 球）新旧算法对拍")
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
cix_path = GAME + r"\CI-X"
d0 = load(cix_path)
out_old = Conv(json.loads(json.dumps(d0)), 2, 3, new_algo=False).run()
out_new2 = Conv(json.loads(json.dumps(d0)), 2, 3, new_algo=True).run()
same_angles = out_old["angleData"] == out_new2["angleData"]
def evkey(d): return sorted((e.get("floor"), e.get("eventType"), json.dumps({k:v for k,v in e.items() if k not in ("floor","eventType")}, sort_keys=True)) for e in d["actions"])
same_actions = evkey(out_old) == evkey(out_new2)
print("  angleData 一致:", same_angles, "  actions 一致:", same_actions)

print("=" * 72)
print("【3】对三球成品再换算（应零改动）")
d3 = load(r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai")
before = json.dumps(d3["angleData"]), evkey(d3)
c3 = Conv(d3, 2, 3, new_algo=True); out3 = c3.run()
after = json.dumps(out3["angleData"]), evkey(out3)
print("  angleData 不变:", before[0] == after[0], "  actions 不变:", before[1] == after[1])
