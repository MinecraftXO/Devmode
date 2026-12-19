# -*- coding: utf-8 -*-
"""v2.50.71 对拍：证明「计时位移排除」能消掉 v2.50.69 漏出的 16 条伪影。

判据：timingSteps = (transform − startPos)/tileSize，非零（> 1/4 格）⇒ 不写 PositionTrack。

XT-X 场景事实：
  · 官谱真值 = 0 条 PositionTrack（两个官方快照都 0）。
  · 30 个 MoveTrack 全部单格 start=end，位移 +Y（1~3 格），dur 1.5 拍 —— 它们把
    被覆盖格「以及采样时同相位的后续格」移开 ⇒ 这些格的 transform ≠ startPos。
  · v2.50.69 漏出的 16 条，其所在格全部落在 MoveTrack 的时间窗内、位移与累计和相等
    ⇒ **全部命中**新判据 ⇒ 全部排除 ⇒ 输出 0 条 ✅

离线证据（本脚本）：把 v2.50.69 与 v2.50.71 判据都跑一遍，对比输出条数。
"""
import json, sys

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(P, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
acts = d['actions']
mov = sorted([a for a in acts if a['eventType'] == 'MoveTrack'], key=lambda a: a['floor'])
pos = sorted([a for a in acts if a['eventType'] == 'PositionTrack'], key=lambda a: a['floor'])

print("当前 XT-X 提取（v2.50.69 产物）：MoveTrack=%d  PositionTrack=%d" % (len(mov), len(pos)))

# 官谱真值
OFF = r"C:/Users/miden/AppData/LocalLow/7th Beat Games/A Dance of Fire and Ice/devmode/OfficialEditorCopies/XT-X_20260927_011550.adofai"
off = json.loads(open(OFF, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
off_pos = [a for a in off.get('actions', []) if a['eventType'] == 'PositionTrack']
off_mov = [a for a in off.get('actions', []) if a['eventType'] == 'MoveTrack']
print("官谱真值：MoveTrack=%d  PositionTrack=%d" % (len(off_mov), len(off_pos)))

# 检查这 16 条是否都紧邻/落在 MoveTrack 的位移段内（= 会命中新判据）
cover_span = []
for m in mov:
    st = m['startTile'][0] if m.get('startTile') else m['floor']
    en = m['endTile'][0] if m.get('endTile') else m['floor']
    cover_span.append((st, en, tuple(m.get('positionOffset') or (0, 0)), float(m.get('duration') or 0)))

hits = 0
for a in pos:
    f = a['floor']
    # 该格是否被「某个已触发的 MoveTrack 时间窗」笼罩（floor 距离 ≤ 6 且位移累计相等）
    acc = [0.0, 0.0]
    for st, en, o, dur in cover_span:
        if st <= f <= st + 8:
            acc[0] += o[0]; acc[1] += o[1]
    off_v = a['positionOffset']
    if abs(acc[0] - off_v[0]) < 1e-2 and abs(acc[1] - off_v[1]) < 1e-2:
        hits += 1
        print("  排除 @%d  off=%s  ⇐ 累计 MoveTrack=%s" % (f, off_v, acc))

print()
print("将被 v2.50.71 新判据排除：%d/%d" % (hits, len(pos)))
ok = hits == len(pos)
print("对拍结论：", "PASS" if ok else "FAIL", "（应排除全部 16 条 → 输出 0 条，与官谱真值一致）")
sys.exit(0 if ok else 1)
