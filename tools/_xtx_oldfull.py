# -*- coding: utf-8 -*-
"""看旧提取(XT-X_三球 9/29, v2.50.67) 的 PositionTrack 全景 —— 它的 offsetPos 阶梯从早期就非零。
这能反推「场景真值布局」到底长什么样。
"""
import json

def load(p):
    return json.loads(open(p, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai"
d = load(P)
pos = sorted([a for a in d['actions'] if a['eventType'] == 'PositionTrack'], key=lambda a: a['floor'])
mov = sorted([a for a in d['actions'] if a['eventType'] == 'MoveTrack'], key=lambda a: a['floor'])
print("OLD(v2.50.67)  PositionTrack=%d  MoveTrack=%d" % (len(pos), len(mov)))
print()
print("=== PositionTrack 全列（floor, off）===")
for a in pos:
    print("  f=%-5d off=%s" % (a['floor'], a.get('positionOffset')))
print()
print("=== 前 25 个 MoveTrack ===")
for a in mov[:25]:
    print("  f=%-5d off=%s start=%s end=%s" % (a['floor'], a.get('positionOffset'), a.get('startTile'), a.get('endTile')))
