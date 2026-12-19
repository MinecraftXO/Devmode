# -*- coding: utf-8 -*-
# v2.50.1 定向修补：给旧 dll（<=2.50.0）换算出的三球成品补 angleOffset × rate(2/3)。
# 安全条件：成品与某个已验证源谱的 (格数, 排序后非零 angleOffset 序列) 完全一致 —— 即「未缩放指纹」。
# 不满足条件的一律跳过并报告。每个被改的文件先做 .bak_ao2501 备份。
import json, os, glob, shutil, sys

GAME = r'D:\steam\steamapps\common\A Dance of Fire and Ice'
W    = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds'
WS   = r'D:\steam\steamapps\workshop\content\977950'
EXP  = os.path.join(GAME, 'Mods', 'devmode', 'exports')
RATE = 2.0 / 3.0   # 2球 -> 3球

def load(p):
    raw = open(p, 'rb').read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    lv = json.loads(raw.decode('utf-8-sig'))
    if isinstance(lv, list):
        lv = lv[0]
    return lv, bom

def sig(lv):
    acts = lv.get('actions', [])
    nz = tuple(sorted(float(a['angleOffset']) for a in acts if a.get('angleOffset')))
    return len(lv.get('angleData', [])), nz

def has_multiplanet(lv):
    return any(a.get('eventType') == 'MultiPlanet' for a in lv.get('actions', []))

# ---------- 1. 候选源谱池 ----------
cands = {}
def add_cand(p):
    try:
        lv, _ = load(p)
        s = sig(lv)
        if s[1]:
            cands.setdefault(s, []).append(p)
    except Exception:
        pass

for wid in ('3481211876', '3656028222'):
    add_cand(os.path.join(WS, wid, 'main.adofai'))
for p in glob.glob(os.path.join(EXP, 'planets_original_*.adofai')):
    add_cand(p)
add_cand(os.path.join(GAME, 'CI-X.bak_20260924_014223'))

# ---------- 2. 待修补成品 ----------
targets = []
for n in sorted(os.listdir(W)):
    if n.endswith('_三球') and not n.endswith('_三球_三球'):
        targets.append((n, os.path.join(W, n, 'main.adofai')))
# 根目录已被写成三球的裸文件
for name in ('CI-X', 'XI-X'):
    p = os.path.join(GAME, name)
    if os.path.exists(p):
        lv, _ = load(p)
        if has_multiplanet(lv):
            targets.append(('<根>' + name, p))

print('=== 修补开始 ===')
patched, skipped = [], []
for name, p in targets:
    if not os.path.exists(p):
        skipped.append((name, 'main.adofai 不存在')); continue
    lv, bom = load(p)
    s = sig(lv)
    if not s[1]:
        skipped.append((name, '无非零 angleOffset，无需修补')); continue
    if s not in cands:
        skipped.append((name, '找不到指纹匹配的源谱（格=%d, 非零AO=%d）' % s[:1] + (len(s[1]),) if False else '找不到指纹匹配的源谱（格=%d, 非零AO=%d）' % (s[0], len(s[1]))))
        continue
    src = cands[s][0]
    # 备份
    bak = p + '.bak_ao2501'
    if not os.path.exists(bak):
        shutil.copy2(p, bak)
    # 修补：全部非零 angleOffset × rate
    n_changed = 0
    for a in lv.get('actions', []):
        v = a.get('angleOffset')
        if v:
            a['angleOffset'] = round(float(v) * RATE, 4)
            n_changed += 1
    text = json.dumps(lv, ensure_ascii=False, separators=(',', ':'))
    if bom:
        text = '\ufeff' + text
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    # 复核
    lv2, _ = load(p)
    s2 = sig(lv2)
    ok = all(abs(y - x * RATE) < 1e-3 for x, y in zip(s[1], s2[1])) and len(s[1]) == len(s2[1])
    patched.append((name, n_changed, os.path.basename(src), 'OK' if ok else '复核失败!'))
    print('  [修补] %-36s 改 %4d 处  源=%s  复核=%s' % (name, n_changed, os.path.basename(src), 'OK' if ok else '失败!'))

print()
print('=== 跳过 ===')
for n, r in skipped:
    print('  [跳过] %-36s %s' % (n, r))
print()
print('共修补 %d 个，跳过 %d 个' % (len(patched), len(skipped)))
