# -*- coding: utf-8 -*-
"""SKILL.md 版本链更新至 v2.50.27。"""
import io

p = r"C:/Users/miden/.workbuddy/skills/adofai-devmode-dev/SKILL.md"
t = io.open(p, "r", encoding="utf-8").read()
t = t.replace("本技能**最后更新于 v2.50.26**", "本技能**最后更新于 v2.50.27**")

anchor = "非泛型 IList 需要 using System.Collections（文件里已有 Generic 时容易漏）。"
assert anchor in t, "anchor not found"
add = anchor + (
    "｜**`2.50.27` 其它轨道「分散·近」出现**（用户口径「其他的淡出淡入要就要轨道出现的分散，要近的」）："
    "淡出淡入分级从「按段峰值」改**逐格**——FindDenseRuns 覆盖格 = 密格档（Fade+预隐藏+密度自适应淡出），"
    "其余格 = 其它档（出现动画 = TrackAnimationType.**Assemble**「分散·近」：每格球到前 ahead 拍从 ±4 格随机散点+随机旋转聚回原位；"
    "Assemble_Far=±8 远档；淡出 3 拍固定）。**关键机制（反编译 ffxFloorAppearPlus/ffxChangeTrack 钉死）**："
    "①AnimateTrack 是状态型：事件之后每格都挂 ffxChangeTrack，tilesAhead/beatsAhead 按 speed 比例缩放后逐格生效——"
    "每格在自己的 entryTime − tilesAhead×拍长 触发，天然逐格错开；②开局/重生时 scrVfxPlus.ScrubToTime(0/entryTime) 会调 "
    "ffxFloorAppearPlus.FloorSetup() 布初始态：Fade=opacity 0、Assemble=位置散开±4+旋转±75°（**不碰透明度**）⇒ "
    "Assemble 段绝不能配 MoveTrack 预隐藏（opacity 0），否则聚回来仍隐形——两档互斥，只有 Fade 需要预隐藏；"
    "③出现动画时长 = min(半拍, 0.5s)；消失动画 startTime = nextfloor.entryTime + tilesBehind×拍长。"
    "段尾「恢复作者状态」只在下一段是排除区时插，密/非密切界不插（下一段段首事件就定义新状态）。"
    "新设置 TrackAnimOthersAppear（默认 Assemble）。教训：校验镜像里「其它档段峰值 ≥50」不一定是错——"
    "密度在阈值附近震荡时不会有连续 8 格 ≥50，FindDenseRuns 正确地不判密，断言要查「段内最长连续密格 < 8」。")
t = t.replace(anchor, add)
io.open(p, "w", encoding="utf-8").write(t)
print("ok", "v2.50.27" in t)
