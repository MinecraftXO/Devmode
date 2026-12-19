# -*- coding: utf-8 -*-
"""v2.50.11 构建校验：整块淡出（≥15 格）+ 前瞻偏移归零。"""
import hashlib
import json
import re
import sys

ROOT = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod'
DLL_BUILT = ROOT + r'\dist\devmode\devmode.dll'
DLL_DEPLOY = (r'D:\steam\steamapps\common\A Dance of Fire and Ice'
              r'\Mods\devmode\devmode.dll')
INFO = ROOT + r'\Info.json'
README = ROOT + r'\README.md'
NOTES = ROOT + r'\dist\devmode\更新说明.md'
ZIP = ROOT + r'\dist\devmode-2.50.11-update.zip'

failures = []


def check(name, ok, detail=''):
    print(('PASS' if ok else 'FAIL') + ' | ' + name + ((' | ' + detail) if detail else ''))
    if not ok:
        failures.append(name)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


info = json.load(open(INFO, encoding='utf-8-sig'))
check('Info.json 版本 = 2.50.11', info.get('Version') == '2.50.11', str(info.get('Version')))

try:
    sb, sd = sha256(DLL_BUILT), sha256(DLL_DEPLOY)
    check('SHA256 built == deployed', sb == sd, sb[:16] + '…')
except FileNotFoundError as e:
    check('SHA256 built == deployed', False, str(e))

raw = open(DLL_BUILT, 'rb').read()

def utf16(s):
    return s.encode('utf-16-le')

for lit in ('每块 ≥ ', '格整块淡出淡入', '块首 MoveTrack 预隐藏', '前瞻偏移从旧默认值 1.5 格迁移到 0'):
    check('dll UTF-16LE 字面量: ' + lit, utf16(lit) in raw)

# UTF-8 符号（#Strings 堆）：字段/属性名进元数据；局部变量不进。
for sym in ('TrackAnimChunkTiles', 'CameraFollowLeadMigrated', 'ChunkTiles'):
    check('dll UTF-8 符号: ' + sym, sym.encode('utf-8') in raw)

src = open(ROOT + r'\src\TrackDensityAnimator.cs', encoding='utf-8').read()
check('整块合并：MergeGap 桥接', 'gap <= Math.Max(0, options.MergeGap)' in src)
check('整块补齐到 ChunkTiles', 'chunk.Start + chunkTiles - 1' in src)
check('淡出循环按块', 'DenseRun chunk = chunks[c]' in src)
check('不再按保护格断开消息', '不再按事件格切成小段' in src)

settings_src = open(ROOT + r'\src\Settings.cs', encoding='utf-8').read()
check('Settings.TrackAnimChunkTiles = 15', re.search(r'TrackAnimChunkTiles = 15', settings_src) is not None)
check('Settings.CameraFollowLeadOffset = 0f', re.search(r'CameraFollowLeadOffset = 0f', settings_src) is not None)

main_src = open(ROOT + r'\src\Main.cs', encoding='utf-8').read()
check('Main 迁移 CameraFollowLeadMigrated', 'CameraFollowLeadMigrated' in main_src)
check('Main 接线 ChunkTiles', 'ChunkTiles = Math.Max(4, Settings.TrackAnimChunkTiles)' in main_src)

readme = open(README, encoding='utf-8').read()
nums = [int(m) for m in re.findall(r'^(\d+)\. ', readme, re.M)]
check('README 编号连续', nums == list(range(1, len(nums) + 1)), '共 %d 条' % len(nums))
check('README 第 44 条（整块淡出）', '44. 整块淡出' in readme)

notes = open(NOTES, encoding='utf-8').read()
check('更新说明标题为 v2.50.11', '（最新 v2.50.11）' in notes)

import os
check('zip 存在', os.path.isfile(ZIP), str(os.path.getsize(ZIP)) + ' B' if os.path.isfile(ZIP) else '')

print()
if failures:
    print('FAILED: %d 项未通过' % len(failures))
    sys.exit(1)
print('ALL PASS')
