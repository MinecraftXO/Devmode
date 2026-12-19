#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.50.102 校验：官谱提取「速度被乘两遍 / 装饰叠一层编辑器 UI」两处修复。

跑法：python tools/_verify25102.py
"""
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


print('== 1. 速度：谱面自带 SetSpeed 就不再扫描 ==')
service = read(os.path.join(SRC, 'OfficialEditorService.cs'))
check('OfficialEditorService 有 hasNativeSpeed 判据', 'bool hasNativeSpeed = json != null && json.Contains("\\"SetSpeed\\"")' in service)
check('OfficialEditorService 有 hasNativeDecorations 判据',
      'LevelJsonArrayAppender.HasEntries(json, "decorations")' in service)
i_branch = service.find('if (hasNativeSpeed)')
i_scan = service.find('SceneFloorEventExporter.AddLoadedFloorEvents')
check('速度判据在扫描调用之前（顺序）', 0 <= i_branch < i_scan, 'branch=%d scan=%d' % (i_branch, i_scan))
check('扫描调用只剩 1 处（不在判据外再调一遍）', service.count('AddLoadedFloorEvents(') == 1,
      'count=%d' % service.count('AddLoadedFloorEvents('))
check('跳过时写日志「谱面自带 SetSpeed 事件，跳过扫描」', '谱面自带 SetSpeed 事件，跳过扫描' in service)

print('== 2. 装饰：谱面自带 decorations 就不再补照片装饰 ==')
i_deco_branch = service.find('if (hasNativeDecorations)')
i_deco_call = service.find('EditorDecorationWriter.AddExportedImages')
check('装饰判据在追加调用之前（顺序）', 0 <= i_deco_branch < i_deco_call,
      'branch=%d call=%d' % (i_deco_branch, i_deco_call))
check('AddExportedImages 调用只剩 1 处', service.count('AddExportedImages(') == 1,
      'count=%d' % service.count('AddExportedImages('))
check('跳过时写日志（自带 decorations）', '谱面自带 decorations，跳过追加' in service)

print('== 3. 场景扫描黑名单：编辑器专属精灵 ==')
resource = read(os.path.join(SRC, 'SceneResourceExporter.cs'))
for hint in ('selection_borders', 'player-bubble', 'addparticle'):
    check('黑名单含 ' + hint, '"' + hint + '"' in resource)
check('IsEditorOnlySprite 存在', 'private static bool IsEditorOnlySprite(' in resource)
i_guard = resource.find('if (IsEditorOnlySprite(renderer))')
i_ret = resource.find('return true;', resource.find('internal static bool IsExportableDecoration'))
check('黑名单判定在 return true 之前（顺序）', 0 <= i_guard < i_ret, 'guard=%d ret=%d' % (i_guard, i_ret))
check('忽略大小写（不靠名字大小写碰运气）', 'StringComparison.OrdinalIgnoreCase' in resource)

print('== 4. 起始基准：不再硬写 1f ==')
floor = read(os.path.join(SRC, 'SceneFloorEventExporter.cs'))
check('旧的 float previous = 1f 已消失（否定，忽略注释行）',
      'float previous = 1f' not in '\n'.join(
          line for line in floor.splitlines() if not line.strip().startswith('//')))
check('基准从第一个 floor >= 2 的格开始', 'measured[baseline].Key < 2' in floor)
check('循环改成从 baseline + 1 起', 'for (int i = baseline + 1;' in floor)
check('基准取的是该格读数', 'float previous = measured[baseline].Value;' in floor)
check('跳过的格写日志（可追溯）', '已跳过，基准取第' in floor)

print('== 5. 出口路径同步 ==')
main = read(os.path.join(SRC, 'Main.cs'))
i_main_check = main.find('text2.IndexOf("\\"SetSpeed\\"", StringComparison.Ordinal)')
i_main_scan = main.find('AddLoadedFloorEvents(text2, modEntryInstance.Logger')
check('Main.cs 导出路径也判 SetSpeed（顺序）', 0 <= i_main_check < i_main_scan,
      'check=%d scan=%d' % (i_main_check, i_main_scan))
check('Main.cs 上分支不扫描（文案）', '谱面自带速度事件，未扫描' in main)

print('== 6. HasEntries 实现 ==')
appender = read(os.path.join(SRC, 'LevelJsonArrayAppender.cs'))
check('HasEntries 是 internal static', 'internal static bool HasEntries(' in appender)
check('空数组算「没有」（IsNullOrWhiteSpace 判空）', 'IsNullOrWhiteSpace(json.Substring(start + 1' in appender)
check('ToCharArray 式解析未引入（依赖 JSON 库属回退）', 'JsonUtility' not in appender)

print('== 7. 产物与三处一致性 ==')
dll = os.path.join(DIST, 'devmode', 'devmode.dll')
zip_path = os.path.join(DIST, 'devmode-2.50.102-update.zip')
info = read(os.path.join(ROOT, 'Info.json'))
check('Info.json 版本 = 2.50.102', '"Version": "2.50.102"' in info)
check('dll 体积 455,168', os.path.getsize(dll) == 455168, str(os.path.getsize(dll)))
check('zip 体积 405,037', os.path.getsize(zip_path) == 405037, str(os.path.getsize(zip_path)))
check('dll SHA256', sha(dll) == '2522d80e96228bd2bfa2c1959098f4227ae449c8046b2a9de9b15968c3335c1e', sha(dll))
check('zip SHA256', sha(zip_path) == 'c6882a9b133057970398cf880e0f9c63715723ed8a33933bbc65d839f7126fd3', sha(zip_path))

names = ['devmode.dll', 'Info.json', 'README.md', '更新说明.md', 'LICENSE', 'NOTICE']
with zipfile.ZipFile(zip_path) as archive:
    inside = {name: archive.read(name) for name in archive.namelist()}
check('zip 恰好六件', sorted(inside.keys()) == sorted(names), str(sorted(inside.keys())))
for name in names:
    local = read_bytes(os.path.join(DIST, 'devmode', name))
    check('zip 内 %s 与 dist\\devmode 逐字节相同' % name, inside[name] == local)
    probe = os.path.join(GAME, name)
    if os.path.exists(probe):
        check('已部署 %s 与 dist\\devmode 相同' % name, read_bytes(probe) == local)

print('== 8. 文档 ==')
notes = read(os.path.join(DIST, 'devmode', '更新说明.md'))
check('更新说明首行版本 = 2.50.102', notes.splitlines()[0].endswith('（最新 v2.50.102）'), notes.splitlines()[0])
check('更新说明有 v2.50.102 小节', '## v2.50.102 修复' in notes)
check('更新说明写了 ×4 / ×0.0625 的实测', '×0.0625' in notes and '×4' in notes)
check('更新说明写了 175 / 579 的对比', '175' in notes and '579' in notes)
check('更新说明写了重提旧副本（scnGame）', 'Worlds\\scnGame' in notes or 'Worlds\\\\scnGame' in notes)
readme = read(os.path.join(ROOT, 'README.md'))
check('README 条目数到 134', '134. **' in readme)
check('README 134 引用用户原话', '现在提取编辑器的官谱有些所读和装饰有点问题' in readme)
check('README 记了 HasEntries 判据', 'LevelJsonArrayAppender.HasEntries' in readme)

print()
print('=' * 56)
print('通过 %d 项，失败 %d 项' % (PASS, len(FAIL)))
if FAIL:
    for item in FAIL:
        print('  ! ' + item)
    sys.exit(1)
print('全部通过')
