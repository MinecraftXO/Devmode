# -*- coding: utf-8 -*-
"""v2.50.74 补丁 C：同步 发布文档（更新说明.md 头部 + README.md 条目 104）。"""
import io
import os
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"

UPD = os.path.join(ROOT, "dist", "devmode", "更新说明.md")
README = os.path.join(ROOT, "README.md")

HEAD_OLD = """# devmode 更新说明（最新 v2.50.73）

## v2.50.73 修复：聚合（聚拢）只在真重合时用——不重叠的密格段改走淡入淡出
"""
HEAD_NEW = """# devmode 更新说明（最新 v2.50.74）

## v2.50.74 修复：聚合（聚拢）门控从「段级」收紧到「格级」——淡入回来了

- **诉求**（原话）：「**怎么没有淡入了**」。诊断现场 = 用户刚重新换算的 **CI-X_三球**（UMM 日志 01:23 那次）
  与 **`3530458498_三球`（Oyasmy，01:12 那次）**。
- **实锤（直接读成品谱的 `AnimateTrack` + 模组运行日志，不靠猜）**：

  | 成品谱 | 聚合（聚拢） | 淡入 |
  |---|---|---|
  | CI-X_三球（v2.50.73 换算） | **11 段 / 533 格（88%）** | 11 段 / 76 格（**12%**） |
  | Oyasmy_三球（v2.50.72 换算） | **7 段 / 918 格（84%）** | 2 段 / 22 格（**2%**） |

- **根因**：v2.50.73 的 `AssembleOnlyWhenOverlap` 判的是 **段级** ——「段内含任一重合格 ⇒ 整段算重叠段」。
  而换算件里几乎**每个密段都含至少一个重合格**（CI-X 11/11 段、Oyasmy 7/7 段）⇒ 全谱 84~88% 的格被拉成
  「聚合（聚拢）」，淡入只剩 2~12% —— 用户看到的正是「淡入没了」。
- **修法**（`src/TrackDensityAnimator.cs`）：
  1. 出现动画档位从「段级」改成**逐格**判定（新局部函数 `TierAt`）：**0** = 密格且**该格自身**真重合
     （聚合 / 聚拢）、**1** = 密格但不重合（`Fade` 淡入，**淡出仍按密度自适应**）、**2** = 非密格（其它段）；
  2. `overlapTile[]` 不再从 `DenseRun.Overlap`（段级）派生，改为取**该格自身**的重合标志；
  3. 把 `FindDenseRuns` 里的几何统计抽成
     `ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors)`，
     让「判密」与「聚合门控」共用**同一份**判据，避免两处各算一遍导致判据漂移；
  4. 统计拆成 `assembleSegments` / `denseFadeSegments`，报告日志能分别看到聚合段数与淡入段数。
- **实测影响（离线复算，同一判密口径）**：CI-X 聚合覆盖 **88% → 59%**（段 11 → 9）、
  Oyasmy **84% → 61%**（段 7 → 24）。段级方案无论怎么收紧都救不回来：
  「段内含完全重合才聚合」= 82% / 98%、「段内重叠格占比 ≥60% 才聚合」= 49% / 41%（过度），
  **只有格级**能真正把淡入还回来。
- **回退**：`Settings.xml` 里 `TrackDensityAssembleOnlyWhenOverlap = false`（退回 v2.50.72 的「凡判密就聚合」）。
- **生效前提**：编舞在**换算时**写入 ⇒ 旧成品不会自己变，**需要重新换算**该关卡。
- **校验**：`tools/_verify2574.py`（静态断言源码 + 部署 dll 的运行时字符串）。

## v2.50.73 修复：聚合（聚拢）只在真重合时用——不重叠的密格段改走淡入淡出
"""

README_TAIL = "（聚合绑真重合、淡出绑密度）。**\n"
README_NEW = README_TAIL + "104. 聚合（聚拢）门控从段级收紧到格级修复——淡入回来了（v2.50.74，用户原话：「怎么没有淡入了」；诊断现场 = 用户刚重新换算的 CI-X_三球 与 3530458498_三球（Oyasmy））。**实锤（直接读成品谱 `AnimateTrack` + 模组运行日志）**：CI-X_三球（v2.50.73 换算）聚合 **11 段 / 533 格（88%）**、淡入 11 段 / 76 格（**12%**）；Oyasmy_三球（v2.50.72 换算）聚合 **7 段 / 918 格（84%）**、淡入 2 段 / 22 格（**2%**）。**根因**：v2.50.73 的 `AssembleOnlyWhenOverlap` 判的是**段级**（段内含任一重合格 ⇒ 整段算重叠段），而换算件里几乎每个密段都含至少一个重合格（CI-X 11/11、Oyasmy 7/7）⇒ 全谱 84~88% 的格被拉成聚合。**修法**（`src/TrackDensityAnimator.cs`）：①出现动画档位改**逐格**（新局部函数 `TierAt`）：0 = 密格且该格自身真重合（聚合/聚拢）、1 = 密格但不重合（`Fade` 淡入，**淡出仍按密度自适应**）、2 = 非密格（其它段）；②`overlapTile[]` 不再从 `DenseRun.Overlap`（段级）派生，改取**该格自身**标志；③把 `FindDenseRuns` 的几何统计抽成 `ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors)`，让「判密」与「聚合门控」共用同一份判据（避免两处漂移）；④统计拆 `assembleSegments` / `denseFadeSegments`，日志分别显示。**为什么必须格级（离线复算，同口径）**：段级方案全都救不回来 ——「段内含完全重合才聚合」= CI-X 82% / Oyasmy 98%、「段内重叠格占比 ≥60% 才聚合」= 49% / 41%（过度）；**只有格级**能把聚合覆盖从 88%/84% 降到 **59%/61%**（淡入 41%/39%，段数 CI-X 9 / Oyasmy 24）。**回退**：`Settings.xml` 的 `TrackDensityAssembleOnlyWhenOverlap = false`。**生效前提**：编舞在**换算时**写入 ⇒ 需**重新换算**。校验 `tools/_verify2574.py`。**教训：在「段」这个尺度上做布尔判定，只要段够长、换算又把重叠铺开，就必然退化成「全段聚合」——门控粒度必须与用户真正在意的东西同尺度（他在意的是「这一块轨道叠没叠」，那是格级的事）。**\n"


def patch(path, pairs):
    raw = io.open(path, "rb").read().decode("utf-8")
    for i, (old, new) in enumerate(pairs):
        cnt = raw.count(old)
        if cnt != 1:
            print("!! %s 片段 %d 命中 %d 次" % (os.path.basename(path), i + 1, cnt))
            sys.exit(1)
        raw = raw.replace(old, new)
    io.open(path, "wb").write(raw.encode("utf-8"))
    print("OK %s（%d 处）" % (os.path.basename(path), len(pairs)))


patch(UPD, [(HEAD_OLD, HEAD_NEW)])
patch(README, [(README_TAIL, README_NEW)])
print("README 行数:", len(io.open(README, "rb").read().decode("utf-8").splitlines()))
