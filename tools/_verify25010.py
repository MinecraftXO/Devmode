# -*- coding: utf-8 -*-
"""v2.50.10 构建校验：彻底跟球（作者长演出改写为跟球运镜）。"""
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
ZIP = ROOT + r'\dist\devmode-2.50.10-update.zip'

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


# 1) Info.json 版本
info = json.load(open(INFO, encoding='utf-8-sig'))
check('Info.json 版本 = 2.50.10', info.get('Version') == '2.50.10', str(info.get('Version')))

# 2) built == deployed (SHA256)
try:
    sb, sd = sha256(DLL_BUILT), sha256(DLL_DEPLOY)
    check('SHA256 built == deployed', sb == sd, sb[:16] + '…')
except FileNotFoundError as e:
    check('SHA256 built == deployed', False, str(e))

# 3) dll 字面量 / 符号
raw = open(DLL_BUILT, 'rb').read()

def utf16(s):
    return s.encode('utf-16-le')

# UTF-16LE 字面量（面板 / 消息文案会进 #US 堆）
for lit in ('彻底跟球', '已改为跟球运镜', '处作者长演出'):
    check('dll UTF-16LE 字面量: ' + lit, utf16(lit) in raw)

# UTF-8 符号（#Strings 堆：字段 / 方法名会进元数据；局部变量不进）
for sym in ('AuthorPerfFollowBall', 'AuthorPerfMinBeats', 'cameraFollowBall'):
    check('dll UTF-8 符号: ' + sym, sym.encode('utf-8') in raw)

# 4) 源码与文档交叉引用
src = open(ROOT + r'\src\PlanetConverter.cs', encoding='utf-8').read()
check('PlanetConverter 写 relativeTo=Player', 'SetActionValue(action, "relativeTo", "Player")' in src)
check('PlanetConverter position 归零', 'SetActionValue(action, "position", UnityEngine.Vector2.zero)' in src)
check('PlanetConverter duration=1 快速回锚', 'SetActionValue(action, "duration", 1.0)' in src)

settings_src = open(ROOT + r'\src\Settings.cs', encoding='utf-8').read()
check('Settings 默认 AuthorPerfMinBeats = 8f', re.search(r'AuthorPerfMinBeats = 8f', settings_src) is not None)

readme = open(README, encoding='utf-8').read()
nums = [int(m) for m in re.findall(r'^(\d+)\. ', readme, re.M)]
check('README 编号连续', nums == list(range(1, len(nums) + 1)), '共 %d 条' % len(nums))
check('README 第 43 条（彻底跟球）', '43. 彻底跟球' in readme)

notes = open(NOTES, encoding='utf-8').read()
check('更新说明标题为 v2.50.10', '（最新 v2.50.10）' in notes)

import os
check('zip 存在', os.path.isfile(ZIP), str(os.path.getsize(ZIP)) + ' B' if os.path.isfile(ZIP) else '')

print()
if failures:
    print('FAILED: %d 项未通过' % len(failures))
    sys.exit(1)
print('ALL PASS')
