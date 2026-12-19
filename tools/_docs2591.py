# -*- coding: utf-8 -*-
"""v2.50.91 文档写入：更新说明新小节 + README 条目 125。"""
import io
import os
import sys


def read(path):
    return io.open(path, encoding="utf-8", newline="").read()


def write(path, text):
    tmp = path + ".tmp"
    io.open(tmp, "w", encoding="utf-8", newline="").write(text)
    os.replace(tmp, path)


# ---------------------------------------------------------------- 更新说明
NOTE = "dist/devmode/更新说明.md"
note = read(NOTE)

old_title = "# devmode 更新说明（最新 v2.50.90）"
new_title = "# devmode 更新说明（最新 v2.50.91）"
assert note.count(old_title) == 1, note.count(old_title)
note = note.replace(old_title, new_title)

section = u"""## v2.50.91 修复：官谱开局停在「预备」不动（卡住不开始）

- **起因**（原话）：「**开始直接卡折**」+ 截图：`1-X` 官谱、开着自动播放，画面停在「预备」，
  进度条在最左、两个星球都没动。
- **现场**（`Player.log` 原样）：
  ```
  ChangeState: Start
  [devmode] 聚拢守护（准备）：起点 seqID=0（entryTime 0 s，全谱 168 格）
  屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start
  屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start
  ```
  帧号 **1041 → 1497**（那一帧 146 ms，约 66 秒）一直停在 `Start`，**从没进入 `Countdown`**。
- **机制**（反编译坐实，`Assembly-CSharp.decompiled.cs`）：
  1. `States.Start → Countdown` 的**唯一**入口是 `OnMusicScheduled()`（29038-29051）；
  2. 而它只由音乐排程协程末尾 `onSongScheduled?.Invoke()`（26938）回调；
  3. 协程开头有一段等待（26872）：
     `for (float timer = 0.1f; timer >= 0f; timer -= Time.deltaTime) { yield return 0; }`
     —— **`Time.timeScale == 0` 时 `Time.deltaTime` 恒为 0，这个循环永不结束**，
     于是回调永不到来，状态机就永远停在「预备」；
  4. `timeScale` 全程序集只有三处写：`paused` 的 setter（30018，`paused ? 0f : 1f`）、
     `Restart()`（28526，`= 1f`）、`Hitstop` 抖屏曲线（87826-87842）。**`Hitstop` 的协程一旦被打断
     （对象销毁 / 组件禁用 / 场景切换），`timeScale` 会永久停在 0** —— 这就是残留的来源。
- **修法**（`src/StartupGuard.cs`，两层，都只在「非暂停状态下卡在 `Start`」时生效）：
  1. 卡住 ≥6 秒且 `timeScale == 0` 且 `paused == false` ⇒ 判定为残留，恢复 `1`
     （真在抖屏时 `Hitstop` 只有零点几秒，6 秒阈值绝不会误伤）；
  2. 仍卡着 ⇒ **重调一次 `scrConductor.StartMusic()`**。它第一句就是
     `StopCoroutine(startMusicCoroutine)`（26856-26860），正好把死在死循环里的旧协程换掉，
     幂等，是这条卡死的对症解法。每关只重试一次；重试后仍无效就打一行诊断
     （`timeScale` / `paused` / `song.isPlaying` / `clip.length` / `song.time` 一次报全）。
  玩家自己按下的暂停（`paused == true`）一律不管，也不会让计时跨过暂停期。
- **顺带查清的两件事**（不改行为，只加对照日志）：
  1. **1-X 提取出来的速度事件可能没扫全**：这次 168 格只识别出 **1 个**变化点
     （第 161 格 → 0.25），而场景里挂着 **18 个 `ffxSpeed` 组件**，9 月 6 日那版提取拿到过
     **10 个**。现在扫描结束时会把「`scrFloor.speed` 变化点数」与「场景内 `ffxSpeed` 组件数
     ＋前 12 个 speed 值」并排报一行，**但暂不改输出** —— `ffxSpeed.speed` 到底是「相对倍率」
     还是「绝对累计速度」还没实测坐实，贸然写回会重演「整条速度线连乘错乱」的老问题。
  2. **音频比谱面短**：`devmode_1-X_spooky.wav` 实测 **81.60 秒**（44.1 kHz / 双声道 / 16 bit，
     8 月 26 日那份旧提取同样大小，不是这次截断的），而谱面第 183 格的 `entryTime` 是
     **151.2 秒** ⇒ 编辑器「从第 183 格试玩」会 `ScrubToTime(151.2s)` 越界，Unity 报
     `An invalid seek position`，随后卡在 `Checkpoint` 等一个永远到不了的时刻。
     这条等速度事件扫全、时间轴对齐之后应该自然消失，所以**这次没有硬改**。

"""
anchor = "## v2.50.90 修复"
assert note.count(anchor) == 1, note.count(anchor)
note = note.replace(anchor, section + anchor, 1)
write(NOTE, note)

# ---------------------------------------------------------------- README
entry = u"""125. **开局卡在「预备」= 等一个永远不来的回调**（v2.50.91，用户原话：「**开始直接卡折**」+ 截图停在 1-X 的「预备」）
     **先把「卡」定性**：查 `Player.log` 的状态机日志（别的模组的体检行也够用）—— `屏保诊断：场景=1-X … 当前状态=Start 补丁状态=Start` **连打两次**、帧号 1041→1497（约 66 秒）都没进 `Countdown`。作业结论：**游戏时间在走、状态机不动**，这不是掉帧也不是死锁主线程。
     **机制（反编译坐实）**：`States.Start → Countdown` 的**唯一**入口是 `OnMusicScheduled()`（29038-29051），而它只由音乐排程协程末尾 `onSongScheduled?.Invoke()`（26938）回调；协程开头是
     `for (float timer = 0.1f; timer >= 0f; timer -= Time.deltaTime) { yield return 0; }`（26872）—— **`Time.timeScale == 0` 时 `Time.deltaTime` 恒为 0，这个 for 永不结束**。`timeScale` 全程序集只有 `paused` setter（30018）、`Restart()`（28526）、`Hitstop` 抖屏曲线（87826-87842）三处写，**`Hitstop` 的协程被打断（对象销毁 / 组件禁用 / 切场景）就会把 `timeScale` 永久留在 0**。
     **修法（两层，都只在「非暂停时卡在 Start」触发）**：① `timeScale == 0` 且 `paused == false` ⇒ 判残留、恢复 1（`Hitstop` 正常只有零点几秒，阈值取 6 秒）；② 仍卡着 ⇒ **重调一次 `scrConductor.StartMusic()`**，它第一句就是 `StopCoroutine(startMusicCoroutine)`，能把死在死循环里的旧协程换掉，幂等。每关只重试一次，之后打一行诊断（`timeScale` / `paused` / `song.isPlaying` / `clip.length`）。玩家自己按的暂停一律不碰，计时也不跨暂停期。
     **顺带两条实测**：① 1-X 这次只扫出 **1 个**速度变化点，场景里却有 **18 个 `ffxSpeed` 组件**（9/6 那版提取拿到 10 个）⇒ 现在会并排报「`scrFloor.speed` 变化点数 / `ffxSpeed` 组件数 + 前 12 个值」，**先测后改**，因为 `ffxSpeed.speed` 是「相对倍率」还是「绝对累计速度」还没坐实，写错就是整条速度线连乘；② `devmode_1-X_spooky.wav` 实测 **81.60 秒**，而谱面第 183 格 `entryTime = 151.2 秒` ⇒ 编辑器从那一格试玩会 `ScrubToTime` 越界、Unity 报 `An invalid seek position`，然后卡在 `Checkpoint` 等一个永远到不了的时刻。
     **教训：看到「卡住不动」先分三层 —— ①画面在不在刷新（掉帧/渲染）②游戏时间在不在走（`Time.timeScale`）③状态机在不在推进（`currentState`）。这三层里任何一层停住，用户看到的都是同一句话。驱动状态机的那一步如果是「等某个回调」，就要顺着回调找它的 `yield` 条件，`Time.deltaTime` 作循环步长的等待在 `timeScale == 0` 时是**永不满足**的。** 校验 `tools/_verify2591.py`。
"""
readme = read("README.md")
assert readme.endswith("\n"), repr(readme[-20:])
if "125. **开局卡在" in readme:
    print("README 条目 125 已存在，跳过追加（幂等）")
else:
    write("README.md", readme + entry)

print("更新说明 bytes", os.path.getsize(NOTE))
print("README bytes", os.path.getsize("README.md"))

n = read(NOTE)
assert n.count("## v2.50.91") == 1 and n.count("## v2.50.90") == 1
assert n.split("\n")[0].strip().endswith("v2.50.91）")
r = read("README.md")
assert r.count("125. **") == 1
assert "125. **开局卡在" in r
print("OK: 更新说明 v2.50.91 小节 + README 条目 125 就位")
