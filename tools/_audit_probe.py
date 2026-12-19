# -*- coding: utf-8 -*-
# 只读探针：核对 ADOFAI「angleData -> 世界坐标(tiles)」算法，并统计运镜事件形态。
# 不写任何关卡文件。
import io
import json
import math
import os
import collections

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_audit_probe.txt"

NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球",
         "CE-TX Dramatic Entrance!_三球", "6J-X_三球", "BJ-X_三球"]

L = []


def log(s):
    L.append(str(s))


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def dir_of(deg):
    r = math.radians(deg)
    return (math.sin(r), math.cos(r))


def is_midspin(a):
    return a is None or a == 999 or a == -1 or (isinstance(a, (int, float)) and a >= 360)


def tiles_of(angles):
    """tiles[i] = tiles[i-1] + dir(angleData[i])，tiles[0] = (0,0)。"""
    pts = [(0.0, 0.0)]
    for i in range(1, len(angles)):
        a = angles[i]
        if is_midspin(a):
            d = dir_of(angles[i - 1]) if i - 1 >= 0 else (0.0, 1.0)
        else:
            d = dir_of(a)
        pts.append((pts[-1][0] + d[0], pts[-1][1] + d[1]))
    return pts


def r2(p):
    return (round(p[0], 2), round(p[1], 2))


# ---------------- 1. 顶层结构 ----------------
log("== 1. 谱面结构 ==")
first = None
for name in NAMES:
    p = os.path.join(WORLDS, name, "main.adofai")
    if not os.path.isfile(p):
        continue
    if first is None:
        first = (name, p, load(p))

name, path, lv = first
log("样本：%s" % name)
log("  顶层 keys: %s" % repr(sorted(lv.keys())))
log("  angleData 长度 = %d" % len(lv.get("angleData") or []))
log("  angleData 前 12 = %s" % repr((lv.get("angleData") or [])[:12]))
song = lv.get("song")
if isinstance(song, dict):
    log("  song keys = %s" % repr(sorted(song.keys())))
    log("  song.bpm = %r  song.pathData = %s" % (
        song.get("bpm"),
        ("有，长度 %d" % len(song.get("pathData"))) if song.get("pathData") else "无"))
log("  pathData 顶层 = %s" % ("有" if lv.get("pathData") else "无"))

# ---------------- 2. MoveCamera 事件形态 ----------------
log("")
log("== 2. MoveCamera 事件形态 ==")
cams = [a for a in (lv.get("actions") or []) if a.get("eventType") == "MoveCamera"]
log("  数量 = %d" % len(cams))
kc = collections.Counter()
for c in cams:
    for k in c:
        kc[k] += 1
log("  字段出现次数 = %s" % repr(dict(kc)))
rel = collections.Counter(str(c.get("relativeTo")) for c in cams)
log("  relativeTo 分布 = %s" % repr(dict(rel)))
for c in cams[:4]:
    log("  样例: %s" % json.dumps(c, ensure_ascii=False))

# ---------------- 3. tiles 坐标 ----------------
log("")
log("== 3. tiles 坐标（(sin,cos) 算法）==")
angles = lv.get("angleData") or []
pts = tiles_of(angles)
log("  前 10 格 = %s" % repr([r2(p) for p in pts[:10]]))
log("  末 5 格  = %s" % repr([r2(p) for p in pts[-5:]]))
xs = [p[0] for p in pts]
ys = [p[1] for p in pts]
log("  x 范围 %.2f ~ %.2f   y 范围 %.2f ~ %.2f" % (min(xs), max(xs), min(ys), max(ys)))
steps = []
for i in range(1, min(25, len(pts))):
    steps.append((round(pts[i][0] - pts[i - 1][0], 2), round(pts[i][1] - pts[i - 1][1], 2)))
log("  步方向 前 24 = %s" % repr(steps))

# ---------------- 4. 用作者 Global/Tile 运镜的 position 校核坐标 ----------------
log("")
log("== 4. 校核：作者运镜 position 是否落在某格上 ==")
tileset = {}
for i, p in enumerate(pts):
    tileset[(round(p[0], 1), round(p[1], 1))] = i
hits = 0
tried = 0
for c in cams:
    if str(c.get("relativeTo")) in ("Global", "Tile"):
        pos = c.get("position")
        if (isinstance(pos, list) and len(pos) == 2
                and isinstance(pos[0], (int, float)) and isinstance(pos[1], (int, float))):
            tried += 1
            key = (round(float(pos[0]), 1), round(float(pos[1]), 1))
            if key in tileset:
                hits += 1
                if hits <= 6:
                    log("  击中：floor %s position %s -> 第 %d 格" % (
                        c.get("floor"), pos, tileset[key]))
log("  Global/Tile 运镜 %d 个，其中 position 精确落在某格上 %d 个" % (tried, hits))

# ---------------- 5. 全部关卡的运镜分布总览 ----------------
log("")
log("== 5. 各关运镜分布 ==")
for nm in NAMES:
    p = os.path.join(WORLDS, nm, "main.adofai")
    if not os.path.isfile(p):
        log("  %-30s 缺文件" % nm)
        continue
    lv2 = load(p)
    c2 = [a for a in (lv2.get("actions") or []) if a.get("eventType") == "MoveCamera"]
    rel2 = collections.Counter(str(a.get("relativeTo")) for a in c2)
    floors = sorted(a.get("floor") for a in c2 if isinstance(a.get("floor"), int))
    gap = 0
    if len(floors) > 1:
        gap = max(floors[i] - floors[i - 1] for i in range(1, len(floors)))
    log("  %-30s 运镜 %4d  相对 %-58s 最大间隔 %4d 格" % (
        nm, len(c2), str(dict(rel2)), gap))

with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("written %d lines" % len(L))
