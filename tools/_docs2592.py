# -*- coding: utf-8 -*-
"""v2.50.92 文档：更新说明新小节 + README 条目 126。可重复执行（幂等）。"""
import io, os

NOTE = "dist/devmode/更新说明.md"
README = "README.md"


def read(path):
    return io.open(path, encoding="utf-8", newline="").read()


def write(path, text):
    tmp = path + ".tmp"
    io.open(tmp, "w", encoding="utf-8", newline="").write(text)
    os.replace(tmp, path)


# ---------------- 1. 更新说明 ----------------
note = read(NOTE)
assert note.startswith("# devmode 更新说明（最新 v2.50.91）"), repr(note[:40])

section = u"""# devmode 更新说明（最新 v2.50.92）

## v2.50.92 修复：官谱提取出来「一开始就卡住」+ 帧率被压低

- **起因**（原话）：「**转换 1-x 后，开始就卡在这**」（截图停在 1-X 的「预备」）
  ＋「**帧率还是很低，我明明都可以很高的**」。
- **现场**（`Player.log` 原样，这一条是决定性的）：
  ```
  [devmode] 聚拢守护（准备）：起点 seqID=159（entryTime 97.2 s，全谱 185 格）
  SoundChannel.cpp(345) : Error executing result (An invalid seek position was passed to this function.)
  [LevelLibrary] ChangeState: Checkpoint      ← 之后再没有动过
  ```
  注意**不是** v2.50.91 猜的 `Start`：第一次从第 1 格开始其实正常进了 `Countdown`，
  是第二次从第 159 格（`entryTime 97.2s`）开始播放时，`song.time` 落到音频之外，
  Unity 拒绝 seek，音频永远起不来，状态机停在 `Checkpoint`。

- **真因：提取出来的谱面比音乐还长**
  - 导出的 `devmode_1-X_spooky.wav` 实测 **81.60 秒**；
  - 而谱面按当时的口径（`settings.bpm = 100` + 1 个速度事件）推算要 **154.2 秒**，超出 **89%**。
  - `settings.bpm = 100` 来自 `scrLevelMaker.m_Bpm`（编辑器残留值），
    而同一场景的体征快照写得很清楚：`场景=1-X bpm=150.00`（`scrConductor.bpm`，游戏真正播放用的值）。

- **改法一：BPM 双候选 + 音频时长当裁判**（`GameBindings.ChooseBaseBpm`）
  两个候选（`m_Bpm` / `conductor.bpm`）相差 <10% 时仍用 `m_Bpm`（保持旧行为）；
  否则谁算出的「格数 × 60 / bpm」更接近音频长度就用谁。1-X 实算：
  `m_Bpm=100 → 111 秒（偏差 36%）`、`conductor=150 → 74 秒（偏差 9.3%）` ⇒ 采用 **150**。

- **改法二：写盘前做时长校验**（新增 `LevelTimingSanity`）
  ① 推算时长 ≤ 音频 × 1.05 ⇒ 原样放行（绝大多数谱面走这里，零改动）；
  ② 否则先试着把 SetSpeed 全摘掉重算，若达标 ⇒ 摘掉（1-X 就是这条：
     第 161 格的 ×0.25 会把最后 24 格拖慢 4 倍、总时长冲到 102.8 秒）；
  ③ 还不达标 ⇒ 只报警不动内容（那种情况 BPM 本身也错了，硬改会把对拍搞乱）。
  摘掉的 SetSpeed 不心疼 —— 反编译坐实 68149-68157：官谱的 `ffxSpeed` 只写
  `controller.d_speed`（视觉/动画进度，见 33908/49774/61908 的 `deltaSongPos * d_speed`），
  **根本不参与 `CalculateFloorEntryTimes`**，写进谱面本来就是错的。

- **改法三：帧率不再「让位」**（`FrameRateOverride`）
  v2.50.89 为了 respect 别的模组的锁帧，加了「连续 3 帧被改回去就永久让位」——
  结果只要有别的模组也在写，本模组就再也不接管，**你自己要的 1000 fps 反而失效**。
  现在面板里的「解除帧率限制 / 目标帧率 / 关闭垂直同步」就是权威意图，本模组负责让它真的生效；
  想锁低帧率就把目标值写低，不要靠让位来表达。
  `targetFrameRate` 是纯 int 赋值、每帧写回零代价；`vSyncCount` 改变会重建交换链，
  所以加了 0.5 秒冷却。日志里会打一行「帧率：已接管 targetFrameRate=… / VSync=…（接管前 …）」。

- **顺手扩了开局守卫**：`StartupGuard` 现在同时看 `Start` 和 `Checkpoint`（两者都在等
  音乐排程回调），诊断行会写明卡在哪一档、`song.time` 与 `clip.length` 分别是多少。

- **重提之后如果还不对，看这两行**：
  ```
  [devmode] 官谱提取：BPM 双候选判定 —— m_Bpm=…（N 格 ≈ … s，偏差 …%）…
  [devmode] 时长校验：谱面推算 … s 超过音频 … s，已摘掉全部 N 个速度事件…
  ```
  第 1 行给出两个候选和各自的偏差，第 2 行给出最终怎么处理的。

"""
note = note.replace("# devmode 更新说明（最新 v2.50.91）\n\n", section, 1)
assert note.count("## v2.50.92") == 1
assert note.count("## v2.50.91") == 1
assert note.split("\n")[0].strip().endswith("v2.50.92）")
write(NOTE, note)

# ---------------- 2. README 条目 126 ----------------
entry = u"""126. **「谱面比音乐长」= 永久卡在 Checkpoint（和卡在 Start 是两回事）**（v2.50.92，用户原话：「**转换 1-x 后，开始就卡在这**」+「**帧率还是很低，我明明都可以很高的**」）
     **怎么一眼分辨这两种卡**：看日志最后一条 `ChangeState:` 是 `Start` 还是 `Checkpoint`。卡 `Start` 是等 `OnMusicScheduled` 回调（见条目 125）；卡 `Checkpoint` 多半是 **`song.time` 越界**——日志里会先冒一条 Unity 原生的 `SoundChannel.cpp(345) : An invalid seek position was passed to this function.`，然后状态停在 `Checkpoint` 再也不动。这次 1-X 的现场就是后者（第 159 格 `entryTime 97.2s` 开始试玩，音频只有 81.60 秒）。
     **根因链（三步，缺一步都推不出来）**：① `scrLevelMaker.m_Bpm` 在官谱场景里只是**编辑器残留值**（1-X 是 100），游戏真正播放用的是 `scrConductor.bpm`（同一场景实测 150）；② 按 100 算 185 格要 111 秒，再叠加第 161 格那个 `scrFloor.speed=0.25` 的 SetSpeed（最后 24 格慢 4 倍）⇒ **154.2 秒**，比音频长 89%；③ 游戏在 `song.time > clip.length` 时 seek 失败 ⇒ 音频永远起不来 ⇒ 卡 `Checkpoint`。
     **关键反证：官谱的 ffxSpeed 不是谱面变速**。反编译 68149-68157：`ffxSpeed.StartEffect` 只做 `ADOBase.controller.d_speed = speed`，而 `d_speed` 的读取者全是动画/滚动进度（`33908 / 33974 / 34047 / 49777` 的 `time += deltaSongPos * d_speed`、`61908` 的 scrollspeed），**不参与 `CalculateFloorEntryTimes`**。所以 9/6 那版把 `ffxSpeed.speed` 当 `bpmMultiplier` 写进 SetSpeed（10 个，值 0.02~0.3）算出来的 **1900 秒**是无意义的 —— 那 18 个组件只影响演出节奏，不进时间轴。
     **定 BPM 的口径：用音频时长当裁判，别猜**。两个候选（`m_Bpm` / `conductor.bpm`）相差 <10% 就用 `m_Bpm`（保持旧行为，避免被播放中途的运行时状态带偏）；否则比较 `格数 × 60 / bpm` 与 `clip.length` 的相对偏差，谁近用谁。1-X 实算 100→111 秒（偏差 36%）vs 150→74 秒（偏差 9.3%）⇒ 150。**「格数」用 `pathData.Length + 1`**（路径串每字符一格、末格没有方向），`angleData` 才用逗号计数。
     **兜底：写盘前做时长校验，分级降级**（`LevelTimingSanity`）：① 推算 ≤ 音频 ×1.05 原样放行；② 否则摘掉全部 SetSpeed 重算，达标就摘（1-X 掉到 74 秒 ✓）；③ 还不达标只报警不改（BPM 本身错了，硬改会毁掉对拍）。摘事件时**重建 actions 数组内容**（保留其余动作原文再拼逗号）比「在原文里删一段」稳，不会留多余逗号。
     **帧率那半句「还是低」是上一版改错的**：v2.50.89 为解决「我用游戏设置锁 60 却被顶回 1000」，加了「连续 3 帧被改回去 ⇒ 永久让位」；副作用是只要有别的模组也在写，本模组就再也不接管，**用户自己要的 1000 fps 反而失效**。正解 = **不让位**：面板里的目标值就是权威意图，想锁低就把目标写低，不要靠让位表达。`targetFrameRate` 是纯 int 赋值、每帧写回零代价；`vSyncCount` 改变会重建 swapchain ⇒ 单独加 0.5 秒冷却。
     **教训：①「卡住」先看最后一条 `ChangeState`，`Start` / `Checkpoint` 是两条完全不同的路；② 派生量（时长）越界时，先证明「这个量的输入对不对」再改输出；③ 反编译确认字段的写入者是谁 —— `ffxSpeed` 写的是 `d_speed` 不是 BPM，一步之差就是 1900 秒和 74 秒的区别；④ 让位/退让类机制要想清楚「退给谁、对方的值是不是用户想要的」，否则会出现「礼貌地把用户的意图弄丢」。** 校验 `tools/_verify2592.py`。
"""
r = read(README)
assert r.endswith("\n"), repr(r[-20:])
if "126. **「谱面比音乐长」" not in r:
    r = r + entry
    write(README, r)
else:
    print("README 条目 126 已存在，跳过")

n2 = read(NOTE)
r2 = read(README)
print("更新说明:", len(n2.encode()), "B | v2.50.92 小节", n2.count("## v2.50.92"),
      "| v2.50.91 小节", n2.count("## v2.50.91"))
print("README:", len(r2.encode()), "B | 条目 126", r2.count("126. **"), "| 条目 125", r2.count("125. **"))
