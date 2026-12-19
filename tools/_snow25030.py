# -*- coding: utf-8 -*-
"""镜像 SnowflakeDetector.FindPure，跑原谱看雪花覆盖范围（对照编舞只插 1 段的谜）。"""
import json, io, math, sys

SRC = r"D:/steam/steamapps/workshop/content/977950/3530453333/main.adofai"
d = json.loads(io.open(SRC, "r", encoding="utf-8-sig").read(), strict=False)
ad = d["angleData"]
n = len(ad)
print("floors:", n, "bpm:", d.get("bpm"))

# ---- TileSeconds 镜像 ----
bpm = float(d.get("bpm") or 120.0)
speed_at = {}
for a in d["actions"]:
    if a["eventType"] == "SetSpeed":
        f = a["floor"]
        if 0 <= f < n:
            speed_at[f] = a
seconds = [0.0] * n
for i in range(n):
    sa = speed_at.get(i)
    if sa is not None:
        # speedType 判断（镜像 ActionTextContains "bpm"）
        st = str(sa.get("speedType", ""))
        if "bpm" in st.lower():
            v = sa.get("beatsPerMinute")
            if v and float(v) > 0:
                bpm = float(v)
        else:
            bpm *= float(sa.get("bpmMultiplier", 1.0) or 1.0)
    seconds[i] = 60.0 / bpm if bpm > 0 else 0.5

# ---- DirectionBins 镜像 ----
def direction_bins(angles, n):
    bins = [-1] * n
    for i in range(n):
        a = angles[i]
        if a is None or a >= 998.5:
            continue
        # 走行方向 = exit angle（度转弧度）→ 8 象限
        b = int(((a % 360.0) / 45.0 + 0.5)) % 8  # 四舍五入到最近象限
        bins[i] = b
    return bins

bins = direction_bins(ad, n)

W = 36
MINSEG = 24
MOTIFS = [4, 6, 8, 9, 12, 18]
TOL = 15.0
COV = 0.85
RHYTHM = 1.4
MINMOTIFTURN = 40.0
MINBINS = 5
MINPERBIN = 3

def norm180(x):
    return ((x + 180.0) % 360.0) - 180.0

def is_periodic(i, w):
    for ln in MOTIFS:
        if ln < 2 or w // ln < 3:
            continue
        turn = 0.0
        for k in range(i, i + ln):
            if ad[k] is not None and ad[k] < 998.5:
                turn += abs(norm180(float(ad[k])))
        if turn < MINMOTIFTURN:
            continue
        compared = matched = 0
        for p in range(i, i + w - ln):
            a1, a2 = ad[p], ad[p + ln]
            if a1 is None or a2 is None or a1 >= 998.5 or a2 >= 998.5:
                continue
            compared += 1
            if abs(norm180(float(a2) - float(a1))) <= TOL:
                matched += 1
        if compared >= w - ln - 2 and compared and matched / compared >= COV:
            return True
    return False

qualified = [False] * n
for i in range(0, n - W + 1):
    lo = min(seconds[i:i + W])
    hi = max(seconds[i:i + W])
    if lo <= 0 or hi / lo > RHYTHM:
        continue
    bc = [0] * 8
    for k in range(i, i + W - 1):
        if bins[k] >= 0:
            bc[bins[k]] += 1
    spread = sum(1 for b in range(8) if bc[b] >= max(1, MINPERBIN))
    if spread < max(2, MINBINS):
        continue
    if not is_periodic(i, W):
        continue
    for k in range(i, i + W):
        qualified[k] = True

ranges = []
start = -1
for k in range(n + 1):
    q = k < n and qualified[k]
    if q and start < 0:
        start = k
    if not q and start >= 0:
        if k - start >= max(4, MINSEG):
            ranges.append((start, k - 1))
        start = -1

cov = sum(e - s + 1 for s, e in ranges)
print("snowflake ranges:", len(ranges), "covered tiles:", cov, "(%.0f%%)" % (100.0 * cov / n))
for s, e in ranges[:15]:
    print("  ", s, "-", e)
