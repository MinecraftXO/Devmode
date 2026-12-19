# -*- coding: utf-8 -*-
"""按节奏相关事件对拍两张谱面：angleData 长度、SetSpeed、Hold、midspin、MoveCamera、事件直方图。"""
import json
import sys
from collections import Counter


def load(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def summarize(path):
    d = load(path)
    angles = d.get("angleData") or []
    actions = d.get("actions") or []
    decos = d.get("decorations") or []
    settings = d.get("settings") or {}
    info = {}
    info["path"] = path
    info["angle_count"] = len(angles)
    info["pathData_len"] = len(d.get("pathData") or "")
    info["midspin"] = sum(1 for a in angles if a == 999)
    info["bpm"] = settings.get("bpm")
    info["offset"] = settings.get("offset")
    info["actions_total"] = len(actions)
    info["decos_total"] = len(decos)
    types = Counter(a.get("eventType") for a in actions)
    info["action_types"] = dict(types)
    deco_types = Counter(x.get("eventType") for x in decos)
    info["deco_types"] = dict(deco_types)
    # SetSpeed
    ss = []
    for a in actions:
        if a.get("eventType") == "SetSpeed":
            ss.append((a.get("floor"), a.get("speedType"), a.get("bpmMultiplier"), a.get("beatsPerMinute")))
    info["setspeed"] = ss
    # Hold
    hs = []
    for a in actions:
        if a.get("eventType") == "Hold":
            hs.append((a.get("floor"), json.dumps(a.get("duration"), sort_keys=True)))
    info["hold"] = hs
    # MoveCamera
    mc = []
    for a in actions:
        if a.get("eventType") == "MoveCamera":
            mc.append((a.get("floor"), a.get("zoom"), a.get("duration"), a.get("relativeTo")))
    info["movecamera_count"] = len(mc)
    info["movecamera_head"] = mc[:6]
    info["movecamera_tail"] = mc[-3:]
    return info


def show(tag, info, with_events=True):
    print("---- %s ----" % tag)
    for k in ("angle_count", "pathData_len", "midspin", "bpm", "offset",
              "actions_total", "decos_total", "movecamera_count"):
        print("  %-18s = %s" % (k, info[k]))
    print("  action_types       = %s" % json.dumps(info["action_types"], ensure_ascii=False, sort_keys=True))
    print("  deco_types         = %s" % json.dumps(info["deco_types"], ensure_ascii=False, sort_keys=True))
    if with_events:
        print("  SetSpeed(%d)        = %s" % (len(info["setspeed"]), info["setspeed"][:20]))
        print("  Hold(%d)            = %s" % (len(info["hold"]), info["hold"][:20]))
        print("  MoveCamera head    = %s" % (info["movecamera_head"],))
        print("  MoveCamera tail    = %s" % (info["movecamera_tail"],))


def main():
    a = summarize(sys.argv[1])
    b = summarize(sys.argv[2])
    show("A = " + a["path"], a)
    show("B = " + b["path"], b)
    print("---- DIFF ----")
    for k in ("angle_count", "midspin", "bpm", "actions_total", "decos_total", "movecamera_count"):
        if a[k] != b[k]:
            print("  %-18s A=%s  B=%s   <<< 不同" % (k, a[k], b[k]))
        else:
            print("  %-18s %s (相同)" % (k, a[k]))
    sa = set(a["setspeed"])
    sb = set(b["setspeed"])
    if sa != sb:
        print("  SetSpeed 差异：只在A=%s  只在B=%s" % (sorted(sa - sb)[:10], sorted(sb - sa)[:10]))
    else:
        print("  SetSpeed 完全一致 (%d 条)" % len(sa))


if __name__ == "__main__":
    main()
