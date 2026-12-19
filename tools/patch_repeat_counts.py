# -*- coding: utf-8 -*-
"""把已有产物里的「重复事件」修正成 v2.44.0 的口径（次数还原为源谱值、Beat 型 interval ×rate）。

背景：v2.43.0 及更早的产物把 repetitions 乘了 rate（少 1/3 次），磁盘上的 main.adofai 里仍是旧数据。
关卡编辑器读的是**文件**，所以修正这份文件后不用重启游戏就能看到红旋转回来。

安全约定：
  · 先备份目标为 <目标>.bak_YYYYmmdd_HHMMSS（沿用游戏目录里的 .bak_ 约定）
  · 只改 RepeatEvents 的 repetitions / interval，其余字段与结构原样保留
  · 分组按 (floor, floorCount, repeatType)，同组内按出现顺序一一配对（模组未重排事件）

用法：python tools/patch_repeat_counts.py <源谱.adofai> <待修正的产物.adofai> [rate]
"""
import json
import os
import shutil
import sys
import time

DEFAULT_RATE = 2.0 / 3.0


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def group_key(a):
    return (a["floor"], a.get("floorCount"), a.get("repeatType"))


def is_floor_mode(a):
    return "floor" in str(a.get("repeatType", "")).lower()


def groups(d, only_events=True):
    out = {}
    for a in d["actions"]:
        if a.get("eventType") == "RepeatEvents":
            out.setdefault(group_key(a), []).append(a)
    return out


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src_path, dst_path = sys.argv[1], sys.argv[2]
    rate = float(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_RATE

    src, dst = load(src_path), load(dst_path)
    gs, gd = groups(src), groups(dst)
    if set(gs) != set(gd):
        print("分组不一致，拒绝写入：仅源有 %s / 仅产物有 %s"
              % (sorted(set(gs) - set(gd))[:5], sorted(set(gd) - set(gs))[:5]))
        return 1

    fixed_reps = fixed_iv = 0
    for k in gs:
        for a, b in zip(gs[k], gd[k]):
            if a.get("repetitions") != b.get("repetitions"):
                b["repetitions"] = a["repetitions"]
                fixed_reps += 1
            if not is_floor_mode(a):
                src_iv = a.get("interval", 1)
                if src_iv is not None:
                    want = round(float(src_iv) * rate, 7)
                    got = float(b.get("interval", 1) or 1)
                    if abs(got - want) > 1e-6:
                        b["interval"] = want
                        fixed_iv += 1

    if fixed_reps == 0 and fixed_iv == 0:
        print("无需修改：%s 的重复事件已符合 v2.44.0 口径" % dst_path)
        return 0

    backup = "%s.bak_%s" % (dst_path, time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(dst_path, backup)
    with open(dst_path, "w", encoding="utf-8") as f:
        json.dump(dst, f, ensure_ascii=False)
    print("已修正 %s" % dst_path)
    print("  备份：%s" % backup)
    print("  repetitions 还原：%d 个块；interval 换算：%d 个块（rate=%g）" % (fixed_reps, fixed_iv, rate))
    return 0


if __name__ == "__main__":
    sys.exit(main())
