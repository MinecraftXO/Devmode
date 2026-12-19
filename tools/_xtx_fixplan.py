# -*- coding: utf-8 -*-
"""v2.50.71 修复方案验证：
「静态位置轨道」应该只保留 **transform − startPos ≈ 0** 的格（格子没被 MoveTrack 搬动）。

但提取发生在编辑器场景里，MoveTrack 的 tween 可能已经跑完 → 格子停在终态
→ transform − startPos = 全量位移 ⇒ 非零 ⇒ 被排除 ✅

唯一会误伤的情况：作者**真的**手写了静态 PositionTrack（在 tween 静止后 offsetPos 非零，
transform − startPos 也非零）。这时 startPos 已经含 offsetPos（PrepVfx 重捕），
所以 transform − startPos 仍然是 0！
⇒ **判据「transform − startPos ≈ 0」恰好只排除动态位移、保留静态偏移** —— 完美。

现在用已有数据验证：XT-X 新提取的 16 条，其所在格的 transform − startPos 是否非零？
我们没有场景实时数据，但可以从「写入的 PositionTrack 值」反推：
  这条被写出来 ⇒ 模组读到 delta ≠ posState ⇒ 该格确实有非零位移
  ⇒ 它一定是被 MoveTrack 搬过的格（因为官谱真值是 0 静态偏移）。
"""
print(__doc__)
import json
pn = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
mov = {a['floor']: a for a in pn['actions'] if a['eventType']=='MoveTrack'}
pos = sorted([a for a in pn['actions'] if a['eventType']=='PositionTrack'], key=lambda x:x['floor'])
print()
print("新提取的 16 条 PositionTrack，检查它前面是否紧邻 MoveTrack：")
for a in pos:
    f = a['floor']
    prev_mov = [g for g in mov if g < f and f - g <= 3]
    print("  POS@%-4d  off=%-22s  前面3格内的 MoveTrack: %s" % (
        f, a['positionOffset'],
        [(g, mov[g]['positionOffset']) for g in sorted(prev_mov)]))
