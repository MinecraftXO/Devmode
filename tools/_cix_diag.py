# -*- coding: utf-8 -*-
"""CI-X 三球成品 vs 两球源谱：装饰/图片/事件实地对账。只读。"""
import json, os, re, glob, math, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
LOG = os.path.join(os.path.expanduser("~"), r"AppData\LocalLow\fizzd\A Dance of Fire and Ice\Player.log")
SETTINGS = os.path.join(GAME, r"Mods\devmode\Settings.xml")

def head(t):
    print("\n" + "=" * 72); print(t); print("=" * 72)

def load_json(p):
    raw = open(p, "rb").read()
    for mode in ("utf-8-sig", "utf-8"):
        try:
            return json.loads(raw.decode(mode, "replace")), raw
        except Exception:
            pass
    return None, raw

def footprint(angles):
    x = y = 0.0; xs = [0.0]; ys = [0.0]
    for a in angles:
        r = math.radians(float(a))
        x += math.sin(r); y += math.cos(r)
        xs.append(x); ys.append(y)
    return (max(xs) - min(xs)), (max(ys) - min(ys))

# ---------- 1) Player.log ----------
head("1) Player.log 关键行（最后 45 条命中）")
try:
    lines = open(LOG, encoding="utf-8", errors="replace").read().splitlines()
    print("总行数", len(lines), " 文件时间", __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(LOG))))
    pats = ("Version", "三球", "图片", "装饰", "运镜", "隐藏", "换算", "失败", "错误", "Exception", "loadCustom", "打开")
    hits = [(i + 1, l.strip()) for i, l in enumerate(lines) if any(p in l for p in pats)]
    for i, l in hits[-45:]:
        print(f"  {i}: {l[:190]}")
except Exception as e:
    print("  ERR", e)

# ---------- 2) Settings.xml ----------
head("2) Settings.xml 关键项")
try:
    s = open(SETTINGS, encoding="utf-8", errors="replace").read()
    for k in ("ExtraAssetFolder", "EnableHideLargeFaintDecos", "DecoHideMinAreaTiles", "DecoHideMaxOpacity",
              "EnableCameraTrackMoveFollow", "CameraRespectAuthor", "EnableCameraKeepInView",
              "CameraFollowPreserveOriginal", "PlanetConvertSnapToLattice", "CameraAuditMargin"):
        m = re.search(r"<%s>(.*?)</%s>" % (k, k), s, re.S)
        print(f"  {k:32} = {m.group(1).strip() if m else '(缺)'}")
except Exception as e:
    print("  ERR", e)

# ---------- 3) 源谱（裸文件） ----------
head("3) CI-X 源谱（游戏根目录裸文件）")
src = os.path.join(GAME, "CI-X")
if os.path.exists(src):
    d, raw = load_json(src)
    print("  文件", src, os.path.getsize(src), "B  mtime",
          __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(src))))
    if d:
        print("  顶层 keys:", list(d.keys()))
        print("  actions:", len(d.get("actions", [])), " decorations:", len(d.get("decorations", [])),
              " angleData:", len(d.get("angleData", [])) or ("pathData" if "pathData" in d else "?"))
        decos = d.get("decorations", [])
        vis = collections.Counter()
        for dec in decos:
            vis[dec.get("visible", "缺省")] += 1
        print("  源谱 decorations visible 分布:", dict(vis))
        ev = collections.Counter(a.get("eventType") for a in d.get("actions", []))
        for k, v in ev.most_common(12):
            print(f"     {k}: {v}")
        imgs = collections.Counter(dec.get("decorationImage") for dec in decos)
        print("  源谱 decorationImage 种类:", len(imgs), " 例:", list(imgs)[:6])
else:
    print("  !! 不存在")

# ---------- 4) 成品 ----------
head("4) Worlds\\CI-X_三球 成品")
prod_dir = os.path.join(WORLDS, "CI-X_三球")
print("  目录存在:", os.path.isdir(prod_dir))
if os.path.isdir(prod_dir):
    print("  目录 mtime", __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(prod_dir))))
    files = sorted(os.listdir(prod_dir))
    ext = collections.Counter(os.path.splitext(f)[1].lower() for f in files)
    print("  文件数", len(files), " 扩展名分布:", dict(ext))
    for f in files[:25]:
        p = os.path.join(prod_dir, f)
        print(f"     {f}  {os.path.getsize(p) if os.path.isfile(p) else '<dir>'}")
    main = os.path.join(prod_dir, "main.adofai")
    if os.path.exists(main):
        d, raw = load_json(main)
        print("  main.adofai", os.path.getsize(main), "B  mtime",
              __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(main))))
        if d:
            print("  顶层 keys:", list(d.keys()))
            print("  actions:", len(d.get("actions", [])), " decorations:", len(d.get("decorations", [])),
                  " angleData:", len(d.get("angleData", [])))
            ev = collections.Counter(a.get("eventType") for a in d.get("actions", []))
            for k, v in ev.most_common(14):
                print(f"     {k}: {v}")
            decos = d.get("decorations", [])
            vis = collections.Counter(dec.get("visible", "缺省") for dec in decos)
            print("  成品 decorations visible 分布:", dict(vis))
            if d.get("angleData"):
                w, h = footprint(d["angleData"])
                print(f"  成品足迹: {w:.2f} x {h:.2f} 格")
            imgs = collections.Counter(dec.get("decorationImage") for dec in decos)
            print("  成品 decorationImage 种类:", len(imgs))
            miss = [i for i in imgs if i and not os.path.exists(os.path.join(prod_dir, os.path.basename(str(i))))]
            print("  成品夹里找不到的图:", len(miss), "例:", miss[:8])
else:
    print("  !! 目录不存在")

head("5) Worlds 下所有 CI-X* 目录")
for p in sorted(glob.glob(os.path.join(WORLDS, "CI-X*"))):
    print("  ", os.path.basename(p), "mtime",
          __import__("time").strftime("%Y-%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(p))))

head("6) exports 里的 CI-X 相关留档（最近 12）")
ex = os.path.join(GAME, r"Mods\devmode\exports")
if os.path.isdir(ex):
    fs = sorted(glob.glob(os.path.join(ex, "*")), key=os.path.getmtime)[-12:]
    for f in fs:
        print("  ", os.path.basename(f), os.path.getsize(f) if os.path.isfile(f) else "<dir>",
              __import__("time").strftime("%m-%d %H:%M:%S", __import__("time").localtime(os.path.getmtime(f))))
else:
    print("  无 exports 目录")

head("7) 素材目录是否可读")
extra = None
try:
    s = open(SETTINGS, encoding="utf-8", errors="replace").read()
    m = re.search(r"<ExtraAssetFolder>(.*?)</ExtraAssetFolder>", s, re.S)
    extra = m.group(1).strip() if m else None
except Exception:
    pass
print("  ExtraAssetFolder =", extra)
if extra and os.path.isdir(extra):
    fs = os.listdir(extra)
    ext = collections.Counter(os.path.splitext(f)[1].lower() for f in fs)
    print("  存在，文件数", len(fs), dict(ext))
else:
    print("  目录不可读")
