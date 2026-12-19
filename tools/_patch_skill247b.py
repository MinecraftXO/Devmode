# -*- coding: utf-8 -*-
"""再给技能补一节「从文件夹加载关卡」（v2.47.0）。"""
import os
import traceback

P = r'C:\Users\miden\.workbuddy\skills\adofai-devmode-dev\SKILL.md'
STATUS = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_skillpatch2_status.txt'

OLD = "## 谱面重载：交给关卡编辑器打开，不在 scnGame 里热替换开玩"
NEW = r'''## 从文件夹加载关卡：先建好文件夹、放好素材，再加载谱面（v2.47.0）

用户需求：「有些谱子先建好文件夹把图片音频放好再加载关卡」→ 澄清后选 **「能从文件夹直接加载关卡」**。

- **核心认识**：ADOFAI 里**谱面所在目录就是该谱的资源目录**（按 `scnCLS` 的惯例找 `songFilename` 与图片）。
  所以「加载」= 把文件夹里的谱面**交给关卡编辑器打开**（复用 `Main.OpenLevelViaEditor`）→ 那个文件夹里的图片/音频**直接被使用**，
  之后换算成 3 球时 `LevelAssets` 也从同一目录取素材一起带走。不需要「先加载谱面再满世界找素材」。
- `LevelAssets.ScanFolder(folder)` 入口优先级：**`main.adofai` → 其它 `.adofai`（序数忽略大小写排序）→ `backup.adofai` 垫底**
  （它是编辑器自己的自动备份，只在没有别的谱面时才当入口）。`main.adofai.bak_2026xxxx_xxxxxx` 这类**带后缀的备份不会被误当谱面**（不以 `.adofai` 结尾）。
  同时数一遍**顶层**的图片 / 音频数量，给列表做快速预览。
- 面板两条用法：**路径框**（任意文件夹）+「加载该文件夹里的谱面」；或「刷新 Worlds 关卡夹列表」→ 逐个关卡夹一行（括号里是图/音数量）**点一下直接加载**。
  列表**只扫一次并缓存**（`Main.EnsureLoadFolderList`，每帧扫盘会拖慢 IMGUI 面板），旁边配「复制 Worlds 目录路径」。
  `Main.WorldsRoot()` = `Environment.SpecialFolder.MyDocuments` + `A Dance of Fire and Ice` + `Worlds`（与 `scnCLS.Awake` 同一算法）。
- **加载完立刻体检**（`LevelAssets.Describe`）：复用**导出用的那套 `Collect`**（`Inspect(json, levelDir)` 只体检不复制）报
  「引用图片 N 张（缺 M）、音乐是什么、音频说明」→ **报的就是换算那一刻会拿走的东西**，素材认不认一眼看得出，不用等换算完才发现缺图。
  「让体检和真实导出走同一份代码」是这类需求最省心的做法：永远不会两边口径不一致。
- 实测真实 `Worlds\`：13 个目录 → **12 个有可加载谱面**（`3656028222_三球` 是空目录，自动跳过）；`CE`(6 入口/图 159/音 6)、`level`(9 入口/图 300/音 9)
  这类含 `sub1..subN` 的世界会把子谱面一并列出。**复核目录扫描逻辑时记得区分「裸目录名 vs 全路径」**（见对拍套路第 8 条）。

## 谱面重载：交给关卡编辑器打开，不在 scnGame 里热替换开玩'''

try:
    text = open(P, 'rb').read().decode('utf-8')
    if '从文件夹加载关卡：先建好文件夹' in text:
        msg = 'ALREADY PATCHED'
    else:
        n = text.count(OLD)
        if n != 1:
            raise RuntimeError('锚点出现 %d 次' % n)
        text = text.replace(OLD, NEW)
        open(P, 'wb').write(text.encode('utf-8'))
        msg = 'PATCHED %d bytes' % os.path.getsize(P)
except Exception:
    msg = 'ERROR\n' + traceback.format_exc()

open(STATUS, 'w', encoding='utf-8').write(msg)
print(msg)
