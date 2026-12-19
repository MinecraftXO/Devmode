# -*- coding: utf-8 -*-
# v2.50.8 构建校验：zip / Info.json 版本、dll built==deployed（SHA256）、
# 新逻辑字面量与符号断言（堆叠运镜 MoveCamera relativeTo=Player + 出段回中）。
import zipfile, hashlib, os, json, sys

ROOT = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod'
GAME = r'D:\steam\steamapps\common\A Dance of Fire and Ice'
ZIP  = os.path.join(ROOT, 'dist', 'devmode-2.50.8-update.zip')
BUILT    = os.path.join(ROOT, 'dist', 'devmode', 'devmode.dll')
DEPLOYED = os.path.join(GAME, 'Mods', 'devmode', 'devmode.dll')

fails = []
def check(name, ok, detail=''):
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))
    if not ok:
        fails.append(name)

check('zip 存在', os.path.exists(ZIP), ZIP)
if os.path.exists(ZIP):
    z = zipfile.ZipFile(ZIP)
    names = z.namelist()
    info_names = [n for n in names if n.endswith('Info.json')]
    v = json.loads(z.read(info_names[0]))['Version']
    check('zip Info.json 版本 = 2.50.8', v == '2.50.8', v)
    upd = [n for n in names if '更新说明' in n]
    if upd:
        head = z.read(upd[0]).decode('utf-8').splitlines()[0]
        check('zip 更新说明首行含 v2.50.8', 'v2.50.8' in head, head)

def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()
if os.path.exists(BUILT) and os.path.exists(DEPLOYED):
    hb, hd = sha(BUILT), sha(DEPLOYED)
    check('built == deployed (sha256)', hb == hd, hb[:12] + ' / ' + hd[:12])
else:
    check('dll 文件存在', False, BUILT if not os.path.exists(BUILT) else DEPLOYED)

if os.path.exists(BUILT):
    dll = open(BUILT, 'rb').read()
    # UTF-16LE 字面量（#US 堆）
    for lit in (
        '堆叠运镜 ',
        ' 条轨道叠在一起且向上/向下穿行',
        '：进段前镜头摆到玩家视角上/下 ',
        ' 格跟随，出段回中）',
        '段堆叠运镜事件构造失败',
        '堆叠运镜：≥ ',
    ):
        pat = lit.encode('utf-16-le')
        check('dll 含字面量「%s」' % lit, pat in dll)
    # UTF-8 符号（#Strings 堆）：方法/字段名会进元数据；局部变量不进（overlapNeighbors 是局部变量，别查）。
    for sym in ('BuildStackCameraEvent', 'StackCameraEnabled', 'StackMinTracks',
                'StackCameraTiles', 'StackMinTravelTiles', 'TravelDy'):
        check('dll 元数据含符号 %s' % sym, sym.encode('utf-8') in dll)
    # 旧功能没误删
    for lit in ('轨道出现/消失：', '段首 MoveTrack 预隐藏 ', '贴边缓和：球快碰到画面边缘了'):
        pat = lit.encode('utf-16-le')
        check('dll 仍含字面量「%s」' % lit, pat in dll)

print()
if fails:
    print('校验失败 %d 项: %s' % (len(fails), ', '.join(fails)))
    sys.exit(1)
print('全部通过')
