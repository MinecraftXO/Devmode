# -*- coding: utf-8 -*-
"""官谱事件提取器 —— 从 ADOFAI 官谱（游戏根目录裸文件，纯 JSON）按类型抽事件。

用法：
    python tools/extract_official_events.py <官谱路径|名字> [事件类型1 事件类型2 ...] [--floor 起,止] [--out 输出目录]

不带事件类型 = 列出全部事件类型的统计。
示例：
    python tools/extract_official_events.py "D:\\...\\CI-X" MoveCamera Flash
    python tools/extract_official_events.py CI-X --out tools/_extract
要点：
- 官谱是明文 JSON：事件在顶层 actions 数组、装饰在顶层 decorations 数组，无需 Unity 资源工具。
- 时间轴：angleOffset 是「格内时刻」（180° = 1 拍）；绝对拍 = 前缀拍数(第 i 格的累计拍) + angleOffset/180；
  秒 = (绝对拍 - BPM 偏移拍) * 60/BPM。含 SetSpeed 的段落秒数会偏（工具只按基准 BPM 估算，拍数永远准）。
- 官谱不存在 pathData 旧格式问题（都是 version>=5 的新格式，angleData 直接可用）。
"""
import json, re, sys, os, csv

def load_level(path):
    raw = open(path, encoding="utf-8-sig", errors="replace").read()
    txt = raw[raw.index("{"):]
    txt = re.sub(r",\s*([}\]])", r"\1", txt)  # 去尾逗号（官谱偶尔有）
    return json.loads(txt, strict=False)      # 容忍字符串里的裸控制符

def resolve_path(name):
    """裸名 -> 游戏根目录下的裸文件。"""
    if os.path.isfile(name):
        return name
    cand = os.path.join(r"D:\steam\steamapps\common\A Dance of Fire and Ice", name)
    if os.path.isfile(cand):
        return cand
    raise SystemExit("找不到官谱文件: %s" % name)

def prefix_beats(angles):
    """第 i 格的绝对拍数 = 前面所有格的拍数和；999(midspin) 不占拍。"""
    beats, out = 0.0, [0.0]
    prev = None
    for a in angles:
        a = float(a)
        if a == 999:
            out.append(beats)      # 中旋格不前进
            continue
        if prev is not None:
            pol = (prev % 360) + (a % 360)
            beats += 1.0 if abs(pol - 180) < 1e-6 else 0.5
        out.append(beats)
        prev = a
    return out

def main():
    argv = sys.argv[1:]
    # 先把带值 flags 及其值摘出来，剩下的才是位置参数（官谱路径 + 事件类型）
    VALUED = ("--floor", "--out")
    floor_lo, floor_hi, outdir = -1, 10**9, "."
    pos = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--floor" and i + 1 < len(argv):
            lo, hi = argv[i + 1].split(",")
            floor_lo, floor_hi = int(lo), int(hi)
            i += 2
        elif a == "--out" and i + 1 < len(argv):
            outdir = argv[i + 1]
            i += 2
        else:
            pos.append(a)
            i += 1
    if not pos:
        raise SystemExit(__doc__)
    path = resolve_path(pos[0])
    types = set(pos[1:])
    os.makedirs(outdir, exist_ok=True)

    d = load_level(path)
    name = os.path.basename(path.rstrip("\\/"))
    angles = d.get("angleData", [])
    pb = prefix_beats(angles)
    settings = d.get("settings", {}) or {}
    bpm = float(settings.get("bpm", 100) or 100)
    offset_beats = float(settings.get("offsetBeats", 0) or 0)
    print("谱面 %s  格数 %d  BPM %s  actions %d  decorations %d" % (
        name, len(angles), bpm, len(d.get("actions", [])), len(d.get("decorations", []))))

    acts = d.get("actions", [])
    from collections import Counter
    c = Counter(e.get("eventType") for e in acts)
    if not types:
        print("\n== 全部事件类型（--后可跟类型名提取）==")
        for t, n in c.most_common():
            print("  %-24s %5d" % (t, n))
        return

    rows = []
    for e in acts:
        t = e.get("eventType")
        if t not in types:
            continue
        f = int(e.get("floor", 0))
        if f < floor_lo or f > floor_hi:
            continue
        ao = float(e.get("angleOffset", 0) or 0)
        beat = pb[f] if f < len(pb) else 0.0
        abs_beat = beat + ao / 180.0
        sec = (abs_beat - offset_beats) * 60.0 / bpm
        rows.append({"floor": f, "absBeat": round(abs_beat, 3), "sec@baseBPM": round(sec, 2),
                     "eventType": t, "params": json.dumps({k: v for k, v in e.items()
                        if k not in ("floor", "eventType")}, ensure_ascii=False)})
    rows.sort(key=lambda r: (r["absBeat"], r["floor"]))

    out_csv = os.path.join(outdir, "%s_events.csv" % name)
    out_json = os.path.join(outdir, "%s_events.json" % name)
    with open(out_csv, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=["floor", "absBeat", "sec@baseBPM", "eventType", "params"])
        w.writeheader()
        w.writerows(rows)
    json.dump(rows, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    print("\n== 提取 %s ==" % (", ".join(sorted(types)) or "(all)"))
    for t in sorted(types):
        print("  %-22s %5d 条" % (t, c.get(t, 0)))
    for r in rows[:12]:
        print("  格%5d  %8.2f拍  %8.2fs  %s" % (r["floor"], r["absBeat"], r["sec@baseBPM"], r["params"][:90]))
    if len(rows) > 12:
        print("  ... 共 %d 条" % len(rows))
    print("输出:", out_csv, "和", out_json)

if __name__ == "__main__":
    main()
