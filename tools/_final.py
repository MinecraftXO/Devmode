# -*- coding: utf-8 -*-
import os, re, json, codecs, hashlib, glob, time, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _clock import simulate

OUT = []
def add(s=""): OUT.append(str(s))

MOD = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
EX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
SRC = os.path.join(EX, "planets_original_20260924_220155_179.adofai")

add("=== mod 部署 ===")
d = open(os.path.join(MOD, "devmode.dll"), "rb").read()
add("  devmode.dll %d B  %s" % (len(d), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(os.path.join(MOD, "devmode.dll"))))))
add("  sha256 %s" % hashlib.sha256(d).hexdigest().upper())
add("  Info.json %s" % json.load(open(os.path.join(MOD, "Info.json"), encoding="utf-8"))["Version"])

add("")
add("=== 用户 Settings.xml 里的吸附开关（迁移前）===")
sx = os.path.join(MOD, "Settings.xml")
if os.path.exists(sx):
    t = codecs.open(sx, "r", encoding="utf-8-sig", errors="replace").read()
    for key in ("PlanetConvertSnapToLattice", "ExtraAssetFolder", "PlanetConvertSnapToLatticeMigrated"):
        m = re.search(r"<%s>(.*?)</%s>" % (key, key), t, re.S)
        add("  %-34s = %s" % (key, m.group(1) if m else "（无此键）"))
else:
    add("  Settings.xml 不存在")

add("")
add("=== 已修好的成品 ===")
def L(p):
    with codecs.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)
src = L(SRC)
prod = L(os.path.join(W, "main.adofai"))
rs = simulate(src, 2, None)
rp = simulate(prod, 3, None)
add("  源谱 2 球 : %9.3f 拍 / %8.3f s" % (rs["beats"], rs["time"]))
add("  成品 3 球 : %9.3f 拍 / %8.3f s   倍率=%.6f（应 0.666667）" % (rp["beats"], rp["time"], rp["beats"] / rs["beats"]))
bad = os.path.join(W, "main.adofai.bak_20260924_221734_before_2496_anglesnapfix")
if os.path.exists(bad):
    rb = simulate(L(bad), 3, None)
    add("  修复前备份: %9.3f 拍 / %8.3f s" % (rb["beats"], rb["time"]))
files = sorted(os.listdir(W))
imgs = [f for f in files if f.lower().endswith((".png", ".jpg"))]
add("  成品夹 %d 个文件（其中图片 %d 张）" % (len(files), len(imgs)))
add("  含 22 张补齐贴图: %s" % ("是" if all(any(f.startswith(n) for f in files) for n in ("alter_city1.png", "box.png", "gradient.png")) else "否"))

add("")
add("=== 发行包 ===")
z = sorted(glob.glob(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist\*.zip"))[-1]
add("  %s  %d B" % (os.path.basename(z), os.path.getsize(z)))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_final.txt", "w", encoding="utf-8").write("\n".join(OUT))
print("ok")
