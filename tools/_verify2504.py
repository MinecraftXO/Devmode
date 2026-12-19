# -*- coding: utf-8 -*-
# v2.50.4 构建校验：zip / Info.json 版本、dll built==deployed（SHA256）、
# 新逻辑字面量反向断言（运镜按新几何适配必须真的编进 dll）。
import zipfile, hashlib, os, json, sys

ROOT = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod'
GAME = r'D:\steam\steamapps\common\A Dance of Fire and Ice'
ZIP  = os.path.join(ROOT, 'dist', 'devmode-2.50.4-update.zip')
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
    check('zip Info.json 版本 = 2.50.4', v == '2.50.4', v)
    upd = [n for n in names if '更新说明' in n]
    if upd:
        head = z.read(upd[0]).decode('utf-8').splitlines()[0]
        check('zip 更新说明首行含 v2.50.4', 'v2.50.4' in head, head)

# 2. dll built == deployed
def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()
if os.path.exists(BUILT) and os.path.exists(DEPLOYED):
    hb, hd = sha(BUILT), sha(DEPLOYED)
    check('built == deployed (sha256)', hb == hd, hb[:12] + ' / ' + hd[:12])
else:
    check('dll 文件存在', False, BUILT if not os.path.exists(BUILT) else DEPLOYED)

# 3. 反向断言：新逻辑字面量必须编进 dll（UTF-16LE，#US 堆）
if os.path.exists(BUILT):
    dll = open(BUILT, 'rb').read()
    for lit in (
        '运镜偏移已按新几何旋转',                # 换算消息
        '无法静态适配，已原样保留',              # 跳过计数消息
        '换算时把作者运镜的偏移按新几何旋转',    # 面板开关文字
    ):
        pat = lit.encode('utf-16-le')
        check('dll 含字面量「%s」' % lit, pat in dll)
    # 元数据（#Strings 堆，UTF-8）：新方法名必须存在
    for sym in ('AdaptCameraLayout', 'BuildPositions', 'DirectionAt'):
        pat = sym.encode('utf-8')
        check('dll 元数据含符号 %s' % sym, pat in dll)
    # 旧功能没误删（UTF-16LE）
    for lit in ('格内时刻 angleOffset ', '换算后自动整理轨道'):
        pat = lit.encode('utf-16-le')
        check('dll 仍含字面量「%s」' % lit, pat in dll)

print()
if fails:
    print('校验失败 %d 项: %s' % (len(fails), ', '.join(fails)))
    sys.exit(1)
print('全部通过')
