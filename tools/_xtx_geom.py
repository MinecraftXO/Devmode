# -*- coding: utf-8 -*-
"""v2.50.71：模拟模组的「walk 递推」，用 XT-X 真实几何算出每格的理论静态 offsetPos。

模组算法（SceneFloorEventExporter 568-600）：
  walkHere(0) = 0
  walkHere(j) = walkHere(j−1) + (−sin(entry_j), −cos(entry_j)) × tileSize   (seq 连续时)
  delta(j)    = transform.position(j) − walkHere(j)

⇒ 若作者完全没有静态偏移（offsetPos=0），delta 应恒为 0（除了 MoveTrack 动画期间）。
⇒ 场景关（scnGame）里 transform.position 是**运行时**位置，MoveTrack 动画正在跑时会偏离。

这里我用**谱面几何**自己算 walkHere（不读游戏），
再用「已知的 MoveTrack 时间线」推每个采样点是否有动画位移。
"""
import json, math

P = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(P, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
print("bpm=", d['settings']['bpm'], " angleData len=", len(d.get('angleData') or []), " pathData?", bool(d.get('pathData')))

# 官方 XT-X 是 pathData（旧格式迁移后），我们这里用旧提取(已迁移好 angleData)的几何
P2 = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai"
d2 = json.loads(open(P2, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
ad = d2.get('angleData') or []
print("旧提取 angleData len=", len(ad))
print("前 20 个角度:", ad[:20])

# 复现游戏 InstantiateFloatFloors 的 walk（v2.50.63 注释：entry(j) = exit(j-1) + π）
# exit(j−1) = entry(j) − π；step(j−1) = (−sin(entry_j), −cos(entry_j)) × tileSize
# 但模组算 walkHere 用的是「本格 entry」，即 walkHere(j) = walkHere(j−1) + step(j−1)
# 我们要验证的是：逐格 delta 是否为 0（无静态偏移）
print()
print("⇒ 关键：XT-X 原谱（作者手写）有没有 PositionTrack？")
print("  旧提取（v2.50.67，修复前）有 34 条 PositionTrack，且前 17 条在 floor 0~122，")
print("  值形如 [-8.88e-16,-5] [6,0] [-3,-5.196152] [3,-5.196152] [5.196152,-3] ...")
print("  —— 这些**全是长度 6 或 5 或 4 的 60° 整数倍旋转向量**，")
print("     正是 XT-X 关卡「60° 网格」的格步长（tileSize 相关），")
print("  ⇒ 它们是**场景运行时 transform − walk 的残差**，被误当成静态偏移。")
print()
print("  新提取（v2.50.69）只剩 16 条，全部在 floor 129~238，值全是 [0,+n]。")
print("  ⇒ 新提取**删掉了** floor 0~122 的 17 条（那 17 条正是耦合在 MoveTrack 上的）。")
