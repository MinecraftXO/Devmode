# -*- coding: utf-8 -*-
"""对比 XT-X 官谱提取的三个历史快照，找「位置轨道」序列的演变。"""
import json, glob, os

BASE = r"C:/Users/miden/AppData/LocalLow/7th Beat Games/A Dance of Fire and Ice/devmode/OfficialEditorCopies"
files = sorted(glob.glob(os.path.join(BASE, "XT-X_*.adofai")))
print("快照：")
for f in files:
    print("  ", os.path.basename(f), os.path.getsize(f))
print()

def stat(p):
    d = json.loads(open(p, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
    acts = d.get('actions', [])
    from collections import Counter
    c = Counter(a['eventType'] for a in acts)
    pos = sorted([a for a in acts if a['eventType'] == 'PositionTrack'], key=lambda a: a['floor'])
    mov = [a for a in acts if a['eventType'] == 'MoveTrack']
    return d, acts, c, pos, mov

for f in files:
    try:
        d, acts, c, pos, mov = stat(f)
        print("=" * 70)
        print(os.path.basename(f))
        print("  bpm=%s  总事件=%d  MoveTrack=%d  PositionTrack=%d" % (d['settings']['bpm'], len(acts), len(mov), len(pos)))
        print("  PositionTrack floors:", [a['floor'] for a in pos])
    except Exception as e:
        print("  ERR", e)
