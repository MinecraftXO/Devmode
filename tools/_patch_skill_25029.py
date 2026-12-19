# -*- coding: utf-8 -*-
"""v2.50.29 SKILL.md 版本链补丁（第二版，按实际锚点）"""
import io

P = r"C:/Users/miden/.workbuddy/skills/adofai-devmode-dev/SKILL.md"
t = io.open(P, "r", encoding="utf-8").read()
assert "本技能**最后更新于 v2.50.28**" in t
t = t.replace("本技能**最后更新于 v2.50.28**", "本技能**最后更新于 v2.50.29**")

old = "校验坑：局部变量（如 denseSegments）不进 dll 元数据，符号检查只能查字段/类型名。"
assert old in t
new = old + ("｜**`2.50.29` 面板纠偏**：v2.50.28 删错了对象——用户要删的是**三球区的无关选项**，"
             "基础页五项（游戏标题/愚人节方块/愚人节漩涡/Debug/旧版自动播放）要保留。恢复基础页五项（每项一行 ↳ 简略介绍）；"
             "三球区删四项（AskUserQuestion 确认）：圆弧重铺、自动整理轨道、只修出屏运镜、长演出彻底跟球——"
             "**只删面板 UI，Settings 字段与换算管线逻辑全保留**（控制台/Settings.xml 仍可控）。"
             "教训：删面板选项前先问用户删哪些，别按自己的「无关」判断删基础功能；"
             "校验要加反断言（管线仍在 + dll 功能符号仍在），证明「面板隐藏 ≠ 功能删除」。")
t = t.replace(old, new)
io.open(P, "w", encoding="utf-8").write(t)
print("ok", "v2.50.29" in t)
