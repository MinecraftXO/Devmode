# -*- coding: utf-8 -*-
"""v2.50.71 收口：把「旧提取 34 条 / 新提取 16 条」的归属讲清楚。

已知事实：
  · 官谱 XT-X 原版：MoveTrack=0、PositionTrack=0（两个官方快照都是）
    ⇒ 场景里**不存在**作者手写的位置轨道；模组写的每一条都是伪影。
  · 场景里唯一会移动格子的是 MoveTrack（30 个，全部单格 +Y，dur=1.5拍）。
  · 提取瞬间 transform.position 含 MoveTrack tween 的**相位**：
      - 若采样那一刻 MoveTrack 已跑完 → transform = startPos + 全量位移
      - 若还在跑 → transform = startPos + 部分位移（非整齐）
    walk 递推 delta = transform − walkHere 会把「MoveTrack 的全量位移」当成静态布局。

  · 旧提取（v2.50.67）：34 条，含 floor 0~122 的 17 条（**在 MoveTrack 之外**，
    是 walk 基准漂移 —— 官谱 pathData 的 entry 角与模组 walk 递推口径差 15°/格累积，
    见 _xtx_migrate_check.py）⇒ 那 17 条是**纯漂移**，不是 MoveTrack 的锅。
  · 新提取（v2.50.69）：16 条，全在 129~238。**floor 0~122 的漂移被清掉了**
    （因为 v2.50.69 的判据把它们判成「不整齐/被排除」？不，它们其实是整齐的 60° 向量）。
"""
print(__doc__)
import json
def load(p): return json.loads(open(p,'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
old = load(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai")
new = load(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai")
po = sorted([a['floor'] for a in old['actions'] if a['eventType']=='PositionTrack'])
pn = sorted([a['floor'] for a in new['actions'] if a['eventType']=='PositionTrack'])
mo = sorted([a['floor'] for a in old['actions'] if a['eventType']=='MoveTrack'])
mn = sorted([a['floor'] for a in new['actions'] if a['eventType']=='MoveTrack'])
print("旧提取 PositionTrack floors:", po)
print("新提取 PositionTrack floors:", pn)
print()
print("旧提取 MoveTrack 数:", len(mo), " floors:", mo)
print("新提取 MoveTrack 数:", len(mn), " floors:", mn)
print()
removed = [f for f in po if f not in [x-0 for x in pn]]
kept = [f for f in pn]
print("新提取保留:", pn)
newtset = set(f+1 for f in pn)   # 新比旧 floor 整体 +1
print("旧提取里对应（+1后）:", sorted(newtset))
print()
print("旧提取中、新提取删掉的 floors:", removed)
