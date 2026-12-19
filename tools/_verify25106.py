#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.50.106 校验：撤掉「整张谱不兜底」，改成逐帧让位。

跑法：python tools/_verify25106.py
B 段是纯 Python 复刻 CameraKeepInView.Tick() 的判据链（旧 / 新对照），不依赖游戏进程；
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


kiv = src('CameraKeepInView.cs')
restorer = src('OfficialCameraRestorer.cs')
audit = src('ExtractionAudit.cs')
settings = src('Settings.cs')
main = src('Main.cs')
prewarm = src('UmmFontPrewarmChars.cs')
readme = read(os.path.join(ROOT, 'README.md'))
notes = read(os.path.join(ROOT, 'docs', '更新说明.md'))
info = read(os.path.join(ROOT, 'Info.json'))
gitignore = read(os.path.join(ROOT, '.gitignore'))

print('=== A. 整谱短路已删、逐帧判据接管 ===')
check('文件头写明 v2.50.106 背景与录屏名',
      'v2.50.106' in kiv and 'QQ20261107-205733.mp4' in kiv)
check('文件头写明「直到出了雪花」口径', '直到出了雪花' in kiv)
check('新增 AuthorialMinGraceSeconds = 1.0f',
      'private const float AuthorialMinGraceSeconds = 1.0f;' in kiv)
check('字段注释降级为「不再当总开关」', '不再当总开关' in kiv)

old_short = 'if (authorCameraInCharge)\n            {\n                return;\n            }'
check('整谱短路已删除（否定断言）', old_short not in kiv)
check('不再打印「不回拉镜头」（否定断言）',
      '按「保留作者演出」不回拉镜头' not in kiv)
check('短路位置改成逐帧判据说明', '原为 `if (authorCameraInCharge) return;`（整谱永久让位），已删除' in kiv)
check('说明六道逐帧判据', '作者运镜补间中 / 搬格演出 / 球静止 / 球在画面内 /' in kiv)

check('新日志写明逐帧让位', '按逐帧判据让位' in kiv)
check('新日志写明不再一刀切', '不再整张谱一刀切' in kiv)
check('新日志引用常量而非写死数字',
      'AuthorialMinGraceSeconds.ToString("0.#")' in kiv)
check('拉回日志带演出谱标记',
      '演出谱，已按逐帧判据确认无人在管镜头' in kiv)

check('grace 分支按 authorCameraInCharge 抬档',
      'if (authorCameraInCharge)\n            {\n                grace = Mathf.Max(grace, AuthorialMinGraceSeconds);' in kiv)
check('用户 grace 更大时以用户为准（Mathf.Max 先算用户值）',
      'float grace = Mathf.Max(0.05f, settings.CameraKeepInViewGraceSeconds);' in kiv)
check('grace 分支在 outOfViewSeconds 累加之后',
      kiv.find('outOfViewSeconds += dt;') < kiv.find('grace = Mathf.Max(grace, AuthorialMinGraceSeconds);'))

print('=== A2. 六道逐帧判据与既有机能仍在 ===')
frames = [
    ('作者运镜补间中', 'CameraMotionGuard.IsAuthorDriving(camera, view, orthoSize, 0)'),
    ('搬格演出', 'OcclusionRelocator.IsBallOnRelocatedFloor(ball)'),
    ('球静止', 'ballStillSeconds > 0.5f'),
    ('球在画面内', 'if (IsInView(view, orthoSize, ballPosition, settings.CameraKeepInViewMargin))'),
    ('出屏未超 grace', 'if (outOfViewSeconds < grace || cooldownSeconds > 0f)'),
    ('冷却', 'cooldownSeconds = Mathf.Max(0.1f, settings.CameraKeepInViewCooldownSeconds);'),
]
for label, needle in frames:
    check('逐帧判据仍在 · ' + label, needle in kiv)
check('判据顺序：短路位置在六道判据之前',
      kiv.find('原为 `if (authorCameraInCharge) return;`') < kiv.find('CameraMotionGuard.IsAuthorDriving'))
check('RefreshAuthorCamera 仍用 IsAuthorCameraInCharge',
      'CameraAudit.IsAuthorCameraInCharge(GameBindings.GetLiveLevelData())' in kiv)
check('Reset 仍重置 authorCameraChecked', 'authorCameraChecked = false;' in kiv)
check('拉回仍走 followMode + UpdateFollowCam',
      'followModeField.SetValue(camera, true);' in kiv
      and 'updateFollowCamMethod.Invoke(camera, new object[] { true });' in kiv)
check('拉回仍保留 2.9.8 Refocus 兜底', 'refocusMethod.Invoke(camera, new object[] { ball });' in kiv)

print('=== A3. 上版成果与周边未被回潮 ===')
check('v2.50.105 的 13 字段常量仍在', 'internal static readonly string[] CameraFields' in restorer)
check('v2.50.105 的全字段幂等判据仍在', '&& fieldEqual)' in restorer)
check('v2.50.104 的 fail open 仍在', 'fail open' in restorer.lower() or '没有原文' in restorer)
check('提取体检面板仍固定 6 行', 'internal const int LineCount = 6;' in audit)
check('没有新增设置项（否定断言）', 'AuthorialMinGraceSeconds' not in settings)
check('Settings.xml 的 4 个兜底默认值未改',
      all(k in settings for k in ('EnableCameraKeepInView = true;',
                                  'CameraKeepInViewMargin = 0.9f;',
                                  'CameraKeepInViewGraceSeconds = 0.3f;',
                                  'CameraKeepInViewCooldownSeconds = 0.6f;')))
check('面板控件数相关代码未动', 'structAuditLines.Length' in main)
prewarm_line = next((l for l in prewarm.splitlines() if l.strip().startswith('"') and len(l) > 200), '')
prewarm_chars = ast.literal_eval(prewarm_line.strip().rstrip(';')) if prewarm_line else ''
check('字体预热仍 931 字（日志文案不进面板）', len(prewarm_chars) == 931, str(len(prewarm_chars)))

print('=== B. 判据矩阵复刻（旧逻辑 / 新逻辑 8 组） ===')
# 复刻 Tick() 的判据链：任一「让位」成立就清零计时且不拉回；
# 全部不成立且出屏时长 >= grace 且无冷却，才拉回。
def frame_chain(driving=False, relocating=False, ball_still=False,
                in_view=False, out_seconds=0.0, cooldown=0.0, grace=0.3):
    if driving or relocating or ball_still or in_view:
        return False
    if out_seconds < max(0.05, grace) or cooldown > 0.0:
        return False
    return True


def legacy(authorial, **kw):
    # v2.50.105：谱里有作者演出 ⇒ 整个 Tick 直接 return，所有时刻都不拉回
    if authorial:
        return False
    return frame_chain(**kw)


def current(authorial, **kw):
    # v2.50.106：逐帧判据照跑；演出谱只把最小容忍抬到 1.0s
    kw = dict(kw)
    if authorial:
        kw['grace'] = max(kw.get('grace', 0.3), 1.0)
    return frame_chain(**kw)


CASES = [
    ('演出谱 · 运镜补间中', dict(authorial=True, driving=True, out_seconds=3.0), False, False),
    ('演出谱 · 搬格演出', dict(authorial=True, relocating=True, out_seconds=3.0), False, False),
    ('演出谱 · 球静止（暂停/编辑器静看）', dict(authorial=True, ball_still=True, out_seconds=3.0), False, False),
    ('演出谱 · 球在画面内', dict(authorial=True, in_view=True, out_seconds=3.0), False, False),
    ('演出谱 · 刚出屏 0.4s（< 1s 容忍）', dict(authorial=True, out_seconds=0.4), False, False),
    ('演出谱 · 持续出屏 1.2s、镜头静止、无人在管', dict(authorial=True, out_seconds=1.2), False, True),
    ('非演出谱 · 持续出屏 0.4s', dict(authorial=False, out_seconds=0.4), True, True),
    ('演出谱 · 用户 grace=2.0s、出屏 1.2s', dict(authorial=True, out_seconds=1.2, grace=2.0), False, False),
]
for label, kw, want_old, want_new in CASES:
    got_old, got_new = legacy(**kw), current(**kw)
    check(label + ' · 旧逻辑 = ' + ('拉回' if want_old else '不拉回'), got_old == want_old, str(got_old))
    check(label + ' · 新逻辑 = ' + ('拉回' if want_new else '不拉回'), got_new == want_new, str(got_new))

check('关键洞：旧逻辑漏判、新逻辑抓到',
      legacy(authorial=True, out_seconds=1.2) is False
      and current(authorial=True, out_seconds=1.2) is True)
check('演出段照样让位（4 组逐帧判据全部不拉回）',
      all(current(**c[1]) is False for c in CASES[:5]))
check('非演出谱行为不变', legacy(authorial=False, out_seconds=0.4) == current(authorial=False, out_seconds=0.4))
check('补充：冷却中不拉回', current(authorial=True, out_seconds=3.0, cooldown=0.5) is False)
check('补充：运镜补间重新开始就立刻让位', current(authorial=True, out_seconds=3.0, driving=True) is False)
check('补充：用户 grace=0.05 也不会被演出谱压到 0.3 以下',
      current(authorial=True, out_seconds=1.1, grace=0.05) is True)

print('=== D. 文档与版本 ===')
check('Info.json 版本 2.50.106', '"Version": "2.50.106"' in info)
check('README 第 138 条', '138. **' in readme and 'v2.50.106' in readme)
check('README 写明存在性判据 ≠ 当前状态判据', '别把「存在性判据」当「当前状态判据」用' in readme)
check('README 写明 8 组矩阵', '8 组判据矩阵' in readme)
check('更新说明头 v2.50.106',
      notes.splitlines()[0].startswith('# devmode 更新说明（最新 v2.50.106）'))
check('更新说明新增 v2.50.106 小节', '## v2.50.106 修复：' in notes)
check('更新说明写明 3272 → 3270 对拍', '3272 → 3270' in notes)
check('更新说明写明判据矩阵表', '演出谱 · 球持续出屏 1.2s' in notes)
check('.gitignore 忽略所有编号抽帧目录', '_vid_frames*/' in gitignore)
check('docs 与 dist 更新说明字节一致',
      read_bytes(os.path.join(ROOT, 'docs', '更新说明.md'))
      == read_bytes(os.path.join(DIST, 'devmode', '更新说明.md')))
check('dist Info.json 同步 2.50.106',
      '"Version": "2.50.106"' in read(os.path.join(DIST, 'devmode', 'Info.json')))

print('=== E. 构建产物 ===')
dll = os.path.join(DIST, 'devmode', 'devmode.dll')
zip_path = os.path.join(DIST, 'devmode-2.50.106-update.zip')
six = ['devmode.dll', 'Info.json', 'README.md', '更新说明.md', 'LICENSE', 'NOTICE']
check('dll 存在且非占位', os.path.isfile(dll) and os.path.getsize(dll) > 400000,
      str(os.path.getsize(dll)) if os.path.isfile(dll) else 'missing')
check('zip 名带新版本', os.path.isfile(zip_path), zip_path)
if os.path.isfile(zip_path):
    with zipfile.ZipFile(zip_path) as handle:
        names = handle.namelist()
        zhashes = {n: hashlib.sha256(handle.read(n)).hexdigest() for n in names}
    check('zip 正好六件', len(names) == 6 and set(names) == set(six), str(names))
    check('打包目录没有 .bak（否定）', not any(n.endswith('.bak') or '.bak_' in n for n in names))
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
