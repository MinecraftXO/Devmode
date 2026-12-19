# -*- coding: utf-8 -*-
"""把整理后的角度数组写回 .adofai（只替换 "angleData" 那一段数组文本，其余字节原样保留）。

沿用模组自己的做法（Main.ReplaceAngleData）：定位 "angleData" 后的 '['，括号配平找配对 ']'，中间整段换新数组。
写前备份为 <目标>.bak_YYYYmmdd_HHmmss。

用法：python tools/apply_untangled_angles.py <目标.adofai> <角度列表.txt>
"""
import io
import json
import os
import shutil
import sys
import time


def find_angle_array_span(text):
    key = '"angleData"'
    i = text.find(key)
    if i < 0:
        raise SystemExit("找不到 angleData")
    j = text.find('[', i + len(key))
    if j < 0:
        raise SystemExit("angleData 后没有 [")
    depth = 0
    for t in range(j, len(text)):
        c = text[t]
        if c == '[':
            depth += 1
        elif c == ']':
            depth -= 1
            if depth == 0:
                return j, t
    raise SystemExit("angleData 数组括号不配对")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    target, angles_txt = sys.argv[1], sys.argv[2]

    with io.open(angles_txt, "r", encoding="utf-8-sig") as f:
        vals = [float(x) for x in f.read().split()]
    with io.open(target, "rb") as f:
        raw = f.read()
    has_bom = raw[:3] == b"\xef\xbb\xbf"
    text = raw.decode("utf-8-sig")

    a, b = find_angle_array_span(text)
    old = json.loads(text[a:b + 1])
    if len(old) != len(vals):
        print("格数不一致，拒绝写入：原 %d / 新 %d" % (len(old), len(vals)))
        return 1

    changed = sum(1 for x, y in zip(old, vals) if abs(float(x) - y) > 1e-6)
    if changed == 0:
        print("无需修改：%s 的角度与整理结果一致" % target)
        return 0

    body = "[" + ",".join(("%g" % v) for v in vals) + "]"
    new_text = text[:a] + body + text[b + 1:]

    # 写前自检：新文本必须能解析，且 angleData 长度不变
    chk = json.loads(new_text)
    assert len(chk["angleData"]) == len(old), "重写后 angleData 长度异常"

    backup = "%s.bak_%s" % (target, time.strftime("%Y%m%d_%H%M%S"))
    shutil.copy2(target, backup)
    # BOM 必须原样保留：原来有 BOM 就写回 BOM，否则会白白改掉文件头。
    with io.open(target, "w", encoding=("utf-8-sig" if has_bom else "utf-8")) as f:
        f.write(new_text)
    print("已写回 %s" % target)
    print("  备份：%s" % backup)
    print("  angleData %d 格中改了 %d 格（BOM=%s）" % (len(old), changed, has_bom))
    return 0


if __name__ == "__main__":
    sys.exit(main())
