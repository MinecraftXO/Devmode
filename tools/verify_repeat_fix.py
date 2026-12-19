# -*- coding: utf-8 -*-
"""验证「重复事件」换算是否正确（v2.44.0 起：repetitions 次数原样保留，Beat 型 interval 乘 rate）。

用法：
    python tools/verify_repeat_fix.py <源谱.adofai> <换算后.adofai> [rate]
未给 rate 时按 2->3 球取 2/3。

注意：块身份用 (floor, floorCount, repeatType)，**不含 interval**（interval 正是要被换算的字段）；
同一 floor 上可能有多个重复块，所以按分组比对「排序后的多重集」，不做一一配位。

检查项：
  A. 每个分组的 repetitions 多重集必须与源谱完全一致（v2.44.0 的核心要求）
  B. 产物里不应再出现小数 repetitions（旧版会把 128 变成 85.33）
  C. Beat 型分组的 interval 多重集应 = 源谱 ×rate；Floor 型应原样不变
  D. Twirl 事件数量应一致
  E. 被重复事件复制出来的 Twirl 拷贝数（源谱 vs 产物，同一口径）应一致
"""
import sys
import json

DEFAULT_RATE = 2.0 / 3.0
TOL = 1e-3


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def group_key(a):
    return (a["floor"], a.get("floorCount"), a.get("repeatType"))


def is_floor_mode(a):
    return "floor" in str(a.get("repeatType", "")).lower()


def groups(d):
    out = {}
    for a in d["actions"]:
        if a.get("eventType") == "RepeatEvents":
            out.setdefault(group_key(a), []).append(a)
    return out


def reps_of(blocks):
    return sorted(int(float(b.get("repetitions", 1))) for b in blocks)


def intervals_of(blocks):
    return sorted(round(float(b.get("interval", 1) or 1), 6) for b in blocks)


def twirl_floors(d):
    return sorted(a["floor"] for a in d["actions"] if a.get("eventType") == "Twirl")


def extra_twirl_copies(d):
    """同一口径（与 tools/repeat_twirl.py 一致）：每个重复块区间内盖住的 Twirl 数 × repetitions。"""
    tw = twirl_floors(d)
    total = 0
    for a in d["actions"]:
        if a.get("eventType") != "RepeatEvents":
            continue
        f = a["floor"]
        fc = a.get("floorCount", 1)
        inside = len([t for t in tw if f <= t <= f + fc])
        if inside:
            total += inside * int(float(a.get("repetitions", 1)))
    return total


def cmp_multiset(actual, expected, tol):
    if len(actual) != len(expected):
        return False
    return all(abs(a - e) <= tol for a, e in zip(sorted(actual), sorted(expected)))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    src_path, prod_path = sys.argv[1], sys.argv[2]
    rate = float(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_RATE

    src, prod = load(src_path), load(prod_path)
    gs, gp = groups(src), groups(prod)
    ok = True

    print("源谱  : %s" % src_path)
    print("产物  : %s" % prod_path)
    print("rate  : %g" % rate)
    print("-" * 70)

    only_src = sorted(set(gs) - set(gp))
    only_prod = sorted(set(gp) - set(gs))
    common = sorted(set(gs) & set(gp))
    print("分组（floor, floorCount, repeatType）：源 %d / 产物 %d（仅源有 %d，仅产物有 %d）"
          % (len(gs), len(gp), len(only_src), len(only_prod)))
    if only_src or only_prod:
        ok = False
        print("   !! 分组集合不一致：仅源有 %s / 仅产物有 %s" % (only_src[:5], only_prod[:5]))

    # A
    bad_a = [(k, reps_of(gs[k]), reps_of(gp[k])) for k in common if reps_of(gs[k]) != reps_of(gp[k])]
    if bad_a:
        ok = False
        print("A. !! %d 个分组的 repetitions 与源谱不一致：" % len(bad_a))
        for k, s, p in bad_a[:12]:
            print("      floor=%-5s type=%-6s src=%s prod=%s" % (k[0], k[2], s, p))
    else:
        print("A. OK 所有 %d 个分组的 repetitions 与源谱一致" % len(common))

    # B
    frac = [a for a in prod["actions"] if a.get("eventType") == "RepeatEvents"
            and isinstance(a.get("repetitions"), float)
            and abs(a["repetitions"] - round(a["repetitions"])) > 1e-9]
    if frac:
        ok = False
        print("B. !! 产物里还有 %d 个小数 repetitions：%s"
              % (len(frac), [(a["floor"], a.get("repetitions")) for a in frac[:5]]))
    else:
        print("B. OK 没有小数 repetitions")

    # C
    bad_c = []
    n_beat = n_floor = 0
    for k in common:
        if is_floor_mode({"repeatType": k[2]}):
            n_floor += 1
            exp = intervals_of(gs[k])
        else:
            n_beat += 1
            exp = [round(v * rate, 6) for v in intervals_of(gs[k])]
        if not cmp_multiset(intervals_of(gp[k]), exp, TOL):
            bad_c.append((k, exp, intervals_of(gp[k])))
    if bad_c:
        ok = False
        print("C. !! %d 个分组的 interval 不符预期（Beat %d 个应为 ×%g，Floor %d 个应不变）："
              % (len(bad_c), n_beat, rate, n_floor))
        for k, exp, got in bad_c[:8]:
            print("      floor=%-5s type=%-6s 期望=%s 实际=%s" % (k[0], k[2], exp, got))
    else:
        print("C. OK interval 全部符合预期（Beat 型 %d 个 ×%g，Floor 型 %d 个不变）"
              % (n_beat, rate, n_floor))

    # D
    ts, tp = twirl_floors(src), twirl_floors(prod)
    if len(ts) != len(tp) or ts != tp:
        ok = False
        print("D. !! Twirl 事件不一致：源 %d 个 / 产物 %d 个" % (len(ts), len(tp)))
        print("      仅源有：%s" % sorted(set(ts) - set(tp)))
        print("      仅产物有：%s" % sorted(set(tp) - set(ts)))
    else:
        print("D. OK Twirl 事件 %d 个、位置完全一致" % len(ts))

    # E
    es, ep = extra_twirl_copies(src), extra_twirl_copies(prod)
    if es != ep:
        ok = False
        print("E. !! 被重复复制出来的 Twirl 拷贝数：源 %d / 产物 %d（差 %d）" % (es, ep, ep - es))
    else:
        print("E. OK 被重复复制出来的 Twirl 拷贝数一致（%d 个）" % es)

    print("-" * 70)
    print("结论：%s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
