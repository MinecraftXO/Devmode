# -*- coding: utf-8 -*-
# 独立镜像：按 CameraFollowGenerator 的规则，对真实关卡算「旧规则 vs 新兜底规则」。
# 目的：确认 (1) 旧规则下球会不会跑出画面；(2) 新规则补插了几处、最多跨几格。
# 只读谱面 JSON，不写任何关卡文件。
import io, json, os, re

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_cam_mirror.txt"

# 用户当前 Settings.xml 里的运镜参数
ZOOM = 100.0
INTERVAL = 1.0
BPM_REF = 120.0
STRENGTH = 1.0
ZOOM_MIN = 125.0
ZOOM_MAX = 200.0
WAIT_FIRST_SPEED = True
KEEP_IN_VIEW = 0.8
BASE_ORTHO = 5.0

NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球", "CE-TX Dramatic Entrance!_三球",
         "6J-X_三球", "BJ-X_三球"]


def load(path):
    with io.open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def speed_events(level):
    out = {}
    for a in level.get("actions") or []:
        if a.get("eventType") == "SetSpeed":
            fl = a.get("floor")
            if isinstance(fl, int) and fl >= 0:
                out[fl] = a
    return out


def apply_speed(table, floor, bpm):
    a = table.get(floor)
    if not a:
        return bpm
    st = str(a.get("speedType", ""))
    if "bpm" in st.lower():
        v = a.get("beatsPerMinute")
        if isinstance(v, (int, float)) and v > 0:
            return float(v)
        return bpm
    m = a.get("bpmMultiplier")
    if isinstance(m, (int, float)):
        return bpm * float(m)
    return bpm


def zoom_for_bpm(bpm):
    if ZOOM <= 0:
        return 0.0
    low, high = min(ZOOM_MIN, ZOOM_MAX), max(ZOOM_MIN, ZOOM_MAX)
    if STRENGTH <= 0 or BPM_REF <= 0 or bpm <= 0 or high <= 0:
        return max(low, min(high, ZOOM))
    v = ZOOM * (bpm / BPM_REF) ** STRENGTH
    return round(max(low, min(high, v)), 1)


def simulate(level, keep_in_view):
    angles = level.get("angleData") or []
    n = len(angles)
    speeds = speed_events(level)
    bpm = level.get("song", {}).get("bpm") if isinstance(level.get("song"), dict) else None
    if not isinstance(bpm, (int, float)) or bpm <= 0:
        bpm = 100.0
    bpm = float(bpm)
    bpm = apply_speed(speeds, 0, bpm)

    first_speed = min([f for f in speeds if f > 0], default=None)
    zoom_start = first_speed if (WAIT_FIRST_SPEED and first_speed is not None) else 0

    hit = 0.0
    last_time = 0.0
    last_floor = 0
    last_zoom = 0.0
    has_zoom = False
    events = 1            # floor 0 接管事件
    safety = 0
    max_gap = 0
    offscreen = 0         # 球确定出画面的事件（跨格数 > 当时可视半高）
    worst = 0.0           # 最大「跨格数 / 可视半高」比值
    gaps = []

    for i in range(1, n):
        hit += 60.0 / bpm
        bpm = apply_speed(speeds, i, bpm)

        gap = i - last_floor
        view_zoom = last_zoom if (i >= zoom_start and has_zoom and last_zoom > 0) else 100.0
        half = BASE_ORTHO * view_zoom / 100.0
        out_of_view = keep_in_view > 0 and gap >= half * keep_in_view

        force = zoom_start > 0 and i == zoom_start
        timed = (hit - last_time) >= INTERVAL
        if not force and not timed and not out_of_view:
            continue

        if out_of_view and not force:
            safety += 1
        if gap > max_gap:
            max_gap = gap
        ratios = gap / half if half > 0 else 0
        if ratios > worst:
            worst = ratios
        if gap > half:
            offscreen += 1
        gaps.append(gap)

        zoom = zoom_for_bpm(bpm)
        if i >= zoom_start and zoom > 0 and (not has_zoom or abs(zoom - last_zoom) >= 0.5):
            last_zoom = zoom
            has_zoom = True

        events += 1
        last_time = hit
        last_floor = i

    return {
        "n": n, "events": events, "follow": events - 1, "safety": safety,
        "max_gap": max_gap, "offscreen": offscreen, "worst": worst,
        "seconds": hit, "gaps": gaps,
    }


lines = []
lines.append("== 跟球运镜「出画面兜底」独立镜像（Python 复刻 C# 规则，只读谱面）==")
lines.append("参数：Zoom=%.0f 间隔=%.1fs 参考BPM=%.0f 强度=%.1f zoom范围=%.0f~%.0f 等第一个变速=%s 兜底比例=%.2f 基准半高=%.1f格"
             % (ZOOM, INTERVAL, BPM_REF, STRENGTH, ZOOM_MIN, ZOOM_MAX, WAIT_FIRST_SPEED, KEEP_IN_VIEW, BASE_ORTHO))
lines.append("")
lines.append("%-32s %6s %6s %10s %10s %8s %10s %8s %8s" % (
    "关卡", "格数", "原运镜", "旧:最多跨格", "旧:出画面", "旧:比值", "新:最多跨格", "新:补插", "新:出画面"))
for name in NAMES:
    path = os.path.join(WORLDS, name, "main.adofai")
    if not os.path.isfile(path):
        lines.append("%-32s 缺文件" % name)
        continue
    lv = load(path)
    cams = len([a for a in (lv.get("actions") or []) if a.get("eventType") == "MoveCamera"])
    old = simulate(lv, 0.0)
    new = simulate(lv, KEEP_IN_VIEW)
    note = "  ← 有作者运镜，整段保留、不生成跟球运镜" if cams > 0 else ""
    lines.append("%-32s %6d %6d %10d %10d %8.2f %10d %8d %8d%s" % (
        name, old["n"], cams, old["max_gap"], old["offscreen"], old["worst"],
        new["max_gap"], new["safety"], new["offscreen"], note))
    if cams == 0:
        lines.append("      旧：跟随 %d 个 / 新：跟随 %d 个（+%d 处兜底）；曲长 %.1f 秒"
                     % (old["follow"], new["follow"], new["safety"], old["seconds"]))

lines.append("")
lines.append("说明：")
lines.append("  最多跨格 = 两个跟随事件之间最多跨了几格 = 镜头最多可能落后球几格（相邻格恒 1 格）。")
lines.append("  出画面 = 跨格数 > 当时可视半高（= 5 × zoom/100 格）的事件数；比值 = 跨格数 / 可视半高。")
lines.append("  新规则下「出画面」必须为 0、比值必须 < 兜底比例（跨格数 >= 半高×比例就先补事件）。")
text = "\n".join(lines)
with io.open(OUT, "w", encoding="utf-8") as f:
    f.write(text)
print("written")
