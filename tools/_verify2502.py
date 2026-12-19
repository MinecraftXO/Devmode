# -*- coding: utf-8 -*-
# v2.50.2 构建校验：zip / Info.json 版本、dll built==deployed（SHA256）、
# 以及新逻辑的字面量反向断言（视野夹紧必须真的编进 dll）。
import zipfile, hashlib, os, json, sys, re

ROOT = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod'
GAME = r'D:\steam\steamapps\common\A Dance of Fire and Ice'
ZIP  = os.path.join(ROOT, 'dist', 'devmode-2.50.2-update.zip')
BUILT    = os.path.join(ROOT, 'dist', 'devmode', 'devmode.dll')
DEPLOYED = os.path.join(GAME, 'Mods', 'devmode', 'devmode.dll')

fails = []
def check(name, ok, detail=''):
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        fails.append(name)

# 1. zip 存在 + 版本
check('zip 存在', os.path.exists(ZIP), ZIP)
if os.path.exists(ZIP):
    z = zipfile.ZipFile(ZIP)
    names = z.namelist()
    info_names = [n for n in names if n.endswith('Info.json')]
    v = json.loads(z.read(info_names[0]))['Version']
    check('zip Info.json 版本 = 2.50.2', v == '2.50.2', v)
    # 更新说明首行
    upd = [n for n in names if '更新说明' in n]
    if upd:
        head = z.read(upd[0]).decode('utf-8').splitlines()[0]
        check('zip 更新说明首行含 v2.50.2', 'v2.50.2' in head, head)

# 2. dll built == deployed
def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()
if os.path.exists(BUILT) and os.path.exists(DEPLOYED):
    hb, hd = sha(BUILT), sha(DEPLOYED)
    check('built == deployed (sha256)', hb == hd, hb[:12] + ' / ' + hd[:12])
else:
    check('dll 文件存在', False, BUILT if not os.path.exists(BUILT) else DEPLOYED)

# 3. 反向断言：新逻辑字面量必须编进 dll（UTF-16LE）
if os.path.exists(BUILT):
    dll = open(BUILT, 'rb').read()
    for lit in ('为保球在画面内', '视野夹紧', '把平移量缩到'):
        pat = lit.encode('utf-16-le')
        check('dll 含字面量「%s」' % lit, pat in dll)
    # 旧字面量还在（没误删功能）
    for lit in ('方块正在移动，镜头整体平移',):
        pat = lit.encode('utf-16-le')
        check('dll 仍含字面量「%s」' % lit, pat in dll)
    # 面板说明更新
    for lit in ('以球不出画面为上限',):
        pat = lit.encode('utf-16-le')
        check('dll 含面板字面量「%s」' % lit, pat in dll)

print()
if fails:
    print('校验失败 %d 项: %s' % (len(fails), ', '.join(fails)))
    sys.exit(1)
print('全部通过')
