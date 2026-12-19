# -*- coding: utf-8 -*-
"""v2.50.90 文档三件之一：更新说明 + README 条目 124。

约定（沿用前几版）：
  * 两个文件都是 LF、无 BOM —— 直接按文本读写，不做行尾转换；
  * 更新说明的标题行版本号和第 1 条小节一起改，避免「标题说新版本、正文还是旧的」；
  * README 条目按序号追加在文件末尾（123 是上一条）。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NOTE = os.path.join(ROOT, "dist", "devmode", "更新说明.md")
README = os.path.join(ROOT, "README.md")


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def replace_once(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise AssertionError("%s: 期望命中 1 次，实际 %d 次" % (label, n))
    return text.replace(old, new)


# ---------------- 更新说明 ----------------
note = read(NOTE)

note = replace_once(
    note,
    "# devmode 更新说明（最新 v2.50.89）",
    "# devmode 更新说明（最新 v2.50.90）",
    "更新说明标题",
)

SECTION = u"""## v2.50.90 修复：「允许编辑普通官谱」这个开关从来没生效过（现在接线了）

- **起因**（原话）：「帮我看看 1-x 这样的官谱怎么开编辑器」→ 顺着入口往上查，发现面板里
  「允许编辑普通官谱（scnGame 官谱也能进编辑器改）」这一项**没有任何代码读它**：
  能点、能存盘、能记住状态，就是运行时零效果。
- **两条入口**（都调用同一个 `OfficialEditorService.OpenCurrentSceneOfficialLevel`）：
  1. **面板**：`Ctrl+F12` →「其他」页 →「官谱编辑器」卡片 →「把当前官谱提取成关卡库关卡并打开编辑」；
  2. **暂停菜单**：进官谱后按 `Esc` →「关卡编辑器」按钮。官谱里这个按钮本来被游戏隐藏，
     本模组用一条 IL 补丁（`PauseMenu.RefreshLayout` 里把两处判断换掉）把它变出来。
  两条路都会：导出场景贴图 → 组装谱面 → 写进 `文档\\A Dance of Fire and Ice\\Worlds\\<关卡名>\\`
  （重复提取更新同一夹，不产生副本）→ 自动切到编辑器打开。
- **改法**：
  1. `IsCurrentSceneOfficialCopyCandidate()` 不再**硬排除 `scnGame`**，改成按「哪一类官谱」分两档：
     普通官谱（1-1 … 12-X / B-X，以及万一跑在 `scnGame` 里的官谱）看「允许编辑普通官谱」；
     特殊官谱（新宇宙 / 场景烘焙：RJ-X / XO-X / MN-X）看「开启特殊官谱编辑器」；
  2. 面板按钮的可用状态改成「**两个开关任一开着**即可点」；
  3. **提取入口自己再判一次档位** —— 只开一类时，另一类场景不会因为按钮可点就被误提取；
  4. `ShouldOverrideSceneOfficialEditorButton()` 去掉多余的 `EnableNeoCosmosEditor` 那一项，
     否则只开「允许编辑普通官谱」时，暂停菜单里的「关卡编辑器」按钮会被永久挡住。
- **默认值与迁移**：本项默认改为**开启**（接线前它无论如何都不生效，所以「既有行为」就是普通官谱也能编辑）。
  `Settings.xml` 里已经存着的 `false` 只可能来自旧的字段默认值 ⇒ 首次运行本版抬成 `true`，
  之后在面板手动关掉的会被保留（独立标记 `OfficialLevelEditorWiredMigrated`）。
- **不用重新换算**：本版只改入口判定，不碰谱面。
- 校验 `tools/_verify2590.py`。

"""
note = replace_once(
    note,
    "## v2.50.89 修复：「解除帧率限制」把别人的锁帧顶掉了",
    SECTION + "## v2.50.89 修复：「解除帧率限制」把别人的锁帧顶掉了",
    "更新说明插入 v2.50.90 小节",
)
write(NOTE, note)

# ---------------- README ----------------
readme = read(README)
ENTRY = u"""124. **「面板上的开关」也可能是空的 —— 没有任何代码读它**（v2.50.90，用户原话：「**帮我看看 1-x 这样的官谱怎么开编辑器**」）
     **怎么发现的**：查「官谱怎么进编辑器」时顺着 `OfficialEditorService.OpenCurrentSceneOfficialLevel()` 往上找入口，发现面板「允许编辑普通官谱 / scnGame 官谱也能进编辑器改」这一项（`Settings.EnableOfficialLevelEditor`）**全项目只有字段声明 + 面板两处引用**，运行时零读取 —— 典型的死开关：能点、能存盘、能记住状态，就是不起作用。
     **为什么会被写死**：`IsCurrentSceneOfficialCopyCandidate()` 里把 `sceneName == "scnGame"` **硬排除**在候选之外，而官谱编辑的两条入口（面板按钮 / 暂停菜单「关卡编辑器」）全部以「是不是候选」为门槛 ⇒ 普通官谱永远不满足。写这段时想的大概是「scnGame 里跑的都是自制谱」，但官谱其实各有独立场景。
     **场景名的实测依据**（下次不用重查）：`OfficialEditorCopies\\1-X` 与 `Worlds\\1-X` 都是按 `Scene.name` 命名的 ⇒ 官谱场景就叫 `1-X`；构建里常驻场景只有 8 个（`scnSplash / scnLoading / scnCLS / scnLevelSelect / scnGame / scnEditor / scnCalibration / scnMinesweeper`），官谱场景不在 build settings 里（另有 `Bundles/neocosmos_scenes_all.bundle` 142 MB + ~490 个 `level*` 场景文件）。
     **附带查清的两件事**：① 1-X 属**场景烘焙型**官谱 —— `resources.assets` 里能枚举出 92 个内嵌谱面歌名（1-1 … 6-3、AR/CE/CI/XS 等），但 `Official Level 1-X` **0 命中**，事件只能从方块组件还原；`Worlds\\1-X`（9/27 导出）只有 2 条事件、`Worlds\\12-X`（10/5 导出）有 83 条 ⇒ 那份 1-X 是旧 dll（没含 v2.50.40+ 的 ffx 还原）导出的，重提一次即可。② 暂停菜单按钮的本地化键是 `pauseMenu.levelEditor`（简中「关卡编辑器」），游戏隐藏它的判据就是 `ADOBase.isOfficialLevel`。
     **改法**：候选判据按「哪一类官谱」分档（普通官谱 → `EnableOfficialLevelEditor`、特殊官谱/新宇宙 → `EnableNeoCosmosEditor`）；面板按钮改成「任一开关开着即可点」；**提取入口自己再判一次档**（只开一类时另一类场景不能靠按钮可用性蒙过去）；`ShouldOverrideSceneOfficialEditorButton()` 删掉多余的 `EnableNeoCosmosEditor` 项；默认改 `true` + 独立迁移标记只抬「旧的 false」。
     **教训：加开关要像加功能一样验收 —— 全项目 grep 一遍字段名，只出现在「声明 + 面板」两处就是没接线（同条目 13 的形态）。判据里写死的场景名/枚举值要能被反证（先查这个命名是从哪来的），别用「硬排除」代替「按语义分档」。** 校验 `tools/_verify2590.py`。
"""
if not readme.endswith("\n"):
    readme += "\n"
assert "124. **" not in readme, "README 里已经有条目 124 了"
readme = readme + ENTRY
write(README, readme)

print("更新说明：已加 v2.50.90 小节，bytes", len(note))
print("README：已加条目 124，bytes", len(readme))
