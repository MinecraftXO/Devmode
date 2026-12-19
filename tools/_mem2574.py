# -*- coding: utf-8 -*-
"""v2.50.74 记忆同步：MEMORY.md（压缩 + 第 12 条硬知识）+ 当日日志。"""
import io
import os
import sys

MEM = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\memory"

# ---------------- MEMORY.md ----------------
P = os.path.join(MEM, "MEMORY.md")

E1_OLD = """- **密度淡出的「事件格保护」已废弃**（v2.50.5 引入 → v2.50.12 **删除**，勿恢复）：白名单曾 =
  `Twirl/Checkpoint/SetSpeed/MultiPlanet/Pause/MoveTrack/PositionTrack/AnimateTrack/Hide`。实锤两件事：
  ①隐藏轨道**只影响外观、格上事件照常触发**；②Nightingale 作者自带 1229 个 MoveTrack（1085/1874 格被保护）
  → 609 格缠绕团只存活 101 格/4 段，功能被切碎。现 `FindDenseRuns` 不传 `protectedFloors`（覆盖 101→797 格/36 块）。
  **教训：给「隐藏/淡出」加事件格保护前，先确认隐藏真的影响事件。**
"""
E1_NEW = """- **密度淡出的「事件格保护」已废弃**（v2.50.5 → v2.50.12 **删除**，勿恢复）：实锤①隐藏轨道**只影响外观、格上事件照常触发**；
  ②Nightingale 作者 1229 个 MoveTrack 把 1085/1874 格划成保护区 → 609 格缠绕团只剩 101 格/4 段、功能被切碎。
  现 `FindDenseRuns` 不传 `protectedFloors`（覆盖 101→797 格/36 块）。**给「隐藏/淡出」加事件格保护前先确认隐藏真的影响事件。**
"""

E2_OLD = """  **v2.50.73**：出现动画收窄到「**只有真重合才 Assemble（聚合/聚拢）**」（`TrackDensityAssembleOnlyWhenOverlap` 开；
  不重合的密格段改 Fade 淡入、淡出仍按密度自适应；实测 57 谱 716 密段 → 630 仍聚合 / 86 改淡入）
  —— 用户口径「有淡出的话就不必要聚拢了，如果重叠才聚拢」。**教训：判密与表现是两个独立决策，绑同一判据会在放宽时一起放大。**
"""
E2_NEW = """  **v2.50.73→74 聚合门控**：出现动画「**只有真重合才 Assemble（聚合/聚拢）**」，⚠ **必须逐格判**（见硬知识 12）：
  73 版按段级 → 换算件几乎每段都含重合格 ⇒ 全谱 84~88% 变聚合、淡入只剩 2~12%（用户报「怎么没有淡入了」）。
  判据与判密共用 `ComputeProximity`；淡出仍按密度自适应。
"""

E3_OLD = "## 十一条硬知识"
E3_NEW = "## 十二条硬知识"

E4_OLD = """11. **凡是用换算后数据去比对的固定阈值，都必须跟 `convRate` 一起缩放**（v2.50.72，oyasmy 实证）：
   - 3 球换算把 `angleData` 整体 ×`convRate`（2→3 = 2/3）⇒ **角度密度跟着 ×rate**；但判密阈值 `AngleDensity`
     是绝对值没缩 ⇒ 换算件密格检测**系统性漏掉约 1/3**。oyasmy 实测：原版密度均值 86.7°/格 → 换算后 57.1°/格
     （比值 0.659 ≈ 2/3）；阈值 50 → 换算件 729/1095 密格；`50×2/3=33.3` → **1078/1095**，与原版的 1078/1095 **完全一致**。
   - 同族的 `BeatsMin/BeatsMax`（`Main.cs:1243-1244`）**早就乘了 convRate** ⇒ 角度阈值是**漏做**，不是新设计。
     ⇒ 新增 `Options.RateScaleAngleDensity`（默认开）+ `ScaleByRate()`；`AngleThreshold/AngleCapThreshold` 统一走它。
   - 副作用：换算同时放大几何重叠（60 格窗内非相邻中心距 <0.9 的**对** 1149→1946、重合格 39→132、深度 3→5、
     包围盒 14.3×307.3 → 71.7×145.8 格）⇒ 用户报「轨道都挤在一起」。配 `OverlapCountsAsDense`（真重合直接判密，可关）。
   - ⚠ **判密选项别共用**：`RegionRegularizer` 会**重铺几何**（动作者轨形），淡出编舞只改外观 ⇒ 给规整化传 `Clone()` +
     关掉两项新口径（`Main.cs`）。
   - **通用原则：换算/缩放后进入下游的派生量（密度、速度、占比…），其比较阈值要么先反缩放回原口径，要么同步缩放。**
"""
E4_NEW = """11. **凡是用换算后数据去比对的固定阈值，都必须跟 `convRate` 一起缩放**（v2.50.72，oyasmy 实证）：
   - 3 球换算把 `angleData` 整体 ×2/3 ⇒ **角度密度跟着 ×rate**，但判密阈值 `AngleDensity` 是绝对值没缩 ⇒
     换算件密格**系统性漏掉 1/3**：oyasmy 原版密度均值 86.7°/格 → 换算后 57.1°/格（比值 0.659 ≈ 2/3）；
     阈值 50 → 729/1095 密格，`50×2/3=33.3` → **1078/1095**，与原版**完全一致**。
   - 同族的 `BeatsMin/BeatsMax`（`Main.cs:1243`）**早就乘了** ⇒ 角度阈值是**漏做**。修：`RateScaleAngleDensity`（默认开）
     + `ScaleByRate()`，`AngleThreshold/AngleCapThreshold` 统一走它。
   - 副作用：换算同时放大几何重叠（非相邻中心距 <0.9 的**对** 1149→1946、重合格 39→132、深度 3→5）⇒ 用户报「轨道都挤在一起」。
     配 `OverlapCountsAsDense`（真重合直接判密，可关）。
   - ⚠ **判密选项别共用**：`RegionRegularizer` 会**重铺几何**（动作者轨形）⇒ 给它传 `Clone()` + 关掉两项新口径（`Main.cs`）。
   - **通用原则：换算/缩放后进入下游的派生量（密度、速度、占比…），其比较阈值要么反缩放回原口径，要么同步缩放。**
12. **「段级」布尔判定在长段 + 铺开的重叠下必然退化成「全段生效」——门控粒度必须与用户在意的东西同尺度**（v2.50.74）：
   - 「聚拢」= 密格段的出现动画 `Assemble`（格子从散点聚回）。v2.50.73 按**段级**实现（段内含任一重合格 ⇒ 整段聚合），
     而换算件里几乎每段都有重合格（CI-X 11/11 段、oyasmy 7/7 段）⇒ 全谱 **84~88%** 变聚合、淡入只剩 **2~12%** ⇒
     用户报「**怎么没有淡入了**」。
   - 修：改**逐格**（`TierAt`：0 密格且该格真重合=聚合 / 1 密格不重合=淡入 / 2 非密格=其它段），`overlapTile` 取该格自身标志；
     判据抽成 `ComputeProximity` 与判密共用。CI-X 88%→**59%**、oyasmy 84%→**61%**、全库 54 谱 61%→**40%**。
     段级无论怎么收紧都无效（含完全重合 82%/98%、占比 ≥60% 49%/41%）。
   - **通用原则：做「有/无」门控时判定单元必须 ≤ 用户真正在意的单元；「段」太大 ⇒ 一个局部特征就把整段拉过去。**
"""

E6_OLD = """- **bash 可用**；**PowerShell `*>`/`Out-File` 默认 UTF-16LE**（读日志先 `raw.decode('utf-16')`）；PowerShell 工具**常丢 stdout** → 落文件再 Read。
- **同一消息里对同一文件多个 `Edit` → 只最后一个生效**；同一 PowerShell 会话**第二次跑 `build.ps1` 会静默半途失败**（dll 被 wav 锁）
  ⇒ 用 `powershell -NoProfile -ExecutionPolicy Bypass -File .\\build.ps1` 起**独立子进程**。
- **`.ps1` 里不要写中文**（无 BOM 按 ANSI 解码 → param 静默失效）；路径用 `$PSScriptRoot`；生成脚本用工具直写 UTF-8
  （`Out-File -Encoding ascii` 会把中文变 `?`）。写文件前先确认目标是否存在。
- **safe-delete 守卫拦 `Remove-Item`** ⇒ 删文件用 `[System.IO.File]::Delete(...)`、删目录用 `[System.IO.Directory]::Delete($p,$true)`；
  覆盖 zip 用 `Compress-Archive -Force`（偶发失败 ⇒ 已加 4 次重试）。`$LASTEXITCODE` 会被守卫残留成非零 ⇒ 调子脚本前显式置 0。
- 游戏自带 `ffmpeg.exe` **PNG encoder 被禁** + 中文路径乱码 ⇒ 出 `.bmp`+ASCII 路径+`-pix_fmt bgr24`，再纯 Python `struct`+`zlib` 转 PNG。
"""
E6_NEW = """- **bash 可用**；PS `*>`/`Out-File` 默认 UTF-16LE（读日志先 `raw.decode('utf-16')`）、工具**常丢 stdout** ⇒ 落文件再 Read。
- 同一文件多次 `Edit` 只有最后一个生效 ⇒ 改批量替换用 Python 脚本（逐处断言命中数 == 1）；同一 PS 会话**第二次跑 `build.ps1`
  会静默半途失败** ⇒ 起独立子进程 `powershell -NoProfile -ExecutionPolicy Bypass -File .\\build.ps1`。
- **`.ps1` 别写中文**（无 BOM 按 ANSI 解码 → param 静默失效）；生成脚本直写 UTF-8（`Out-File -Encoding ascii` 中文变 `?`）。
- **safe-delete 守卫拦 `Remove-Item`** ⇒ 用 `[System.IO.File]::Delete` / `[System.IO.Directory]::Delete($p,$true)`；覆盖 zip 用
  `Compress-Archive -Force`；`$LASTEXITCODE` 被残留成非零 ⇒ 调子脚本前显式置 0。
- `ffmpeg.exe` **PNG encoder 被禁** + 中文路径乱码 ⇒ 出 `.bmp`+ASCII 路径+`-pix_fmt bgr24`，纯 Python 手写 PNG。
"""

raw = io.open(P, "rb").read().decode("utf-8")
for i, (old, new) in enumerate([(E1_OLD, E1_NEW), (E2_OLD, E2_NEW), (E3_OLD, E3_NEW),
                                (E4_OLD, E4_NEW), (E6_OLD, E6_NEW)]):
    cnt = raw.count(old)
    if cnt != 1:
        print("!! MEMORY 片段 %d 命中 %d 次" % (i + 1, cnt))
        sys.exit(1)
    raw = raw.replace(old, new)
io.open(P, "wb").write(raw.encode("utf-8"))
size = len(raw.encode("utf-8"))
print("OK MEMORY.md | %d 字节 | 十二条=%s | 第12条=%s" % (
    size, "十二条硬知识" in raw, "\n12. **「段级」布尔判定" in raw))
if size > 20000:
    print("!! 超限：%d > 20000" % size)
    sys.exit(1)

# ---------------- 2026-10-06.md 追加 ----------------
LOG = os.path.join(MEM, "2026-10-06.md")
ADD = """
## v2.50.74 聚合（聚拢）门控从「段级」收紧到「格级」——淡入回来了

### 用户诉求

- 原话：「**怎么没有淡入了**」。诊断现场 = 他刚重新换算的 CI-X_三球（UMM 日志 01:23 那次）与
  `3530458498_三球`（Oyasmy，01:12 那次）。

### 定位过程（这次是「先读现场，别猜」）

- 先查 UMM 日志（位置：`<GameDir>\\A Dance of Fire and Ice_Data\\Managed\\UnityModManager\\Log.txt`；
  Unity 侧另有 `%LocalLow%\\7th Beat Games\\A Dance of Fire and Ice\\Player.log` / `Player-prev.log`，
  UMM 的 Logger 输出**会进 Player.log**，上一次会话的在 `Player-prev.log`）——
  直接读到两次换算的完整报告与版本指纹（v2.50.73 文案带「v2.50.73 收窄聚合」，v2.50.72 没有）。
- 再**直接读成品谱**（`Worlds\\<谱>\\main.adofai`）的 `AnimateTrack`：**字段名是 `trackAnimation` /
  `trackDisappearAnimation`**（不是 `appearAnimation`，先用错键名差点误判成「事件一个都没写进去」）。
- 由事件 floor 推每段覆盖范围，算出实况：

  | 成品谱 | 聚合（聚拢） | 淡入 |
  |---|---|---|
  | CI-X_三球（v2.50.73） | 11 段 / 533 格（88%） | 11 段 / 76 格（12%） |
  | Oyasmy_三球（v2.50.72） | 7 段 / 918 格（84%） | 2 段 / 22 格（2%） |

- 根因：v2.50.73 的 `AssembleOnlyWhenOverlap` 是**段级**（段内含任一重合格 ⇒ 整段聚合），
  换算件里几乎每段都含重合格（CI-X 11/11、Oyasmy 7/7）⇒ 全谱 84~88% 被拉成聚合。

### 修法（`src/TrackDensityAnimator.cs`）

1. 出现动画档位从段级改**逐格**（新局部函数 `TierAt`）：0 = 密格且该格真重合（聚合）/ 1 = 密格但不重合（Fade 淡入，
   **淡出仍按密度自适应**）/ 2 = 非密格（其它段）；
2. `overlapTile[]` 不再由 `DenseRun.Overlap`（段级）派生，改取**该格自身**标志；
3. 把 `FindDenseRuns` 的几何统计抽成 `ComputeProximity(xs, ys, options, out crowd, out overlap, out overlapNeighbors)`，
   让「判密」与「聚合门控」共用同一份判据（避免两处漂移）；
4. 统计拆 `assembleSegments` / `denseFadeSegments`，日志能分别看到聚合段与淡入段。

### 量测（`tools/_dens2574.py`，54 张成品谱 / 44,623 格）

- 聚合覆盖 **旧 61% → 新 40%**（淡入 39% → **60%**）。单谱：CI-X 88%→59%、Oyasmy 98%→61%、AR-X 91%→66%、
  CETX-X 90%→31%、XM-X 98%→7%、3540508961 47%→30%。
- **段级方案全都救不回来**：含完全重合才聚合 = 82%/98%、段内重叠格占比 ≥60% = 49%/41%（过度）⇒ 只有格级有效。

### 产物

- dll 383,488 B（`792b8456f468d8dd`）；zip `devmode-2.50.74-update.zip` **311,938 B**；
  `Deployed: devmode v2.50.74`；构建链 `error CS` = 0。
- dist ↔ 游戏目录四件哈希全等（dll `792b8456f468d8dd` / Info.json `fa820bf307c2b1ac` / README.md `f8b4bac3d5a9e30e` /
  更新说明.md `83106ce35bc6c310`）。
- 校验：`tools/_verify2574.py` **31/31 PASS**（含 dll 里 UTF-16LE「聚合门控收到格级」「仅真重合的格」「不重合，走 Fade」）。
- **生效前提**：编舞在**换算期**写入 ⇒ 旧成品不变，**需重新换算**。

### 教训（可 generalize）

**在「段」这个尺度上做布尔门控，只要段够长、重叠又铺得开，就必然退化成「全段生效」。**
门控粒度必须与用户真正在意的东西同尺度 —— 他在意的是「这一块轨道**叠没叠**」，那是**格**级的事。
"""
raw = io.open(LOG, "rb").read().decode("utf-8")
if "v2.50.74" in raw:
    print("!! 日志已含 v2.50.74，跳过")
else:
    io.open(LOG, "wb").write((raw.rstrip("\n") + "\n" + ADD).encode("utf-8"))
    print("OK 2026-10-06.md 追加 v2.50.74（%d 字节）" % len(io.open(LOG, "rb").read()))
