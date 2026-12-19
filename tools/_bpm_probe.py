# -*- coding: utf-8 -*-
"""扫 Worlds 下所有 .adofai，导出「BPM / 变速事件」结构报告。

用途：回答「换算后 BPM 倍频器（SetSpeed）是不是全错了 / 节奏对不对」。
不做任何推断，只把原始结构摊平，另算一个「等效 BPM 时间轴」的实时总长。
"""
import json
import os
import glob

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\AppData\Local\Temp\bpm_probe.txt"


def norm(v):
    """speedType / planets 可能是字符串或数字。"""
    if v is None:
        return None
    return str(v)


def speed_effect(ev):
    """把一个 SetSpeed 事件折成 (bpm_after_or_multiplier, kind)。"""
    st = norm(ev.get("speedType"))
    is_mult = st is not None and "mult" in st.lower()
    if is_mult:
        return ev.get("bpmMultiplier", 1.0), "x"
    return ev.get("beatsPerMinute", 0.0), "bpm"


def scan(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception as e:
        return {"error": str(e)}

    song = data.get("settings", {}) or {}
    events = data.get("actions", []) or []
    angles = data.get("angleData") or []
    path_data = data.get("pathData") or ""

    speeds, multiplanets, pauses = [], [], []
    for ev in events:
        t = norm(ev.get("eventType"))
        fl = ev.get("floor")
        if t == "SetSpeed":
            val, kind = speed_effect(ev)
            speeds.append((fl, kind, val, norm(ev.get("speedType"))))
        elif t == "MultiPlanet":
            multiplanets.append((fl, norm(ev.get("planets"))))
        elif t == "Pause":
            pauses.append((fl, ev.get("duration"), ev.get("countdownTicks")))

    return {
        "bpm": song.get("bpm"),
        "song": song.get("song"),
        "offset": song.get("offset"),
        "floors": len(angles) if angles else len(path_data) + 1,
        "events": len(events),
        "speeds": speeds,
        "multiplanets": multiplanets,
        "pauses": pauses,
    }


def timeline(info):
    """按 SetSpeed 折叠出一条等效 BPM 时间轴，返回 (段列表, 实时总长)。

    规则（与 CameraFollowGenerator.ApplySpeed 一致）：
      - Multiplier：bpm *= 值
      - Bpm：bpm = 值（绝对）
    每格 1 拍，另外 Pause.duration 额外加拍。
    """
    base = info["bpm"] or 120.0
    bpm = float(base)
    per_floor = {}
    speeds = {}
    for fl, kind, val, _st in info["speeds"]:
        if fl is None:
            continue
        # 同层取最后一个（与游戏一致）
        speeds[int(fl)] = (kind, val)
    extra = {}
    for fl, dur, _ct in info["pauses"]:
        if fl is None:
            continue
        extra[int(fl)] = float(dur or 0)

    total = 0.0
    n = info["floors"]
    for i in range(n):
        if i in speeds:
            kind, val = speeds[i]
            try:
                val = float(val)
            except (TypeError, ValueError):
                val = None
            if val:
                if kind == "x":
                    bpm *= val
                else:
                    bpm = val
        beat = 60.0 / bpm if bpm else 0.0
        t = beat * (1.0 + extra.get(i, 0.0))
        per_floor[i] = t
        total += t
    return bpm, total, len(speeds)


def main():
    lines = []
    files = []
    for dirpath, _dirs, names in os.walk(WORLDS):
        for nm in names:
            if nm.lower().endswith(".adofai"):
                files.append(os.path.join(dirpath, nm))
    files.sort()

    lines.append("=== Worlds 下 .adofai 一览（%d 个）===" % len(files))
    summary = {}
    for p in files:
        rel = os.path.relpath(p, WORLDS)
        info = scan(p)
        if "error" in info:
            lines.append("  %-60s  [PARSE ERROR] %s" % (rel, info["error"]))
            continue
        endbpm, total, nspeed = timeline(info)
        summary[p] = info
        lines.append("  %s" % rel)
        lines.append("      bpm=%-8s song=%-28s floors=%-5s events=%-5s SetSpeed=%d MultiPlanet=%d Pause=%d"
                     % (info["bpm"], info["song"], info["floors"], info["events"],
                        len(info["speeds"]), len(info["multiplanets"]), len(info["pauses"])))
        lines.append("      末态BPM=%-9.3f 实时总长=%.3f s（%.3f 分钟）" % (endbpm, total, total / 60.0))
        for fl, kind, val, st in info["speeds"]:
            lines.append("        SetSpeed floor=%-6s type=%-11s %s=%s" % (fl, st, "bpmMultiplier" if kind == "x" else "beatsPerMinute", val))
        for fl, pl in info["multiplanets"]:
            lines.append("        MultiPlanet floor=%-6s planets=%s" % (fl, pl))
        for fl, dur, ct in info["pauses"]:
            lines.append("        Pause floor=%-6s duration=%s ticks=%s" % (fl, dur, ct))

    # 成对比较：同名（去掉 _三球 后缀）的原谱 vs 换算谱
    lines.append("")
    lines.append("=== 原谱 / 换算谱 成对比较 ===")
    pairs = []
    for p, info in summary.items():
        d = os.path.dirname(p)
        nm = os.path.splitext(os.path.basename(p))[0]
        if os.path.basename(d).endswith("_三球"):
            src_dir = os.path.dirname(d)
            cand = os.path.join(src_dir, nm + ".adofai")
            pairs.append((cand, p))
    for a, b in sorted(pairs):
        if not os.path.exists(a):
            lines.append("  (缺原谱) %s" % a)
            continue
        ia, ib = summary.get(a) or scan(a), summary.get(b) or scan(b)
        if "error" in ia or "error" in ib:
            continue
        _, ta, _ = timeline(ia)
        _, tb, _ = timeline(ib)
        lines.append("  %s" % os.path.relpath(b, WORLDS))
        lines.append("      原谱 bpm=%s 实时=%.3f s | 换算 bpm=%s 实时=%.3f s | 比值=%.4f"
                     % (ia["bpm"], ta, ib["bpm"], tb, (tb / ta) if ta else 0))
        lines.append("      原谱 SetSpeed=%d 换算 SetSpeed=%d" % (len(ia["speeds"]), len(ib["speeds"])))

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", OUT, len(lines), "lines")


if __name__ == "__main__":
    main()
