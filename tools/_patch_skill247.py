# -*- coding: utf-8 -*-
"""给 adofai-devmode-dev 技能补 v2.47.0 学到的知识（一次做完，避免同文件多次 Edit 丢编辑）。"""
import os
import traceback

P = r'C:\Users\miden\.workbuddy\skills\adofai-devmode-dev\SKILL.md'
STATUS = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_skillpatch_status.txt'
NL = '\n'

REPL = []

# (a) 环境坑：重定向编码 + Set-Content 不建目录
REPL.append((
    "- PowerShell 工具**经常丢 stdout**（`Write-Output` / `Write-Host` 的结果拿不到）→ 把结果 `Out-File $env:TEMP\\xxx.txt -Encoding utf8`，再用 Read 读。",
    "- PowerShell 工具**经常丢 stdout**（`Write-Output` / `Write-Host` 的结果拿不到）→ 把结果 `Out-File $env:TEMP\\xxx.txt -Encoding utf8`，再用 Read 读。\n"
    "  - **别用裸 `*>` / `*>&1 | Out-File` 不带 `-Encoding`**：默认写出 **UTF-16LE**，Read 工具会判成 \"Cannot display content of binary file\" 直接读不出来。\n"
    "    要么显式 `-Encoding UTF8`（配 `Out-String -Width 200` 防折行），要么干脆让 **Python 自己把结果写进 utf-8 文件**（最省事，`open(p,'w',encoding='utf-8')`）。\n"
    "  - **`Set-Content` 的父目录不存在时整条命令 exit 1 且无任何输出**（不是脚本报错）→ 症状是「日志文件根本没生成」。先确认目录在，再写日志。",
))

# (b) 二进制串编码：把「反射用的名字字面量」也点明
REPL.append((
    "- 读 dll / 二进制里的**中文字符串**要用 **UTF-16LE 字节模式**搜索（元数据 #US 堆）。把整个文件 `[Text.Encoding]::Unicode.GetString($bytes)` 再 `IndexOf` 会因字符串的字节偏移可能是奇数而奇偶错位、漏命中（会误报 -1）；用字节子序列查找才可靠。类名/字段名在 #Strings 堆是 UTF-8，用 UTF-8 字节模式搜。",
    "- 读 dll / 二进制里的**中文字符串**要用 **UTF-16LE 字节模式**搜索（元数据 #US 堆）。把整个文件 `[Text.Encoding]::Unicode.GetString($bytes)` 再 `IndexOf` 会因字符串的字节偏移可能是奇数而奇偶错位、漏命中（会误报 -1）；用字节子序列查找才可靠。类名/字段名在 #Strings 堆是 UTF-8，用 UTF-8 字节模式搜。\n"
    "  - **反射用的「名字字面量」也是 UTF-16（#US 堆），不是 UTF-8**：`GetMethod(\"UpdateFollowCam\")` / `GetField(\"followMode\")` / `GetField(\"camobj\")`\n"
    "    里的那串名字是**用户字符串**，按 UTF-8 去 dll 里找会**全部 missing**（v2.47.0 的复核脚本就这么误报过 3 条）。判据：**代码里带引号的字符串 → UTF-16LE；纯标识符（类型/方法/字段声明）→ UTF-8**。",
))

# (c) 新知识：运行时相机兜底
NEW_SECTION = r'''
## 运行时镜头兜底：球跑出画面就把镜头拉回球（v2.47.0）

用户需求：「这个运镜做检测，如果视角里没有玩家就跟随」→ 澄清后选 **「一直跟球 ＋ 出画面兜底」**（保留现有跟球运镜，只在球离开画面时拉回；改动最小、观感不变）。

**先做的一步判断（决定了兜底放哪儿）**：`tools/_cam_classify.py` 分类 `Worlds\` 里成品的运镜来源 → **作者运镜 300+ 处，我生成的跟球运镜只有 0~3 处**。
⇒ 「球跑出画面」只发生在作者运镜上（大跳段 / 带旋转镜头 / 两事件隔十几格），**生成期规则（只覆盖我生成的运镜）救不了 → 运行时兜底是主力**。做这类需求先量清「问题由谁的产物造成」，再决定补在哪一层。

### 实现（`src/CameraKeepInView.cs` + `src/Patches.cs` 的 `CameraKeepInViewPatch`）

- **挂点：`scrCamera.Update` 的 Postfix**（每帧在游戏算完镜头之后检测）。用 `Prepare()` 判 `AccessTools.TypeByName("scrCamera") != null`，**不满足就整个补丁不挂** —— 一个找不到目标的补丁会把模组加载搞崩。
- **可视范围要取「真正在渲染的相机」`scrCamera.camobj`**（不是 `scrCamera` 自己）：`camobj.orthographicSize` = 半高（**单位就是世界格**，`= 5 × zoom/100`）、半宽 = 半高 × `Screen.width/Screen.height`。
- 镜头带 roll（运镜的 `rotation`）时**必须先把「球相对镜头」的偏移转到镜头坐标系再比**：`angle = -view.eulerAngles.z` 后做二维旋转（等价于投影到镜头 right/up 基向量）。不转会在斜镜头下误判。
- 找球：优先 `scrCamera.furthestPlanet`（游戏自己维护的「最靠前的那颗球」），取不到退回 `scrController.chosenPlanet`（都是 `scrPlanet` → `Component.transform`）。
- **拉回 = 借游戏自己的跟球逻辑，顺序不能反**：
  ```csharp
  followModeField.SetValue(camera, true);      // 必须先开
  updateFollowCamMethod.Invoke(camera, new object[] { true });
  ```
  `scrCamera.UpdateFollowCam(bool)` **第一句就是 `if (!followMode) return;`**，先调它等于什么都不做。
  因为是游戏自己的补间 → **平滑拉回不是瞬移**；而且**下一个 `MoveCamera` 事件照常接管**（Global/Tile 那几种会自己 `SetToFreeMode`），**不会永久改掉作者运镜**。
- 防误动作三条（否则会在编辑器里抢镜头、或让镜头来回抽）：
  1. **球静止时不动作**（位移 < 阈值持续 ~0.5s → 判定暂停 / 编辑器里静看谱面）；
  2. 连续出画面 **> `CameraKeepInViewGraceSeconds`(0.3s)** 才动手；
  3. 两次拉回至少隔 **`CameraKeepInViewCooldownSeconds`(0.6s)**。
- 面板给实时计数 `CameraKeepInView.Pulls`（重开关卡归零）—— 用户能直接看出这张谱到底触发过没有，比让人猜有用得多。
- `Tick()` 里换镜头对象（`scrCamera.instance` 变化 = 打开新关卡/重开）时把计时与计数一起归零。

### 生成期那条规则（`CameraFollowGenerator.Options.KeepInView` / `BaseOrthoSize`）

- 补插跟随事件时，若 `tilesBetween >= 可视半高 × KeepInView`（默认 `5 × zoom/100 × 0.8`）就**不管时间间隔到没到，提前补一个跟随事件**。
- 依据：**相邻格间距恒为 1 格**（实测绘得），所以「跨了几格」= 镜头最多可能落后球几格；逼近可视半高时球就会出画面。
- 结果消息里写明「两事件最多跨 N 格（镜头最多落后球 N 格，上限 = 可视半高 × 0.8），为此提前补插 M 处」，`KeepInView <= 0` 关闭。

### 新设置项（`Settings.cs`）
`CameraFollowKeepInView` 0.8｜`CameraFollowBaseOrthoSize` 5｜`EnableCameraKeepInView` true｜`CameraKeepInViewMargin` 0.9（判定余量，钳在 [0.2, 1]）｜`CameraKeepInViewGraceSeconds` 0.3｜`CameraKeepInViewCooldownSeconds` 0.6。

'''

REPL.append((
    "## ADOFAI 镜头 zoom 的语义（硬件级事实，别猜）",
    NEW_SECTION.lstrip('\n') + "## ADOFAI 镜头 zoom 的语义（硬件级事实，别猜）",
))

# (d) 对拍套路：镜像 C# 逻辑时入参要看清全路径 / 裸名
REPL.append((
    "7. 样例：`.workbuddy\\qclaw_refs\\verify_full.py`（球数互转，20/20 通过）",
    "7. 样例：`.workbuddy\\qclaw_refs\\verify_full.py`（球数互转，20/20 通过）\n"
    "8. **镜像「目录扫描」这类逻辑时，先确认 C# 那侧拿到的是全路径还是裸名**：C# 用 `Directory.GetDirectories(root)` 返回**全路径**，\n"
    "   而 Python `os.listdir(root)` 返回**裸目录名** —— 直接把它喂给镜像函数会让 `isdir/isfile` 全为 False，\n"
    "   **复核脚本自己误报「0 个可加载关卡夹」，看起来像产品 bug**（v2.47.0 真踩过）。镜像前先把入参打印出来对一眼。",
))

try:
    text = open(P, 'rb').read().decode('utf-8')
    done = []
    for old, new in REPL:
        if new.split('\n')[0] in text and old not in text:
            done.append('skip(already): ' + old[:40])
            continue
        n = text.count(old)
        if n != 1:
            raise RuntimeError('锚点出现 %d 次: %r' % (n, old[:60]))
        text = text.replace(old, new)
        done.append('ok: ' + old[:40].replace('\n', ' '))
    open(P, 'wb').write(text.encode('utf-8'))
    msg = 'PATCHED %d bytes\n' % os.path.getsize(P) + '\n'.join(done)
except Exception:
    msg = 'ERROR\n' + traceback.format_exc()

open(STATUS, 'w', encoding='utf-8').write(msg)
print(msg)
