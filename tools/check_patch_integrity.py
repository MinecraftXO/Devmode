# -*- coding: utf-8 -*-
"""修正后完整性核对：除了预期的 repetitions / interval，其它字段一个都不能变。

用法：python tools/check_patch_integrity.py <修正前备份.adofai> <修正后.adofai>
"""
import json
import sys
from collections import Counter


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def main():
    before, after = load(sys.argv[1]), load(sys.argv[2])
    ok = True

    if set(before) != set(after):
        ok = False
        print("!! 顶层键不同：%s" % (set(before) ^ set(after)))
    else:
        print("顶层键一致：%s" % sorted(before))

    if before.get("settings") != after.get("settings"):
        ok = False
        print("!! settings 变了")
    else:
        print("settings 未变（bpm=%s）" % after.get("settings", {}).get("bpm"))

    if before.get("angleData") != after.get("angleData"):
        ok = False
        print("!! angleData 变了")
    else:
        print("angleData 未变（%d 格）" % len(after.get("angleData") or []))

    ba, aa = before["actions"], after["actions"]
    if len(ba) != len(aa):
        ok = False
        print("!! 事件数量不同：%d -> %d" % (len(ba), len(aa)))
    else:
        print("事件数量一致：%d" % len(aa))
    ha = Counter(a.get("eventType") for a in ba)
    hb = Counter(a.get("eventType") for a in aa)
    if ha != hb:
        ok = False
        print("!! 事件类型直方图不同")
    else:
        print("事件类型直方图一致（%d 种）" % len(ha))

    # 逐条比对：除 repetitions / interval 外，其余键值必须完全相同
    changed_keys = Counter()
    diffs = []
    for i, (x, y) in enumerate(zip(ba, aa)):
        if set(x) != set(y):
            ok = False
            diffs.append((i, "键集合", set(x) ^ set(y)))
            continue
        for k in x:
            if x[k] != y.get(k):
                if k in ("repetitions", "interval"):
                    changed_keys[k] += 1
                else:
                    ok = False
                    diffs.append((i, k, x[k], y.get(k)))
    print("预期内的改动：%s（共 %d 处）" % (dict(changed_keys), sum(changed_keys.values())))
    if diffs:
        print("!! 预期外的改动 %d 处：%s" % (len(diffs), diffs[:8]))
    else:
        print("除 repetitions / interval 外无任何字段变化")

    print("完整性：%s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
