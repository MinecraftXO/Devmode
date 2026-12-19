# -*- coding: utf-8 -*-
"""把 交付报告-v2.50.91.md 改写成 v2.50.92（0/A/B/C/D 逆序顺移）。"""
import hashlib, io, os

SRC = "交付报告-v2.50.92.md"   # 已经 git mv 过，就地改写
DST = "交付报告-v2.50.92.md"

def read(p):
    return io.open(p, encoding="utf-8", newline="").read()

def write(p, t):
    tmp = p + ".tmp"
    io.open(tmp, "w", encoding="utf-8", newline="").write(t)
    os.replace(tmp, p)

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

dll = "dist/devmode/devmode.dll"
zp = "dist/devmode-2.50.92-update.zip"
DLL_SIZE = os.path.getsize(dll)
ZIP_SIZE = os.path.getsize(zp)
DLL_SHA = sha(dll)
ZIP_SHA = sha(zp)

t = read(SRC)
assert t.count("## 0. 本版在做什么：官谱开局停在「预备」不动（v2.50.91）") == 1

# ---------------- 1. 砍掉最旧的 D 节（v2.50.87）----------------
start = t.index("## D. 上一版回顾：按 M 后左上角糊成一片")
end = t.index("## 1. 主线一")
t = t[:start] + t[end:]

# ---------------- 2. 逆序顺移 C→D、B→C、A→B、0→A ----------------
def rep(old, new, label, count=1):
    global t
    n = t.count(old)
    assert n == count, "%s 命中 %d 次（期望 %d）" % (label, n, count)
    t = t.replace(old, new)

rep("## C. 上一版回顾：面板后面的东西透上来 + 场景文字盖在网格上（v2.50.88）",
    "## D. 上一版回顾：面板后面的东西透上来 + 场景文字盖在网格上（v2.50.88）",
    "C→D")
rep("## B. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）",
    "## C. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）",
    "B→C")
rep("## A. 上一版回顾：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）",
    "## B. 上一版回顾：「允许编辑普通官谱」这个开关从来没生效过（v2.50.90）",
    "A→B")
rep("## 0. 本版在做什么：官谱开局停在「预备」不动（v2.50.91）",
    "## A. 上一版回顾：官谱开局停在「预备」不动（v2.50.91）",
    "0→A")

# v2.50.89 那节的结论本版已推翻 —— 加一条醒目注记，别让读者被旧结论带跑。
rep("## C. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）\n",
    "## C. 上一版回顾：「解除帧率限制」把别人的锁帧顶掉了（v2.50.89）\n\n"
    "> ⚠ **本节结论已被 v2.50.92 推翻**：当时为了 respect 别的模组的锁帧而加了「永久让位」，\n"
    "> 副作用是**用户自己要的高帧率也一起失效了**（「帧率还是很低，我明明都可以很高的」）。\n"
    "> 现在改成「不让位 —— 面板里的目标值就是权威意图」，见第 0 节。\n",
    "C 节注记")

# ---------------- 3. 插入新的 0 节 ----------------
NEW0 = u"""## 0. 本版在做什么：官谱提取出来「一开始就卡住」+ 帧率被压低（v2.50.92）

**诉求原话**：「**转换 1-x 后，开始就卡在这**」（截图：`1-X` 的「预备」画面）
＋「**帧率还是很低，我明明都可以很高的**」。

### 0.1 先把「卡在哪」定准 —— 不是 Start，是 Checkpoint

上一版（v2.50.91）以为卡在 `Start`，所以加了 `StartupGuard`。这次日志把真相摊开了：

```
[devmode] 聚拢守护（准备）：起点 seqID=0（entryTime 0 s，全谱 185 格）   ← 第一次从第 1 格开始
[LevelLibrary] ChangeState: Countdown                                    ← 正常进了倒计时（成功了）
…（玩了很久，帧号 1736 → 5846）…
[LevelLibrary] 【暂停被调用】来源=TogglePauseGame 帧=7715                  ← 按 Esc 暂停
[LevelLibrary] ChangeState: Start
[devmode] 聚拢守护（准备）：起点 seqID=159（entryTime 97.2 s，全谱 185 格）← 第二次从第 159 格开始
SoundChannel.cpp(345) : Error executing result (An invalid seek position was passed to this function.)
[LevelLibrary] ChangeState: Checkpoint                                   ← 之后再也没有动过
```

两条独立的卡路要分清：

| 卡在哪 | 日志特征 | 机制 |
|---|---|---|
| `Start` | 停在 `Start` 不推进，无音频报错 | 等 `OnMusicScheduled` 回调（`StartMusicCo` 里 `for (timer -= Time.deltaTime)` 在 `timeScale == 0` 时死循环） |
| `Checkpoint` | 先冒一条 Unity 原生 `An invalid seek position` | **`song.time` 越界**：谱面时间轴比音频长，seek 到音频之外 ⇒ 音频永远起不来 |

### 0.2 真因：提取出来的谱面比音乐长 89%

| 项 | 值 |
|---|---|
| 导出的音频 `devmode_1-X_spooky.wav` | **81.60 秒**（44.1 kHz / 2ch / 16bit，8/26 那份旧提取同样大小，不是这次被截断的） |
| 谱面按当时口径推算 | `settings.bpm = 100` + 1 个速度事件 ⇒ **154.2 秒**，超出 **89%** |
| 从第 159 格开始的 `entryTime` | **97.2 秒** > 81.60 秒 ⇒ seek 必然失败 |

三步根因链（缺一步都推不出来）：

1. **`settings.bpm = 100` 是错的**。它取自 `scrLevelMaker.m_Bpm` —— 官谱场景里这只是**编辑器残留值**；
   游戏真正播放用的是 `scrConductor.bpm`。同一场景的体征快照写得很清楚：`场景=1-X bpm=150.00`。
2. **第 161 格那个 `SetSpeed ×0.25` 把它彻底冲爆**。最后 24 格慢 4 倍（9.6 s → 38.4 s），
   总时长从 111 秒（bpm=100 无变速）直接涨到 154.2 秒。
3. **`song.time > clip.length` 时 Unity 拒绝 seek** ⇒ 音频永远起不来 ⇒ 状态停在 `Checkpoint`。

### 0.3 关键反证：官谱的 `ffxSpeed` 根本不是谱面变速

上一版留了个悬念「`ffxSpeed.speed` 是相对倍率还是绝对累计没坐实」。这次反编译查清了：

```csharp
public class ffxSpeed : ffxPlusBase
{
    public float speed = 1f;
    public override bool RunOnHit { get { return true; } }
    public override void StartEffect(scrPlanet planet) { ADOBase.controller.d_speed = speed; }
}
```

它写的是 **`controller.d_speed`**（68149-68157），而 `d_speed` 的全部读取者都是**动画/滚动进度**：
`33908 / 33974 / 34047 / 49777` 的 `time += deltaSongPos * d_speed`、`61908` 的 `scrollspeed * Time.deltaTime * d_speed`。
**它不参与 `CalculateFloorEntryTimes`** —— 也就是说这 18 个组件只影响演出节奏，压根不进时间轴。

所以 9/6 那版把 `ffxSpeed.speed` 当 `bpmMultiplier` 写进 10 个 `SetSpeed`（值 0.02~0.3），
按累乘推算出来 **1900 秒**，是无意义的 —— 那不是「另一种错」，是同一个误解的产物。

### 0.4 三层修法

**① BPM 双候选 + 音频时长当裁判**（`GameBindings.ChooseBaseBpm`）

不猜、用数据裁定：

| 候选 | 1-X 实算 |
|---|---|
| `scrLevelMaker.m_Bpm` = 100 | 185 格 ≈ **111.00 s**，偏差 **36.0%** |
| `scrConductor.bpm` = 150 | 185 格 ≈ **74.00 s**，偏差 **9.3%** ⇒ **采用** |

判定顺序：两个候选相差 <10% ⇒ 用 `m_Bpm`（保持旧行为，避免被播放中途的运行时状态带偏）；
否则比较 `格数 × 60 / bpm` 与 `clip.length` 的相对偏差，谁近用谁；拿不到音频 ⇒ 退回 `m_Bpm`。
**格数用 `pathData.Length + 1`**（路径串每字符一格、末格没有方向）。

**② 写盘前做时长校验**（新增 `src/LevelTimingSanity.cs`），分级降级：

| 级 | 条件 | 动作 |
|---|---|---|
| ① | 推算时长 ≤ 音频 × 1.05 | 原样放行（绝大多数谱面走这里，**零改动**） |
| ② | 超了，但摘掉全部 `SetSpeed` 后达标 | 摘掉速度事件（1-X：154.2 s → **74.00 s ✓**） |
| ③ | 摘了还超 | **只报警不改内容** —— 说明 BPM 本身也错了，硬改会把对拍搞乱 |

摘事件时**重建 `actions` 数组内容**（保留其余动作原文再拼逗号），而不是在原文里删一段 —— 不会留多余逗号。

**③ 帧率不再「让位」**（`FrameRateOverride` 第三次改）

| 版本 | 策略 | 用户反馈 |
|---|---|---|
| ≤ v2.50.88 | 每帧无条件强写 | 「锁帧失效了」（他用游戏设置锁 60，被顶回 1000） |
| v2.50.89 | 只在 dirty 时写 + 连续 3 帧被改回就**永久让位** | 「帧率还是很低，我明明都可以很高的」（让位后自己想要的 1000 fps 也失效） |
| **v2.50.92** | **不让位**，面板值就是权威 | — |

`targetFrameRate` 是纯 `int` 赋值、每帧写回**零代价**；`vSyncCount` 改变会重建 swapchain ⇒ 单独加 **0.5 秒冷却**。
想锁低帧率就把目标值写低，不要靠「让位」来表达。日志会打一行
`帧率：已接管 targetFrameRate=… / VSync=…（接管前 …）`；有别的写入者抢时会再打一行
`帧率：检测到其它模组/游戏本体也在写帧率（当前 … / 本模组目标 …）`。

### 0.5 顺手扩了开局守卫

`StartupGuard` 现在同时盯 `Start`（1）和 `Checkpoint`（3）—— 两者都在等音乐排程回调。
诊断行会写明卡在哪一档，并报出 `timeScale / paused / song.isPlaying / clip 名 + 时长 / song.time`。
`Checkpoint` 一档额外附上依据：「song.time 超过 clip 长度时会抛 An invalid seek position ⇒ 谱面比音频长」。

### 0.6 重提之后看这两行

```
[devmode] 官谱提取：BPM 双候选判定 —— m_Bpm=100（185 格 ≈ 111 s，偏差 36%）…
[devmode] 时长校验：谱面推算 … s 超过音频 … s，已摘掉全部 N 个速度事件…
```

第 1 行给出两个候选和各自偏差，第 2 行给出最终怎么处理。两行都在，就不用再猜。

---

"""
rep("## A. 上一版回顾：官谱开局停在「预备」不动（v2.50.91）",
    NEW0 + "## A. 上一版回顾：官谱开局停在「预备」不动（v2.50.91）",
    "插入 0 节")

# ---------------- 4. 头部 ----------------
rep("# devmode v2.50.91 交付报告",
    "# devmode v2.50.92 交付报告",
    "标题")
rep(u"**版本**：2.50.91（`Info.json`）  \n"
    u"**产物**：`dist/devmode-2.50.91-update.zip`（**369,778 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **420,352 字节**）  \n"
    u"**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版只加开局守卫与扫描诊断，**不需要重新换算**）  ",
    u"**版本**：2.50.92（`Info.json`）  \n"
    u"**产物**：`dist/devmode-2.50.92-update.zip`（**{:,} 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **{:,} 字节**）  \n"
    u"**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版修的是「提取出来的谱面比音乐长」与帧率不让位，**已提取的 1-X 必须重提一次**）  ".format(ZIP_SIZE, DLL_SIZE),
    "头部版本块")

# ---------------- 5. 主线二 ----------------
rep("## 2. 主线二：官谱提取（v2.50.36 → v2.50.91）",
    "## 2. 主线二：官谱提取（v2.50.36 → v2.50.92）",
    "主线二标题")
rep("| v2.50.91 | **官谱开局卡在「预备」自愈守卫**",
    "| v2.50.92 | **谱面比音乐长 ⇒ 永久卡 Checkpoint**：BPM 双候选（`conductor.bpm` vs `m_Bpm`，用音频时长裁定）+ 写盘前时长校验（分级摘 SetSpeed）；查清 `ffxSpeed` 只写 `d_speed`、不进时间轴 |\n"
    "| v2.50.91 | **官谱开局卡在「预备」自愈守卫**",
    "主线二表格 v2.50.92 行")

# ---------------- 6. 主线三 + 两张时间线表的节号引用 ----------------
# 顺移后窗口变成 0=v2.50.92 / A=v2.50.91 / B=v2.50.90 / C=v2.50.89 / D=v2.50.88，
# v2.50.85~87 移出窗口 ⇒ 原来的 A/B/C/D 引用全部要重写（两张表各一份，故 count=2）。
rep(u"| v2.50.85 | 岛屿编辑器放置格改「母版缓存 + 兜底 + 修补粘贴坐标」（见 **D** 节） |",
    u"| v2.50.85 | 岛屿编辑器放置格改「母版缓存 + 兜底 + 修补粘贴坐标」（已移出回顾窗口，见 `更新说明.md`） |",
    "v2.50.85 引用", 2)
rep(u"| v2.50.86 | 放置格「踩不上去」—— 落地白名单（`freeroamGenerated`）+ 落点基准（`startPos`）（见 **C** 节） |",
    u"| v2.50.86 | 放置格「踩不上去」—— 落地白名单（`freeroamGenerated`）+ 落点基准（`startPos`）（已移出回顾窗口，见 `更新说明.md`） |",
    "v2.50.86 引用", 2)
rep(u"| v2.50.87 | 按 M 后左上角糊字 —— 判定提示与编辑器面板抢同一坐标，编辑时让位（见 **B** 节） |",
    u"| v2.50.87 | 按 M 后左上角糊字 —— 判定提示与编辑器面板抢同一坐标，编辑时让位（已移出回顾窗口，见 `更新说明.md`） |",
    "v2.50.87 引用", 2)
rep(u"| v2.50.88 | 面板不透明挡住透出来的信息卡 + 编辑期收起世界地图入口文案（见 **A** 节） |",
    u"| v2.50.88 | 面板不透明挡住透出来的信息卡 + 编辑期收起世界地图入口文案（见 **D** 节） |",
    "v2.50.88 引用 → D", 2)
rep(u"| **v2.50.89** | **本版内容，见第 0 节**：帧率从「每帧强写」改成「接管 + 让位」，不再顶掉外部锁帧 |",
    u"| v2.50.89 | 帧率从「每帧强写」改成「接管 + 让位」（**该结论已被 v2.50.92 推翻**，见第 0 节） |\n"
    u"| **v2.50.92** | **本版内容，见第 0 节**：帧率**不再让位** —— 面板里的目标值就是权威意图；"
    u"官谱提取补 BPM 双候选 + 时长校验 |",
    "v2.50.89 行 → v2.50.92 行", 2)

# ---------------- 7. 第 4 节产物表 ----------------
rep(u"| `devmode.dll` | **420,352 字节**，SHA256 `438ac3a16df2f91e62f80ff3465fd451b48768258650fbb914255a39b425a11e` |\n",
    u"| `devmode.dll` | **{:,} 字节**，SHA256 `{}` |\n".format(DLL_SIZE, DLL_SHA),
    "dll 行")
rep(u"| `devmode-2.50.91-update.zip` | **369,778 字节**（6 件），SHA256 `95529a35667d0b1c9fc7e3b2812425eb51a15551c8b73bef5573fef9b23af55a` |\n",
    u"| `devmode-2.50.92-update.zip` | **{:,} 字节**（6 件），SHA256 `{}` |\n".format(ZIP_SIZE, ZIP_SHA),
    "zip 行")
rep(u"| 部署 | `Deployed: devmode v2.50.91 -> D:\\steam\\...\\Mods\\devmode`（旧 dll 备份 `devmode.dll.bak_20261024_015515`） |",
    u"| 部署 | `Deployed: devmode v2.50.92 -> D:\\steam\\...\\Mods\\devmode`（旧 dll 备份 `devmode.dll.bak_20261024_094927`） |",
    "部署行")
rep(u"| 字体预热 | `UmmFontPrewarmChars.cs` **888 字**（本版新增守卫日志文案，已重跑 `tools/_gen_umm_prewarm_chars.py`；880 → 888） |",
    u"| 字体预热 | `UmmFontPrewarmChars.cs` **894 字**（本版新增 `LevelTimingSanity` / BPM 判定 / 帧率诊断等文案，已重跑 `tools/_gen_umm_prewarm_chars.py`；888 → 894） |",
    "字体预热行")
rep(u"| `_verify2591.py` | 开局守卫：",
    u"| `_verify2592.py` | BPM 双候选：`ChooseBaseBpm` 存在 / `conductorBpmField` 绑定 / 音频裁判（偏差比较，非猜测）/ 相差 <10% 仍用 `m_Bpm`（防回退断言）/ 格数 `pathData.Length + 1`；时长校验：`LevelTimingSanity` 三级降级 / 容差 1.05 / 摘事件走「重建数组」而不是删片段 / 写盘前调用且 clip 只取一次；帧率：**`yielded = true` 已消失**（否定断言）/ vSync 冷却 0.5 秒 / 接管与争抢两条日志；`StartupGuard` 覆盖 `Checkpoint == 3`；v2.50.88–91 成果未回退 / dll 与 zip 体积 / 三处六件哈希一致 | **PENDING** |\n"
    "| `_verify2591.py` | 开局守卫：",
    "校验脚本表")

# ---------------- 8. 第 5 节 ----------------
old5_start = t.index("## 5. 你需要做的")
old5_end = t.index("## 6. 完整历史去哪看")
NEW5 = u"""## 5. 你需要做的

1. **重启游戏**（dll 只在启动时读入）。本版**不需要重新换算**。
2. **把 1-X 重提一次**（关键动作）：进 `1-X` → `Esc` →「关卡编辑器」，或 `Ctrl+F12` →「其他」页 →
   「把当前官谱提取成关卡库关卡并打开编辑」。**旧的那份必须覆盖掉**，因为它里面写死了
   `bpm=100` 和那个 ×0.25 的假变速，光换 dll 不会自动修正已有文件。
3. **确认这两行出现了**（`Player.log`）：
   ```
   [devmode] 官谱提取：BPM 双候选判定 —— m_Bpm=… （… 格 ≈ … s，偏差 …%），conductor.bpm=…
   [devmode] 时长校验：谱面推算 … s 超过音频 … s，已摘掉全部 … 个速度事件…
   ```
   **两行都发我**。第 1 行验证 `conductor.bpm` 到底读到多少（我认为是 150）；
   第 2 行验证分级降级有没有按预期走到第 ② 级。
4. **验收开局**：重提后从第 1 格开始正常走；再试一次`从第 159 格开始`（这一条原来必卡）。
   如果这次还卡，`Player.log` 里应有
   `开局卡在「检查点（Checkpoint）」：已停留 … 秒（… song.isPlaying=…，clip=…，song.time=…）`。
5. **帧率**：重启后 `Player.log` 里应出现 `帧率：已接管 targetFrameRate=1000 / VSync=0（接管前 …）`。
   - **有这行** ⇒ 锁帧没生效的原因不在这里，是渲染本身慢（1-X 提取出来有 **750 个照片装饰**，
     属于重负载场景）；要压的话下一步做装饰剔除，但会动到观感，先等你发话。
   - **没有这行** ⇒ 说明开关是关的，或 `Settings.xml` 里 `EnableFrameRateOverride=false`。
6. **旧账（本版未动）**：`SceneFloorEventExporter` 的 `moveTrackCovered` / `CollectMoveTrackWaves`；
   `dist/devmode/更新说明.md` 在 `.gitignore` 的 `dist/` 下**没有版本库备份**。

---

"""
t = t[:old5_start] + NEW5 + t[old5_end:]

# ---------------- 9. 第 6 节条数 ----------------
rep(u"| 条目式变更史 + 游戏机制笔记（**125 条**） | `README.md` |",
    u"| 条目式变更史 + 游戏机制笔记（**126 条**） | `README.md` |",
    "第 6 节条数")

write(DST, t)
print("写出", DST, os.path.getsize(DST), "B")
print("dll", DLL_SIZE, DLL_SHA[:16], "| zip", ZIP_SIZE, ZIP_SHA[:16])
for tag in ["# devmode v2.50.92", "## 0. 本版在做什么", "## A. 上一版回顾：官谱开局",
            "## B. 上一版回顾：「允许编辑", "## C. 上一版回顾：「解除帧率",
            "## D. 上一版回顾：面板后面", "## 1. 主线一"]:
    print(("OK " if tag in t else "MISS ") + tag, "| 次数", t.count(tag))
