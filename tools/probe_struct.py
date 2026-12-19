# -*- coding: utf-8 -*-
"""看清 CI-X 的结构：源谱/成品的转角直方图、中旋数、以及「重合格」是不是由 1 拍（180°）转角造成的。"""
import io, json, os, sys, collections

sys.path.insert(0, r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools")
import untangle  # noqa: E402

W = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXP = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
MID = 999.0


def hist(a):
    h = collections.Counter()
    for i in range(1, len(a)):
        if a[i] == MID or a[i - 1] == MID:
            continue
        h[round((a[i] - a[i - 1]) % 360, 2)] += 1
    return dict(sorted(h.items()))


out = []
pairs = [("CI-X_三球", "planets_original_20260923_003808_243.adofai"),
         ("CETX-X_三球", "planets_original_20260922_235026_444.adofai")]
for name, src in pairs:
    out.append("== %s ==" % name)
    for tag, path in (("源谱(2球)", os.path.join(EXP, src)), ("成品(3球)", os.path.join(W, name, "main.adofai"))):
        if not os.path.isfile(path):
            out.append("  %s 缺失 %s" % (tag, path))
            continue
        d = json.load(io.open(path, "r", encoding="utf-8-sig"))
        a = [float(v) for v in d["angleData"]]
        h = hist(a)
        m = untangle.metrics(a)
        pts = m["pts"]
        cells = collections.Counter((round(x, 3), round(y, 3)) for x, y in pts)
        dups = [k for k, v in cells.items() if v > 1]
        out.append("  %s n=%d 中旋=%d dup=%d tangle=%d" % (tag, len(a), sum(1 for v in a if v == MID), m["dup"], m["tangle"]))
        out.append("     转角直方图: %s" % h)
        # 判断每个重合格与相邻格的关系
        if dups:
            idx_by_cell = collections.defaultdict(list)
            for i, (x, y) in enumerate(pts):
                idx_by_cell[(round(x, 3), round(y, 3))].append(i)
            sample = []
            for k in dups[:8]:
                idxs = idx_by_cell[k]
                sample.append((idxs, [round(idxs[j + 1] - idxs[j]) for j in range(len(idxs) - 1)]))
            out.append("     重合格样例（楼层、相邻重合格间距）: %s" % sample)
    out.append("")

io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_probe_struct.txt", "w", encoding="utf-8").write("\n".join(out))
print("done")
