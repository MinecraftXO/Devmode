# -*- coding: utf-8 -*-
"""对拍：Python 参考实现产出的 .adofai 与 C# 宿主产出的 angles.txt 逐格比对。

用法:
  python compare_untangle.py <python结果.adofai> <csharp角度.txt> [容差]
"""
import json, sys

def main():
    if len(sys.argv) < 3:
        print('usage: compare_untangle.py <py.adofai> <cs.angles.txt> [tol]')
        return 2
    tol = float(sys.argv[3]) if len(sys.argv) > 3 else 0.05
    py = json.loads(open(sys.argv[1], encoding='utf-8-sig').read())['angleData']
    cs = [float(x) for x in open(sys.argv[2], encoding='utf-8').read().split()]
    print('py tiles = %d   cs tiles = %d' % (len(py), len(cs)))
    if len(py) != len(cs):
        print('FAIL: 格数不一致')
        return 1
    diffs = []
    for i, (a, b) in enumerate(zip(py, cs)):
        if abs(a - 999.0) < 1e-6 and abs(b - 999.0) < 1e-6:
            continue
        d = abs((a - b) % 360.0)
        d = min(d, 360.0 - d)
        if d > tol:
            diffs.append((i, a, b, d))
    print('mismatch = %d / %d' % (len(diffs), len(py)))
    for row in diffs[:20]:
        print('   #%d  py=%r  cs=%r  delta=%.3f' % row)
    if not diffs:
        print('PASS: 逐格一致（容差 %g）' % tol)
        return 0
    return 1

if __name__ == '__main__':
    sys.exit(main())
