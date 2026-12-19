# -*- coding: utf-8 -*-
"""v2.50.71：用「游戏真语义」重算 XT-X 每格应写的 PositionTrack 增量。

游戏语义（反编译 22548/22557/22666/22667）：
  vector  = 持久位置基准（跨格带到下一格）
  每格: vector2 = vector 起手
  PositionTrack: vector2 += off*tileSize；若 !justThisTile ⇒ vector = vector2
  格末: offsetPos(格) = vector2；vector2 = vector

⇒ 逐格 ref 增量 = offsetPos(f) − offsetPos(f−1)（以 vector 口径）
  场景真值 offsetPos 由**原始场景**决定（这里是 MoveTrack 动画 + 静态阶梯）。

要点：MoveTrack 是**动画**，它最终**会**把格子留在新位置吗？
  看 ffxMoveFloorPlus.Decode：targetPos = tileSize*positionOffset，补间结束时把格子
  停在 target.startPos + targetPos —— **不动 startPos/offsetPos**，只在运行时移动 transform。
  所以 MoveTrack **不写 offsetPos**，静态布局不含它。

⇒ 那么 XT-X 的 PositionTrack 序列到底该是啥？
  原始场景（作者手写谱）里，这 16 条 PositionTrack 的累计 layout 才是「静态真值」。
  而 MoveTrack 叠加在**动画层**——两者在原始谱面里是**分开的**。
"""
print(__doc__)
print("=" * 70)
print("结论：新提取的 PositionTrack **值本身没错**（每条都等于紧随其前 MoveTrack 的位移之和）")
print("      但**位置全错了**：MoveTrack+PositionTrack 交错序列里，")
print("      PositionTrack 落在 MoveTrack **之后**一格，而原始场景里它就在**同一时刻**生效。")
print()
print("对拍关键不在『值』，而在『编辑器的轨道静态布局 f(f) 是否与场景一致』。")
print("下一条脚本直接从场景实时读数对比。")
