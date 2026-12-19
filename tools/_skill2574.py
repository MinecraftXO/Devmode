# -*- coding: utf-8 -*-
"""v2.50.74：SKILL.md 同步（版本链条目 + 「最后更新于」）。"""
import io
import sys

P = r"C:\Users\miden\.workbuddy\skills\adofai-devmode-dev\SKILL.md"

ADD = """  **`2.50.74` 聚合门控从「段级」收到「格级」（修「怎么没有淡入了」）**：用户原话「**怎么没有淡入了**」。
  **诊断套路（值得复用）**：①先读 **UMM 日志** —— 位置 `<GameDir>\\A Dance of Fire and Ice_Data\\Managed\\UnityModManager\\Log.txt`；
  UMM Logger 的输出**也会进** `%LocalLow%\\7th Beat Games\\A Dance of Fire and Ice\\Player.log`，**上一次会话的在 `Player-prev.log`**
  —— 报告里带版本指纹（v2.50.73 的文案多一句「v2.50.73 收窄聚合」），能直接判断「眼前这张成品是哪版写的」。
  ②再**直接读成品谱** `<Worlds>\\<谱>\\main.adofai` 的 `AnimateTrack`，⚠ **字段名是 `trackAnimation` / `trackDisappearAnimation`**，
  不是 `appearAnimation`（用错键名会误判成「事件一个都没写进去」，白查一轮）；把事件按 `floor` 排序即可推出每段覆盖范围。
  **实况**：CI-X_三球（v2.50.73 写）聚合 **11 段 / 533 格（88%）**、淡入 11 段 / 76 格（12%）；
  Oyasmy_三球（v2.50.72 写）聚合 **7 段 / 918 格（84%）**、淡入 2 段 / 22 格（2%）。
  **根因**：v2.50.73 的判据是**段级**（段内含任一重合格 ⇒ 整段算重叠段），而换算件里几乎每段都含重合格
  （CI-X 11/11、oyasmy 7/7）⇒ 全谱 84~88% 被拉成聚合。**修法**（`src/TrackDensityAnimator.cs`）：
  ①出现动画档位改**逐格**（新局部函数 `TierAt`：0 = 密格且该格真重合 → 聚合 / 1 = 密格但不重合 → `Fade` 淡入
  （**淡出仍按密度自适应**）/ 2 = 非密格 → 其它段）；②`overlapTile[]` 不再从 `DenseRun.Overlap`（段级）派生，
  改取**该格自身**标志；③`FindDenseRuns` 的几何统计抽成 `ComputeProximity(xs, ys, options, out crowd, out overlap,
  out overlapNeighbors)`，判密与聚合门控共用**同一份**判据（防两处漂移）；④统计拆 `assembleSegments` / `denseFadeSegments`。
  **只有格级有效**：段级无论怎么收紧都救不回来（「段内含完全重合才聚合」= CI-X 82% / oyasmy 98%；
  「段内重叠格占比 ≥60%」= 49% / 41%，过度）。实测 `tools/_dens2574.py`（54 谱 / 44,623 格）：
  聚合覆盖 **61% → 40%**（淡入 39% → 60%）；CI-X 88%→59%、oyasmy 98%→61%、CETX-X 90%→31%、XM-X 98%→7%。
  校验 `tools/_verify2574.py` 31/31。**教训：在「段」这个尺度上做布尔门控，只要段够长、重叠又铺得开，
  就必然退化成「全段生效」—— 门控粒度必须与用户真正在意的东西同尺度（他在意的是「这一块轨道叠没叠」，那是格级的事）。**
  生效需**重新换算**。｜
"""

raw = io.open(P, "rb").read().decode("utf-8")
nl = "\r\n" if "\r\n" in raw else "\n"
print("换行符:", repr(nl))

anchor = "  聚合绑真重合、淡出绑角度密度。** 生效需**重新换算**。｜" + nl
if raw.count(anchor) != 1:
    print("!! 锚点命中 %d 次" % raw.count(anchor))
    sys.exit(1)
raw = raw.replace(anchor, anchor + ADD.replace("\n", nl))

old_hdr = "- 版本对照（本技能**最后更新于 v2.50.73**）："
new_hdr = "- 版本对照（本技能**最后更新于 v2.50.74**）："
if raw.count(old_hdr) != 1:
    print("!! 版本声明命中 %d 次" % raw.count(old_hdr))
    sys.exit(1)
raw = raw.replace(old_hdr, new_hdr)

io.open(P, "wb").write(raw.encode("utf-8"))
print("OK SKILL.md | 字节 %d | 含 2.50.74 条目 %d | 最后更新于 v2.50.74 %d" % (
    len(raw.encode("utf-8")), raw.count("**`2.50.74` 聚合门控"), raw.count("最后更新于 v2.50.74")))
