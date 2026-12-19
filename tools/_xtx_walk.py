# -*- coding: utf-8 -*-
"""v2.50.71 真正的根因：**walk 递推基准被 MoveTrack 污染**。

模组 v2.50.62 的 walk 递推（SceneFloorEventExporter 584-615）：
    walkHere(0)   = 0
    walkHere(j)   = walkHere(j−1) + step(j−1)      (seq 连续)
      step = (−sin(entry_j), −cos(entry_j)) × tileSize
    delta(j)      = transform(j) − walkHere(j)

关键：**walkHere 用的是「angle」理论步进，完全不看 transform。**
⇒ 若某一格 k 被 MoveTrack 搬走了（transform(k) 变了），
   walkHere(k+1..) 仍按理论递推 ⇒ 从 k+1 起 delta 全部带上「k 的位移」这个常数偏移！

XT-X：MoveTrack@129 off=[0,1] ⇒ transform(129) 比理论多 (0,1)。
  但 floor 129~134 的 angle 都是 0 ⇒ walkHere 在 129→134 之间**不前进**（step=0）?
  实际 angle=0 时 step=(−sin0,−cos0)*tile=(0,−1)*tile ⇒ 每格**向下 1 格**。
  ⇒ walkHere 前进，但 transform 是真实的（这些格没被搬）⇒ delta 应≈0。

  除非……angleData 里 129~134 的值不是 0。让我核对。
"""
import json
po = json.loads(open(r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai",'rb').read().decode('utf-8-sig',errors='replace'), strict=False)
ad = po.get('angleData') or []
print("floor 126~146 的 angleData：")
for i in range(126, 147):
    print("  %3d : %5.0f" % (i, ad[i]))
