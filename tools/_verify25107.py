#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.50.107 校验：BUG-001「关卡编辑器不死模式被每帧覆写」修复。

跑法：python tools/_verify25107.py
B 段是纯 Python 复刻 RuntimeStateController 的 noFail 链路（旧 / 新对照），不依赖游戏进程；
E 段校验构建产物，需在 build.ps1 之后跑。
"""
import ast
import hashlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
DIST = os.path.join(ROOT, 'dist')
GAME = r'D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode'

PASS = 0
FAIL = []


def check(name, cond, detail=''):
    global PASS
    if cond:
        PASS += 1
        print('  PASS  ' + name)
    else:
        FAIL.append(name + (('  <' + detail + '>') if detail else ''))
        print('  FAIL  ' + name + (('  <' + detail + '>') if detail else ''))


def read(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as handle:
        return handle.read()


def read_bytes(path):
    with open(path, 'rb') as handle:
        return handle.read()


def sha(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def src(name):
    return read(os.path.join(SRC, name))


rsc = src('RuntimeStateController.cs')
main = src('Main.cs')
bindings = src('GameBindings.cs')
settings = src('Settings.cs')
kiv = src('CameraKeepInView.cs')
restorer = src('OfficialCameraRestorer.cs')
audit = src('ExtractionAudit.cs')
readme = read(os.path.join(ROOT, 'README.md'))
notes = read(os.path.join(ROOT, 'docs', '更新说明.md'))
info = read(os.path.join(ROOT, 'Info.json'))
bug = read(os.path.join(ROOT, 'docs', 'BUG-001-关卡编辑器不死模式失效.md'))

print('=== A. 源码：ExternalFlag 双记录与按需写入 ===')
check('引入 System.Collections.Generic（日志去重表）',
      'using System.Collections.Generic;' in rsc)
check('新增 ExternalFlag 嵌套类', 'private sealed class ExternalFlag' in rsc)
check('ExternalFlag 有 Original（外部意图基准）', 'internal bool Original;' in rsc)
check('ExternalFlag 有 LastWritten（模组上次写入值）', 'internal bool LastWritten;' in rsc)
check('Capture 同时初始化两个值',
      'Original = current;' in rsc and 'LastWritten = current;' in rsc)
check('AdoptIfExternal 存在', 'internal bool AdoptIfExternal(bool current)' in rsc)
check('AdoptIfExternal 先比对 LastWritten（防自我吸收）',
      'if (current == LastWritten)' in rsc)
check('AdoptIfExternal 采纳外部值为新基准', 'Original = current;' in rsc)
check('Desired = 模组开关 || 外部基准', 'return modEnable || Original;' in rsc)
check('MarkWritten 只更新 LastWritten', 'internal void MarkWritten(bool value)' in rsc)
check('三个字段各有一个 ExternalFlag 实例',
      all(x in rsc for x in ['noFailFlag = new ExternalFlag()',
                             'allowDevFlag = new ExternalFlag()',
                             'allowDebugFlag = new ExternalFlag()']))

check('旧的一次性快照字段已删除（否定断言）',
      'private bool originalNoFail;' not in rsc
      and 'private bool originalAllowDevCached;' not in rsc
      and 'private bool originalAllowDebug;' not in rsc)
check('旧的「每帧无条件写」已删除（否定断言）',
      'GameBindings.SetNoFail(controller, settings.EnableImmortal || originalNoFail);' not in rsc
      and 'GameBindings.SetAllowDevCached(controller, settings.EnableIsDev || originalAllowDevCached);' not in rsc)
check('接管时改为 Capture 三个字段',
      all(x in rsc for x in ['noFailFlag.Capture(GameBindings.GetNoFail(controller));',
                             'allowDevFlag.Capture(GameBindings.GetAllowDevCached(controller));',
                             'allowDebugFlag.Capture(GameBindings.GetAllowDebug(controller));']))
check('三条链路统一走 ApplyFlag', rsc.count('ApplyFlag(') >= 4,
      'ApplyFlag( 出现次数 %d' % rsc.count('ApplyFlag('))
for name in ['noFail', '_allowDevCached', '_allowDebug']:
    check('ApplyFlag 覆盖 ' + name, '"' + name + '"' in rsc)

# 判据顺序：先读 → 再采纳 → 再算 desired → 再按需写 → 最后 MarkWritten
i_read = rsc.index('bool current = read(controller);')
i_adopt = rsc.index('bool baselineChanged = flag.AdoptIfExternal(current);', i_read)
i_desired = rsc.index('bool desired = flag.Desired(modEnable);', i_adopt)
i_wrote = rsc.index('bool wrote = current != desired;', i_desired)
i_mark = rsc.index('flag.MarkWritten(desired);', i_wrote)
check('⚠ 判据顺序：读 → 采纳 → desired → 判定写入 → 更新 LastWritten',
      i_read < i_adopt < i_desired < i_wrote < i_mark)
check('只在 current != desired 时写', 'if (wrote)' in rsc and 'write(controller, desired);' in rsc)
check('注释写明「先比对再写再更新」的顺序约束',
      '必须先用「上一帧的 LastWritten」比对，再写、再更新 LastWritten' in rsc)
check('注释写明「不能每帧读当前值当基准」的理由',
      '模组开关会再也关不掉' in rsc)

check('RestoreController 用最新外部基准 noFail',
      'GameBindings.SetNoFail(controller, noFailFlag.Original);' in rsc)
check('RestoreController 用最新外部基准 _allowDevCached',
      'GameBindings.SetAllowDevCached(controller, allowDevFlag.Original);' in rsc)
check('RestoreController 用最新外部基准 _allowDebug',
      'GameBindings.SetAllowDebug(controller, allowDebugFlag.Original);' in rsc)
check('RestoreController 注释说明不抹回旧快照', '不该在场景切换时被抹回旧值' in rsc)

check('日志去重表存在', 'private readonly Dictionary<string, string> lastFlagLogs' in rsc)
check('日志去重走 TryGetValue', 'lastFlagLogs.TryGetValue(name, out previous)' in rsc)
check('接管时打一行快照日志', '内存开关：接管 controller，基准 noFail=' in rsc)
check('诊断行含基准 / 当前 / 写入 / 基准变化 / 模组开关',
      all(x in rsc for x in ['"：基准="', '" 当前="', '" 写入="',
                             '" 基准变化="', '" 模组开关="']))
check('诊断行区分「实写」与「无需写」',
      '(wrote ? "（实写）" : "（无需写）")' in rsc)
check('日志只在状态变化时打（!changed && !wrote 提前返回）',
      'if (!baselineChanged && !wrote)' in rsc)
check('诊断走 Main.LogDev（会进 Player.log）', 'Main.LogDev(line);' in rsc)

print('=== A2. 未改动的边界 ===')
check('Main.cs 仍每帧调 runtimeState.Update', 'runtimeState.Update(Settings);' in main)
check('GameBindings 仍绑定 scrController.noFail 字段',
      'controllerNoFail = RequireField(controllerType, "noFail");' in bindings)
check('GameBindings.GetNoFail / SetNoFail 签名未变',
      'internal static bool GetNoFail(object controller)' in bindings
      and 'internal static void SetNoFail(object controller, bool value)' in bindings)
check('Settings.cs 未新增设置项（否定断言）',
      all(x not in settings for x in ['ExternalFlag', 'lastFlagLogs', 'AdoptIfExternal']))
check('面板控件数相关代码未动（体检 6 行）', 'internal const int LineCount = 6;' in audit)
check('面板结构采样代码仍在', 'structAuditLines.Length' in main)
check('v2.50.105 的 13 字段常量仍在',
      'internal static readonly string[] CameraFields' in restorer)
check('v2.50.105 的全字段幂等判据仍在', '&& fieldEqual)' in restorer)
check('v2.50.106 的演出谱最小容忍仍在',
      'private const float AuthorialMinGraceSeconds = 1.0f;' in kiv)
check('v2.50.106 的整谱短路仍被删除（否定断言）',
      '// 作者运镜在管这张谱 → 整段接管，球出画也不拉回（那是作者的演出）。' not in kiv)

prewarm_line = next((l for l in src('UmmFontPrewarmChars.cs').splitlines()
                     if l.strip().startswith('"') and len(l) > 200), '')
prewarm_chars = ast.literal_eval(prewarm_line.strip().rstrip(';')) if prewarm_line else ''
check('字体预热仍 931 字（日志文案不进面板）', len(prewarm_chars) == 931,
      str(len(prewarm_chars)))

user_xml = os.path.join(GAME, 'Settings.xml')
if os.path.isfile(user_xml):
    ux = read(user_xml)
    check('用户 Settings.xml 的 EnableImmortal 未被覆盖', '<EnableImmortal>false</EnableImmortal>' in ux)
    check('用户手改的 CameraAuditFixFarCamera=true 未被覆盖',
          '<CameraAuditFixFarCamera>true</CameraAuditFixFarCamera>' in ux)

print('=== B. 判据矩阵：旧逻辑 vs 新逻辑（离线复刻） ===')


class Old(object):
    """v2.50.106：一次性快照 + 每帧无条件写。"""
    def __init__(self, initial):
        self.original = initial

    def frame(self, current, enable):
        return enable or self.original


class New(object):
    """v2.50.107：ExternalFlag（先比对 LastWritten → 采纳 → 按需写 → 更新）。"""
    def __init__(self, initial):
        self.original = initial
        self.last = initial
        self.logs = {}
        self.log_count = 0
        self.writes = 0

    def frame(self, current, enable):
        baseline_changed = False
        if current != self.last:
            baseline_changed = current != self.original
            self.original = current
        desired = enable or self.original
        wrote = current != desired
        if wrote:
            self.writes += 1
        self.last = desired
        if baseline_changed or wrote:
            line = (self.original, current, desired, baseline_changed, enable)
            if self.logs.get('noFail') != line:
                self.logs['noFail'] = line
                self.log_count += 1
        return desired


class World(object):
    """串联每帧字段值：tick 的 current 来自上一帧写入结果，external() 模拟帧间外部改动。"""
    def __init__(self, initial, impl):
        self.value = initial
        self.state = impl(initial)

    def external(self, value):
        self.value = value

    def tick(self, enable, frames=1, external_each=None):
        for _ in range(frames):
            if external_each is not None:
                self.value = external_each
            self.value = self.state.frame(self.value, enable)
        return self.value


def pair(initial=False):
    return World(initial, Old), World(initial, New)


# ① 用户实报时序
o, n = pair()
o.external(True); n.external(True)
vo, vn = o.tick(False, 6), n.tick(False, 6)
check('BUG-001 时序：旧逻辑写回 false', vo is False, str(vo))
check('BUG-001 时序：新逻辑保留 true', vn is True, str(vn))
check('BUG-001 时序：旧=漏拍判失败 / 新=不死生效', vo is False and vn is True)

# ② 稳定帧零写入
o, n = pair()
o.tick(False, 10); n.tick(False, 10)
check('模组开关关且外部没动：新逻辑零写入', n.state.writes == 0,
      'writes=%d' % n.state.writes)
check('模组开关关且外部没动：字段仍是 false', n.value is False)

# ③ 模组开关开
o, n = pair()
vo, vn = o.tick(True, 5), n.tick(True, 5)
check('模组开关开：旧逻辑 = true', vo is True)
check('模组开关开：新逻辑 = true（行为不变）', vn is True)

# ④ 模组开关开 → 关（关键回归：不能被自己写的值粘住）
o, n = pair()
o.tick(True, 5); n.tick(True, 5)
vo, vn = o.tick(False, 3), n.tick(False, 3)
check('模组开关开→关：旧逻辑拉回 false', vo is False)
check('模组开关开→关：新逻辑也拉回 false（幂等未破）', vn is False, str(vn))
check('模组开关开→关：基准未被自己的 true 污染', n.state.original is False)

# ⑤ 编辑器按钮开 → 再关
n = World(False, New)
n.external(True); opened = n.tick(False, 3)
n.external(False); closed = n.tick(False, 3)
check('编辑器按钮开：new = true', opened is True)
check('编辑器按钮再关：new = false（跟随外部）', closed is False)
o = World(False, Old)
o.external(True); o.tick(False, 3)
o.external(False)
check('编辑器按钮开→再关：旧逻辑恒 false（对比）', o.tick(False, 3) is False)

# ⑥ 模组开关开时外部试图关掉
n = World(False, New)
n.tick(True, 3)
n.external(False)
forced = n.tick(True, 3)
after = n.tick(False, 3)
check('模组开时外部关不掉（强制 true）', forced is True, str(forced))
check('关掉模组开关后回到外部最后意图 false', after is False, str(after))

# ⑦ 抖动不刷屏
n = World(False, New)
n.tick(True, 50, external_each=False)
check('游戏每帧回写 50 帧：日志去重后只 1 行', n.state.log_count == 1,
      'lines=%d' % n.state.log_count)
check('抖动期间字段仍保持 true', n.value is True)

# ⑧ 场景切换还原用最新基准
n = World(False, New)
n.external(True); n.tick(False, 2)
check('RestoreController 目标 = 最新外部基准 true', n.state.original is True)
o = World(False, Old)
o.external(True); o.tick(False, 2)
check('旧逻辑 RestoreController 目标仍是旧快照 false（对比）', o.state.original is False)

# ⑨ 游戏自带 noFail=true、无外部改动
o, n = pair(True)
vo, vn = o.tick(False, 5), n.tick(False, 5)
check('游戏自带 true：旧逻辑不动', vo is True)
check('游戏自带 true：新逻辑不动且零写入', vn is True and n.state.writes == 0)

# ⑩ 外部改动被采纳后不再重复报
n = World(False, New)
n.external(True); n.tick(False, 1)
before = n.state.log_count
n.tick(False, 20)
check('采纳一次后连续 20 帧不再写、不再打日志',
      n.state.writes == 0 and n.state.log_count == before,
      'writes=%d lines=%d' % (n.state.writes, n.state.log_count))

print('=== C. BUG-001 报告结案 ===')
check('BUG-001 状态标为已修复', '**状态**：**已修复** —— v2.50.107' in bug)
check('BUG-001 不再写「待修（本轮只提交报告」',
      '待修（本轮只提交报告' not in bug)
check('BUG-001 第 5 节标注方案 A 已实施', '## 5. 修法（**v2.50.107 已实施：方案 A**' in bug)
check('BUG-001 第 9 节存在', '## 9. 修复记录（v2.50.107' in bug)
check('BUG-001 写明 Play() 不重建 controller', '已由源码取证排除' in bug)
check('BUG-001 写明 10 组判据矩阵', '10 组全 PASS' in bug)
check('BUG-001 写明实机验证口径', '内存开关 noFail：基准=True' in bug)
check('BUG-001 保留原始证据清单（第 8 节）', '## 8. 证据清单' in bug)

print('=== D. 文档与版本 ===')
check('Info.json 版本 2.50.107', '"Version": "2.50.107"' in info)
check('README 第 139 条', '139. **' in readme and 'v2.50.107' in readme)
check('README 写明一次性快照 + 每帧无条件写的危害',
      '「一次性快照 + 每帧无条件写」= 把游戏状态托管过来' in readme)
check('更新说明头 v2.50.107',
      notes.splitlines()[0].startswith('# devmode 更新说明（最新 v2.50.107）'))
check('更新说明新增 v2.50.107 小节', '## v2.50.107 修复：' in notes)
check('更新说明写明 BUG-001 与提交号', 'BUG-001' in notes and 'fcd1553' in notes)
check('更新说明写明 Play() 不重建 controller',
      'scnEditor.Play()' in notes and '45004' in notes and '不重建 controller' in notes)
check('更新说明写明判据矩阵 10 组', '10 组全 PASS' in notes)
check('更新说明写明不新增设置项', '**不新增设置项**' in notes)
check('docs 与 dist 更新说明字节一致',
      read_bytes(os.path.join(ROOT, 'docs', '更新说明.md'))
      == read_bytes(os.path.join(DIST, 'devmode', '更新说明.md')))
check('dist Info.json 同步 2.50.107',
      '"Version": "2.50.107"' in read(os.path.join(DIST, 'devmode', 'Info.json')))

print('=== E. 构建产物 ===')
dll = os.path.join(DIST, 'devmode', 'devmode.dll')
zip_path = os.path.join(DIST, 'devmode-2.50.107-update.zip')
six = ['devmode.dll', 'Info.json', 'README.md', '更新说明.md', 'LICENSE', 'NOTICE']
check('dll 存在且非占位', os.path.isfile(dll) and os.path.getsize(dll) > 400000,
      str(os.path.getsize(dll)) if os.path.isfile(dll) else 'missing')
check('zip 名带新版本', os.path.isfile(zip_path), zip_path)
if os.path.isfile(zip_path):
    with zipfile.ZipFile(zip_path) as handle:
        names = handle.namelist()
        zhashes = {n: hashlib.sha256(handle.read(n)).hexdigest() for n in names}
    check('zip 正好六件', len(names) == 6 and set(names) == set(six), str(names))
    check('打包目录没有 .bak（否定）',
          not any(n.endswith('.bak') or '.bak_' in n for n in names))
    for name in six:
        local = os.path.join(DIST, 'devmode', name)
        deployed = os.path.join(GAME, name)
        check('zip 内一致 ' + name, zhashes.get(name) == sha(local))
        check('部署一致 ' + name,
              os.path.isfile(deployed) and read_bytes(deployed) == read_bytes(local))
    print('  dll SHA256  ' + sha(dll))
    print('  zip SHA256  ' + sha(zip_path))
    print('  dll / zip bytes  %d / %d' % (os.path.getsize(dll), os.path.getsize(zip_path)))

print()
print('=' * 56)
print('通过 %d 项，失败 %d 项' % (PASS, len(FAIL)))
if FAIL:
    for item in FAIL:
        print('  ! ' + item)
    sys.exit(1)
print('全部通过')
