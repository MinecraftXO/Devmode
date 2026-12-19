# -*- coding: utf-8 -*-
"""SKILL.md 版本链更新至 v2.50.28。"""
import io

p = r"C:/Users/miden/.workbuddy/skills/adofai-devmode-dev/SKILL.md"
t = io.open(p, "r", encoding="utf-8").read()
t = t.replace("本技能**最后更新于 v2.50.27**", "本技能**最后更新于 v2.50.28**")

anchor = "断言要查「段内最长连续密格 < 8」。"
assert anchor in t, "anchor not found"
add = anchor + (
    "｜**`2.50.28` 面板瘦身+修打开卡顿**（用户口径「每次在UMM里打开选项都会卡比较长的时间，删一些无关选项，"
    "每个单选框后加一个简略介绍，其他无关介绍全删」）：①卡顿根因 = EnsureLoadFolderList **首次打开面板同步扫 Worlds 目录**"
    "（每关卡夹枚举文件）——改 ThreadPool 后台线程（纯文件 IO 不碰 Unity API；loadFolderList/status 引用赋值回主线程，"
    "volatile bool loadFolderScanning 防重入），面板显示「正在后台扫描」；②面板移除无关选项（Settings 字段保留、"
    "控制台指令仍可控）：游戏标题 / 愚人节方块 / 愚人节漩涡 / Debug / 旧版自动播放；③每个开关后一行「↳」简略介绍，"
    "多行长介绍与判据细节段落全删。**教训：往 README 插条目的 heredoc 里 `\\n` 会被写成字面量黏行**（58/59 两次都中招）"
    "——插入前先确认上一条行尾，统一用 `txt.find + chr(10)` 拼接，写完复查 `startswith(('58. ','59. ','60. '))` 条数。")
t = t.replace(anchor, add)
io.open(p, "w", encoding="utf-8").write(t)
print("ok", "v2.50.28" in t)
