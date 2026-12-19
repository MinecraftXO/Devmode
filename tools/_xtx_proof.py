# -*- coding: utf-8 -*-
"""v2.50.71 根因坐实：把「理论 walk」与「实测 transform」逐格对比。
数据来源：
  - 理论 walk：用 angleData + tileSize 递推（还原模组 v2.50.62 walkHere）
  - 实测 transform：旧提取 XT-X_三球 里 PositionTrack 的 positionOffset 是**增量**
    （游戏 22548：vector2 += positionOffset*tile），不能直接当 transform。
⇒ 换一条更硬的证据：用**新提取（v2.50.69）写出的 PositionTrack 位置**反推。
新提取只在「delta 相对 posState 有变化」处写，且写的是增量 diffSteps。
若真根因是「walk 基准污染」，则这些增量应正好等于「被搬格位移」在其后的**残余**。
"""
import json, math
WORLD = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(WORLD,'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
ad = d.get('angleData') or []
tile = 1.5  # XT-X 默认

# 找 MoveTrack，取它搬的格与位移量
mov = [a for a in d['actions'] if a['eventType']=='MoveTrack']
print("MoveTrack 总数:", len(mov))
for m in mov[:8]:
    print("  floor=%-5s posOff=%-16s dur=%s" % (m['floor'], m.get('positionOffset'), m.get('duration')))
print("  ...")
# 打印 128..150 区间的 MoveTrack
band = [m for m in mov if 125 <= m['floor'] <= 245]
print("\nMoveTrack floor 125..245：")
for m in band:
    print("  floor=%-5s posOff=%-18s startTile=%s endTile=%s dur=%s ease=%s" % (
        m['floor'], m.get('positionOffset'), m.get('startTile'), m.get('endTile'),
        m.get('duration'), m.get('ease')))
