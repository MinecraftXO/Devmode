# -*- coding: utf-8 -*-
"""作者运镜整段接管：判据普查（v2.49.8）。

镜像 C# 的 CameraAudit.IsFramingCamera / IsAuthorCameraInCharge：
    阈值 = BaseOrthoSize(5) × 100/100 × Margin(0.8) = 4.0 格
    某条 MoveCamera 命中任一条 → 这张谱算「作者在演出」：
      ① position 模长 ≥ 4.0（拉远看全景；某一分量为 null 时该轴不参与 → 判不了，跳过）
      ② rotation ≠ 0（|rotation| > 0.01）
      ③ relativeTo 存在且不是 Player（大小写不敏感）
模组自己生成的跟球事件恒为 relativeTo=Player + position=[0,0] + 无 rotation → 不会被误判。
"""
import io
import json
import math
import os
import re
import sys
from collections import Counter

WORKSHOP = r"D:\steam\steamapps\workshop\content\977950"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
THRESHOLD = 5.0 * 100.0 / 100.0 * 0.8


def load(path):
    raw = io.open(path, "rb").read()
    text = re.sub(r',(\s*[}\]])', r'\1', raw.decode("utf-8-sig"))
    return json.loads(text, strict=False)


def events_of(path):
    """返回 (events, 解析方式)。正则兜底只为拿到 eventType/relativeTo/position/rotation 这几项。"""
    try:
        level = load(path)
        return level.get("actions", []) or [], "json"
    except Exception:
        text = io.open(path, "rb").read().decode("utf-8-sig", errors="replace")
        blocks = re.findall(r'\{[^{}]*"eventType"\s*:\s*"MoveCamera"[^{}]*\}', text, re.S)
        events = []
        for block in blocks:
            item = {"eventType": "MoveCamera"}
            rel = re.search(r'"relativeTo"\s*:\s*"([^"]*)"', block)
            if rel:
                item["relativeTo"] = rel.group(1)
            pos = re.search(r'"position"\s*:\s*\[([^\]]*)\]', block)
            if pos:
                parts = [p.strip() for p in pos.group(1).split(",")]
                item["position"] = [None if p == "null" else float(p) for p in parts]
            rot = re.search(r'"rotation"\s*:\s*(-?[\d.eE+]+)', block)
            if rot:
                item["rotation"] = float(rot.group(1))
            events.append(item)
        return events, "regex"


def far(item):
    pos = item.get("position")
    if not isinstance(pos, list) or len(pos) < 2:
        return False
    if pos[0] is None or pos[1] is None:
        return False          # 只给一轴 → 判不了，保留作者意图
    return math.hypot(float(pos[0]), float(pos[1])) >= THRESHOLD


def rotated(item):
    value = item.get("rotation")
    if value is None:
        return False
    try:
        return abs(float(value)) > 0.01
    except (TypeError, ValueError):
        return False


def non_player(item):
    rel = item.get("relativeTo")
    return bool(rel) and "player" not in str(rel).lower()


def classify(item):
    reasons = []
    if far(item):
        reasons.append("拉远")
    if rotated(item):
        reasons.append("旋转")
    if non_player(item):
        reasons.append("非跟球")
    return reasons


def survey(paths, title):
    print("=== %s ===" % title)
    rows = []
    for path in paths:
        try:
            events, how = events_of(path)
        except Exception as exc:
            print("  跳过 %s（%s）" % (path, str(exc)[:40]))
            continue
        cameras = [e for e in events
                   if isinstance(e, dict) and str(e.get("eventType", "")).lower() == "movecamera"]
        if not cameras:
            rows.append((path, 0, None, Counter(), how))
            continue
        all_reasons = Counter()
        hit = False
        for item in cameras:
            reasons = classify(item)
            if reasons:
                hit = True
                all_reasons.update(reasons)
        rows.append((path, len(cameras), hit, all_reasons, how))

    with_cam = [r for r in rows if r[1] > 0]
    author = [r for r in with_cam if r[2]]
    print("谱面 %d 张：有运镜 %d，没运镜 %d" % (len(rows), len(with_cam), len(rows) - len(with_cam)))
    print("有运镜的里面，判为「作者在演出」→ 体检只看不改：%d / %d" % (len(author), len(with_cam)))
    total = Counter()
    for row in author:
        total.update(row[3])
    print("命中原因合计：%s" % dict(total))
    print("")
    for path, count, hit, reasons, how in sorted(author, key=lambda r: -r[1]):
        name = os.path.basename(os.path.dirname(path))
        print("   %-42s 运镜 %-4d %s" % (name[:42], count, dict(reasons)))
    return rows


def main():
    workshop = sorted(p for p in
                      (os.path.join(WORKSHOP, d, "main.adofai") for d in os.listdir(WORKSHOP))
                      if os.path.exists(p))
    survey(workshop, "创意工坊 %d 张" % len(workshop))

    worlds = sorted(p for p in
                    (os.path.join(WORLDS, d, "main.adofai") for d in os.listdir(WORLDS))
                    if os.path.exists(p))
    if worlds:
        print("")
        survey(worlds, "自己的关卡库 %d 张" % len(worlds))
    return 0


if __name__ == "__main__":
    sys.exit(main())
