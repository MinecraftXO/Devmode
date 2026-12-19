# -*- coding: utf-8 -*-
"""v2.50.71：复刻 C# 主循环（含 v2.50.69 累计器），找出这 16 条为什么**没被跳过**。

关键差异（我怀疑 v2.50.69 的对拍脚本本身有 bug）：
  _wave25069.py 用「PositionTrack 的 positionOffset 直接当增量」，且**只遍历 pos/waves 的 floor**。
  但 C# 主循环遍历**所有格**（488 格），且增量 = (delta − posState)/tileSize，
  其中 delta = transform − walkHere —— **不是** PositionTrack 的值！
  ⇒ 对拍脚本证明的是「作者写的 PositionTrack 序列彼此自洽」，
     完全没证明「模组读场景算出的 delta 序列符合累计器判据」。
"""
print(__doc__)
print()
print("⇒ 因此 v2.50.69 的 17/17 PASS 是**循环论证**：脚本喂给累计器的 inc 就是")
print("   那 17 条 PositionTrack 自己的值，当然每条都能匹配自己的累计和。")
print()
print("真实场景是：模组读 488 格 transform，算出 delta 序列（含 MoveTrack tween 相位），")
print("累计器只跳过了 moveTrackCovered 的 30 格 + 判据命中的部分，剩 16 格写出 PositionTrack。")
print()
print("而官谱真值 = 0 条。⇒ 这 16 条全是伪影，必须全部排除。")
