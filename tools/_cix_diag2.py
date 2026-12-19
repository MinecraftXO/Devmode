# -*- coding: utf-8 -*-
"""CI-X: 源谱 / 成品 / exports 留档 三方对账 + 装饰逐字段 diff + 贴图尺寸。只读。"""
import json, os, re, glob, math, time, struct, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXPORTS = os.path.join(GAME, r"Mods\devmode\exports")
EXTRA = r"C:\Users\miden\Downloads\CI-TX_REINCARNATION\CI-TX_REINCARNATION"
PROD = os.path.join(WORLDS, "CI-X_三球")
PROD_MAIN = os.path.join(PROD, "main.adofai")

def head(t):
    print("\n" + "=" * 74); print(t); print("=" * 74)

def ts(p):
    return time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))

def load(p):
    try:
        return json.loads(open(p, "rb").read().decode("utf-8-sig", "replace"))
    except Exception as e:
        print("   JSON ERR", p, e); return None

def footprint(angles):
    x = y = 0.0; xs = [0.0]; ys = [0.0]
    for a in angles:
        r = math.radians(float(a)); x += math.sin(r); y += math.cos(r); xs.append(x); ys.append(y)
    return (max(xs) - min(xs)), (max(ys) - min(ys))

def summarise(tag, d):
    if not d: return
    ang = d.get("angleData") or []
    ev = collections.Counter(a.get("eventType") for a in d.get("actions", []))
    decos = d.get("decorations", [])
    vis = collections.Counter(("缺省" if "visible" not in x else x["visible"]) for x in decos)
    w, h = footprint(ang) if ang else (0, 0)
    print(f"\n[{tag}] actions={len(d.get('actions',[]))} decorations={len(decos)} angleData={len(ang)}")
    print(f"  足迹 {w:.2f} x {h:.2f} 格    visible分布 {dict(vis)}")
    print("  事件:", dict(ev))
    mp = [a for a in d.get("actions", []) if a.get("eventType") == "MultiPlanet"]
    print("  MultiPlanet:", [(a.get("floor"), a.get("planets")) for a in mp][:6], " 共", len(mp))
    ss = [a for a in d.get("actions", []) if a.get("eventType") == "SetSpeed"][:4]
    print("  SetSpeed 前4:", [(a.get("floor"), a.get("speedType"), a.get("bpmMultiplier"), a.get("beatsPerMinute")) for a in ss])

# ---------- 0) 找 Player.log ----------
head("0) 找 Player.log")
cands = glob.glob(r"C:\Users\miden\AppData\LocalLow\*\*\Player.log") + glob.glob(r"C:\Users\miden\AppData\LocalLow\*\Player.log")
cands += glob.glob(os.path.join(GAME, "*.log")) + glob.glob(os.path.join(GAME, "**", "Player.log"))
for c in cands:
    print("  ", c, os.path.getsize(c) if os.path.isfile(c) else "?", ts(c) if os.path.exists(c) else "")

# ---------- 1) 源谱 / 成品 ----------
head("1) 源谱（根目录裸文件 CI-X）")
SRC = os.path.join(GAME, "CI-X")
print("  路径", SRC, os.path.getsize(SRC), "B  mtime", ts(SRC))
dsrc = load(SRC); summarise("根目录 CI-X", dsrc)

head("2) 成品 Worlds\\CI-X_三球\\main.adofai")
print("  ", PROD_MAIN, os.path.getsize(PROD_MAIN), "B  mtime", ts(PROD_MAIN))
dprod = load(PROD_MAIN); summarise("成品", dprod)

# ---------- 3) exports 成对留档 ----------
head("3) exports 里的 planets_* 留档（近 20，含球数与足迹）")
fs = sorted(glob.glob(os.path.join(EXPORTS, "planets_*.adofai")), key=os.path.getmtime)[-20:]
for f in fs:
    d = load(f)
    if not d: continue
    ang = d.get("angleData") or []
    mp = [a for a in d.get("actions", []) if a.get("eventType") == "MultiPlanet"]
    w, h = footprint(ang) if ang else (0, 0)
    print(f"  {os.path.basename(f)}  {os.path.getsize(f)}B  {ts(f)}  ang={len(ang)} 足迹={w:.1f}x{h:.1f} MP={[(a.get('floor'),a.get('planets')) for a in mp][:3]} deco={len(d.get('decorations',[]))}")

# ---------- 4) 装饰逐字段 diff：源 vs 成品 ----------
head("4) 装饰逐字段 diff（根目录 CI-X  vs  成品）")
if dsrc and dprod:
    a = dsrc.get("decorations", []); b = dprod.get("decorations", [])
    print("  数量", len(a), len(b))
    n = min(len(a), len(b)); diffkeys = collections.Counter()
    for i in range(n):
        ka, kb = set(a[i]), set(b[i])
        if ka != kb:
            diffkeys["KEYSET@%d" % i] += 1
            print(f"   [{i}] key 差异 src-only={ka-kb} prod-only={kb-ka}")
        for k in ka & kb:
            if a[i][k] != b[i][k]:
                diffkeys[k] += 1
                if diffkeys[k] <= 3:
                    print(f"   [{i}] {k}: src={a[i][k]!r} -> prod={b[i][k]!r}")
    print("  差异字段统计:", dict(diffkeys))

# ---------- 5) 贴图尺寸 ----------
head("5) 引用的 50 张图的尺寸（成品夹 / 素材夹 / 游戏无）")
def png_dim(p):
    try:
        with open(p, "rb") as f:
            b = f.read(33)
        if b[:8] != b"\x89PNG\r\n\x1a\n": return None
        w, h = struct.unpack(">II", b[16:24])
        return w, h
    except Exception:
        return None

imgs = sorted({d.get("decorationImage") for d in (dprod or {}).get("decorations", []) if d.get("decorationImage")})
bad = []
for name in imgs:
    pp = os.path.join(PROD, name); pe = os.path.join(EXTRA, name)
    dp = png_dim(pp) if os.path.exists(pp) else None
    de = png_dim(pe) if os.path.exists(pe) else None
    sp = os.path.getsize(pp) if os.path.exists(pp) else -1
    se = os.path.getsize(pe) if os.path.exists(pe) else -1
    flag = "" if (dp and de and dp == de and sp == se) else "  <<< 不一致"
    if flag: bad.append((name, dp, de, sp, se))
    if flag or (dp and (dp[0] < 8 or dp[1] < 8)):
        print(f"   {name:34} prod={dp} {sp}B   extra={de} {se}B{flag}")
print("  有差异/超小图数量:", len(bad))

# ---------- 6) 面积最大 / scale 最夸张的装饰 ----------
head("6) scale 最夸张的 12 个装饰（看谁可能变成巨型白块）")
if dprod:
    rows = []
    for i, dec in enumerate(dprod.get("decorations", [])):
        sc = dec.get("scale") or [100, 100]
        try:
            s = abs(float(sc[0])) * abs(float(sc[1]))
        except Exception:
            s = 0
        rows.append((s, i, dec))
    for s, i, dec in sorted(rows, reverse=True)[:12]:
        img = dec.get("decorationImage")
        d = png_dim(os.path.join(PROD, img)) if img else None
        tiles = (s * (d[0] * d[1]) / 1e8) if d else None
        print(f"   [{i}] scale={dec.get('scale')} img={img} dim={d} 面积≈{tiles and round(tiles,1)}格² floor={dec.get('floor')} vis={dec.get('visible','缺省')}")

# ---------- 7) 成品夹里所有非图文件 ----------
head("7) 成品夹非 .png 文件")
for f in sorted(os.listdir(PROD)):
    if not f.lower().endswith(".png"):
        p = os.path.join(PROD, f)
        print(f"   {f}  {os.path.getsize(p) if os.path.isfile(p) else '<dir>'}  {ts(p)}")
