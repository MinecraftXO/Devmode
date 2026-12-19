# -*- coding: utf-8 -*-
"""v2.49.7 部署校验：字节级 + 包内容 + 版本号。"""
import hashlib, os, glob, zipfile, json, time

L = []
ok = 0
bad = 0
def chk(name, cond, extra=""):
    global ok, bad
    if cond:
        ok += 1
        L.append("PASS  %s %s" % (name, extra))
    else:
        bad += 1
        L.append("FAIL  %s %s" % (name, extra))

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest().upper()

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"

L.append("=== 部署物 ===")
L.append("dll: %s  %d B  %s" % (DLL, os.path.getsize(DLL), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(DLL)))))
L.append("dll sha256: %s" % sha(DLL))
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8"))
L.append("Info.json Version: %s" % info.get("Version"))
chk("版本号 = 2.49.7", info.get("Version") == "2.49.7", repr(info.get("Version")))

data = open(DLL, "rb").read()
L.append("")
L.append("=== 字节级：新增成员名（#Strings 堆，UTF-8）===")
for s in ("ActualSwept", "sourceBeats", "targetBeats", "ComputeAngle", "PlanetConverter"):
    chk("UTF8 %r" % s, s.encode("utf-8") in data)

L.append("")
L.append("=== 字节级：新增/保留文案（#US 堆，UTF-16LE）===")
for s in (" 时间轴自检：源谱 ", " 拍 → 换算后 ", " 拍（倍率 ×", "，偏差 ", " ⚠ 时间轴偏差过大：成品节奏会与原曲错位，请检查 Settings.xml 里的", "（应为 false）。"):
    chk("UTF16 %r" % s, s.encode("utf-16-le") in data)

L.append("")
L.append("=== 发行包 ===")
zips = sorted(glob.glob(os.path.join(PROJ, "dist", "devmode-2.49.7*.zip")), key=os.path.getmtime)
if zips:
    z = zips[-1]
    L.append("zip: %s  %d B" % (os.path.basename(z), os.path.getsize(z)))
    L.append("zip sha256: %s" % sha(z))
    with zipfile.ZipFile(z) as zf:
        for i in zf.infolist():
            L.append("   %-28s %8d" % (i.filename, i.file_size))
            if i.filename.endswith("更新说明.md"):
                txt = zf.read(i).decode("utf-8", "replace")
                chk("包内说明含 v2.49.7", "v2.49.7" in txt)
                chk("包内说明含 +75.38%", "+75.38%" in txt)
            if i.filename.endswith("devmode.dll"):
                inner = zf.read(i)
                chk("包内 dll 与部署版一致", hashlib.sha256(inner).hexdigest().upper() == sha(DLL))
else:
    L.append("!! 未找到 dist\\devmode-2.49.7*.zip")
    bad += 1

L.append("")
L.append("=== 结果 ===")
L.append("PASS=%d  FAIL=%d" % (ok, bad))
open(os.path.join(PROJ, "tools", "_verify2497.txt"), "w", encoding="utf-8").write("\n".join(L))
print("ok")
