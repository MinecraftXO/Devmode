# -*- coding: utf-8 -*-
"""v2.50.30 SKILL.md 补丁"""
import io

P = r"C:/Users/miden/.workbuddy/skills/adofai-devmode-dev/SKILL.md"
t = io.open(P, "r", encoding="utf-8").read()
assert "本技能**最后更新于 v2.50.29**" in t
t = t.replace("本技能**最后更新于 v2.50.29**", "本技能**最后更新于 v2.50.30**")

old = "校验要加反断言（管线仍在 + dll 功能符号仍在），证明「面板隐藏 ≠ 功能删除」。"
assert old in t
new = old + ("｜**`2.50.30` 修「视角乱甩」+去聚合动画（v2.50.25 搬格的致命 bug 被用户实测揪出）**："
             "①FindParkSpot 返回停点**世界坐标**，被直接当 PositionTrack 的 positionOffset"
             "（relativeTo=ThisTile = **相对偏移**）写入 ⇒ 格子搬到「本格+几十格」天边（实测 390 号 +81 格），"
             "球到前 MT 带同量级反向位移从天边飞回 = 用户说的「聚合动画」，且被 CameraTrackMoveFollow"
             "（读球所在格 transform−(startPos+offsetPos)）牵进镜头 = 「视角乱甩」。修复：PT/MT 都写"
             "停点−本格的相对偏移 + CameraTrackMoveFollow 排除 RelocatedFloors（换算时登记、Reset 清空；"
             "scrFloor.index 在基类 ADOBase，GetField 要 FlattenHierarchy）。**教训：相对偏移 vs 世界坐标"
             "是 ADOFAI 位移事件的第一坑，写 offset 前先问 relativeTo 语义；用户报「乱甩/乱飞」先查模组"
             "自己插的位移事件量级**（成品 JSON 里 positionOffset 绝对值 >10 格必是 bug）。"
             "②Assemble→Fade 回退（用户实效后改主意，口径反复属正常——改默认值+迁移标记即可，别删功能）。"
             "③**编舞覆盖率要用换算成品谱验证**（编舞跑在换算中途 angleList 上，B 段重铺改了转角）；"
             "日志显示 3651163732 只 3 段/159 格 = 作者 9 个 Fade AT 治理区间管全谱，属「优先作者演出」正确行为。"
             "④模组 PositionTrack 的 eventTag 在成品 JSON 丢失（MT 有 PT 无，未深究）——重复换算靠"
             "「作者位移事件让位」防叠加。⑤排查利器：**Player.log 里的换算报告**"
             "（C:/Users/miden/AppData/LocalLow/7th Beat Games/A Dance of Fire and Ice/Player.log，"
             "grep [devmode]）有每张谱的完整模块报告，比离线镜像更权威。")
t = t.replace(old, new)
io.open(P, "w", encoding="utf-8").write(t)
print("ok", "v2.50.30" in t)
