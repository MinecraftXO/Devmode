# -*- coding: utf-8 -*-
# 独立镜像：复刻 CameraAudit 的两条判据（只读谱面 JSON，不写任何关卡文件）。
#   (1) 空档：两个运镜事件之间隔了 >= 阈值 格 -> 该段补插「跟随玩家」事件
#   (2) 偏移：运镜自身 |position| >= 阈值 -> 该事件改成「跟随玩家」
# 阈值 = BASE_ORTHO × zoom/100 × MARGIN（可视半高 × 比例）。
import io
import json
import math
import os

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_audit_mirror.txt"

NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球",
         "CE-TX Dramatic Entrance!_三球", "6J-X_三球", "BJ-X_三球"]

MARGIN = 0.8
BASE_ORTHO = 5.0
FIX_FAR = True

L = []


def log(s):
    L.append(str(s))


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def zoom_of(a):
    z = a.get("zoom")
    if isinstance(z, (int, float)) and z > 0:
        return float(z)
    return 0.0


def threshold(zoom):
    half = BASE_ORTHO * (zoom if zoom > 0 else 100.0) / 100.0
    return half * MARGIN


def offset_len(a):
    """|position|；某一轴为 null / 缺省 -> None（C# 里同样不判）。"""
    pos = a.get("position")
    if not isinstance(pos, list) or len(pos) < 2:
        return None
    if isinstance(pos[0], (int, float)) and isinstance(pos[1], (int, float)):
        return math.hypot(float(pos[0]), float(pos[1]))
    return None


def plan(frm, to, lim):
    span = to - frm
    if span <= 0 or lim <= 0:
        return 0
    segs = int(math.ceil(span / lim))
    if segs <= 1:
        return 0
    cnt = 0
    prev = frm
    for j in range(1, segs):
        fl = frm + int(round(span * j / segs))
        if fl <= prev or fl >= to:
            continue
        cnt += 1
        prev = fl
    return cnt


def audit(level):
    actions = level.get("actions") or []
    cams = [(i, a) for i, a in enumerate(actions)
            if a.get("eventType") == "MoveCamera"
            and isinstance(a.get("floor"), int) and a["floor"] >= 0]
    cams.sort(key=lambda t: (t[1]["floor"], t[0]))
    n = len(level.get("angleData") or [])
    r = {"n": n, "cams": len(cams), "spans": 0, "inserted": 0,
         "farfixed": 0, "maxgap": 0, "far_events": [], "gap_events": []}
    if not cams:
        return r

    cur_zoom = 100.0
    z0 = zoom_of(cams[0][1])
    if z0 > 0:
        cur_zoom = z0
    anchor = cams[0][1]["floor"]

    for k, (idx, a) in enumerate(cams):
        f = a["floor"]
        if k > 0:
            gap = f - anchor
            r["maxgap"] = max(r["maxgap"], gap)
            lim = threshold(cur_zoom)
            if lim > 0 and gap > lim:
                r["spans"] += 1
                cnt = plan(anchor, f, lim)
                r["inserted"] += cnt
                r["gap_events"].append((anchor, f, gap, round(lim, 2), cnt))
        if FIX_FAR:
            lim = threshold(cur_zoom)
            ol = offset_len(a)
            if lim > 0 and ol is not None and ol >= lim:
                r["farfixed"] += 1
                r["far_events"].append((f, round(ol, 2), round(lim, 2),
                                        a.get("relativeTo")))
        anchor = f
        z = zoom_of(a)
        if z > 0:
            cur_zoom = z

    if n > 1:
        tail = (n - 1) - anchor
        r["maxgap"] = max(r["maxgap"], tail)
        lim = threshold(cur_zoom)
        if lim > 0 and tail > lim:
            r["spans"] += 1
            cnt = plan(anchor, n - 1, lim)
            r["inserted"] += cnt
            r["gap_events"].append((anchor, n - 1, tail, round(lim, 2), cnt))

    return r


log("== CameraAudit 独立镜像（只读谱面）==")
log("参数：比例=%.2f 基准半高=%.1f 格 → 阈值 = %.1f 格 × zoom/100" % (MARGIN, BASE_ORTHO, BASE_ORTHO * MARGIN))
log("")
log("%-32s %6s %6s %8s %8s %8s %8s" % ("关卡", "格数", "运镜", "最大空档", "空档段", "补插", "改跟随"))
total = {"spans": 0, "inserted": 0, "farfixed": 0}
detail = []
for name in NAMES:
    p = os.path.join(WORLDS, name, "main.adofai")
    if not os.path.isfile(p):
        log("%-32s 缺文件" % name)
        continue
    r = audit(load(p))
    log("%-32s %6d %6d %8d %8d %8d %8d" % (
        name, r["n"], r["cams"], r["maxgap"], r["spans"], r["inserted"], r["farfixed"]))
    total["spans"] += r["spans"]
    total["inserted"] += r["inserted"]
    total["farfixed"] += r["farfixed"]
    detail.append((name, r))

log("")
log("合计：空档段 %d，补插跟球 %d 个，改跟随玩家 %d 个" % (
    total["spans"], total["inserted"], total["farfixed"]))
log("")
log("== 明细（每关前 6 处） ==")
for name, r in detail:
    log("-- %s" % name)
    if not r["gap_events"] and not r["far_events"]:
        log("   无需改动")
        continue
    for (a, b, gap, lim, cnt) in r["gap_events"][:6]:
        log("   空档 floor %d → %d（%d 格，阈值 %.2f）→ 补插 %d 个" % (a, b, gap, lim, cnt))
    for (f, ol, lim, rel) in r["far_events"][:6]:
        log("   偏移 floor %d |position| = %.2f（阈值 %.2f，原 relativeTo=%s）→ 改跟随玩家"
            % (f, ol, lim, rel))

with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("written %d lines" % len(L))
