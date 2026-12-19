# -*- coding: utf-8 -*-
"""v2.50.71 核心对拍：把「原始场景布局」与「v2.50.69 新提取」逐格比。

关键：作者在 XT-X 里的 MoveTrack 是**单格 +Y 动画**（dur=1.5拍）。
游戏里 MoveTrack 只动 transform，**不动 offsetPos**。
但模组复原 PositionTrack 时读的是 transform.position − startPos。

⚠ 重要：v2.50.63 之后 startPos 由 PrepVfx **在事件烘焙（ApplyEventsToFloors）之后重捕**
   ⇒ startPos 已含 PositionTrack 的 offsetPos，**不含** MoveTrack 的运行时 tween。
   ⇒ transform − startPos 在**截图那一刻**（MoveTrack tween 已跑完）会**包含 MoveTrack 位移**！

所以 v2.50.69 的逻辑是：
   「MoveTrack 把格子搬走了 ⇒ transform−startPos 里混进了 MoveTrack 位移 ⇒ 这不是静态布局，
     PositionTrack 不该把它烘成静态。」—— **正确**。

问题是：**MoveTrack 位移被排除后，剩下的静态布局是什么？**
   = 原始 offsetPos（作者手写的静态阶梯）。

⇒ 因此真正该问的是：**新提取的 16 条 PositionTrack，是否等于「原始场景 offsetPos 阶梯」？**
"""
import json, os

# 1) 新提取（v2.50.69，10/5）
NEW = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
# 2) 旧提取（v2.50.67，9/29 —— 这一版是 v2.50.69 修之前）
OLD = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai"

def load(p):
    return json.loads(open(p, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)

def stair(d, tag):
    acts = sorted(d['actions'], key=lambda a: (a['floor'], 0 if a['eventType'] == 'PositionTrack' else 1))
    by = {}
    for a in acts:
        by.setdefault(a['floor'], []).append(a)
    vec = [0.0, 0.0]
    out = {}
    for f in range(0, max(by) + 1):
        v2 = list(vec)
        for a in by.get(f, []):
            if a['eventType'] == 'PositionTrack':
                off = a.get('positionOffset') or [0.0, 0.0]
                v2[0] += off[0]; v2[1] += off[1]
                vec = list(v2)
        out[f] = (round(v2[0], 3), round(v2[1], 3))
    return out

SN, SO = stair(load(NEW), 'new'), stair(load(OLD), 'old')
# 旧提取的 floor 整体 -1（口径见上轮对拍），对齐后比
print("floor |  新提取 offsetPos   | 旧提取(对齐-1) offsetPos | 同否")
diff = 0
for f in range(120, 250):
    a = SN.get(f, (0, 0))
    b = SO.get(f + 1, (0, 0))   # 旧提取 floor 需 -1 对齐
    same = (abs(a[0]-b[0]) < 1e-2 and abs(a[1]-b[1]) < 1e-2)
    if not same: diff += 1
    print(" %4d | %-18s | %-24s | %s" % (f, a, b, "OK" if same else "DIFF"))
print("\nDIFF 格数 =", diff)
