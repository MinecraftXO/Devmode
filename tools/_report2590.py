# -*- coding: utf-8 -*-
"""v2.50.90 交付报告改写：标题/产物数字 + 章节逆序顺移 + 新增 0 节。

沿用前几版的纪律：
  * 章节必须**逆序**替换（C→D、B→C、A→B、0→A），顺序替换会让编号互相踩；
  * 报告保留最近 5 个版本窗口 ⇒ 最旧的 v2.50.85 整节删掉（它在更新说明里一条不少）；
  * 体积与哈希**从磁盘现算**，不手抄（手抄必错，且改完文档要重建 zip，手抄值会立刻过期）。
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "交付报告-v2.50.90.md")
DLL = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.90-update.zip")


def read(path):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def rep(text, old, new, label, expect=1):
    n = text.count(old)
    if n != expect:
        raise AssertionError("%s: 期望命中 %d 次，实际 %d 次" % (label, expect, n))
    return text.replace(old, new)


dll_size = os.path.getsize(DLL)
zip_size = os.path.getsize(ZIP)
dll_sha = sha256(DLL)
zip_sha = sha256(ZIP)

t = read(REPORT)

# ---------------- 1. 标题与头部 ----------------
t = rep(t, u"# devmode v2.50.89 交付报告", u"# devmode v2.50.90 交付报告", "标题")
t = rep(t, u"**版本**：2.50.89（`Info.json`）", u"**版本**：2.50.90（`Info.json`）", "版本行")

t = rep(
    t,
    u"**产物**：`dist/devmode-2.50.89-update.zip`（**362,491 字节**，含 `devmode.dll` + `Info.json` + "
    u"`README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **415,744 字节**）  ",
    u"**产物**：`dist/devmode-2.50.90-update.zip`（**{zip:,} 字节**，含 `devmode.dll` + `Info.json` + "
    u"`README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **{dll:,} 字节**）  ".format(
        zip=zip_size, dll=dll_size),
    "产物行",
)

t = rep(
    t,
    u"**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版只动帧率写入策略，**不需要重新换算**）  ",
    u"**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版只改官谱编辑入口的档位判定，**不需要重新换算**）  ",
    "状态行",
)

# ---------------- 2. 章节逆序顺移 ----------------
# 2.1 删掉最旧的一节（v2.50.85）—— 保留窗口 = 最近 5 个版本
start = t.index(u"## D. 上一版回顾：岛屿编辑器「放置方格」改成母版缓存")
end = t.index(u"## 1. 主线一：")
t = t[:start] + t[end:]
assert u"母版缓存 + 兜底 + 修补粘贴坐标（v2.50.85）" not in t, "v2.50.85 小节没删干净"

t = rep(t, u"## C. 上一版回顾：放置格「踩不上去」", u"## D. 上一版回顾：放置格「踩不上去」", "C→D")
t = rep(t, u"## B. 上一版回顾：按 M 后左上角糊成一片", u"## C. 上一版回顾：按 M 后左上角糊成一片", "B→C")
t = rep(t, u"## A. 上一版回顾：面板后面的东西透上来", u"## B. 上一版回顾：面板后面的东西透上来", "A→B")
t = rep(
    t,
    u"## 0. 本版在做什么：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）",
    u"## A. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）",
    "0→A",
)

# ---------------- 3. 新增 0 节 ----------------
SECTION0 = u"""## 0. 本版在做什么：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）

**诉求原话**：「**帮我看看 1-x 这样的官谱怎么开编辑器**」。顺着入口往上翻代码时发现：
面板里「允许编辑普通官谱（scnGame 官谱也能进编辑器改）」这一项**没有任何代码读它** ——
能点、能存盘、能记住状态，运行时零效果。

### 0.1 两条入口（都走同一个函数）

| 入口 | 操作 | 门槛 |
|---|---|---|
| 面板 | `Ctrl+F12` →「其他」页 →「官谱编辑器」→「把当前官谱提取成关卡库关卡并打开编辑」 | 当前场景是官谱 |
| 暂停菜单 | 进官谱后 `Esc` →「**关卡编辑器**」（铅笔图标） | 当前场景是官谱 **+** 对应档位的开关开着 |

官谱里那个暂停菜单按钮**本来被游戏隐藏**（游戏用 `ADOBase.isOfficialLevel` 判断），本模组用一条 IL 补丁
（`PauseMenu.RefreshLayout` 里把 `isOfficialLevel` / `isScnGame` 两处 getter **各替换 2 次**，
结构不匹配会主动抛「与 3.3.1 不一致，已拒绝应用」）把它变出来，点击再由 `SceneOfficialEditorClickPatch`
拦到（`buttonType == 1`）。按钮的本地化键是 `pauseMenu.levelEditor`（简中「关卡编辑器」）。

两条路都会：导出场景贴图 → 组装谱面（事件 / 装饰 / 音乐一并带出）→ 写进
`文档\\A Dance of Fire and Ice\\Worlds\\<关卡名>\\`（**重复提取更新同一夹，不产生副本**）→ 自动切到编辑器打开。

### 0.2 为什么这个开关是死的

`IsCurrentSceneOfficialCopyCandidate()` 里把 `sceneName == "scnGame"` **硬排除**在候选之外，而两条入口
全部以「是不是候选」为门槛 ⇒ 普通官谱永远不满足条件。写这段时想的大概是「scnGame 里跑的都是自制谱」。

实测反证（下次不用再查）：`OfficialEditorCopies\\1-X` 与 `Worlds\\1-X` 都是按 `Scene.name` 命名的
⇒ 官谱场景就叫 `1-X`；构建里常驻场景只有 8 个
（`scnSplash / scnLoading / scnCLS / scnLevelSelect / scnGame / scnEditor / scnCalibration / scnMinesweeper`），
官谱场景不在 build settings 里（另有 `Bundles/neocosmos_scenes_all.bundle` 142 MB 与约 490 个 `level*` 场景文件）。

### 0.3 改法：按「哪一类官谱」分档

1. 候选判据不再排除 `scnGame`，改成两类各管各的：
   - **普通官谱**（1-1 … 12-X / B-X，以及万一跑在 `scnGame` 里的官谱）→ `EnableOfficialLevelEditor`；
   - **特殊官谱**（新宇宙 / 场景烘焙：RJ-X / XO-X / MN-X）→ `EnableNeoCosmosEditor`。
2. 面板按钮的可用状态改成「**两个开关任一开着**即可点」。
3. **提取入口自己再判一次档位** —— 否则只开一类时，另一类场景靠「按钮可点」就能蒙过去。
4. `ShouldOverrideSceneOfficialEditorButton()` 去掉多余的 `EnableNeoCosmosEditor` 项：那正是
   「只开普通官谱时暂停菜单按钮仍被挡住」的另一半原因（`IsCurrentSceneOfficialCopyCandidate` 已经分过档）。
5. 默认值改成 `true`（接线前它无论如何都不生效，所以「既有行为」就是普通官谱也能编辑），并加独立迁移标记
   `OfficialLevelEditorWiredMigrated`：`Settings.xml` 里存的 `false` 只可能来自旧字段默认值 ⇒ 首次运行本版
   抬成 `true`，之后手动关掉的会被保留。

### 0.4 顺手查清的两件事（不是本版改的，但影响你怎么用）

- **1-X 是「场景烘焙型」官谱**：`resources.assets`（859 MB）里能枚举出 **92 个内嵌谱面歌名**
  （1-1 … 6-3、AR / CE / CI / XS 等），但 `Official Level 1-X` **0 命中** ⇒ 它没有可直接读取的谱面 JSON，
  事件只能从方块上的 ffx 组件还原（v2.50.39~50 那批逻辑）。
  你 `Worlds\\1-X` 里那份是 **9/27 12:51** 导出的，只有 **2 条事件**（SetSpeed / ColorTrack）；
  而 `Worlds\\12-X`（10/5 导出）有 **83 条**（MoveCamera 60 / SetHitsound 6 / Flash 2 / AnimateTrack 1…）
  ⇒ 那份 1-X 出自还没含 v2.50.40+ 还原逻辑的旧会话（**dll 只在游戏启动时读入**）。
  **重启后重提一次即可覆盖同夹，把事件带出来。**
- **不需要删文件夹**：重复提取 = 更新 `Worlds\\1-X\\` 同一夹，装饰 / 贴图 / 音乐一起刷新。

"""
t = rep(t, u"## A. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）",
        SECTION0 + u"## A. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）", "插入 0 节")

# ---------------- 4. 产物与验证 ----------------
t = rep(
    t,
    u"| `devmode.dll` | **415,744 字节**，SHA256 `8ff25d35268d63e9417cc4c01023ae35fc091a6a64d3dbc44145661a3dfe32e2` |",
    u"| `devmode.dll` | **{:,} 字节**，SHA256 `{}` |".format(dll_size, dll_sha),
    "dll 行",
)
t = rep(
    t,
    u"| `devmode-2.50.89-update.zip` | **362,491 字节**（6 件），SHA256 `501005ddeebe8765bace5532534e2649973e55d0a324e1aabd1a19760cca686a` |",
    u"| `devmode-2.50.90-update.zip` | **{:,} 字节**（6 件），SHA256 `{}` |".format(zip_size, zip_sha),
    "zip 行",
)
t = rep(
    t,
    u"| 部署 | `Deployed: devmode v2.50.89 -> D:\\steam\\...\\Mods\\devmode`（旧 dll 备份 `devmode.dll.bak_20261024_011437`） |",
    u"| 部署 | `Deployed: devmode v2.50.90 -> D:\\steam\\...\\Mods\\devmode`（旧 dll 备份 `devmode.dll.bak_20261024_013305`） |",
    "部署行",
)
t = rep(
    t,
    u"| 字体预热 | `UmmFontPrewarmChars.cs` **880 字**（本版新增了让位提示文案，已重跑 `tools/_gen_umm_prewarm_chars.py`） |",
    u"| 字体预热 | `UmmFontPrewarmChars.cs` **880 字**（本版改了开关说明文案，已重跑 `tools/_gen_umm_prewarm_chars.py`） |",
    "字体行",
)

# 校验脚本表：新行（计数在脚本跑完后回填，见 _fill2590.py；这里先占位以便校验脚本抓 PENDING）
ANCHOR = u"| `_verify2589.py` | 帧率接管 + 让位"
idx = t.index(ANCHOR)
line_end = t.index(u"\n", idx) + 1
ROW = (u"| `_verify2590.py` | 开关接线：`EnableOfficialLevelEditor` 真的被读（否定断言：全项目只剩声明+面板就报错）/ "
       u"`IsCurrentSceneOfficialCopyCandidate` 不再排除 `scnGame` / 两档分派 / 面板按钮「任一开关」/ 提取入口二次判档 / "
       u"`ShouldOverride` 去掉多余项 / 默认 true + 迁移标记与迁移块 / v2.50.88–89 成果未回退 / dll 与 zip 体积 / 三处六件哈希一致 | "
       u"PENDING |\n")
t = t[:line_end] + ROW + t[line_end:]

# ---------------- 5. 你需要做的 ----------------
old_start = t.index(u"## 5. 你需要做的")
old_end = t.index(u"## 6. 完整历史去哪看")
NEW5 = u"""## 5. 你需要做的

1. **重启游戏**（dll 只在启动时读入）。本版**不需要重新换算**。
2. **验收一（开关真的接上了）**：进任意普通官谱（1-1 … 1-X 都行）→ 按 `Esc` →
   暂停菜单里应出现「**关卡编辑器**」按钮。这一条以前无论如何都不会出现，是本版接线的直接效果。
3. **验收二（提取能带出事件）**：点它 → 状态行会报告「场景贴图 N 张、照片装饰 M 个；全格事件 K 个」→
   自动进编辑器打开 `Worlds\\1-X\\main.adofai`。**重提 1-X 时 K 应远大于 2**（你那夹是 9/27 旧会话导出的）。
   也可以走面板：`Ctrl+F12` →「其他」页 →「官谱编辑器」→「把当前官谱提取成关卡库关卡并打开编辑」。
4. **验收三（开关能挡住）**：把「基础」页的「允许编辑普通官谱」关掉 →
   暂停菜单按钮应消失；此时点面板上的提取按钮会提示「这张官谱的编辑入口在设置里关掉了」。
5. **想回原版演出**：面板里「原场景预览（保留兔子 / 蜗牛 / 特效）」。
6. **旧账（本版未动）**：`SceneFloorEventExporter` 的 `moveTrackCovered` / `CollectMoveTrackWaves`；
   `dist/devmode/更新说明.md` 在 `.gitignore` 的 `dist/` 下**没有版本库备份**。

---

"""
t = t[:old_start] + NEW5 + t[old_end:]

# ---------------- 6. 其余散点 ----------------
t = rep(t, u"条目式变更史 + 游戏机制笔记（**123 条**）", u"条目式变更史 + 游戏机制笔记（**124 条**）", "README 条目数")
t = rep(t, u"## 2. 主线二：官谱提取（v2.50.36 → v2.50.71）", u"## 2. 主线二：官谱提取（v2.50.36 → v2.50.90）", "主线二标题")
t = rep(
    t,
    u"| v2.50.69 ~ 2.50.71 | 位置轨道与移动轨道**同格重复**去重",
    u"| v2.50.90 | **「允许编辑普通官谱」开关接线**（此前是死开关：能点、运行时零效果）；候选判据按「普通 / 特殊官谱」分档 |\n"
    u"| v2.50.69 ~ 2.50.71 | 位置轨道与移动轨道**同格重复**去重",
    "主线二表格新增行",
)
t = rep(t, u"**当前 v2.50.89（第三位 89）不在节奏节点**", u"**当前 v2.50.90（第三位 90）不在节奏节点**", "发布节奏行")

write(REPORT, t)
print(u"报告已改写：dll {},{} B / zip {},{} B".format(
    dll_size // 1000, dll_size % 1000, zip_size // 1000, zip_size % 1000))
print(u"dll sha", dll_sha)
print(u"zip sha", zip_sha)
print(u"章节:", [ln for ln in t.split("\n") if ln.startswith("## ")][:8])
