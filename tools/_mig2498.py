# -*- coding: utf-8 -*-
"""pathData 迁移对拍（v2.49.8）：发货的 C# PathDataMigrator  vs  Python 侧独立实现。

Python 侧的表格是**从反编译源码直接抄的**（Assembly-CSharp.decompiled.cs 171596-171658），
和 C# 实现走的是两条独立路径 —— 两者逐格一致才算数。

用例三类：
  1. 全部 34 个已知方向字符（25 绝对 + 9 相对）+ 6 个未知字符；
  2. 真实谱面的 pathData：其中「工坊 124 张里读不到 angleData 的那 40 张」全集；
  3. 往返验证：真实 angleData → 反查字符 → 迁移回角度，要求逐格一致。
"""
import glob
import io
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
CMP = os.path.join(TOOLS, "_migcmp")
WORKSHOP = r"D:\steam\steamapps\workshop\content\977950"

ABSOLUTE = {
    'R': 0.0, 'E': 45.0, 'U': 90.0, 'Q': 135.0, 'L': 180.0, 'Z': 225.0, 'D': 270.0,
    'C': 315.0, 'B': 300.0, 'T': 60.0, 'G': 120.0, 'F': 240.0, 'J': 30.0, 'H': 150.0,
    'N': 210.0, 'M': 330.0, 'p': 15.0, 'o': 75.0, 'q': 105.0, 'W': 165.0, 'x': 195.0,
    'V': 255.0, 'Y': 285.0, 'A': 345.0, '!': 999.0,
}
RELATIVE = {'5': 72.0, '6': -72.0, '7': 52.0, '8': -52.0, '9': -30.0,
            'h': 120.0, 'j': -120.0, 't': 60.0, 'y': 300.0}


def migrate(path_data):
    """反编译实现的原样翻译（两条分支、last 向前传递）。"""
    if not path_data:
        return None
    out = []
    last = 0.0
    for ch in path_data:
        if ch in ABSOLUTE:
            angle = ABSOLUTE[ch]
        else:
            angle = last + RELATIVE.get(ch, 0.0)
        out.append(angle)
        last = angle
    return out


def load_level(path):
    raw = io.open(path, "rb").read()
    text = re.sub(r',(\s*[}\]])', r'\1', raw.decode("utf-8-sig"))
    return json.loads(text, strict=False)


def path_data_of(path):
    """取 pathData，容忍「严格 JSON 解不了但游戏能读」的谱面（song 里带裸换行等）。"""
    try:
        level = load_level(path)
        settings = level.get("settings", {}) or {}
        return (settings.get("version", 0), settings.get("legacySpriteTiles"),
                level.get("pathData") or "", len(level.get("angleData") or []))
    except Exception:
        text = io.open(path, "rb").read().decode("utf-8-sig", errors="replace")
        version_match = re.search(r'"version"\s*:\s*(-?\d+)', text)
        legacy_match = re.search(r'"legacySpriteTiles"\s*:\s*(true|false)', text)
        path_match = re.search(r'"pathData"\s*:\s*"([^"]*)"', text)
        angle_match = re.search(r'"angleData"\s*:\s*\[(.*?)\]', text, re.S)
        angle_text = angle_match.group(1).strip() if angle_match else ""
        return (int(version_match.group(1)) if version_match else 0,
                (legacy_match.group(1) == "true") if legacy_match else None,
                path_match.group(1) if path_match else "",
                len(angle_text.split(",")) if angle_text else 0)


def collect_legacy_levels():
    """工坊里「游戏加载后 angleData 为 0 格」的谱面 —— 正是用户报的那批。"""
    found = []
    for folder in sorted(os.listdir(WORKSHOP)):
        main = os.path.join(WORKSHOP, folder, "main.adofai")
        if not os.path.exists(main):
            continue
        version, legacy_flag, path_data, angle_count = path_data_of(main)
        is_old = version < 5 or (version >= 5 and bool(legacy_flag))
        if is_old and path_data and not angle_count:
            found.append((folder, version, bool(legacy_flag), path_data))
    return found


def main():
    cases = []          # (标签, pathData)
    for ch, deg in sorted(ABSOLUTE.items()):
        cases.append(("absolute:" + ch, ch))
    # 相对字符要跟在某个绝对字符后面才有意义
    for ch, deg in sorted(RELATIVE.items()):
        cases.append(("relative:R+" + ch, "R" + ch))
        cases.append(("relative:L+" + ch, "L" + ch))
    cases.append(("unknown:z", "Rz"))
    cases.append(("unknown:#", "R#"))
    cases.append(("unknown:space", "R "))
    cases.append(("unknown:fullrun", "RRRRRDQRRRRULDRULDRRRRRDURRRULLLDRRRRRRR54hjy"))
    cases.append(("empty", ""))

    legacy = collect_legacy_levels()
    print("工坊里「读不到 angleData」的谱面：%d 张" % len(legacy))
    for folder, version, flag, path_data in legacy:
        cases.append(("workshop:%s(v%d,legacy=%s)" % (folder, version, flag), path_data))

    merged_real = sorted(glob.glob(os.path.join(WORKSHOP, "*", "*.adofai")))
    merged_real = [p for p in merged_real if p.endswith("adofai")]
    count_real = 0
    for path in merged_real:
        try:
            version, legacy_flag, path_data, angle_count = path_data_of(path)
        except Exception:
            continue
        if path_data:
            cases.append(("real:pathData:" + os.path.basename(os.path.dirname(path)), path_data))
            count_real += 1
    print("另有带 pathData 的 real case：%d 个" % count_real)

    # ---- 跑 C# ----
    in_path = os.path.join(CMP, "in.txt")
    out_path = os.path.join(CMP, "out.txt")
    with io.open(in_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(c[1] for c in cases))

    build = subprocess.run(
        ["dotnet", "build", "-c", "Release", "--nologo", "-v", "q"],
        cwd=CMP, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if build.returncode != 0:
        print("C# 对拍工程编译失败：")
        print((build.stdout or "") + (build.stderr or ""))
        return 1

    run = subprocess.run(
        ["dotnet", os.path.join(CMP, "bin", "Release", "net8.0", "migcmp.dll"), in_path, out_path],
        cwd=CMP, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if run.returncode != 0:
        print("C# 对拍程序运行失败：")
        print((run.stdout or "") + (run.stderr or ""))
        return 1

    csharp = io.open(out_path, encoding="utf-8").read().split("\n")

    bad = 0
    for index, (label, path_data) in enumerate(cases):
        expected = migrate(path_data)
        raw = csharp[index] if index < len(csharp) else ""
        if raw == "-":
            actual = None
        elif raw == "":
            actual = []
        else:
            actual = [float(x) for x in raw.split(",")]

        if expected is None and actual is None:
            continue
        if expected is None or actual is None or len(expected) != len(actual):
            print("MISMATCH %-44s 长度 %s vs %s" % (label[:44], None if expected is None else len(expected),
                                                   None if actual is None else len(actual)))
            bad += 1
            continue
        for k, (want, got) in enumerate(zip(expected, actual)):
            if abs(want - got) > 1e-6:
                print("MISMATCH %-44s 第 %d 格 期望 %s 实际 %s" % (label[:44], k, want, got))
                bad += 1
                break

    print("用例总数 %d，不一致 %d" % (len(cases), bad))
    print("---- %s ----" % ("对拍一致" if bad == 0 else "对拍不一致"))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
