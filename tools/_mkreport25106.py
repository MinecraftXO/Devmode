#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 v2.50.105 交付报告生成 v2.50.106：回顾窗口整体顺移 + 新增第 0 节。

两张时间线表里「文本完全相同」的行必须用行级替换（上一版踩过）。
跑法：python tools/_mkreport25106.py
"""
import os
import re

SOURCE = '交付报告-v2.50.105.md'
OUTPUT = '交付报告-v2.50.106.md'
t = open(SOURCE, 'r', encoding='utf-8').read()


def sub(old, new, tag, n=1):
    global t
    hits = t.count(old)
    assert hits == n, '%s: expected %d hits, got %d' % (tag, n, hits)
    t = t.replace(old, new, n)


# ① 最旧的 D 节（v2.50.101 回顾）移出窗口
start = t.index('## D. 回顾（v2.50.101）')
end = t.index('## 1. 主线一：', start)
t = t[:start] + t[end:]
print('removed D section chars:', end - start)

# ② 引用顺移（一次性正则，避免链式覆盖）
sub('（**回顾，见 D 节**）', '（已移出回顾窗口，见 `更新说明.md`）', 'drop D refs')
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
sub('## A. 本版在做什么：移动视角的「所有配置」都要读取（v2.50.105）',
    '## A. 回顾（v2.50.105）：移动视角的「所有配置」都要读取', 'A head wording')
sub('**本版内容，见第 0 节**', '**回顾，见 A 节**', 'table 0 refs', 2)

# ④ 头部元信息
sub('''# devmode v2.50.105 交付报告

**版本**：2.50.105（`Info.json`）  
**产物**：`dist/devmode-2.50.105-update.zip`（**429,188 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **489,472 字节**）  
**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版把「移动视角的所有配置」真正读全，并把运镜还原的幂等判据从 2 个计数升级为 13 字段逐条比对 —— 帧率、换算、运镜保护三层、装饰隐藏、编辑器补开、v2.50.102 三条防护、v2.50.103 体检、v2.50.104 还原主流程一律不变）  
''',
    '''# devmode v2.50.106 交付报告

**版本**：2.50.106（`Info.json`）  
**产物**：`dist/devmode-2.50.106-update.zip`（**432,051 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **489,984 字节**）  
**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版撤掉「整张谱不回拉球」的兜底短路，改成逐帧让位 —— 帧率、换算、v2.50.102/103/104/105 的提取与运镜成果、谱面数据、作者取景一律不变）  
''', 'header')

# ⑤ 新第 0 节
new0 = '''## 0. 本版在做什么：让「作者演出让位」有时段边界（v2.50.106）

**诉求原话**：「**还是怪怪的**」，附录屏 `QQ20261107-205733.mp4`。选了「修整张让位」这个方向。
上一版（v2.50.105）把官谱运镜按原文整条还原、并把 13 个字段逐条读全，
但录屏里球在后半段仍然跑到画面边缘 —— 这次的问题**不在提取数据**，在**运行时的兜底开关**。

### 0.1 先排除「上版没生效」与「数据丢了」

抽帧（`_vid_frames2/`，每秒 / 每 0.5 秒）取证：0–6s 预备倒计时，7–17s 蓝天段球基本居中
（x≈45–55%），18–20s 黑场白线，**20.5s 起球突然到画面右缘 x≈90%**，
22s「开始！」大字时球仍在右侧，全程**没有一次被拉回**。

| 排查项 | 结论 |
|---|---|
| `Player.log` | `Version '2.50.105'. Loading`；`运镜还原 365 → 397 条（相对球 74 → 111）`；`移动视角配置：读到 13 项（…）`；体检「正常」⇒ **104/105 该做的都做到了** |
| 落盘 vs 官谱原文 | `Worlds\\devmode\\scnGame\\main.adofai` 对 `CI-X`：`actions` 3272 → 3270 **只差 2 条**（`floor 1` 的 `SetSpeed`、`MultiPlanet: ThreePlanets`），且是 3 球→2 球换算的正常产物（`angleData` / `beatsPerMinute` / 全部时间字段统一 ×1.5）⇒ **数据没丢，体检也没漏** |
| 还原后的运镜几何 | 397 条与原文**逐条全等**：44 条 `|offset|≥3` 格、49 条非 0 `rotation`、`zoom` 175×84 / 200×12 —— 全是按换算前轨道设计的取景 |

### 0.2 根因：把「存在性判据」当成了「当前状态判据」

`CameraKeepInView.Tick()` 开头有一句 `if (authorCameraInCharge) return;`，
而该布尔来自 `CameraAudit.IsAuthorCameraInCharge()` —— 它只问
「**谱里是否存在**拉远 / 旋转 / 非跟球的运镜」。CI-X 有一大把 ⇒
一个布尔把**整张谱、所有时刻**的兜底全关掉，后面六道早就写好的逐帧判据**一次都跑不到**。

日志在 v2.50.105 下仍打印「按『保留作者演出』不回拉镜头」（350 行）；
只剩贴边缓和每帧推 0.4 单位（累计 96 帧）、方块移动跟镜头平移 1.74，救不回来。

⚠ 这与用户 v2.49.9 原话「用作者自己的运镜**直到出了雪花**」冲突 —— 让位本该有边界。
也是「**门控单元必须 ≤ 用户在意的单元**」的又一次复现：用户关心的是**此刻**，
代码拿**整张谱**当门控。

### 0.3 修法（`src/CameraKeepInView.cs`，最小改动）

1. **删掉整谱短路**，让 `Tick()` 里已有的六道**逐帧判据**真正生效：
   作者运镜补间中（`CameraMotionGuard.IsAuthorDriving`）/ 搬格演出 / 球静止 /
   球在画面内 / 出屏未超 grace / 冷却中 —— 任一成立都让位且清零出屏计时，
   **全部不成立**才借游戏自己的 `followMode + UpdateFollowCam` 平滑拉回。
2. `authorCameraInCharge` **降级**为「演出谱的最小出屏容忍」：
   默认 `grace=0.3s` 会把作者的**静态拍景**（镜头不动、球故意在画外）误拉，
   演出谱取 `max(用户 grace, 1.0s)`；超过 1 秒仍出屏且没人在管镜头 ⇒ 不是演出，是球真丢了。
   用户把 grace 调更大时**以用户值为准**，不覆盖配置。
3. 日志改写：不再说「不回拉镜头」，改成「按逐帧判据让位…超过 1 秒才平滑拉回」；
   真拉回时带一句「演出谱，已按逐帧判据确认无人在管镜头」，方便对拍。

**没新增设置项、没动面板、没动 `Settings.xml`、没动谱面数据、没动作者取景。**

### 0.4 判据矩阵复刻（`tools/_verify25106.py` B 段实跑 8 组，不靠 mock）

| 场景 | 旧逻辑 | 新逻辑 |
|---|---|---|
| 演出谱 · 运镜补间中 / 搬格演出 / 球静止 / 球在画面内（4 组） | 不拉回 | **不拉回**（逐帧让位，演出不破） |
| 演出谱 · 球刚出屏 0.4s（< 1s 容忍） | 不拉回 | **不拉回** |
| **演出谱 · 球持续出屏 1.2s、镜头静止、球在动、无人在管** | **不拉回（漏判）** | **拉回** |
| 非演出谱 · 球持续出屏 0.4s | 拉回 | **拉回（行为不变）** |
| 演出谱 · 用户把 grace 调到 2.0s、出屏 1.2s | 不拉回 | **不拉回（用户值优先）** |

另有 3 组补充断言（冷却中 / 运镜补间重新开始 / 用户 grace 极小值）。
第 3 行是本版补的洞，第 4 行证明非演出谱行为没被改坏。

### 0.5 没动的

v2.50.104 原文还原与 fail open、v2.50.105 的 13 字段全字段校验与 `[运镜字段]` 报告节、
`PlanetConverter.AdaptCameraLayout`、帧率接管与三段探针、换算、运镜保护三层、
轨道密度动画、装饰隐藏、编辑器补开、v2.50.102 三条防护、v2.50.103 体检五项判据、
`Settings.xml` 用户值（`CameraAuditFixFarCamera=true` 仍不覆盖）、`dist\\` 与 `.bak_*`。

> ⚠ **本版没碰的另一处候选**：`PlanetConverter.AdaptCameraLayout()` 会在换算期按新轨道
> 旋转/修正作者偏移，而 v2.50.104 的「整条原文替换」可能撤销了它。若重启后球仍偏、
> 且日志显示兜底已拉回，下一版应朝这个方向查；本轮按你选的方向只修兜底开关。

---

'''
anchor = '## A. 回顾（v2.50.105）：'
assert t.count(anchor) == 1
t = t.replace(anchor, new0 + anchor, 1)

# ⑥ 两张时间线表：行级替换（105 行文本前缀相同，不能按子串全局替）
sub('## 2. 主线二：官谱提取（v2.50.36 → v2.50.105）',
    '## 2. 主线二：官谱提取（v2.50.36 → v2.50.106）', 'mainline2 head')
lines = t.split('\n')
prefix = '| **v2.50.105** | **回顾，见 A 节**'
idxs = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(idxs) == 2, str(idxs)
lines[idxs[0]] = (
    '| **v2.50.106** | **本版内容，见第 0 节**：撤掉「整张谱不兜底」短路，改成六道逐帧判据；'
    '演出谱最小出屏容忍 1 秒（**回顾，见 A 节** 的 105 版校验不变） |\n'
    + '| v2.50.105 | 移动视角 13 项配置全量读取 + 全字段幂等判据；'
      '体检报告新增 `[运镜字段]` 节（**回顾，见 A 节**） |')
lines[idxs[1]] = (
    '| **v2.50.106** | **本版内容，见第 0 节**：`CameraKeepInView` 逐帧让位 / '
    '`max(用户 grace, 1.0s)` / 日志改写；不新增设置项、面板仍 6 行 |\n' + lines[idxs[1]])
t = '\n'.join(lines)

# ⑦ 产物与验证
sub('''| `devmode.dll` | **489,472 字节**，SHA256 `a1510426abae5301e4822ce25b5d2da320c39d0e0479224949042c52771f5726` |
| `devmode-2.50.105-update.zip` | **429,188 字节**（6 件），SHA256 `e2da26aa26a5e7561358dc165b54c6a9b63d35173be21b656b965053fb45dec0` |
| 部署 | `Deployed: devmode v2.50.105 -> D:////steam////...////Mods////devmode`（旧 dll 备份 `devmode.dll.bak_20261107_141743`） |''',
    '''| `devmode.dll` | **489,984 字节**，SHA256 `288890048b178b5dfcc5167ac36dbbb6dcab0b4b0abed601015ea19d7d32f377` |
| `devmode-2.50.106-update.zip` | **432,051 字节**（6 件），SHA256 `6d7b5fa3903fb4bcf22fc89ef57940a45751aa797c9013c866ca0512791303a4` |
| 部署 | `Deployed: devmode v2.50.106 -> D:////steam////...////Mods////devmode`（旧 dll 备份 `devmode.dll.bak_20261107_211227`） |''',
    'artifact table')
sub('| 字体预热 | `UmmFontPrewarmChars.cs` **931 字**（本版新增的「· 读到 13 项配置」等面板文案用字已在字符集内，**未改预热表**） |',
    '| 字体预热 | `UmmFontPrewarmChars.cs` **931 字**（本版只改 `Player.log` 日志文案、不进 IMGUI 面板，**未改预热表**） |',
    'prewarm row')
sub('| `_verify25105.py` | **本版**：',
    '| `_verify25106.py` | **本版**：整谱短路删除（否定断言）/ `AuthorialMinGraceSeconds = 1.0f` / '
    'grace 分支 `Mathf.Max(grace, AuthorialMinGraceSeconds)` 且用户值优先 / 六道逐帧判据全在 / '
    '日志文案改写与拉回标记 / **否定：不新增设置项** / 上版 13 字段与面板 6 行未回潮 / '
    '**B 段判据矩阵 8 组旧·新对照（旧逻辑漏判、新逻辑抓到）** + 3 组补充 / '
    '字体预热仍 931 字 / 文档与版本 / zip 六件与三处哈希一致 | **83/83 PASS** |\n'
    '| `_verify25105.py` | 上一版：',
    'verify table head')

# ⑧ 第 5 节整段替换
s5 = t.index('## 5. 你需要做的')
e5 = t.index('## 6. 完整历史去哪看', s5)
new5 = '''## 5. 你需要做的

1. **重启游戏**（dll 只在启动时读入；本次部署已备份旧 dll 为 `devmode.dll.bak_20261107_211227`）。
2. **重新进一次这张谱**（不用重新提取 —— 本版改的是运行时兜底，不是提取数据）。
3. **看日志变化**：不再出现「按『保留作者演出』不回拉镜头」，改成

   ```
   [devmode] 球出画面兜底：谱里存在作者演出运镜（拉远看全景 / 镜头旋转 / 非跟球），按逐帧判据让位：运镜补间中 / 搬格演出 / 球静止都不抢镜头；球持续出画面超过 1 秒且没人在管镜头，才平滑拉回（不再整张谱一刀切）。
   ```

4. **球真跑到边缘约 1 秒后**，应看到

   ```
   [devmode] 球出画面兜底：球不在镜头里，已把镜头拉回球（累计 N 次；演出谱，已按逐帧判据确认无人在管镜头）。
   ```

5. **重点回传**：拉回有没有打断雪花段 / 拉远全景这类**作者演出**？
   如果打断，把 `AuthorialMinGraceSeconds` 从 `1.0f` 再抬一档即可（只改常量、不动判据、不动谱面）。
6. **如果球仍偏而日志没有「拉回」**：说明卡在 `CameraMotionGuard.IsAuthorDriving` 或搬格演出判据，
   把 `Player.log` 发我；下一版按 0.5 节的候选查 `PlanetConverter.AdaptCameraLayout` 被撤销的问题。
7. **帧率那边的待回传项仍在**：重启后大厅帧率是否上升（LevelLibrary 玩家框对照实验）、
   以及进一首谱后面板「分段：脚本 / 收尾 / 等待」那一行。
8. **旧账（本版未动）**：`SceneFloorEventExporter` 的 `moveTrackCovered` / `CollectMoveTrackWaves`
   缺回归表；网页端残留 Release 清理。

---

'''
t = t[:s5] + new5 + t[e5:]

# ⑨ 第 6 / 7 节
sub('**137 条**', '**138 条**', 'readme count')
sub('**当前 v2.50.105（第三位 105）不在节奏节点**',
    '**当前 v2.50.106（第三位 106）不在节奏节点**', 'rhythm current')

tmp = OUTPUT + '.tmp'
open(tmp, 'w', encoding='utf-8', newline='').write(t)
os.replace(tmp, OUTPUT)
print('wrote', OUTPUT, 'bytes', len(t.encode('utf-8')), 'lines', t.count('\n'))
