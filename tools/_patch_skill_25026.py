# -*- coding: utf-8 -*-
import io
p = r"C:/Users/miden/.workbuddy/skills/adofai-devmode-dev/SKILL.md"
t = io.open(p, 'r', encoding='utf-8').read()
t = t.replace("本技能**最后更新于 v2.50.25**", "本技能**最后更新于 v2.50.26**")
anchor = "非泛型 IList 需要 using System.Collections（文件里已有 Generic 时容易漏）。"
add = (anchor
    + "｜**`2.50.26` 淡出分两档**（用户口径「其它轨道改成3拍淡出，5~7淡入，除了作者的轨道显示和消失、"
    "三球转换的密度检测淡出淡入」）：全谱编舞段循环里按段内峰值角度密度分档——≥AngleDensity(50) 的密区段保留 "
    "BeatsForDensity 自适应淡出（0.5~3 拍×convRate），其它段固定 TrackAnimFadeOutBehind（默认 10→3）。"
    "**迁移坑**：Settings.xml 已被上一版写进默认值 10，改默认值必须配一次性迁移标记"
    "（TrackAnimFadeOutBehindMigrated，只迁「正好等于旧默认值」的）；且迁移在游戏加载时执行，"
    "部署后立即读 Settings.xml 看到的还是旧值，校验脚本别把它当 FAIL（提示即可）。"
    "校验坑：局部变量（如 denseSegments）不进 dll 元数据，符号检查只能查字段/类型名。")
assert anchor in t
t = t.replace(anchor, add)
io.open(p, 'w', encoding='utf-8').write(t)
print('ok', 'v2.50.26' in t)
