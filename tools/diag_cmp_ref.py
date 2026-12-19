# -*- coding: utf-8 -*-
"""决定性对拍：
 1) 模组产物 vs 参考实现产物 —— SetSpeed / Twirl / MultiPlanet / Hold 的 floor 与数值是否一致（判断移植是否忠实）；
 2) 原运镜 vs 生成运镜 —— rotation / relativeTo 的字段统计（判断「少了旋转」）。"""
import json
import sys
from collections import Counter


def load(p):
    with open(p, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def ev(d, t):
    return [x for x in (d.get("actions") or []) if x.get("eventType") == t]


def key_setspeed(x):
    return (x.get("floor"), x.get("speedType"), round(float(x.get("bpmMultiplier", 0)), 4),
            round(float(x.get("beatsPerMinute", 0)), 3))


def main():
    mod_path, ref_path, a_path = sys.argv[1], sys.argv[2], sys.argv[3]
    mod = load(mod_path)
    ref = load(ref_path)
    a = load(a_path)

    print("=" * 72)
    print("① 模组产物 vs 参考产物 —— 事件表对拍")
    for t in ("SetSpeed", "Twirl", "MultiPlanet", "Hold"):
        me = ev(mod, t)
        re_ = ev(ref, t)
        if t == "SetSpeed":
            ms = sorted(set(map(key_setspeed, me)))
            rs = sorted(set(map(key_setspeed, re_)))
            print("  SetSpeed 模组 %d 条 / 参考 %d 条 ; 集合相同=%s" % (len(me), len(re_), ms == rs))
            if ms != rs:
                print("     只在模组：%s" % [x for x in ms if x not in rs][:8])
                print("     只在参考：%s" % [x for x in rs if x not in ms][:8])
        else:
            mf = sorted(x.get("floor") for x in me)
            rf = sorted(x.get("floor") for x in re_)
            print("  %-12s 模组 %d 条 / 参考 %d 条 ; floor 相同=%s" % (t, len(me), len(re_), mf == rf))
            if mf != rf:
                print("     模组:%s" % mf[:30])
                print("     参考:%s" % rf[:30])

    print("=" * 72)
    print("② 原运镜(A) vs 生成运镜(模组产物) —— 旋转 / 相对目标")
    for tag, d in (("A 原谱", a), ("模组产物", mod)):
        mc = ev(d, "MoveCamera")
        rot = Counter(str(x.get("rotation", "<无>")) for x in mc)
        rel = Counter(str(x.get("relativeTo", "<无>")) for x in mc)
        print("  [%s] MoveCamera %d 个" % (tag, len(mc)))
        print("       有 rotation 的 = %d ; rotation 取值分布 = %s" % (sum(1 for x in mc if "rotation" in x), dict(rot)))
        print("       relativeTo 分布 = %s" % dict(rel))


if __name__ == "__main__":
    main()
