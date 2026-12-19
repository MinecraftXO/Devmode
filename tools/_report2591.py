# -*- coding: utf-8 -*-
"""v2.50.91 交付报告改写：标题/产物数字 + 章节逆序顺移 + 新增 0 节。

沿用前几版的纪律：
  * 章节必须**逆序**替换（D 删、C→D、B→C、A→B、0→A），顺序替换会让编号互相踩；
  * 报告保留最近 5 个版本窗口 ⇒ 最旧的 v2.50.86 整节删掉（它在更新说明里一条不少）；
  * 体积与哈希**从磁盘现算**，不手抄（改完文档要重建 zip，手抄值会立刻过期）。
"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPORT = os.path.join(ROOT, "交付报告-v2.50.91.md")
DLL = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
ZIP = os.path.join(ROOT, "dist", "devmode-2.50.91-update.zip")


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
t = rep(t, u"# devmode v2.50.90 交付报告", u"# devmode v2.50.91 交付报告", "标题")
t = rep(t, u"**版本**：2.50.90（`Info.json`）", u"**版本**：2.50.91（`Info.json`）", "版本行")

t = rep(
    t,
    u"**产物**：`dist/devmode-2.50.90-update.zip`（**365,012 字节**，含 `devmode.dll` + `Info.json` + "
    u"`README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **416,256 字节**）  ",
    u"**产物**：`dist/devmode-2.50.91-update.zip`（**{zip:,} 字节**，含 `devmode.dll` + `Info.json` + "
    u"`README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **{dll:,} 字节**）  ".format(
        zip=zip_size, dll=dll_size),
    "产物行",
)

t = rep(
    t,
    u"**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版只改官谱编辑入口的档位判定，**不需要重新换算**）  ",
    u"**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版只加开局守卫与扫描诊断，**不需要重新换算**）  ",
    "状态行",
)

# ---------------- 2. 章节逆序顺移 ----------------
# 2.1 删掉最旧的一节（v2.50.86）—— 保留窗口 = 最近 5 个版本
start = t.index(u"## D. 上一版回顾：放置格「踩不上去」")
end = t.index(u"## 1. 主线一：")
t = t[:start] + t[end:]
assert u"（v2.50.86）" not in t, "v2.50.86 小节没删干净"

t = rep(t, u"## C. 上一版回顾：按 M 后左上角糊成一片",
        u"## D. 上一版回顾：按 M 后左上角糊成一片", "C→D")
t = rep(t, u"## B. 上一版回顾：面板后面的东西透上来",
        u"## C. 上一版回顾：面板后面的东西透上来", "B→C")
t = rep(t, u"## A. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）",
        u"## B. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）", "A→B")
t = rep(
    t,
    u"## 0. 本版在做什么：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）",
    u"## A. 上一版回顾：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）",
    "0→A",
)

# ---------------- 3. 新增 0 节 ----------------
SECTION0 = u"""## 0. 本版在做什么：官谱开局停在「预备」不动（v2.50.91）

**诉求原话**：「**开始直接卡折**」，配一张截图：`1-X` 官谱、开着自动播放，画面停在「预备」，
进度条在最左、星球没有移动。

### 0.1 先把「卡」定性：不是掉帧，是状态机不动

`Player.log` 里这三行是决定性的（别的模组的体检行也能当旁证）：

```
ChangeState: Start
[devmode] 聚拢守护（准备）：起点 seqID=0（entryTime 0 s，全谱 168 格）
屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start
屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start
```

帧号 **1041 → 1497** 之间一直是 `Start` —— 那一帧耗时 146 ms，折合约 **66 秒**，
**从没进入 `Countdown`**。同一段里 `本帧Tick` 只有 19~21 ms（逻辑在跑）、画面也在刷新，
所以既不是死锁主线程，也不是掉帧。

### 0.2 机制：`Start → Countdown` 只由一个回调驱动

反编译坐实（`Assembly-CSharp.decompiled.cs`）：

1. `States.Start → Countdown` 的**唯一**入口是 `OnMusicScheduled()`（29038-29051）：
   `States states = (gameworld && !forceNoCountdown) ? States.Countdown : States.PlayerControl;`
2. 而它只由音乐排程协程末尾的 `onSongScheduled?.Invoke()`（26938）回调；
3. 协程开头有一段等待（26872）：
   ```csharp
   for (float timer = 0.1f; timer >= 0f; timer -= Time.deltaTime) { yield return 0; }
   ```
   —— **`Time.timeScale == 0` 时 `Time.deltaTime` 恒为 0，这个 `for` 永不结束**，
   回调永不到来，状态机就永远停在「预备」。
4. `timeScale` 全程序集只有三处写：`paused` 的 setter（30018，`paused ? 0f : 1f`）、
   `Restart()`（28526，`= 1f`）、`Hitstop` 抖屏曲线（87826-87842）。

**残留的来源就是第 4 条的最后一项**：`Hitstop.DoStop` 用 `Time.unscaledDeltaTime` 推进、
用 `curve` 写 `timeScale`（默认曲线 0→0），协程正常跑完会把 `oldTimescale` 恢复回去；
但**协程一旦被打断**（对象销毁 / 组件禁用 / 切场景），`Time.timeScale` 就永久留在 0。

### 0.3 改法：两层守卫，只在「非暂停时卡在 Start」生效

新增 `src/StartupGuard.cs`，`Main.OnUpdate` 里每 0.25 秒查一次（用 `Time.unscaledTime` 计时，
不受 `timeScale` 影响）：

| 条件 | 动作 |
|---|---|
| 卡在 `Start` ≥ **6 秒** 且 `timeScale == 0` 且 `paused == false` | 判定为残留，恢复 `timeScale = 1` |
| 仍然卡着 | **重调一次** `scrConductor.StartMusic()` |

第二层是这条卡死的对症解法：`StartMusic` 第一句就是
`if (startMusicCoroutine != null) StopCoroutine(startMusicCoroutine)`（26856-26860），
正好把死在死循环里的旧协程换掉，**幂等**。

- 阈值取 6 秒：真在抖屏时 `Hitstop` 只有零点几秒，绝不会误伤。
- 每关**只重试一次**；重试后仍无效就打一行诊断，把
  `timeScale` / `paused` / `song.isPlaying` / `clip` 名与长度 / `song.time` 一次报全。
- 玩家自己按下的暂停（`paused == true`）**一律不管**，计时也不会跨过暂停期
  （换场景时清空本关额度）。

### 0.4 顺带查清的两件事（本版只加日志，不改行为）

- **1-X 的速度事件这次只扫出 1 个**：168 格里只有第 161 格读出变化（→ 0.25），
  而场景里挂着 **18 个 `ffxSpeed` 组件**；9 月 6 日那版提取拿到过 **10 个**变化点。
  原因在 `TryReadFloorSpeed` **优先**读 `scrFloor.speed` —— 官谱原场景里这个字段不反映脚本事件
  （`ApplyEventsToFloors` 只在自定义关加载时跑）。现在扫描结束会并排报一行
  「`scrFloor.speed` 变化点数 / 场景内 `ffxSpeed` 组件数 + 前 12 个 speed 值」，
  **但暂不改输出**：`ffxSpeed.speed` 是「相对倍率」还是「绝对累计速度」还没实测坐实，
  贸然写回 `bpmMultiplier` 会重演「整条速度线连乘错乱」的老 bug。
- **音频比谱面短**：`devmode_1-X_spooky.wav` 实测 **81.60 秒**
  （44.1 kHz / 双声道 / 16 bit；8 月 26 日那份旧提取同样大小，**不是这次截断的**），
  而谱面第 183 格的 `entryTime` 是 **151.2 秒** ⇒ 编辑器「从第 183 格试玩」会
  `ScrubToTime(151.2s)` 越界，Unity 报 `An invalid seek position`，随后卡在 `Checkpoint`
  等一个永远到不了的时刻。这条等速度事件扫全、时间轴对齐后应自然消失，所以这次没有硬改。

"""
t = rep(t, u"## A. 上一版回顾：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）",
        SECTION0 + u"## A. 上一版回顾：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）", "插入 0 节")

# ---------------- 4. 产物与验证 ----------------
# 体积与哈希整行重写（用正则锚定整行，避免只换一半把旧哈希尾巴拼上去）
import re

before = t
t = re.sub(
    r"\| `devmode\.dll` \| \*\*[\d,]+ 字节\*\*，SHA256 `[0-9a-f]{64}` \|",
    u"| `devmode.dll` | **{:,} 字节**，SHA256 `{}` |".format(dll_size, dll_sha),
    t,
    count=1,
)
assert t != before, "dll 行没匹配到"
before = t
t = re.sub(
    r"\| `devmode-2\.50\.\d+-update\.zip` \| \*\*[\d,]+ 字节\*\*（6 件），SHA256 `[0-9a-f]{64}` \|",
    u"| `devmode-2.50.91-update.zip` | **{:,} 字节**（6 件），SHA256 `{}` |".format(zip_size, zip_sha),
    t,
    count=1,
)
assert t != before, "zip 行没匹配到"
t = rep(
    t,
    u"| 部署 | `Deployed: devmode v2.50.90 -> D:\\steam\\...\\Mods\\devmode`（旧 dll 备份 `devmode.dll.bak_20261024_013305`） |",
    u"| 部署 | `Deployed: devmode v2.50.91 -> D:\\steam\\...\\Mods\\devmode`（旧 dll 备份 `devmode.dll.bak_20261024_015515`） |",
    "部署行",
)
t = rep(
    t,
    u"| 字体预热 | `UmmFontPrewarmChars.cs` **880 字**（本版改了开关说明文案，已重跑 `tools/_gen_umm_prewarm_chars.py`） |",
    u"| 字体预热 | `UmmFontPrewarmChars.cs` **888 字**（本版新增守卫日志文案，已重跑 `tools/_gen_umm_prewarm_chars.py`；880 → 888） |",
    "字体行",
)

# 校验脚本表：新行（计数在脚本跑完后回填；这里先占位以便校验脚本抓 PENDING）
ANCHOR = u"| `_verify2590.py` |"
idx = t.index(ANCHOR)
line_end = t.index(u"\n", idx) + 1
ROW = (u"| `_verify2591.py` | 开局守卫：`StartupGuard` 存在且反射绑定 `state`/`paused`/`StartMusic`；"
       u"阈值 6 秒 / 间隔 0.25 秒 / `States.Start == 1`；`timeScale == 0` 才恢复 1；"
       u"`paused` 提前返回（否定断言：暂停时不许动手）；每关只重试一次；"
       u"`Main.OnUpdate` 已挂 `StartupGuard.Tick()`；`SceneFloorEventExporter` 的速度对照日志存在且**未改输出行为**；"
       u"v2.50.88–90 成果未回退 / dll 与 zip 体积 / 三处六件哈希一致 | "
       u"PENDING |\n")
t = t[:line_end] + ROW + t[line_end:]

# ---------------- 5. 你需要做的 ----------------
old_start = t.index(u"## 5. 你需要做的")
old_end = t.index(u"## 6. 完整历史去哪看")
NEW5 = u"""## 5. 你需要做的

1. **重启游戏**（dll 只在启动时读入）。本版**不需要重新换算**。
2. **验收一（开局能进倒计时）**：进任意官谱（`1-X` 就行）→ 看能不能正常从「预备」走到开局。
   如果这次又卡住，`Player.log` 里应出现这一行（本版新加的诊断）：
   `开局卡在「预备」：已在 Start 状态停留 … 秒（scene=…，timeScale=…，paused=…，song.isPlaying=…，clip=…）`，
   紧接着一行 `开局卡住：已重调一次 scrConductor.StartMusic()…`。
   **把这两行发我**就能一次定性（有没有 `timeScale=0`、音频到底在不在播）。
3. **验收二（速度扫描对照）**：进 `1-X` → `Esc` →「关卡编辑器」重提一次 →
   `Player.log` 里会多一行 `速度扫描对照：scrFloor.speed 变化点 N 个；场景内 ffxSpeed 组件 M 个（前 12 个 speed 值：…）`。
   **把这一行发我** —— 我要用它确认 `ffxSpeed.speed` 的语义，才能把丢掉的那 9 个速度事件安全补回来。
4. **暂时别从第 183 格试玩**：音频 81.6 秒、谱面时间轴 151.2 秒，从那一格起会卡在 `Checkpoint`。
   从头开始试玩不受影响。
5. **旧账（本版未动）**：`SceneFloorEventExporter` 的 `moveTrackCovered` / `CollectMoveTrackWaves`；
   `dist/devmode/更新说明.md` 在 `.gitignore` 的 `dist/` 下**没有版本库备份**。

---

"""
t = t[:old_start] + NEW5 + t[old_end:]

# ---------------- 6. 其余散点 ----------------
t = rep(t, u"条目式变更史 + 游戏机制笔记（**124 条**）", u"条目式变更史 + 游戏机制笔记（**125 条**）", "README 条目数")
t = rep(t, u"## 2. 主线二：官谱提取（v2.50.36 → v2.50.90）",
        u"## 2. 主线二：官谱提取（v2.50.36 → v2.50.91）", "主线二标题")
t = rep(
    t,
    u"| v2.50.90 | **「允许编辑普通官谱」开关接线**",
    u"| v2.50.91 | **官谱开局卡在「预备」自愈守卫**（`StartupGuard`：`timeScale` 残留 0 恢复 + 重调 `StartMusic`）；速度扫描加对照诊断 |\n"
    u"| v2.50.90 | **「允许编辑普通官谱」开关接线**",
    "主线二表格新增行",
)
t = rep(t, u"**当前 v2.50.90（第三位 90）不在节奏节点**", u"**当前 v2.50.91（第三位 91）不在节奏节点**", "发布节奏行")

write(REPORT, t)
print(u"报告已改写：dll {},{} B / zip {},{} B".format(
    dll_size // 1000, dll_size % 1000, zip_size // 1000, zip_size % 1000))
print(u"dll sha", dll_sha)
print(u"zip sha", zip_sha)
print(u"章节:", [ln for ln in t.split("\n") if ln.startswith("## ")][:8])
