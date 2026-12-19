# -*- coding: utf-8 -*-
"""轨道整理器（离线）：把「胡在一起」的 .adofai 轨道用旋转 / 镜像理顺。

原理
----
轨道形状完全由 angleData（每格绝对方向）决定；按单位步长走一遍即得每格坐标。
若某一格落进「非相邻的旧轨道」里（间距 < --crowd），即为缠绕。
解缠绕 = 从该处之前的某个「接缝」j 起，对 j 之后的整段做刚性变换：

  rotK   尾部整体旋转 K×(180/球数)   保留尾部内部全部结构，只改朝向
  mir    尾部镜像（转角取反）        所有转角的幅度不变，只翻转左右

变换只动「接缝处的那一个拐弯」，其余全保留；事件 / 装饰挂在 floor 上自动跟随。
接受的每一步都必须让全谱缠绕数严格下降，否则回退 —— 不会越理越乱。

用法
----
  python untangle.py in.adofai                              # 整理，输出 in.untangled.adofai
  python untangle.py in.adofai --ref orig.adofai            # 只修原谱没有的缠绕（推荐）
  python untangle.py in.adofai --to 3 --mode all --report r.html
"""
import argparse, json, math, os, sys, collections

MIDSPIN = 999.0


# ---------------------------------------------------------------- 几何

def walk(angles):
    """angleData -> 每格坐标。999（midspin）沿用上一格方向。"""
    pts = [(0.0, 0.0)]
    prev = 0.0
    x = y = 0.0
    for i, v in enumerate(angles):
        if i == 0:
            prev = 0.0 if v == MIDSPIN else v
            continue
        a = prev if v == MIDSPIN else v
        r = math.radians(a)
        x += math.sin(r)
        y += math.cos(r)
        pts.append((x, y))
        prev = a
    return pts


class Grid:
    """0.5 单位网格，用于 O(1) 邻域查询；每个点带索引。"""
    CELL = 0.5

    def __init__(self):
        self.d = collections.defaultdict(list)

    def key(self, p):
        return (int(math.floor(p[0] / self.CELL)), int(math.floor(p[1] / self.CELL)))

    def add(self, p, idx):
        self.d[self.key(p)].append((idx, p))

    def near(self, p, r):
        kx, ky = self.key(p)
        span = int(math.ceil(r / self.CELL))
        out = []
        for dx in range(-span, span + 1):
            for dy in range(-span, span + 1):
                for idx, q in self.d.get((kx + dx, ky + dy), ()):
                    if math.dist(p, q) < r:
                        out.append((idx, q))
        return out


def flags_of(pts, crowd, skip):
    """逐格冲突标志。只与索引 <= i-skip 的点比较：
    紧邻的前一格本来就该挨着（距离 1.0），再前两格的近距离是拐弯本身，不是缠绕。"""
    flags = [False] * len(pts)
    g = Grid()
    pending = []
    for i, p in enumerate(pts):
        while pending and pending[0][0] <= i - skip:
            idx, q = pending.pop(0)
            g.add(q, idx)
        if i >= skip and g.near(p, crowd):
            flags[i] = True
        pending.append((i, p))
    return flags


def conflicts(angles, crowd=0.95, skip=2, ref_pts=None):
    """返回 (待修冲突索引集合, 全部冲突标志, 坐标)。
    ref_pts 非空且 mode=new 时：若转换后的第 i 格附近（索引差 > skip）本来就有原谱的格子，
    说明那块地儿原谱也在用 → 不算「转换新增」，不修。"""
    pts = walk(angles)
    flags = flags_of(pts, crowd, skip)
    bad = {i for i, f in enumerate(flags) if f}
    if ref_pts is not None and bad:
        rg = Grid()
        for idx, p in ref_pts:
            rg.add(p, idx)
        for i in sorted(bad):
            if any(abs(ri - i) > skip for ri, _ in rg.near(pts[i], crowd)):
                bad.discard(i)
    return bad, flags, pts


def metrics(angles, crowd=0.95, skip=2):
    pts = walk(angles)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    w = max(xs) - min(xs)
    h = max(ys) - min(ys)
    cells = collections.Counter((round(a, 3), round(b, 3)) for a, b in pts)
    return dict(w=w, h=h, n=len(pts), dup=sum(1 for v in cells.values() if v > 1),
                tangle=sum(flags_of(pts, crowd, skip)),
                density=100.0 * len(pts) / max(1.0, w * h), pts=pts)


# ---------------------------------------------------------------- 变换

def apply_move(angles, j, mv, step):
    out = list(angles)
    if mv.startswith('rot'):
        k = int(mv[3:])
        for t in range(j, len(out)):
            if out[t] != MIDSPIN:
                out[t] = (out[t] + k * step) % 360
    else:                                  # mir：尾部每个转角取反
        cur = out[j]
        for t in range(j + 1, len(out)):
            if out[t] == MIDSPIN or out[t - 1] == MIDSPIN:
                continue
            cur = (cur - (out[t] - out[t - 1]) % 360) % 360
            out[t] = cur
    return out


def apply_seg(angles, j, k, th):
    """把 [j, k] 这一段整体旋转 th：段内结构不变，接缝 j 与 k+1 各改一个拐弯，
    k 之后的所有方向原样不动 —— 于是 k 之后的整条尾部只是被「平移」到旁边（形状完全不变）。
    这就是「用旋转把某一段挪开」的做法。"""
    out = list(angles)
    hi = min(k, len(out) - 1)
    for t in range(j, hi + 1):
        if out[t] != MIDSPIN:
            out[t] = (out[t] + th) % 360
    return out


def move_cost(mv):
    return int(mv[3:]) if mv.startswith('rot') else 0


def candidates(step, planets):
    """返回 (名字, 生成函数)。rot/mir 作用于整条尾部；seg 只旋转中间一段。"""
    out = []
    for k in range(1, planets + 1):
        out.append((f'rot{k}', lambda ang, j, name=None, k=k: apply_move(ang, j, f'rot{k}', step)))
    out.append(('mir', lambda ang, j, name=None: apply_move(ang, j, 'mir', step)))
    for th in (step, 2 * step, 3 * step, -step, -2 * step, -3 * step):
        for L in (4, 8, 16, 32):
            out.append((f'seg{L}@{th:+.0f}', lambda ang, j, L=L, th=th: apply_seg(ang, j, j + L, th)))
    return out


def greedy(angles, plans, step, ref_pts, crowd, skip, window, max_edits, verbose, tag):
    """一趟贪心：每次挑「让全谱待修缠绕数降得最多」的接缝+手法；不严格下降就停。"""
    out = list(angles)
    cur, _, _ = conflicts(out, crowd, skip, ref_pts)
    edits, tried = [], set()
    while cur and len(edits) < max_edits:
        first = min(cur)
        best = None
        for j in range(first, max(0, first - window) - 1, -1):
            if j < 1:
                break
            for name, fn in plans:
                if (j, name) in tried:
                    continue
                cand = fn(out, j)
                c, _, _ = conflicts(cand, crowd, skip, ref_pts)
                key = (len(c), -j, len(name))
                if best is None or key < best[0]:
                    best = (key, j, name, cand, c)
            if best and best[0][0] == 0:
                break
        if best is None or len(best[4]) >= len(cur):
            break
        _, j, name, out, cur = best
        edits.append((j, name))
        tried.add((j, name))
        if verbose:
            print(f'  [{tag}] #{len(edits)} 第 {j} 格 {name} → 待修缠绕 {len(cur)}')
    return out, edits, len(cur)


def solve(angles, planets=3, ref_pts=None, crowd=0.95, skip=2,
          window=24, max_edits=120, verbose=False):
    """两族手法交替跑，直到都不再改善。
    整条尾部旋转擅长「大搬家」，分段旋转擅长「局部挪开」，单独用哪一族都会卡住。"""
    step = 180.0 / planets
    plans = candidates(step, planets)
    tail = [p for p in plans if p[0].startswith(('rot', 'mir'))]
    out, edits = list(angles), []
    best_n = len(conflicts(out, crowd, skip, ref_pts)[0])
    for rnd in range(6):
        improved = False
        for tag, pl, win in (('尾旋', tail, max(window, 40)), ('分段', plans, window)):
            cand, e, n = greedy(out, pl, step, ref_pts, crowd, skip, win,
                                max_edits - len(edits), verbose, f'{tag}{rnd + 1}')
            if n < best_n:
                out, edits, best_n = cand, edits + e, n
                improved = True
        if not improved or best_n == 0 or len(edits) >= max_edits:
            break
    return out, edits


# ---------------------------------------------------------------- 报告

def turn_hist(angles):
    h = collections.Counter()
    for i in range(2, len(angles)):
        if angles[i] == MIDSPIN or angles[i - 1] == MIDSPIN:
            continue
        h[round((angles[i] - angles[i - 1]) % 360)] += 1
    return dict(sorted(h.items()))


def lattice_check(angles, planets):
    step = 180.0 / planets
    c = collections.Counter()
    for i in range(2, len(angles)):
        if angles[i] == MIDSPIN or angles[i - 1] == MIDSPIN:
            continue
        m = min((angles[i] - angles[i - 1]) % 360, 360 - (angles[i] - angles[i - 1]) % 360)
        if abs(m / step - round(m / step)) < 1e-6:
            c['整数格点'] += 1
        elif abs(m / (step / 2) - round(m / (step / 2))) < 1e-6:
            c['半格'] += 1
        else:
            c['非格点'] += 1
    return dict(c)


def panel(pts, W, H, pad, sw, color):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0 = min(xs), min(ys)
    w = max(1e-6, max(xs) - x0)
    h = max(1e-6, max(ys) - y0)
    s = min((W - 2 * pad) / w, (H - 2 * pad) / h)
    ox = pad + (W - 2 * pad - w * s) / 2
    oy = pad + (H - 2 * pad - h * s) / 2
    pl = ' '.join(f'{round(ox + (p[0] - x0) * s)},{round(H - oy - (p[1] - y0) * s)}' for p in pts)
    return f'<polyline points="{pl}" fill="none" stroke="{color}" stroke-width="1" stroke-linejoin="round"/>'


def write_report(path, series, rows, note):
    figs = []
    for lab, ang, col in series:
        m = metrics(ang)
        figs.append(f'<div class="fig"><div class="cap">{lab}</div>'
                    f'<svg viewBox="0 0 300 300" width="100%">{panel(m["pts"], 300, 300, 6, 1, col)}</svg>'
                    f'<div class="cap2">外接 {m["w"]:.0f}×{m["h"]:.0f} · 密度 {m["density"]:.2f}% '
                    f'· 缠绕格 {m["tangle"]} · 重复格 {m["dup"]}</div></div>')
    head = ''.join(f'<th>{h}</th>' for h in ('阶段', '外接尺寸', '密度', '缠绕格', '重复格'))
    body = ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in row) + '</tr>' for row in rows)
    html = ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<title>轨道整理结果</title><style>'
            'body{font:14px/1.7 "Microsoft YaHei",system-ui,sans-serif;color:#1f2328;background:#fff;'
            'margin:0;padding:24px}h2{font-size:17px;margin:0 0 14px}'
            '.row{display:flex;gap:14px;flex-wrap:wrap}'
            '.fig{flex:1 1 280px;border:1px solid #e3e6ea;border-radius:10px;padding:8px;background:#fbfbfc}'
            '.cap{font-size:13px;color:#5b6570;margin-bottom:4px}'
            '.cap2{font-size:12px;color:#5b6570;margin-top:4px}'
            'table{border-collapse:collapse;margin-top:16px;font-size:13px}'
            'th,td{border:1px solid #e3e6ea;padding:5px 10px;text-align:right}'
            'th:first-child,td:first-child{text-align:left}thead th{background:#f7f8fa}'
            'p{font-size:12.5px;color:#5b6570;margin-top:14px}</style></head><body>'
            '<h2>轨道整理结果</h2><div class="row">' + ''.join(figs) + '</div>'
            '<table><thead><tr>' + head + '</tr></thead><tbody>' + body + '</tbody></table>'
            f'<p>{note}</p></body></html>')
    open(path, 'w', encoding='utf-8').write(html)


# ---------------------------------------------------------------- 入口

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('input')
    ap.add_argument('-o', '--out', default=None)
    ap.add_argument('--ref', default=None, help='原谱，用于 --mode new 对照')
    ap.add_argument('--to', type=int, default=3, help='目标球数（步进角 = 180/N）')
    ap.add_argument('--mode', choices=['new', 'all'], default=None,
                    help='new=只修原谱没有的缠绕（默认有 --ref 时）；all=全修')
    ap.add_argument('--crowd', type=float, default=0.95, help='间距小于此值算缠绕')
    ap.add_argument('--window', type=int, default=24, help='向前回看的接缝窗口')
    ap.add_argument('--max-edits', type=int, default=120)
    ap.add_argument('--report', default=None)
    ap.add_argument('-v', '--verbose', action='store_true')
    a = ap.parse_args()

    mode = a.mode or ('new' if a.ref else 'all')
    data = json.loads(open(a.input, 'r', encoding='utf-8-sig').read())
    if not data.get('angleData'):
        print('ERROR: 该谱面没有 angleData，无法整理')
        return 2
    angles = [float(v) for v in data['angleData']]
    ref_angles = None
    ref_pts = None
    if a.ref:
        ref_angles = [float(v) for v in json.loads(open(a.ref, 'r', encoding='utf-8-sig').read())['angleData']]
        if len(ref_angles) != len(angles):
            print(f'ERROR: 参考谱面格数不一致（{len(ref_angles)} vs {len(angles)}）')
            return 2
        if mode == 'new':
            ref_pts = list(enumerate(walk(ref_angles)))

    m0 = metrics(angles, a.crowd)
    c0, _, _ = conflicts(angles, a.crowd, 2, ref_pts)
    out, edits = solve(angles, a.to, ref_pts, a.crowd, 2, a.window, a.max_edits, a.verbose)
    m1 = metrics(out, a.crowd)
    c1, _, _ = conflicts(out, a.crowd, 2, ref_pts)
    ref_m = metrics(ref_angles, a.crowd) if ref_angles is not None else None

    print(f'输入  : {a.input}')
    print(f'模式  : {mode}    目标球数 {a.to}（步进角 {180.0 / a.to:.0f}°）')
    if ref_m:
        print(f'原谱  : 外接 {ref_m["w"]:.0f}x{ref_m["h"]:.0f}  密度 {ref_m["density"]:5.2f}%  '
              f'缠绕格 {ref_m["tangle"]:3d}  重复格 {ref_m["dup"]:3d}')
    print(f'整理前: 外接 {m0["w"]:.0f}x{m0["h"]:.0f}  密度 {m0["density"]:5.2f}%  '
          f'缠绕格 {m0["tangle"]:3d}  重复格 {m0["dup"]:3d}')
    print(f'整理后: 外接 {m1["w"]:.0f}x{m1["h"]:.0f}  密度 {m1["density"]:5.2f}%  '
          f'缠绕格 {m1["tangle"]:3d}  重复格 {m1["dup"]:3d}')
    print(f'待修缠绕({mode}掩码后): {len(c0)} -> {len(c1)}')
    print(f'接缝修正: {len(edits)} 处  {collections.Counter(m for _, m in edits).most_common()}')
    print(f'  接缝位置前 24: {[j for j, _ in edits[:24]]}')
    print(f'转角格点检查(整理后): {lattice_check(out, a.to)}')
    print(f'格数  : {len(angles)} -> {len(out)}')
    print(f'转角分布 前: {turn_hist(angles)}')
    print(f'转角分布 后: {turn_hist(out)}')

    outp = a.out or (os.path.splitext(a.input)[0] + '.untangled.adofai')
    new = dict(data)
    new['angleData'] = [MIDSPIN if v == MIDSPIN else round(v, 2) for v in out]
    print(f'settings/actions/decorations 未改动: '
          f'{all(new.get(k) == data.get(k) for k in ("settings", "actions", "decorations"))}')
    print(f'除 angleData 外键集合一致: {set(new) == set(data)}')
    json.dump(new, open(outp, 'w', encoding='utf-8'), ensure_ascii=False)
    print(f'写出  : {outp}')

    if a.report:
        series = ([('原谱', ref_angles, '#185FA5')] if ref_angles else []) + \
                 [('整理前', angles, '#534AB7'), ('整理后', out, '#3B6D11')]
        rows = []
        if ref_m:
            rows.append(['原谱', f'{ref_m["w"]:.0f}×{ref_m["h"]:.0f}', f'{ref_m["density"]:.2f}%',
                         ref_m['tangle'], ref_m['dup']])
        rows.append(['整理前', f'{m0["w"]:.0f}×{m0["h"]:.0f}', f'{m0["density"]:.2f}%',
                     m0['tangle'], m0['dup']])
        rows.append(['整理后', f'{m1["w"]:.0f}×{m1["h"]:.0f}', f'{m1["density"]:.2f}%',
                     m1['tangle'], m1['dup']])
        note = (f'模式 {mode}　步进角 {180.0 / a.to:.0f}°　接缝修正 {len(edits)} 处 '
                f'{collections.Counter(m for _, m in edits).most_common()}。'
                f'「缠绕格」＝与不相邻旧轨道间距小于 {a.crowd} 的格数；'
                f'原谱本身也有的缠绕不会被计入修正目标（mode=new）。')
        write_report(a.report, series, rows, note)
        print(f'报告  : {a.report}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
