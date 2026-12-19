#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 v2.50.106 交付报告生成 v2.50.107：回顾窗口整体顺移 + 新增第 0 节。

两张时间线表里「文本完全相同」的行必须用行级替换（前几版踩过）。
跑法：python tools/_mkreport25107.py
"""
import os
import re

SOURCE = '交付报告-v2.50.106.md'
OUTPUT = '交付报告-v2.50.107.md'
t = open(SOURCE, 'r', encoding='utf-8').read()


def sub(old, new, tag, n=1):
    global t
    hits = t.count(old)
    assert hits == n, '%s: expected %d hits, got %d' % (tag, n, hits)
    t = t.replace(old, new, n)


# ① 最旧的 D 节（v2.50.102 回顾）移出窗口
start = t.index('## D. 回顾（v2.50.102）')
end = t.index('## 1. 主线一：', start)
t = t[:start] + t[end:]
print('removed D section chars:', end - start)

# ② 引用顺移（一次性正则，避免链式覆盖）；两张时间线表各有一处 D 引用
sub('（**回顾，见 D 节**）', '（已移出回顾窗口，见 `更新说明.md`）', 'drop D refs', 2)
shift = {'A': 'B', 'B': 'C', 'C': 'D'}
t, n = re.subn(r'见 ([ABC]) 节', lambda m: '见 ' + shift[m.group(1)] + ' 节', t)
print('shifted section refs:', n)
assert n >= 5

# ③ 主标题顺移 0→A、A→B、B→C、C→D
def shift_head(m):
    return '## ' + {'0': 'A', 'A': 'B', 'B': 'C', 'C': 'D'}[m.group(1)] + '. '


t, n = re.subn(r'(?m)^## ([0ABC])\. ', shift_head, t)
print('shifted heads:', n)
assert n == 4
sub('## A. 本版在做什么：让「作者演出让位」有时段边界（v2.50.106）',
    '## A. 回顾（v2.50.106）：让「作者演出让位」有时段边界', 'A head wording')
sub('**本版内容，见第 0 节**', '**回顾，见 A 节**', 'table 0 refs', 2)

# ④ 头部元信息
sub('''# devmode v2.50.106 交付报告

**版本**：2.50.106（`Info.json`）  
**产物**：`dist/devmode-2.50.106-update.zip`（**432,051 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **489,984 字节**）  
**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版撤掉「整张谱不回拉球」的兜底短路，改成逐帧让位 —— 帧率、换算、v2.50.102/103/104/105 的提取与运镜成果、谱面数据、作者取景一律不变）  
''',
    '''# devmode v2.50.107 交付报告

**版本**：2.50.107（`Info.json`）  
**产物**：`dist/devmode-2.50.107-update.zip`（**435,121 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **492,032 字节**）  
**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版结案 BUG-001 —— 关卡编辑器「不死模式」不再被每帧覆写 —— 帧率、换算、v2.50.102～106 的提取 / 运镜 / 兜底成果、谱面数据、作者取景一律不变）  
''', 'header')

# ⑤ 新第 0 节
new0 = '''## 0. 本版在做什么：结案 BUG-001，编辑器「不死模式」不再被每帧覆写（v2.50.107）

**诉求原话**：「**在使用 devmode 时，在关卡编辑器里打开不死模式，开始时候并没有开启不死**」→
提交 `docs/BUG-001-关卡编辑器不死模式失效.md`（`fcd1553`，状态「待修」）→ 本版「**修复**」。
只改 `src/RuntimeStateController.cs`，**不动面板 / `Settings.xml` / 谱面数据 / 游戏程序集，不新增设置项**。

### 0.1 根因：一次性快照 + 每帧无条件写，把游戏状态托管了过来

| 侧 | 事实 |
|---|---|
| 游戏 | `scnEditor.ToggleNoFail()`（反编译 `44635`）直接 `ADOBase.controller.noFail = !…`，**不写 `GCS.useNoFail`、不重建 controller**，UI 只在点击那一刻染色、之后不同步；死亡判定读的正是 `controller.noFail`（`21076`） |
| devmode | `Main.cs:1623` 每帧 `runtimeState.Update` → 旧 `RuntimeStateController.cs:128` 无条件 `SetNoFail(EnableImmortal \\|\\| originalNoFail)`，而 `originalNoFail` **只在 controller 实例变化时采一次** |

编辑器按钮改的是**同一个实例的同一个字段**，不触发重采样；用户 `EnableImmortal=false`
⇒ OR 恒为 `false` ⇒ 按钮刚打开的 `true` 下一帧被写回 `false`，按钮却还是白的。

**先排除 BUG-001 第 7 节的待验证项**：`scnEditor.Play()`（`45004`）只做
`ADOBase.controller.currentSeqID = 0` + `customLevel.Play(num)` + `buttonNoFail.interactable = false`，
**复用同一个 controller**，不触发 `Awake` 里的 `noFail = GCS.useNoFail`（`28595`）
⇒ 「第二处覆盖源」不成立，只需修这一处。

### 0.2 修法：把「模组写进去的值」和「外部改过的值」分开记

1. 新增 `ExternalFlag`：`Original`（外部意图基准）+ `LastWritten`（模组上次写入值）；
   `noFail` / `_allowDevCached` / `_allowDebug` 三个字段共用，顺带修掉同类潜在覆盖。
2. 每帧**先读** `current`：与 `LastWritten` 不同 ⇒ 一定是外部（编辑器按钮 / `N` 快捷键 /
   游戏自身）改的 ⇒ **采纳为新 `Original`，不覆盖它**；
   `desired = 模组开关 || Original`，**只在 `current != desired` 时写**。
   模组开关关掉时基本零写入，游戏字段完全由游戏自己管。
3. `RestoreController()` 改成还原成**最新外部基准**，不再抹回刚接管时的旧快照。
4. 补可观测性：接管时一行快照 + 按字段去重的诊断行
   （`基准 / 当前 / 写入 / 基准变化 / 模组开关`）。旧链路对 `noFail` **一行日志都没有**。

> ⚠ **判据顺序决定成败**：必须「先用上一帧 `LastWritten` 比对 → 再写 → 再更新 `LastWritten`」。
> 若改成「每帧读当前值当基准」，模组自己写进去的 `true` 下一帧就被吸收成新基准，
> `EnableImmortal` 关掉时再也拉不回来。第二个坑是「只 OR `GCS.useNoFail`」——
> 编辑器按钮压根不写它。两个都没踩。

### 0.3 判据矩阵复刻（`tools/_verify25107.py` B 段实跑 10 组，不靠 mock）

| 场景 | 旧逻辑 | 新逻辑 |
|---|---|---|
| **编辑器按钮开不死 → 开始播放** | `false` ⇒ 漏拍判失败 | **`true` ⇒ 不死生效** |
| 模组开关关、外部没动（10 帧） | 每帧写 `false` | **零写入** |
| 模组开关开 | `true` | **`true`（行为不变）** |
| 模组开关开 → 关 | `false` | **`false`（幂等未破，没被自己的 `true` 粘住）** |
| 编辑器按钮开 → 再关 | 恒 `false` | **`true` → `false` 跟随** |
| 模组开时外部试图关掉 | `true` | **强制 `true`；关掉模组开关后回到外部最后意图 `false`** |
| 游戏每帧回写（50 帧抖动） | 每帧写 | **日志去重后只 1 行** |
| 场景切换 `RestoreController()` | 抹回旧快照 | **还原成最新基准** |
| 游戏自带 `noFail=true`、无外部改动 | `true` | **`true` 且零写入** |

第 1 行是用户实报的洞，第 4 行证明模组开关的幂等没有被改坏，第 7 行证明诊断日志不会刷屏。

### 0.4 没动的

帧率接管与三段探针、换算、运镜保护三层、v2.50.104 原文还原与 fail open、
v2.50.105 的 13 字段全字段校验与 `[运镜字段]` 报告节、v2.50.106 的逐帧让位、
装饰隐藏、编辑器补开、v2.50.102 三条防护、v2.50.103 体检五项判据、
面板（体检仍固定 6 行 / 按钮数不变 / 字体预热仍 931 字）、
`Settings.xml` 用户值（`EnableImmortal=false`、`CameraAuditFixFarCamera=true` 均不覆盖）、
`dist\\` 与 `.bak_*`。`docs/BUG-001-…md` 状态改为「已修复」并追加第 9 节修复记录，
原始第 1～8 节取证保持不改。

---

'''
anchor = '## A. 回顾（v2.50.106）：'
assert t.count(anchor) == 1
t = t.replace(anchor, new0 + anchor, 1)

# ⑥ 两张时间线表：行级替换（两张表都有同前缀的 106 行，不能按子串全局替）
sub('## 2. 主线二：官谱提取（v2.50.36 → v2.50.106）',
    '## 2. 主线二：官谱提取（v2.50.36 → v2.50.107）', 'mainline2 head')
lines = t.split('\n')
prefix = '| **v2.50.106** | **回顾，见 A 节**'
idxs = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(idxs) == 2, str(idxs)
lines[idxs[0]] = (
    '| **v2.50.107** | **本版内容，见第 0 节**：结案 BUG-001 —— 「模组写进去的值」与「外部改过的值」分开记；'
    '只在需要改变时写 / 去重诊断日志 / 三字段统一（**回顾，见 A 节** 的 106 版逐帧让位不变） |\n'
    + '| v2.50.106 | 撤掉「整张谱不兜底」短路，改成六道逐帧判据；演出谱最小出屏容忍 1 秒（**回顾，见 A 节**） |')
lines[idxs[1]] = (
    '| **v2.50.107** | **本版内容，见第 0 节**：`RuntimeStateController` 的 `ExternalFlag` 双记录 / '
    '三字段统一按需写入 / 日志去重；BUG-001 结案、面板仍 6 行 |\n'
    + '| **v2.50.106** | **回顾，见 A 节**：`CameraKeepInView` 逐帧让位 / '
      '`max(用户 grace, 1.0s)` / 日志改写；不新增设置项、面板仍 6 行 |')
t = '\n'.join(lines)

# ⑦ 产物与验证
sub('''| `devmode.dll` | **489,984 字节**，SHA256 `288890048b178b5dfcc5167ac36dbbb6dcab0b4b0abed601015ea19d7d32f377` |
| `devmode-2.50.106-update.zip` | **432,051 字节**（6 件），SHA256 `6d7b5fa3903fb4bcf22fc89ef57940a45751aa797c9013c866ca0512791303a4` |
| 部署 | `Deployed: devmode v2.50.106 -> D:////steam////...////Mods////devmode`（旧 dll 备份 `devmode.dll.bak_20261107_211227`） |''',
    '''| `devmode.dll` | **492,032 字节**，SHA256 `1855e530bf5a9a81f946879e9831ea822926034c59207354c4c4305569524546` |
| `devmode-2.50.107-update.zip` | **435,121 字节**（6 件），SHA256 `9c308cb5e7ddc1aede5f447fc0f5284cc8f46df83bc6300254e5d1dd2efbbdf2` |
| 部署 | `Deployed: devmode v2.50.107 -> D:////steam////...////Mods////devmode`（旧 dll 备份 `devmode.dll.bak_20261114_103730`） |''',
    'artifact table')
sub('| 字体预热 | `UmmFontPrewarmChars.cs` **931 字**（本版只改 `Player.log` 日志文案、不进 IMGUI 面板，**未改预热表**） |',
    '| 字体预热 | `UmmFontPrewarmChars.cs` **931 字**（本版新增的也是 `Player.log` 日志文案、不进 IMGUI 面板，**未改预热表**） |',
    'prewarm row')
sub('| `_verify25106.py` | **本版**：',
    '| `_verify25107.py` | **本版**：`ExternalFlag` 双记录 / `AdoptIfExternal` 先比对 `LastWritten` / '
    '**判据顺序断言：读 → 采纳 → desired → 判定写入 → 更新 `LastWritten`** / '
    '**否定：旧的一次性快照字段与每帧无条件写已删除** / 三字段统一 `ApplyFlag` / '
    '只在 `current != desired` 时写 / `RestoreController` 用最新基准 / 日志去重与诊断行五要素 / '
    '**否定：未新增设置项** / 上版 13 字段、面板 6 行、106 短路删除未回潮 / '
    '`BUG-001` 报告结案 7 项 / **B 段判据矩阵 10 组旧·新对照（旧漏判、新抓到）** / '
    '字体预热仍 931 字 / 文档与版本 / zip 六件与三处哈希一致 | **103/103 PASS** |\n'
    '| `_verify25106.py` | 上一版：',
    'verify table head')

# ⑧ 第 5 节整段替换
s5 = t.index('## 5. 你需要做的')
e5 = t.index('## 6. 完整历史去哪看', s5)
new5 = '''## 5. 你需要做的

1. **重启游戏**（dll 只在启动时读入；本次部署已备份旧 dll 为 `devmode.dll.bak_20261114_103730`）。
2. **关卡编辑器打开任意谱 → 点「不死模式」（或 `N`）→ 开始播放 → 故意漏拍**，
   确认现在**不死、继续播**。不用重新提取，本版改的是运行时状态托管，不是谱面数据。
3. **看 `Player.log` 两行**（都是本版新增）：

   ```
   [devmode] 内存开关：接管 controller，基准 noFail=false / _allowDevCached=… / _allowDebug=…（模组开关 不死=False isDev=True debug=False）
   [devmode] 内存开关 noFail：基准=True 当前=True 写入=True（无需写） 基准变化=是 模组开关=关
   ```

   第二行就是编辑器按钮被采纳的时刻；之后**不应再出现 `写入=False`**。
   `docs/BUG-001-…md` 第 9.4 节有完整口径。
4. **回归三件事**（若异常请连 `Player.log` 一起发我）：
   - devmode 面板「基础 → 不死模式（noFail）」开 / 关是否仍能强制生效并还原；
   - 编辑器按钮开 → 再关是否跟随；
   - 退出编辑器 / 场景切换后，其它关卡不会莫名变成不死。
5. **临时绕过不再需要**：以前得在面板开全局「不死模式」，现在编辑器按钮本身就够了
   （面板开关保留可用）。
6. **v2.50.106 仍待回传**：拉回有没有打断雪花段 / 拉远全景这类作者演出？
   若打断，把 `AuthorialMinGraceSeconds` 从 `1.0f` 抬一档即可（只改常量）。
   若球仍偏而日志显示兜底已拉回，下一版查 `PlanetConverter.AdaptCameraLayout` 被撤销的候选。
7. **帧率两项老账**：重启后大厅帧率是否上升（LevelLibrary 玩家框对照实验）、
   进一首谱后面板「分段：脚本 / 收尾 / 等待」那一行。
8. **旧账（本版未动）**：`SceneFloorEventExporter` 的 `moveTrackCovered` / `CollectMoveTrackWaves`
   缺回归表；网页端残留 Release 清理；禁用 devmode 后的编辑器按钮对照实验。

---

'''
t = t[:s5] + new5 + t[e5:]

# ⑨ 第 6 / 7 节
sub('**138 条**', '**139 条**', 'readme count')
sub('**当前 v2.50.106（第三位 106）不在节奏节点**',
    '**当前 v2.50.107（第三位 107）不在节奏节点**', 'rhythm current')

tmp = OUTPUT + '.tmp'
open(tmp, 'w', encoding='utf-8', newline='').write(t)
os.replace(tmp, OUTPUT)
print('wrote', OUTPUT, 'bytes', len(t.encode('utf-8')), 'lines', t.count('\n'))
