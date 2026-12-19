# -*- coding: utf-8 -*-
"""v2.49.6 部署校验：字节序精确匹配 + 负例检查，避免假阳性/假阴性。"""
import os, json, hashlib, zipfile, glob

DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
INFO = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\Info.json"
ZIPS = sorted(glob.glob(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist\*.zip"))

out = []
ok = 0
fail = 0
def chk(name, cond, extra=""):
    global ok, fail
    if cond:
        ok += 1
        out.append("  [PASS] %s %s" % (name, extra))
    else:
        fail += 1
        out.append("  [FAIL] %s %s" % (name, extra))

data = open(DLL, "rb").read()
out.append("部署 dll: %d B  sha256=%s" % (len(data), hashlib.sha256(data).hexdigest().upper()))
out.append("")

# 1) UTF-8（#Strings 堆：类型/成员名）
# 只放「成员名」（字段/方法/类型）——局部变量名不进 #Strings 堆，查不到是正常的，不要列。
utf8_names = ["PlanetConvertSnapToLatticeMigrated", "PlanetConvertSnapToLattice",
              "SourceBeats", "TargetBeats", "sourceBeats", "targetBeats",
              "TryReadFloorSpeed", "AppendDetectedChanges", "MigrateSettings"]
out.append("-- UTF-8 成员名 --")
for n in utf8_names:
    chk(n, n.encode("utf-8") in data)

# 2) UTF-16LE（#US 堆：字符串字面量）
utf16_lits = ["时间轴自检：源谱 ", "时间轴偏差过大", "换算角度吸附到 N 球网格",
              "换算后 ", "拍（倍率 ×", "避开退化角"]
out.append("-- UTF-16 字符串字面量 --")
for s in utf16_lits:
    chk(repr(s), s.encode("utf-16-le") in data)

# 3) 负例：应当消失的
#    注意：MidpointRounding / AwayFromZero 在 QualityOfLifeOverrides.cs 里仍被合法使用，
#    不能在字节层做「不存在」判定（会假阳性）。吸附路径是否还用 AwayFromZero 改由
#    反编译 IL 核验（tools\_il2496.ps1）：该路径应为 1 参数的 Math.Round(double)。
#    「避开退化角，没有被当成 2 拍掉头」这句仍在（吸附分支的守卫，手动打开吸附时才走），
#    所以它不能当负例。
out.append("-- 负例（应不存在）--")
for s, enc in (("设置失败", "utf-16-le"),):
    chk("NOT " + repr(s), s.encode(enc) not in data)

# 4) Info.json
ji = json.load(open(INFO, encoding="utf-8"))
chk("Info.json Version", ji.get("Version") == "2.49.6", ji.get("Version"))

# 5) 发行包
out.append("")
out.append("-- 发行包 --")
z = ZIPS[-1]
zs = os.path.getsize(z)
out.append("  %s  %d B  sha256=%s" % (os.path.basename(z), zs, hashlib.sha256(open(z, "rb").read()).hexdigest().upper()))
with zipfile.ZipFile(z) as zf:
    inner = {i.filename: i.file_size for i in zf.infolist()}
out.append("  entries=%s" % inner)
chk("zip 内含 2.49.6 dll", inner.get("devmode.dll") == len(data),
    "zip=%s dll=%s" % (inner.get("devmode.dll"), len(data)))
chk("zip 名含 2.49.6", "2.49.6" in os.path.basename(z))

out.append("")
out.append("== 通过 %d / 失败 %d ==" % (ok, fail))
open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_verify2496.txt", "w", encoding="utf-8").write("\n".join(out))
print("ok fail=%d" % fail)
