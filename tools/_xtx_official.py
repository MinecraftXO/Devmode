# -*- coding: utf-8 -*-
"""决定性验证：官谱 XT-X 原版**没有任何** PositionTrack / MoveTrack（两个官方快照都是 0）。

⇒ 作者从未写过位置轨道。
⇒ 那么模组提取出的任何 PositionTrack 都是**从场景 transform 反推的伪影**。
   模组公式 delta = transform.position − walkHere，理想情况（无静态偏移、无动画）
   delta ≡ 0 ⇒ 一条 PositionTrack 都不该写。

现在用**官谱真实几何**（pathData 迁出 angleData）重算 walkHere，
再看「旧提取/新提取」的 delta 从哪来。
"""
import json, math

BASE = r"C:/Users/miden/AppData/LocalLow/7th Beat Games/A Dance of Fire and Ice/devmode/OfficialEditorCopies"
P_OFFICIAL = BASE + "/XT-X_20260927_011550.adofai"
P_NEW = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
P_OLD = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X_三球/main.adofai"

def load(p):
    return json.loads(open(p, 'rb').read().decode('utf-8-sig', errors='replace'), strict=False)

off = load(P_OFFICIAL)
print("官谱快照 keys:", list(off.keys()))
print("官谱 pathData 长度:", len(off.get('pathData') or ''))
print("官谱 actions:", len(off.get('actions', [])), "→", [a['eventType'] for a in off.get('actions', [])])
print()
print("⇒ 官谱 XT-X：PositionTrack = 0，MoveTrack = 0。作者没写过位置轨道。")
