# -*- coding: utf-8 -*-
"""v2.50.13 构建校验：白闪降档（亮色 Flash 峰值不透明度按比例压到上限）。"""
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
ZIP = ROOT + r'\dist\devmode-2.50.13-update.zip'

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
check('Info.json 版本 = 2.50.13', info.get('Version') == '2.50.13', str(info.get('Version')))

try:
    sb, sd = sha256(DLL_BUILT), sha256(DLL_DEPLOY)
    check('SHA256 built == deployed', sb == sd, sb[:16] + '…')
except FileNotFoundError as e:
    check('SHA256 built == deployed', False, str(e))

raw = open(DLL_BUILT, 'rb').read()

def utf16(s):
    return s.encode('utf-16-le')

# 运行时字符串字面量（拼接前的片段）
for lit in ('白闪降档：', '黑场演出不动；只压不删，节拍闪光的手感保留', '，不用压。',
            '白闪降档已关闭。', '跳过白闪降档'):
    check('dll UTF-16LE 字面量: ' + lit, utf16(lit) in raw)

# 类型/成员符号（#Strings 堆，UTF-8）
for sym in ('FlashSoften', 'ColorLuma', 'BrightTotal', 'EnableFlashSoften',
            'FlashOpacityMax', 'FlashBrightLuma'):
    check('dll UTF-8 符号: ' + sym, sym.encode('utf-8') in raw)

src = open(ROOT + r'\src\FlashSoften.cs', encoding='utf-8').read()
check('亮色判定两头都要亮', 'startLuma < brightLuma || endLuma < brightLuma' in src)
check('按比例压档保形', 'float factor = maxOpacity / peak;' in src)
check('只压存在的键', 'if (startRaw != null)' in src and 'if (endRaw != null)' in src)

settings_src = open(ROOT + r'\src\Settings.cs', encoding='utf-8').read()
check('Settings.EnableFlashSoften = true', 'public bool EnableFlashSoften = true;' in settings_src)
check('Settings.FlashOpacityMax = 15', re.search(r'FlashOpacityMax = 15f', settings_src) is not None)
check('Settings.FlashBrightLuma = 170', re.search(r'FlashBrightLuma = 170f', settings_src) is not None)

main_src = open(ROOT + r'\src\Main.cs', encoding='utf-8').read()
check('Main 接线 FlashSoften.Run', 'FlashSoften.Run(liveLevelData, flashOptions)' in main_src)
check('Main 汇总 flashNote', 'densityNote + decoNote + flashNote' in main_src)
check('Main 面板开关', 'Settings.EnableFlashSoften = GUILayout.Toggle' in main_src)

readme = open(README, encoding='utf-8').read()
nums = [int(m) for m in re.findall(r'^(\d+)\. ', readme, re.M)]
check('README 编号连续', nums == list(range(1, len(nums) + 1)), '共 %d 条' % len(nums))
check('README 第 46 条（白闪降档）', '46. 白闪降档' in readme)

notes = open(NOTES, encoding='utf-8').read()
check('更新说明标题为 v2.50.13', '（最新 v2.50.13）' in notes)

import os
check('zip 存在', os.path.isfile(ZIP), str(os.path.getsize(ZIP)) + ' B' if os.path.isfile(ZIP) else '')

print()
if failures:
    print('FAILED: %d 项未通过' % len(failures))
    sys.exit(1)
print('ALL PASS')
