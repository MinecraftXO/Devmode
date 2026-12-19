# -*- coding: utf-8 -*-
"""v2.44.0 重复事件换算的离线自测。

把 C# 里 ScaleRepeats 的判定规则镜像成 Python，跑在真实源谱上：
  · 修复后（preserve=True）：repetitions 原样保留、Beat 型 interval ×rate
  · 修复前（preserve=False，参考算法行为）：repetitions ×rate、interval 原样
然后：
  1) 用 tools/verify_repeat_fix.py 校验「修复后」产物（应通过）
  2) 同一校验跑「修复前」产物（应不通过 —— 证明校验能抓到这次的缺陷）
  3) 单独比「复制偏移」：每个重复块把事件复制到哪些「源谱拍位置」，
     两边必须完全一致（次数相同 + 间距换算正确）

用法：python tools/test_repeat_fix.py <源谱.adofai> [rate]
"""
import copy
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
PY = sys.executable
DEFAULT_RATE = 2.0 / 3.0


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def save(d, p):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)


def is_floor_mode(a):
    return "floor" in str(a.get("repeatType", "")).lower()


def scale_numeric(v, factor):
    """镜像 C# 的 ScaleNumeric：整数且缩放后仍为整数 → 保持整数形态，否则 double。"""
    scaled = float(v) * factor
    if isinstance(v, int):
        r = round(scaled)
        if abs(scaled - r) < 1e-9:
            return int(r)
    return scaled


def simulate(src, rate, preserve):
    d = copy.deepcopy(src)
    for a in d["actions"]:
        if a.get("eventType") != "RepeatEvents":
            continue
        if preserve:
            # 新逻辑：次数不动；只有「按拍」的 interval 换算
            if not is_floor_mode(a):
                a["interval"] = scale_numeric(a.get("interval", 1), rate)
        else:
            # 旧逻辑（参考算法）：次数乘 rate，interval 不动
            if "repetitions" in a:
                a["repetitions"] = scale_numeric(a["repetitions"], rate)
    return d


def copies_in_src_beats(d, rate):
    """每个重复块复制出的「源谱拍位置」集合（把成品产物按 1/rate 折回源谱拍）。"""
    out = {}
    for a in d["actions"]:
        if a.get("eventType") != "RepeatEvents":
            continue
        reps = int(float(a.get("repetitions", 1)))
        iv = float(a.get("interval", 1) or 1)
        if is_floor_mode(a):
            offsets = [round(k * iv, 4) for k in range(1, reps + 1)]  # 格单位，直接比
        else:
            offsets = [round(k * iv / rate, 4) for k in range(1, reps + 1)]
        key = (a["floor"], a.get("floorCount"), a.get("repeatType"))
        out.setdefault(key, []).extend(offsets)
    for k in out:
        out[k].sort()
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    src_path = sys.argv[1]
    rate = float(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_RATE
    src = load(src_path)

    tmp = os.path.join(PROJECT, ".workbuddy", "_tmp")
    os.makedirs(tmp, exist_ok=True)
    new_path = os.path.join(tmp, "sim_preserve_repeats.adofai")
    old_path = os.path.join(tmp, "sim_reference_repeats.adofai")
    save(simulate(src, rate, True), new_path)
    save(simulate(src, rate, False), old_path)

    ok = True

    print("=" * 74)
    print("1) 用 verify_repeat_fix.py 校验【修复后】产物（期望通过）")
    r = subprocess.run([PY, os.path.join(HERE, "verify_repeat_fix.py"), src_path, new_path, str(rate)],
                       capture_output=True, text=True, encoding="utf-8")
    print(r.stdout.rstrip())
    if r.returncode != 0:
        ok = False
        print("   !! 期望通过，实际未通过")

    print()
    print("=" * 74)
    print("2) 同一校验跑【修复前】产物（期望不通过 —— 证明校验能抓到缺陷）")
    r2 = subprocess.run([PY, os.path.join(HERE, "verify_repeat_fix.py"), src_path, old_path, str(rate)],
                        capture_output=True, text=True, encoding="utf-8")
    lines = [l for l in r2.stdout.splitlines() if l.startswith(("A.", "B.", "D.", "E.", "   !!"))]
    print("\n".join(lines))
    if r2.returncode == 0:
        ok = False
        print("   !! 期望不通过，实际通过了（校验太弱）")

    print()
    print("=" * 74)
    print("3) 复制偏移（按源谱拍折算）逐块比对")
    cs = copies_in_src_beats(src, 1.0)
    cn = copies_in_src_beats(load(new_path), rate)
    co = copies_in_src_beats(load(old_path), rate)
    same_new = sum(1 for k in cs if cs[k] == cn.get(k))
    same_old = sum(1 for k in cs if cs[k] == co.get(k))
    print("   块数 %d：修复后与源谱一致 %d 个；修复前与源谱一致 %d 个"
          % (len(cs), same_new, same_old))
    tot_src = sum(len(v) for v in cs.values())
    tot_new = sum(len(v) for v in cn.values())
    tot_old = sum(len(v) for v in co.values())
    print("   复制份数总计：源谱 %d / 修复后 %d / 修复前 %d" % (tot_src, tot_new, tot_old))
    if same_new != len(cs) or tot_src != tot_new:
        ok = False
        print("   !! 修复后的复制偏移与源谱不一致")
    if same_old == len(cs):
        ok = False
        print("   !! 修复前竟与源谱一致（说明源谱本来就没有这个问题？）")

    print("=" * 74)
    print("结论：%s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
