# -*- coding: utf-8 -*-
"""v2.50.74 补丁 D：README.md 追加条目 104（注意 README 是 CRLF）。"""
import io
import sys

PATH = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\README.md"

TAIL = "（聚合绑真重合、淡出绑密度）。**\r\n"

NEW = TAIL + (
    "104. 聚合（聚拢）门控从段级收紧到格级修复——淡入回来了（v2.50.74，用户原话：「怎么没有淡入了」；"
    "诊断现场 = 用户刚重新换算的 CI-X_三球 与 3530458498_三球（Oyasmy））。"
    "**实锤（直接读成品谱 `AnimateTrack` + 模组运行日志）**：CI-X_三球（v2.50.73 换算）聚合 "
    "**11 段 / 533 格（88%）**、淡入 11 段 / 76 格（**12%**）；Oyasmy_三球（v2.50.72 换算）聚合 "
    "**7 段 / 918 格（84%）**、淡入 2 段 / 22 格（**2%**）。"
    "**根因**：v2.50.73 的 `AssembleOnlyWhenOverlap` 判的是**段级**（段内含任一重合格 ⇒ 整段算重叠段），"
    "而换算件里几乎每个密段都含至少一个重合格（CI-X 11/11、Oyasmy 7/7）⇒ 全谱 84~88% 的格被拉成聚合。"
    "**修法**（`src/TrackDensityAnimator.cs`）：①出现动画档位改**逐格**（新局部函数 `TierAt`）："
    "0 = 密格且该格自身真重合（聚合/聚拢）、1 = 密格但不重合（`Fade` 淡入，**淡出仍按密度自适应**）、"
    "2 = 非密格（其它段）；②`overlapTile[]` 不再从 `DenseRun.Overlap`（段级）派生，改取**该格自身**标志；"
    "③把 `FindDenseRuns` 的几何统计抽成 "
    "`ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors)`，"
    "让「判密」与「聚合门控」共用同一份判据（避免两处漂移）；④统计拆 `assembleSegments` / `denseFadeSegments`，日志分别显示。"
    "**为什么必须格级（离线复算，同口径）**：段级方案全都救不回来 ——「段内含完全重合才聚合」= "
    "CI-X 82% / Oyasmy 98%、「段内重叠格占比 ≥60% 才聚合」= 49% / 41%（过度）；**只有格级**"
    "能把聚合覆盖从 88%/84% 降到 **59%/61%**（淡入 41%/39%，段数 CI-X 9 / Oyasmy 24）。"
    "**回退**：`Settings.xml` 的 `TrackDensityAssembleOnlyWhenOverlap = false`。"
    "**生效前提**：编舞在**换算时**写入 ⇒ 需**重新换算**。校验 `tools/_verify2574.py`。"
    "**教训：在「段」这个尺度上做布尔判定，只要段够长、换算又把重叠铺开，就必然退化成「全段聚合」——"
    "门控粒度必须与用户真正在意的东西同尺度（他在意的是「这一块轨道叠没叠」，那是格级的事）。**\r\n"
)

raw = io.open(PATH, "rb").read().decode("utf-8")
if raw.count(TAIL) != 1:
    print("!! 尾串命中 %d 次" % raw.count(TAIL))
    sys.exit(1)
if "104. 聚合（聚拢）门控从段级收紧到格级修复" in raw:
    print("!! 条目 104 已存在")
    sys.exit(1)
io.open(PATH, "wb").write(raw.replace(TAIL, NEW).encode("utf-8"))
t = io.open(PATH, "rb").read().decode("utf-8")
print("OK README.md -> 条目 104 已追加 | 行数", len(t.splitlines()), "| 字节", len(t.encode("utf-8")))
