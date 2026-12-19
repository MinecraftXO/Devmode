#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从 v2.50.104 交付报告生成 v2.50.105：回顾窗口整体顺移 + 新增第 0 节。

用行级替换处理两张时间线表里文本完全相同的 104 行（上一版踩过）。
跑法：python tools/_mkreport25105.py
"""
import os
import re

SOURCE = '交付报告-v2.50.104.md'
OUTPUT = '交付报告-v2.50.105.md'
t = open(SOURCE, 'r', encoding='utf-8').read()


def sub(old, new, tag, n=1):
    global t
    hits = t.count(old)
    assert hits == n, '%s: expected %d hits, got %d' % (tag, n, hits)
    t = t.replace(old, new, n)


# ① 最旧的 D 节（v2.50.100 回顾）移出窗口
start = t.index('## D. 回顾（v2.50.100）')
end = t.index('## 1. 主线一：', start)
t = t[:start] + t[end:]

# ② 引用顺移（一次性正则，避免链式覆盖）
sub('（**回顾，见 D 节**）', '（已移出回顾窗口，见 `更新说明.md`）', 'drop D refs')
shift = {'A': 'B', 'B': 'C', 'C': 'D'}
t, n = re.subn(r'见 ([ABC]) 节', lambda m: '见 ' + shift[m.group(1)] + ' 节', t)
assert n >= 5, n


# ③ 主标题顺移 0→A、A→B、B→C、C→D
def shift_head(m):
    return '## ' + {'0': 'A', 'A': 'B', 'B': 'C', 'C': 'D'}[m.group(1)] + '. '


t, n = re.subn(r'(?m)^## ([0ABC])\. ', shift_head, t)
assert n == 4, n
sub('## A. 本版在做什么：把被展平的作者运镜，从提取源头还原回去（v2.50.104）',
    '## A. 回顾（v2.50.104）：把被展平的作者运镜，从提取源头还原回去', 'A head wording')
sub('**本版内容，见第 0 节**', '**回顾，见 A 节**', 'table 0 refs', 2)

# ④ 头部元信息
sub('''# devmode v2.50.104 交付报告

**版本**：2.50.104（`Info.json`）  
**产物**：`dist/devmode-2.50.104-update.zip`（**425,103 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **485,376 字节**）  
**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版修掉官谱提取把「相对球」运镜展平成「相对格 + 绝对位移」的问题 —— 帧率、换算、运镜保护三层、装饰隐藏、编辑器补开、v2.50.102 三条防护、v2.50.103 体检一律不变）  
''',
    '''# devmode v2.50.105 交付报告

**版本**：2.50.105（`Info.json`）  
**产物**：`dist/devmode-2.50.105-update.zip`（**429,188 字节**，含 `devmode.dll` + `Info.json` + `README.md` + `更新说明.md` + `LICENSE` + `NOTICE` 共 **6 件**；其中 `devmode.dll` **489,472 字节**）  
**状态**：已构建、已验证、**已部署**（`Mods\\devmode\\`，**重启游戏即生效**；本版把「移动视角的所有配置」真正读全，并把运镜还原的幂等判据从 2 个计数升级为 13 字段逐条比对 —— 帧率、换算、运镜保护三层、装饰隐藏、编辑器补开、v2.50.102 三条防护、v2.50.103 体检、v2.50.104 还原主流程一律不变）  
''', 'header')

# ⑤ 新第 0 节
new0 = '''## 0. 本版在做什么：移动视角的「所有配置」都要读取（v2.50.105）

**诉求原话**：「**先在把移动视角的所有配置都要读取**」。选了「升级全字段校验」这个方向。
上一版（v2.50.104）已经把被 `Encode()` 展平的作者运镜按原文整条换回来，
但「有没有真的还原」只靠 **2 个计数**判断：`MoveCamera` 条数 + `relativeTo: Player` 条数。
这两个数一样就打印「已经是原文口径，无需改写」——**配置本身一个字段都没读**。
本版先把配置读全，再把判据钉到字段级。

### 0.1 先把配置读全：13 项事件字段 + 36 项模组设置

官谱原文 `CI-X`（游戏根目录无扩展名裸文件）的 **397 条 `MoveCamera`**，字段全集 **13 项**：
8 项每条必有（`floor / eventType / duration / angleOffset / ease / dontDisable / minVfxOnly / eventTag`），
5 项可选。下表右两列是 `levelData.Encode()` 输出（`Worlds\\devmode\\scnGame`）实际还剩多少：

| 字段 | 原文 | Encode | 字段 | 原文 | Encode |
|---|---|---|---|---|---|
| `floor` | 397 | 365 | `zoom` | 245 | 240 |
| `eventType` | 397 | 365 | `position` | 168 | 136 |
| `duration` | 397 | 365 | `relativeTo` | 166 | 134 |
| `angleOffset` | 397 | 365 | `rotation` | 85 | 81 |
| `ease` | 397 | 365 | `active` | 7 | 7 |
| `dontDisable` | 397 | 365 | `minVfxOnly` | 397 | 365 |
| `eventTag` | 397 | 365 | | | |

模组侧另读了 `Mods\\devmode\\Settings.xml` 的 **36 项**运镜配置：面板「三球 → 镜头」只暴露
4 个开关（`CameraRespectAuthor` / `EnableCameraTrackMoveFollow` / `EnableCameraEdgeGuard` /
`EnableCameraKeepInView`，均 true），其余走 Settings.xml 细调。**唯一被手动改过的是
`CameraAuditFixFarCamera=true`**（源码默认 false）——按约定绝不覆盖；且它只在
「换算成 3 球」的 `CameraAudit` 生效，**对官谱提取不起作用**，所以视角问题不能靠它修。

> ⚠ **13 项不是白名单。** 还原本来就是「整条原文 JSON 替换」，游戏以后加的新字段会照样带过来；
> `ReadFieldNames` 会把没列进 `CameraFields` 的 key 自动追加并一起报出来。这张表只是让
> 「读了哪些配置」变得可见、有据可查。

### 0.2 根因：门控单元比用户在意的单元粗了一整级

上版幂等判据 = `条数相同 && Player 条数相同`。只要某个官谱 `Encode()` 后**条数恰好没变**，
但 `zoom` / `position` / `rotation` 被展平，就会被判成「已是原文」直接跳过还原 ——
用户关心的是**配置项**，代码只看了**计数**。这是「门控单元必须 ≤ 用户在意的单元」
在提取链路上的又一次复现。

### 0.3 修法（`src/OfficialCameraRestorer.cs`）

1. `CameraFields` 13 项 + `RawField`（字符串 / 数组 / 标量 / `null` 都能读）
   + `NormalizeField`：**时间字段按倍率归一**（`duration` / `angleOffset`），其它数值统一到
   6 位小数 —— `1.33333333333333` vs `1.333333`、`100` vs `100.0` 不该被当成差异，
   否则真正还原过的谱面永远判不了幂等。
2. **幂等判据升级**为 `条数 + Player 条数 + 逐条逐字段值一致` 三条全过才算「已是原文」。
3. `Restore` 拆成**外层包装 + `RestoreCore`**：不管走哪个分支（找到原文 / 没找到 / 已是原文 /
   倍率不明 / 异常），都统计 `Fields` / `FieldHits` / `FieldDiffs` / `FieldNote`。
4. **提取体检报告全文新增 `[运镜字段]` 一节**（13 项 + 逐字段命中数 + 逐条差异），
   `Player.log` 多打一行 `移动视角配置：读到 13 项（…）`；结论行追加「· 读到 13 项配置」。
   `Compare` 签名不变、**面板仍固定 6 行、按钮数不变**（v2.50.100 的 IMGUI 崩溃链不许回潮）。

### 0.4 真实数据四组复刻（`tools/_verify25105.py` 实跑，不靠 mock）

| 场景 | 条数 | 相对球 | 旧判据 | 新判据 |
|---|---|---|---|---|
| 原文 vs 原文（倍率 1） | 397 / 397 | 111 / 111 | 已还原 | 已还原 |
| 原文 vs 按倍率 1.5 还原 | 397 / 397 | 111 / 111 | 已还原 | **已还原（幂等未破）** |
| 原文 vs `Encode()` 输出 | 397 / 365 | 111 / 74 | 需还原 | 需还原 |
| **条数 / Player 都不变，改掉 1 条 Tile 的 `zoom`+`position`** | 397 / 397 | 111 / 111 | **误判「已还原」→ 跳过** | **抓到 `zoom 差 1 条` / `position 差 1 条` → 还原** |

第 2 行证明归一化没有把幂等弄坏，第 4 行证明本版补的洞确实存在且被堵上。

### 0.5 没动的

还原主流程（原文定位 / 倍率只从时间字段取 / `(floor, angleOffset)` 稳定排序 / fail open）、
帧率接管与三段探针、换算、运镜保护三层、轨道密度动画、装饰隐藏、编辑器补开、
v2.50.102 三条防护、v2.50.103 体检五项判据、`Settings.xml` 用户值、`dist\\` 与 `.bak_*`。

---

'''
anchor = '## A. 回顾（v2.50.104）：'
assert t.count(anchor) == 1
t = t.replace(anchor, new0 + anchor, 1)

# ⑥ 两张时间线表：行级替换（104 行文本完全相同，不能按子串全局替）
sub('## 2. 主线二：官谱提取（v2.50.36 → v2.50.104）',
    '## 2. 主线二：官谱提取（v2.50.36 → v2.50.105）', 'mainline2 head')
lines = t.split('\n')
prefix = '| **v2.50.104** | **回顾，见 A 节**'
idxs = [i for i, line in enumerate(lines) if line.startswith(prefix)]
assert len(idxs) == 2, str(idxs)
lines[idxs[0]] = (
    '| **v2.50.105** | **本版内容，见第 0 节**：移动视角 13 项配置全量读取 + 全字段幂等判据；'
    '体检报告新增 `[运镜字段]` 节（**回顾，见 A 节** 的 104 版修法不变） |\n'
    + '| v2.50.104 | 官谱运镜按原文还原' + lines[idxs[0]][len(prefix):])
lines[idxs[1]] = (
    '| **v2.50.105** | **本版内容，见第 0 节**：移动视角所有配置都要读取（13 项字段 + 36 项设置）'
    '/ 幂等判据升级为逐字段比对 / 体检报告 `[运镜字段]` 节；面板仍 6 行 |\n' + lines[idxs[1]])
t = '\n'.join(lines)

# ⑦ 产物与验证
sub('''| `devmode.dll` | **485,376 字节**，SHA256 `0ea43895d34f3cb0cdea6c9cca2c6d90cb5692e61539ed78f01a7848434cd1a8` |
| `devmode-2.50.104-update.zip` | **425,103 字节**（6 件），SHA256 `e36dc7de65a550c0a1a0ad559e1f61c368d6250f4f4528084a0aa6e7cac10ae7` |
| 部署 | `Deployed: devmode v2.50.104 -> D:////steam////...////Mods////devmode`（旧 dll 备份 `devmode.dll.bak_20261107_135751`） |''',
    '''| `devmode.dll` | **489,472 字节**，SHA256 `a1510426abae5301e4822ce25b5d2da320c39d0e0479224949042c52771f5726` |
| `devmode-2.50.105-update.zip` | **429,188 字节**（6 件），SHA256 `e2da26aa26a5e7561358dc165b54c6a9b63d35173be21b656b965053fb45dec0` |
| 部署 | `Deployed: devmode v2.50.105 -> D:////steam////...////Mods////devmode`（旧 dll 备份 `devmode.dll.bak_20261107_141743`） |''',
    'artifact table')
sub('| 字体预热 | `UmmFontPrewarmChars.cs` **931 字**（新增「运镜已还原 / 未找到原文」等结论行文案，已重跑 `tools/_gen_umm_prewarm_chars.py`；930 → 931） |',
    '| 字体预热 | `UmmFontPrewarmChars.cs` **931 字**（本版新增的「· 读到 13 项配置」等面板文案用字已在字符集内，**未改预热表**） |',
    'prewarm row')
sub('| `_verify25104.py` | 本版：',
    '| `_verify25105.py` | **本版**：`CameraFields` 13 项与非白名单追加 / `RawField` 三类 token / '
    '`NormalizeField` 倍率归一与 6 位小数 / **判据顺序断言：条数 → Player → `&& fieldEqual`** / '
    '`RestoreCore` 外层包装与 4 个快照属性 / 所有分支都出 `FieldNote` / 报告 `[运镜字段]` 节且 '
    '`Compare` 仍 10 参、面板仍 6 行 / 日志顺序 / **D 段真实谱面四组复刻（旧判据漏判、新判据抓到）** / '
    '文档与版本 / zip 六件与三处哈希一致 | **100/100 PASS** |\n| `_verify25104.py` | 上一版：',
    'verify table head')

# ⑧ 第 5 节整段替换
s5 = t.index('## 5. 你需要做的')
e5 = t.index('## 6. 完整历史去哪看', s5)
new5 = '''## 5. 你需要做的

1. **重启游戏**（dll 只在启动时读入；本次部署已备份旧 dll 为 `devmode.dll.bak_20261107_141743`）。
2. **重新提取一次 CI-X**，或直接点「修复旧副本（先备份）」修 11:33 那份。
   如果上一版已经把它修好了，本版会走「已是原文」分支 —— 但这次会**真的逐字段核一遍 13 项**，
   一致才跳过；日志里仍会看到字段清单。
3. **看两行日志**（第二行是本版新增）：

   ```
   [devmode] 官谱提取：运镜还原：MoveCamera 365 → 397 条（相对球 74 → 111 条），按原文恢复 relativeTo / position / zoom…
   [devmode] 官谱提取：移动视角配置：读到 13 项（floor、eventType、duration、angleOffset、ease、dontDisable、minVfxOnly、eventTag、zoom、position、relativeTo、rotation、active）；逐字段命中 …
   ```

4. **体检报告全文**多出 `[运镜字段]` 一节（13 项 + 「原文 / Encode」逐字段命中数 + 逐条比对结论）；
   面板结论行多一句「· 读到 13 项配置」，**面板仍固定 6 行**。
5. **如果视角还偏而日志写「已是原文口径」**：把报告全文或诊断包发我 —— 新判据会列出
   具体哪些字段不一致（`zoom 差 N 条` / `position 差 N 条` …），能直接定位是哪种展平。
6. **没找到同歌名原文的谱面仍原样放行**（fail open），这时请发诊断包，我再加一条定位路径。
7. **帧率那边的待回传项仍在**：重启后大厅帧率是否上升（LevelLibrary 玩家框对照实验）、
   以及进一首谱后面板「分段：脚本 / 收尾 / 等待」那一行。
8. **旧账（本版未动）**：`SceneFloorEventExporter` 的 `moveTrackCovered` / `CollectMoveTrackWaves`
   缺回归表；网页端残留 Release 清理。

---

'''
t = t[:s5] + new5 + t[e5:]

# ⑨ 第 6 / 7 节
sub('**136 条**', '**137 条**', 'readme count')
sub('**当前 v2.50.104（第三位 104）不在节奏节点**',
    '**当前 v2.50.105（第三位 105）不在节奏节点**', 'rhythm current')

tmp = OUTPUT + '.tmp'
open(tmp, 'w', encoding='utf-8', newline='').write(t)
os.replace(tmp, OUTPUT)
print('wrote', OUTPUT, 'bytes', len(t.encode('utf-8')), 'lines', t.count('\n'))
