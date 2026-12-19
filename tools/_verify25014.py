# -*- coding: utf-8 -*-
"""v2.50.14 构建校验：强制跟球过渡自然化。"""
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
ZIP = ROOT + r'\dist\devmode-2.50.14-update.zip'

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
check('Info.json 版本 = 2.50.14', info.get('Version') == '2.50.14', str(info.get('Version')))

try:
    sb, sd = sha256(DLL_BUILT), sha256(DLL_DEPLOY)
    check('SHA256 built == deployed', sb == sd, sb[:16] + '…')
except FileNotFoundError as e:
    check('SHA256 built == deployed', False, str(e))

raw = open(DLL_BUILT, 'rb').read()

def utf16(s):
    return s.encode('utf-16-le')

for lit in ('缓动滑向球', '疑惑闪左闪右'):
    check('dll UTF-16LE 字面量: ' + lit, utf16(lit) in raw)

for sym in ('CameraFollowTransitionBeats', 'CameraFollowTransitionEase',
            'AuthorPerfReturnBeats', 'TransitionBeats', 'TransitionEase'):
    check('dll UTF-8 符号: ' + sym, sym.encode('utf-8') in raw)

src = open(ROOT + r'\src\CameraAudit.cs', encoding='utf-8').read()
check('LeadBeats = 6', 'internal const int LeadBeats = 6;' in src)
check('补间时长下限', 'float tween = Math.Max(duration, options.TransitionBeats);' in src)
check('缓动写进事件', 'options.TransitionEase' in src)

tda = open(ROOT + r'\src\TrackDensityAnimator.cs', encoding='utf-8').read()
check('堆叠运镜提前量约束', 'prevStackOffFloor' in tda and 'earlyBeats' in tda)

pc = open(ROOT + r'\src\PlanetConverter.cs', encoding='utf-8').read()
check('彻底跟球回锚可调', 'AuthorPerfReturnBeats' in pc)
check('旧的固定 1 拍回锚已删', '"duration", 1.0' not in pc)

settings_src = open(ROOT + r'\src\Settings.cs', encoding='utf-8').read()
check('Settings 过渡三键', all(k in settings_src for k in (
    'CameraFollowTransitionBeats = 6f', 'CameraFollowTransitionEase = "OutQuad"',
    'AuthorPerfReturnBeats = 4f')))

main_src = open(ROOT + r'\src\Main.cs', encoding='utf-8').read()
check('Main 接线 Transition', 'TransitionBeats = Settings.CameraFollowTransitionBeats' in main_src)

readme = open(README, encoding='utf-8').read()
nums = [int(m) for m in re.findall(r'^(\d+)\. ', readme, re.M)]
check('README 编号连续', nums == list(range(1, len(nums) + 1)), '共 %d 条' % len(nums))
check('README 第 47 条', '47. 强制跟球过渡自然化' in readme)

notes = open(NOTES, encoding='utf-8').read()
check('更新说明标题为 v2.50.14', '（最新 v2.50.14）' in notes)

import os
check('zip 存在', os.path.isfile(ZIP), str(os.path.getsize(ZIP)) + ' B' if os.path.isfile(ZIP) else '')

print()
if failures:
    print('FAILED: %d 项未通过' % len(failures))
    sys.exit(1)
print('ALL PASS')
