# -*- coding: utf-8 -*-
"""v2.50.12 构建校验：取消事件格切碎 + 作者 None/None 复位不错杀密块。"""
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
ZIP = ROOT + r'\dist\devmode-2.50.12-update.zip'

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
check('Info.json 版本 = 2.50.12', info.get('Version') == '2.50.12', str(info.get('Version')))

try:
    sb, sd = sha256(DLL_BUILT), sha256(DLL_DEPLOY)
    check('SHA256 built == deployed', sb == sd, sb[:16] + '…')
except FileNotFoundError as e:
    check('SHA256 built == deployed', False, str(e))

raw = open(DLL_BUILT, 'rb').read()

def utf16(s):
    return s.encode('utf-16-le')

# v2.50.12 改动全在方法内部逻辑（注释不进 dll、新变量是局部变量不进元数据），
# dll 侧只能验：旧有运行时字面量仍在 + 构建产物是新的。
for lit in ('每块 ≥ ', '格整块淡出淡入', '块首 MoveTrack 预隐藏'):
    check('dll UTF-16LE 字面量仍在: ' + lit, utf16(lit) in raw)

import os
import datetime
mt = datetime.datetime.fromtimestamp(os.path.getmtime(DLL_BUILT))
fresh = mt >= datetime.datetime(2026, 9, 25, 13, 30)
check('dll 为本次新构建（mtime ≥ 2026-09-25 13:30）', fresh, str(mt))

src = open(ROOT + r'\src\TrackDensityAnimator.cs', encoding='utf-8').read()
check('不再传保护格给 FindDenseRuns', 'FindDenseRuns(angles, options);' in src)
check('保护格白名单已删除', 'protectedEventTypes' not in src)
check('作者真动画才让块', 'authorManagedFloors' in src)
check('真动画判定含 disappear', "appearName != \"None\" || disappearName != \"None\"" in src)
check('整块合并仍保留（v2.50.11）', 'gap <= Math.Max(0, options.MergeGap)' in src)

readme = open(README, encoding='utf-8').read()
nums = [int(m) for m in re.findall(r'^(\d+)\. ', readme, re.M)]
check('README 编号连续', nums == list(range(1, len(nums) + 1)), '共 %d 条' % len(nums))

notes = open(NOTES, encoding='utf-8').read()
check('更新说明标题为 v2.50.12', '（最新 v2.50.12）' in notes)

import os
check('zip 存在', os.path.isfile(ZIP), str(os.path.getsize(ZIP)) + ' B' if os.path.isfile(ZIP) else '')

print()
if failures:
    print('FAILED: %d 项未通过' % len(failures))
    sys.exit(1)
print('ALL PASS')
