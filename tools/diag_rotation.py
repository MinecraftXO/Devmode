# -*- coding: utf-8 -*-
"""摊开 settings 全字段 + 统计角度/转角/旋转相关事件（Twirl / midspin / angleOffset）。"""
import json
import sys
from collections import Counter


def load(p):
    with open(p, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def norm(delta):
    d = delta % 360.0
    if d > 180.0:
        d -= 360.0
    return round(d, 3)


def angles(d):
    return [float(x) for x in (d.get("angleData") or [])]


def report(tag, path):
    d = load(path)
    a = angles(d)
    st = d.get("settings") or {}
    print("=" * 70)
    print("[%s] %s" % (tag, path))
    print("  settings 字段：")
    for k in sorted(st.keys()):
        v = st[k]
        if isinstance(v, str) and len(v) > 60:
            v = v[:57] + "..."
        print("     %-24s = %r" % (k, v))
    print("  angleData 格数 = %d ; midspin(999) = %d" % (len(a), sum(1 for x in a if x == 999)))
    distinct = sorted(set(x for x in a if x != 999))
    print("  不同角度值 (%d 个) = %s" % (len(distinct), distinct[:40]))
    # 转角统计
    turns = []
    for i in range(1, len(a)):
        if a[i] == 999 or a[i - 1] == 999:
            continue
        turns.append(norm(a[i] - a[i - 1]))
    tc = Counter(turns)
    print("  转角分布 (共 %d 个可测转角)：%s" % (len(turns), dict(sorted(tc.items(), key=lambda kv: -kv[1]))))
    # 旋转类事件
    acts = d.get("actions") or []
    tw = [x.get("floor") for x in acts if x.get("eventType") == "Twirl"]
    mp = [(x.get("floor"), x.get("planets")) for x in acts if x.get("eventType") == "MultiPlanet"]
    print("  Twirl(旋转) 事件 %d 个，floor=%s" % (len(tw), tw[:40]))
    print("  MultiPlanet 事件 %d 个：%s" % (len(mp), mp[:10]))
    # 事件里带 rotation / angleOffset 的
    rot_keys = Counter()
    for x in acts:
        for k in ("rotation", "angleOffset", "direction", "speedType"):
            if k in x:
                rot_keys[x.get("eventType") + "." + k] += 1
    print("  含 rotation/angleOffset 的字段统计：%s" % dict(rot_keys))
    return {"path": path, "n": len(a), "mid": sum(1 for x in a if x == 999),
            "distinct": distinct, "turns": dict(tc), "twirls": tw, "multiplanet": mp,
            "angleOffset": st.get("angleOffset"), "settings": st}


def main():
    a = report("A 原始/2球", sys.argv[1])
    b = report("B 成品/3球", sys.argv[2])
    print("=" * 70)
    print("对比：angleOffset  A=%r  B=%r" % (a["angleOffset"], b["angleOffset"]))
    print("对比：Twirl 数    A=%d  B=%d ；floor 相同=%s" % (len(a["twirls"]), len(b["twirls"]), a["twirls"] == b["twirls"]))
    print("对比：midspin     A=%d  B=%d" % (a["mid"], b["mid"]))


if __name__ == "__main__":
    main()
