# -*- coding: utf-8 -*-
import io
p = r"C:/Users/miden/.workbuddy/skills/adofai-devmode-dev/SKILL.md"
t = io.open(p, 'r', encoding='utf-8').read()
t = t.replace("本技能**最后更新于 v2.50.24**", "本技能**最后更新于 v2.50.25**")
old = "PositionTrack 还有 editorOnly（暂停才生效）/justThisTile（只动本格）/relativeTo 字段。"
new = (old
    + "｜**`2.50.25` 遮挡搬格**（用户配方「在遮挡的地方放一个位置轨道，设置在周围没方块的地方，然后再前几个加一个移动轨道，"
    "设置全部起点方块，两个数值都填位置轨道在的轨道数，位置偏移填负数」）：新模块 OcclusionRelocator——跨段重叠"
    "（索引差≥6 且中心距<0.9）的**后格 j** 插 PT(justThisTile=true, +P=空地) + 前第 4 格 MT(范围{j}, −P, 4/3拍 OutCirc)。"
    "**机制账（本次反编译钉死）**：①justThisTile=true ⇒ 偏移只落当前格不并进 running vector"
    "（ApplyEventsToFloors `if(!output6) vector=vector2`），否则 PT 会把整条尾巴搬走；"
    "②MoveTrack 目标=startPos(含 PT 烘焙)+positionOffset ⇒ −P 正好还原；"
    "③行星落点=scrPlanet storedPosition=**floor.transform.position**（跟烘进位移走）"
    "⇒ 停在空地的格子必须搬回原位再落球。"
    "注意区分作者的「电梯过渡」惯用法（PT@F+P 与 MT@F-1 范围{F-1}+P **同号**，球站格上一起滑进位移尾巴，是演出不是遮挡修复）"
    "——用户配方与它是两回事，别混。与淡出编舞通道独立（MoveTrack 缺字段=disabled）；作者 PT/MT 格让位；"
    "eventTag=devmode-reloc 幂等；上限 80 格按盖住数取前 N。"
    "教训：字符串字面量校验一律 UTF-16LE（\"devmode-reloc\" 这种 ASCII 字面量也在 #US 堆，用 UTF-8 搜必假阴性）；"
    "非泛型 IList 需要 using System.Collections（文件里已有 Generic 时容易漏）。")
assert old in t, "anchor not found"
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8').write(t)
print('ok', 'v2.50.25' in t)
