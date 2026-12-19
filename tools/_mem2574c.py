# -*- coding: utf-8 -*-
"""v2.50.74 记忆同步 C：MEMORY.md 三处精简（20,086 → ≤20,000）。"""
import io
import sys

P = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\memory\MEMORY.md"

A_OLD = """- `ffmpeg.exe` **PNG encoder 被禁** + 中文路径乱码 ⇒ 出 `.bmp`+ASCII 路径+`-pix_fmt bgr24`，纯 Python 手写 PNG。
"""
A_NEW = """- `ffmpeg.exe` **PNG encoder 被禁**+中文路径乱码 ⇒ 出 `.bmp`+ASCII 路径，纯 Python 手写 PNG。
"""

B_OLD = """   - **通用原则：换算/缩放后进入下游的派生量（密度、速度、占比…），其比较阈值要么反缩放回原口径，要么同步缩放。**
"""
B_NEW = """   - **通用原则：换算后进入下游的派生量，其比较阈值要么反缩放回原口径，要么同步缩放。**
"""

C_OLD = """   - 修：改**逐格**（`TierAt`：0 密格+真重合=聚合 / 1 密格不重合=淡入 / 2 非密格=其它段），`overlapTile` 取该格自身标志，
     判据抽成 `ComputeProximity` 与判密共用。CI-X 88%→**59%**、oyasmy 84%→**61%**、全库 61%→**40%**。
     段级收紧无效（含完全重合 82%/98%、占比 ≥60% 49%/41%）。
"""
C_NEW = """   - 修：改**逐格**判定（密格且该格自身真重合才聚合；`TierAt` 三档：聚合/淡入/其它段），`overlapTile` 取该格自身标志，
     判据抽成 `ComputeProximity` 与判密共用。CI-X 88%→59%、oyasmy 84%→61%、全库 61%→40%；
     段级收紧无效（含完全重合 82%/98%、占比 ≥60% 49%/41%）。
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
print("MEMORY.md %d -> %d 字节（%s）" % (before, after, "达标 ≤20000" if after <= 20000 else "仍超限"))
sys.exit(0 if after <= 20000 else 1)
