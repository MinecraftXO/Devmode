# -*- coding: utf-8 -*-
"""v2.50.74 记忆同步 B：MEMORY.md 二次压缩（20,409 → ≤20,000）。中文按 3 字节/字，必须用字节校验。"""
import io
import os
import sys

P = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\memory\MEMORY.md"

A_OLD = """  用户原话「**有轨道重合了就不可以**……淡出的要根据密度来决定几拍，**0.5~5**」。真重合 = 非相邻格中心距 <0.9
  （`TrackAnimOverlapRadius`），重合按 ×2 计入拥挤度；峰值 [3,16] 线性映射 0.5~5 拍；含重合段门槛放宽到 ≥max(4,MinRun/4)。
  **不因作者用过 AnimateTrack 就整张跳过**（CI-X 作者有 6 个 Fade），改段级合并：作者事件落在段内才让段，
  其余照插且**出区事件恢复进入前的作者状态**（AnimateTrack 是状态型）。对拍 `tools/_dens2503.py`。⚠ 只在换算期生效。
"""
A_NEW = """  用户原话「**有轨道重合了就不可以**……淡出的要根据密度来决定几拍，**0.5~5**」。真重合 = 非相邻格中心距 <0.9
  （`TrackAnimOverlapRadius`），重合 ×2 计入拥挤度；峰值 [3,16] 线性映射 0.5~5 拍。**不因作者用过 AnimateTrack 就整张跳过**
  （CI-X 作者有 6 个 Fade），改段级合并：作者事件落在段内才让段，其余照插且**出区恢复进入前的作者状态**（状态型事件）。
  对拍 `tools/_dens2503.py`。⚠ 只在换算期生效。
"""

B_OLD = """  **v2.50.73→74 聚合门控**：出现动画「**只有真重合才 Assemble（聚合/聚拢）**」，⚠ **必须逐格判**（见硬知识 12）：
  73 版按段级 → 换算件几乎每段都含重合格 ⇒ 全谱 84~88% 变聚合、淡入只剩 2~12%（用户报「怎么没有淡入了」）。
  判据与判密共用 `ComputeProximity`；淡出仍按密度自适应。
"""
B_NEW = """  **v2.50.73→74 聚合门控**：出现动画「**只有真重合才 Assemble（聚合/聚拢）**」，⚠ **必须逐格判**（硬知识 12）。
  判据与判密共用 `ComputeProximity`；淡出仍按密度自适应。
"""

C_OLD = """   - 「聚拢」= 密格段的出现动画 `Assemble`（格子从散点聚回）。v2.50.73 按**段级**实现（段内含任一重合格 ⇒ 整段聚合），
     而换算件里几乎每段都有重合格（CI-X 11/11 段、oyasmy 7/7 段）⇒ 全谱 **84~88%** 变聚合、淡入只剩 **2~12%** ⇒
     用户报「**怎么没有淡入了**」。
   - 修：改**逐格**（`TierAt`：0 密格且该格真重合=聚合 / 1 密格不重合=淡入 / 2 非密格=其它段），`overlapTile` 取该格自身标志；
     判据抽成 `ComputeProximity` 与判密共用。CI-X 88%→**59%**、oyasmy 84%→**61%**、全库 54 谱 61%→**40%**。
     段级无论怎么收紧都无效（含完全重合 82%/98%、占比 ≥60% 49%/41%）。
   - **通用原则：做「有/无」门控时判定单元必须 ≤ 用户真正在意的单元；「段」太大 ⇒ 一个局部特征就把整段拉过去。**
"""
C_NEW = """   - 「聚拢」= 密格段的出现动画 `Assemble`。v2.50.73 按**段级**实现（段内含任一重合格 ⇒ 整段聚合），而换算件里几乎每段
     都有重合格（CI-X 11/11、oyasmy 7/7）⇒ 全谱 **84~88%** 变聚合、淡入只剩 2~12% ⇒ 用户报「**怎么没有淡入了**」。
   - 修：改**逐格**（`TierAt`：0 密格+真重合=聚合 / 1 密格不重合=淡入 / 2 非密格=其它段），`overlapTile` 取该格自身标志，
     判据抽成 `ComputeProximity` 与判密共用。CI-X 88%→**59%**、oyasmy 84%→**61%**、全库 61%→**40%**。
     段级收紧无效（含完全重合 82%/98%、占比 ≥60% 49%/41%）。
   - **通用原则：门控单元必须 ≤ 用户真正在意的单元；「段」太大 ⇒ 一个局部特征就把整段拉过去。**
"""

raw = io.open(P, "rb").read().decode("utf-8")
before = len(raw.encode("utf-8"))
for i, (old, new) in enumerate([(A_OLD, A_NEW), (B_OLD, B_NEW), (C_OLD, C_NEW)]):
    cnt = raw.count(old)
    if cnt != 1:
        print("!! 片段 %d 命中 %d 次" % (i + 1, cnt))
        sys.exit(1)
    raw = raw.replace(old, new)
io.open(P, "wb").write(raw.encode("utf-8"))
after = len(raw.encode("utf-8"))
print("MEMORY.md %d -> %d 字节（%s）" % (before, after, "达标" if after <= 20000 else "仍超限"))
sys.exit(0 if after <= 20000 else 1)
