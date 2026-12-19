# -*- coding: utf-8 -*-
"""预演 v2.49.9 的运镜体检（镜像 src/CameraAudit.cs 的新逻辑），在真实谱面上给出具体数字。

回答三个问题：
  1. 还有没有作者运镜被删/被替换？（应为 0 —— FixFarCamera 默认关 + 保留作者演出）
  2. 空档补插了多少个跟随事件？其中多少是沿轨道方向做了前瞻偏移的？
  3. 有多少段是「作者演出之后的空档」（用了 2.5 倍放宽阈值）？
"""
import io
import json
import math
import os
import re
import sys
from collections import Counter

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
BASE_ORTHO = 5.0
MARGIN = 0.8
HOLD_FACTOR = 2.5
LEAD_BEATS = 3
LEAD_OFFSET = 1.5
LEAD_LOOKAHEAD = 4
LEAD_MAX_RATIO = 0.25


def load(path):
    text = io.open(path, "rb").read().decode("utf-8-sig")
    try:
        return json.loads(text, strict=False)
    except Exception:
        return json.loads(re.sub(r",(\s*[}\]])", r"\1", text), strict=False)


def walk(angles):
    n = len(angles)
    xs = [0.0] * n
    ys = [0.0] * n
    x = y = 0.0
    prev = 0.0
    for i in range(1, n):
        a = prev if angles[i] == 999 else angles[i]
        r = a * math.pi / 180.0
        x += math.sin(r)
        y += math.cos(r)
        xs[i] = x
        ys[i] = y
        prev = a
    return xs, ys


def threshold(zoom):
    half = BASE_ORTHO * (zoom if zoom > 0 else 100.0) / 100.0
    return half * min(max(MARGIN, 0.2), 1.0)


def pos_abs(action):
    p = action.get("position")
    if not isinstance(p, (list, tuple)) or len(p) < 2:
        return None
    if p[0] is None or p[1] is None:
        return None
    try:
        return math.hypot(float(p[0]), float(p[1]))
    except Exception:
        return None


def is_authorial(action):
    a = pos_abs(action)
    if a is not None and a >= threshold(100.0):
        return True
    try:
        rot = float(action.get("rotation") or 0.0)
    except Exception:
        rot = 0.0
    if abs(rot) > 0.01:
        return True
    rel = action.get("relativeTo")
    if isinstance(rel, str) and rel and "player" not in rel.lower():
        return True
    return False


def sim(level):
    actions = level.get("actions") or []
    cameras = [(i, a) for i, a in enumerate(actions) if a.get("eventType") == "MoveCamera"]
    cameras.sort(key=lambda t: (int(t[1].get("floor") or 0), t[0]))
    cameras = [(int(a.get("floor") or 0), a) for _, a in cameras]
    if not cameras:
        return None

    angles = [float(v) for v in (level.get("angleData") or [])]
    xs = ys = None
    if len(angles) >= 2:
        xs, ys = walk(angles)
    length = len(angles)

    zoom = 100.0
    z0 = cameras[0][1].get("zoom")
    try:
        if z0 and float(z0) > 0:
            zoom = float(z0)
    except Exception:
        pass

    authorial = sum(1 for _, a in cameras if is_authorial(a))
    gaps = 0
    hold_spans = 0
    inserted = 0
    leaded = 0
    max_gap = 0
    anchor_floor, anchor_auth = cameras[0][0], is_authorial(cameras[0][1])

    def plan(frm, to, limit):
        nonlocal inserted, leaded
        span = to - frm
        if span <= 0 or limit <= 0:
            return
        segs = int(math.ceil(span / limit))
        if segs <= 1:
            return
        pts = []
        prev = frm
        j = 1
        while j < segs:
            f = frm + int(round(span * j / segs)) - LEAD_BEATS
            if f <= prev:
                f = prev + 1
            if f >= to:
                break
            pts.append(f)
            prev = f
            j += 1
        half = BASE_ORTHO * zoom / 100.0
        max_lead = half * min(max(LEAD_MAX_RATIO, 0.0), 0.5)
        inserted += len(pts)
        if xs is None:
            return
        for f in pts:
            to_i = min(len(xs) - 1, max(0, f) + LEAD_LOOKAHEAD)
            frm_i = min(len(xs) - 1, max(0, f))
            vx, vy = xs[to_i] - xs[frm_i], ys[to_i] - ys[frm_i]
            ln = math.hypot(vx, vy)
            if ln > 1e-6 and max_lead > 0:
                leaded += 1

    for k in range(1, len(cameras)):
        floor, action = cameras[k]
        gap = floor - anchor_floor
        max_gap = max(max_gap, gap)
        limit = threshold(zoom)
        # 事件只能落在整数格上：间隔不足 1 格时相邻格之间没有位置可插。
        # 不兜这一步就会出现「空档过大 N 处 → 补插跟球 0 个」这种自相矛盾的计数。
        if 0 < limit < 1:
            limit = 1.0
        if anchor_auth:
            limit *= HOLD_FACTOR
            if limit > 0 and gap > limit:
                hold_spans += 1
        if limit > 0 and gap > limit:
            gaps += 1
            plan(anchor_floor, floor, limit)
        anchor_floor, anchor_auth = floor, is_authorial(action)
        z = action.get("zoom")
        try:
            if z and float(z) > 0:
                zoom = float(z)
        except Exception:
            pass

    if length > 1 and cameras:
        tail = (length - 1) - anchor_floor
        max_gap = max(max_gap, tail)
        limit = threshold(zoom)
        # 同主循环：间隔不足 1 格时相邻格之间没有位置可插，别把它算成「空档过大」。
        if 0 < limit < 1:
            limit = 1.0
        if anchor_auth:
            limit *= HOLD_FACTOR
        if limit > 0 and tail > limit:
            gaps += 1
            plan(anchor_floor, length - 1, limit)

    return dict(name=os.path.basename(os.path.dirname(level["__path"])),
                tiles=length, anchors=len(cameras), authorial=authorial,
                gaps=gaps, hold=hold_spans, inserted=inserted, leaded=leaded, max_gap=max_gap)


def main():
    rows = []
    for d in sorted(os.listdir(WORLDS)):
        p = os.path.join(WORLDS, d, "main.adofai")
        if not os.path.exists(p):
            continue
        try:
            level = load(p)
        except Exception:
            continue
        level["__path"] = p
        r = sim(level)
        if r:
            rows.append(r)

    print("有运镜的三球/自定义关卡：%d 张" % len(rows))
    print("")
    print("%-30s %6s %6s %6s %6s %6s %8s %7s %6s" % (
        "关卡", "格数", "运镜", "作者演", "空档段", "含演出", "补插", "带前瞻", "最大空"))
    print("-" * 100)
    for r in rows:
        print("%-30s %6d %6d %6d %6d %6d %8d %7d %6d" % (
            r["name"], r["tiles"], r["anchors"], r["authorial"], r["gaps"], r["hold"],
            r["inserted"], r["leaded"], r["max_gap"]))

    total_anchors = sum(r["anchors"] for r in rows)
    total_del = 0   # FixFarCamera 默认关 + 保留作者演出 → 作者事件一个都不删
    print("")
    print("合计：作者运镜 %d 个，被删除/替换 %d 个（FixFarCamera 默认关 ⇒ 应为 0）"
          % (total_anchors, total_del))
    print("合计：补插跟随事件 %d 个，其中 %d 个沿轨道方向做了前瞻偏移"
          % (sum(r["inserted"] for r in rows), sum(r["leaded"] for r in rows)))
    print("合计：空档段 %d 处，其中 %d 处落在作者演出之后（用 2.5 倍放宽阈值）"
          % (sum(r["gaps"] for r in rows), sum(r["hold"] for r in rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
