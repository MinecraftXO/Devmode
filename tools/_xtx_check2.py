# -*- coding: utf-8 -*-
"""v2.50.71 关键自查：新判据会不会**只排除一部分**、仍漏出伪影？

判据 = 该格的 (transform − startPos) 非零。这是**逐格实时读数**，不是模型。
离线无法直接得到 transform/startPos，但可以从「模组写出的 PositionTrack」反推：

v2.50.69 主循环里，只有走到 else 分支才会写 PositionTrack，
而 else 分支的前提是 `diffSteps != 0`（该格 delta 相对 posState 有变化）。
这个 delta 变化**只可能**来自两种情况：
  (a) 该格本身被 MoveTrack 搬了（transform 变了）；
  (b) walk 递推基准被前面的 MoveTrack 污染。

两种情况下，该格的 transform − startPos 是否非零？
  (a) 是 —— 格子真的被搬了，transform ≠ startPos ⇒ 新判据排除 ✅
  (b) 该格**没被搬**（transform = startPos），但 walkHere 算错 ⇒ delta ≠ 0。
      ⇒ 新判据**不排除**（timingSteps = 0）⇒ 仍会写 PositionTrack ❌

⇒ 所以必须确认 16 条各自属于 (a) 还是 (b)。
"""
import json
# 区分方法：逐格看该格的 floor 是否落在「某个 MoveTrack 的 start..end 覆盖范围」内
P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(P, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
mov = [a for a in d['actions'] if a['eventType'] == 'MoveTrack']
pos = sorted([a for a in d['actions'] if a['eventType'] == 'PositionTrack'], key=lambda a: a['floor'])

# 组件的 start/end（组件上）—— JSON 的 startTile/endTile 只是事件格本身
# 编辑器 MoveTrack 的语义：startTile/endTile 是**范围**；[n,'Start'] 表示第 n 格
# 新提取里 start=end=floor ⇒ 单格移动
covered = set()
for m in mov:
    st = m['startTile'][0] if m.get('startTile') else m['floor']
    en = m['endTile'][0] if m.get('endTile') else m['floor']
    covered.update(range(st, en + 1))

print("MoveTrack 覆盖格（start..end）：")
print(" ", sorted(covered))
print()
for a in pos:
    f = a['floor']
    in_cov = f in covered
    print("  POS@%-4d off=%-16s  在覆盖内=%s" % (f, a['positionOffset'], in_cov))
