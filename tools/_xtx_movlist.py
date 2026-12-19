# -*- coding: utf-8 -*-
"""核对：新提取的 16 条 PositionTrack 重放出的 offsetPos 阶梯，
是否等于「作者原始谱面里的静态布局」？

作者原始谱面 = 场景原始 offsetPos（每格静态位移）。
模组读的是场景 transform.position − startPos ≈ offsetPos（v2.50.63 口径）。

若新提取的 PositionTrack 值 == 逐格 offsetPos 增量 ⇒ 正确。
但日志说「读 488 格，写入 16 个事件（PositionTrack 16 处）；位置轨道排除 MoveTrack 覆盖格 30 个、非整齐偏移 84 个」
——**排除 114 格**，只写了 16 条！
如果原来的静态阶梯是**每格 +1**（如用户最初描述「位置轨道就一个不变」），
那 488 格里应该有几百条 PositionTrack。

⇒ 假设：XT-X 的静态阶梯其实**不是**每格 +1，而是**只有 16 处突变**（其余格保持）。
   那么 16 条是对的。「就一个不变」可能指别的东西。
"""
print(__doc__)

import json
d = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai", 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
mov = [a for a in d['actions'] if a['eventType'] == 'MoveTrack']
pos = [a for a in d['actions'] if a['eventType'] == 'PositionTrack']
print("MoveTrack=%d  PositionTrack=%d" % (len(mov), len(pos)))
print()
print("MoveTrack 一览（全部 %d 个）：" % len(mov))
for a in sorted(mov, key=lambda x: x['floor']):
    print("   f=%-4d off=%-14s dur=%s ao=%s op=%s" % (a['floor'], a.get('positionOffset'), a.get('duration'), a.get('angleOffset'), a.get('opacity')))
