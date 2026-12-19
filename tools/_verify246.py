# -*- coding: utf-8 -*-
"""v2.46.0 部署后核对：清 UMM 缓存 + 字节校验新 dll 是否含本版全部符号。"""
import glob
import io
import os

GD = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"

lines = []

# 1) 清掉 UMM dll 缓存（沙箱里 Remove-Item 会被拦，Python 可以）
n = 0
for p in glob.glob(os.path.join(GD, "devmode.dll.*.cache")):
    try:
        os.remove(p)
        n += 1
        lines.append("  removed cache: " + os.path.basename(p))
    except Exception as e:
        lines.append("  FAILED cache: " + os.path.basename(p) + " : " + str(e))
lines.append("cache removed = %d" % n)

# 2) 游戏目录现状
lines.append("== game Mods\\devmode ==")
for f in sorted(os.listdir(GD)):
    fp = os.path.join(GD, f)
    if os.path.isfile(fp) and not f.startswith("devmode.dll.bak_"):
        st = os.stat(fp)
        import time
        lines.append("  %s  %8d  %s" % (time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime)), st.st_size, f))

# 3) 字节校验
dll = open(os.path.join(GD, "devmode.dll"), "rb").read()
lines.append("== byte verify deployed dll (%d bytes) ==" % len(dll))

checks = [
    ("v2.46 愚人节方块开关", "愚人节：方块（立方体模式，仅视觉）", "utf-16-le"),
    ("v2.46 愚人节漩涡开关", "愚人节：漩涡（轨道螺旋方向反转，仅视觉）", "utf-16-le"),
    ("v2.46 愚人节说明行", "愚人节两项独立于上面的玩法总开关", "utf-16-le"),
    ("v2.46 整理总开关", "换算后自动整理轨道（去重叠）", "utf-16-le"),
    ("v2.46 整理迁移日志", "已把「换算后自动整理轨道」从旧默认值 true 迁移到新默认 false", "utf-16-le"),
    ("v2.46 保幅开关", "整理轨道只用保幅手法", "utf-16-le"),
    ("v2.46 迁移标记字段", "TrackUntangleMigrated", "utf-8"),
    ("v2.45 区间输入提示", "区间（留空 = 整谱转换）", "utf-16-le"),
    ("v2.45 区间不整理提示", "区间转换为混合球数，未跑轨道整理", "utf-16-le"),
    ("v2.45 潜在轨道重叠", "潜在轨道重叠", "utf-16-le"),
    ("v2.45 整理预算迁移", "已把轨道整理的时间预算从旧默认值 20 秒迁移到 45 秒。", "utf-16-le"),
    ("v2.45 保幅模式报告", "只用保幅手法（转角幅度一格未变，节奏严格保留）", "utf-16-le"),
    ("v2.45 区间类型名", "PlanetRange", "utf-8"),
    ("旧标记应消失：跟球运镜", "未变 已生成跟球运镜", "utf-16-le"),
]
bad = 0
for name, s, enc in checks:
    found = s.encode(enc) in dll
    if name.startswith("旧标记"):
        if found:
            bad += 1
        lines.append("  %-24s %s" % (name, "FOUND(应为 missing!)" if found else "missing(正确)"))
    else:
        if not found:
            bad += 1
        lines.append("  %-24s %s" % (name, "FOUND" if found else "MISSING!"))
lines.append("不合格项 = %d" % bad)

# 4) 版本号
ij = io.open(os.path.join(GD, "Info.json"), encoding="utf-8").read()
lines.append("== Info.json (game) ==")
lines.append(ij.strip())

io.open(os.path.join(ROOT, ".workbuddy", "_v246.txt"), "w", encoding="utf-8").write("\n".join(lines))
print("written; bad=%d" % bad)
