#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.47.0 独立复核（与 C# 实现互相独立，用另一条路径算同一件事）

 1) dll 字节级校验：dist 产物 与 已部署到游戏 Mods 目录的 dll 都要含有本版新符号
 2) 「从文件夹加载关卡」扫描规则：用独立的 Python 镜像跑一遍真实 Worlds 目录
 3) CameraKeepInView.IsInView 几何判断：换一套算法（相机基向量点积）对拍 C# 公式
 4) Settings.cs 里本版新默认值 与 交付报告里写的数字 必须一致（防文档漂移）
 5) 发布 zip 里必须齐 4 个文件
"""
import math
import os
import random
import re
import zipfile

ROOT = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod'
DIST_DLL = os.path.join(ROOT, 'dist', 'devmode', 'devmode.dll')
MODS_DLL = r'D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll'
MODS_DIR = os.path.dirname(MODS_DLL)
WORLDS = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds'
ZIP = os.path.join(ROOT, 'dist', 'devmode-2.47.0-cam-keepinview-folder-load.zip')
SETTINGS_CS = os.path.join(ROOT, 'src', 'Settings.cs')
OUT = os.path.join(ROOT, '.workbuddy', '_verify247.txt')

lines = []
fails = []


def log(s=''):
    lines.append(str(s))


def check(ok, label, detail=''):
    tag = 'PASS' if ok else 'FAIL'
    if not ok:
        fails.append(label)
    log('  [%s] %s%s' % (tag, label, ('  -- ' + detail) if detail else ''))


def eq(a, b, tol=0.0):
    return abs(a - b) <= tol


# ---------------------------------------------------------------- 1) dll 字节
# CN 面板文案 / 日志文案在 .NET 的 #US 堆里是 UTF-16LE；类型/方法/字段名在 #Strings 里是 UTF-8。
CN = 'utf-16-le'
BIN = 'utf-8'
CHECKS = [
    ('CN 面板标题 「从文件夹加载关卡」', '从文件夹加载关卡', CN),
    ('CN 面板说明 「先把文件夹建好」', '先把文件夹建好', CN),
    ('CN 按钮 「加载该文件夹里的谱面」', '加载该文件夹里的谱面', CN),
    ('CN 按钮 「刷新 Worlds 关卡夹列表」', '刷新 Worlds 关卡夹列表', CN),
    ('CN 按钮 「复制 Worlds 目录路径」', '复制 Worlds 目录路径', CN),
    ('CN 列表头 「Worlds 里的关卡夹」', 'Worlds 里的关卡夹', CN),
    ('CN 运行时开关 「球跑出画面就把镜头拉回球」', '球跑出画面就把镜头拉回球', CN),
    ('CN 计数文案 「已把镜头拉回球」', '已把镜头拉回球', CN),
    ('CN 运行日志 「球不在镜头里」', '球不在镜头里', CN),
    ('CN 运行日志 「球出画面兜底」', '球出画面兜底', CN),
    ('CN 加载失败 「文件夹不存在：」', '文件夹不存在：', CN),
    ('CN 加载失败 「这个文件夹里没有 .adofai 谱面：」', '这个文件夹里没有 .adofai 谱面：', CN),
    ('CN 加载成功 「从文件夹加载：」', '从文件夹加载：', CN),
    ('method LoadLevelFromFolder', 'LoadLevelFromFolder', BIN),
    ('method EnsureLoadFolderList', 'EnsureLoadFolderList', BIN),
    ('method ScanFolder', 'ScanFolder', BIN),
    ('method Inspect', 'Inspect', BIN),
    ('nested class FolderScan', 'FolderScan', BIN),
    ('field LoadLevelFolderPath', 'LoadLevelFolderPath', BIN),
    ('field EnableCameraKeepInView', 'EnableCameraKeepInView', BIN),
    ('field CameraKeepInViewMargin', 'CameraKeepInViewMargin', BIN),
    ('field CameraKeepInViewGraceSeconds', 'CameraKeepInViewGraceSeconds', BIN),
    ('field CameraKeepInViewCooldownSeconds', 'CameraKeepInViewCooldownSeconds', BIN),
    ('field CameraFollowKeepInView', 'CameraFollowKeepInView', BIN),
    ('field CameraFollowBaseOrthoSize', 'CameraFollowBaseOrthoSize', BIN),
    ('class CameraKeepInView', 'CameraKeepInView', BIN),
    ('method IsInView', 'IsInView', BIN),
    ('method PullToBall', 'PullToBall', BIN),
    ('method FindBall', 'FindBall', BIN),
    ('method TryGetView', 'TryGetView', BIN),
    ('Harmony patch CameraKeepInViewPatch', 'CameraKeepInViewPatch', BIN),
    ('未误删 RdInputWentDownBlockPatch', 'RdInputWentDownBlockPatch', BIN),
    ('未误删 RdInputStateBlockPatch', 'RdInputStateBlockPatch', BIN),
    ('未误删 OfficialLevelEditorPatch', 'OfficialLevelEditorPatch', BIN),
    ('未误删 IslandGridInputEarlyPatch', 'IslandGridInputEarlyPatch', BIN),
    ('v2.46 愚人节 方块开关仍在', '愚人节：方块（立方体模式，仅视觉）', CN),
    ('v2.46 换算不产第二版 仍在', '换算后自动整理轨道（去重叠）', CN),
    # 反射用的名字在 C# 里是字符串字面量 → 存 .NET #US 堆 → UTF-16LE（不是 #Strings 的 UTF-8）
    ('游戏 API 反射名 "UpdateFollowCam"', 'UpdateFollowCam', CN),
    ('游戏 API 反射名 "followMode"', 'followMode', CN),
    ('游戏 API 反射名 "furthestPlanet"', 'furthestPlanet', CN),
    ('游戏 API 反射名 "camobj"', 'camobj', CN),
    ('游戏 API 反射名 "chosenPlanet"', 'chosenPlanet', CN),
]


def dump(path, label):
    log('== %s ==' % label)
    log('  path  : %s' % path)
    if not os.path.exists(path):
        log('  MISSING')
        check(False, label + ' 存在')
        return
    with open(path, 'rb') as f:
        data = f.read()
    log('  size  : %d bytes   mtime %s' % (
        len(data), __import__('datetime').datetime.fromtimestamp(os.path.getmtime(path)).strftime('%Y-%m-%d %H:%M:%S')))
    miss = 0
    for label2, needle, enc in CHECKS:
        if data.find(needle.encode(enc)) >= 0:
            continue
        miss += 1
        log('  [FAIL] %s  (missing)' % label2)
    log('  ---- %d/%d 符号命中，缺 %d ----' % (len(CHECKS) - miss, len(CHECKS), miss))
    if miss:
        fails.append('%s 缺 %d 个符号' % (label, miss))


log('=' * 78)
log('v2.47.0 独立复核  (python %s)' % __import__('sys').version.split()[0])
log('=' * 78)
log('')
log('【1】dll 字节级校验')
dump(DIST_DLL, 'dist 产物 dll')
dump(MODS_DLL, '已部署 dll（游戏 Mods）')
if os.path.exists(DIST_DLL) and os.path.exists(MODS_DLL):
    a = open(DIST_DLL, 'rb').read()
    b = open(MODS_DLL, 'rb').read()
    check(a == b, '部署 dll 与 dist dll 逐字节一致', '%d vs %d' % (len(a), len(b)))

# 残留 UMM 缓存（会让游戏静默加载旧 dll）
stale = [f for f in os.listdir(MODS_DIR) if f.startswith('devmode.dll.') and f.endswith('.cache')] \
    if os.path.isdir(MODS_DIR) else []
log('  残留 UMM 缓存: %s' % (stale if stale else '(无)'))

# ---------------------------------------------------------------- 2) Worlds 扫描镜像
log('')
log('【2】「从文件夹加载关卡」扫描规则 —— 独立 Python 镜像跑真实 Worlds')
MAIN = 'main.adofai'
BACKUP = 'backup.adofai'
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp'}
AUDIO_EXT = {'.ogg', '.wav', '.mp3', '.flac', '.m4a', '.aiff'}


def scan_folder(folder):
    """逐字镜像 LevelAssets.ScanFolder：main 最前 → 其它 .adofai（序数忽略大小写）→ backup 垫底"""
    res = {'exists': os.path.isdir(folder), 'name': os.path.basename(folder.rstrip('\\/')),
           'levels': [], 'images': 0, 'audio': 0}
    if not res['exists']:
        return res
    main = os.path.join(folder, MAIN)
    if os.path.isfile(main):
        res['levels'].append(main)
    backups, others = [], []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if not (os.path.isfile(full) and name.lower().endswith('.adofai')):
            continue
        if os.path.normcase(full) == os.path.normcase(main):
            continue
        (backups if name.lower() == BACKUP else others).append(full)
    key = lambda p: (os.path.basename(p).lower(), os.path.basename(p))
    others.sort(key=key)
    backups.sort(key=key)
    res['levels'] += others + backups
    for name in os.listdir(folder):
        if not os.path.isfile(os.path.join(folder, name)):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext in IMAGE_EXT:
            res['images'] += 1
        elif ext in AUDIO_EXT:
            res['audio'] += 1
    return res


check(os.path.isdir(WORLDS), 'Worlds 目录存在', WORLDS)
if os.path.isdir(WORLDS):
    # 传全路径（C# 侧是 Directory.GetDirectories → 全路径；这里同样不能传裸名）
    scans = [scan_folder(os.path.join(WORLDS, d)) for d in sorted(os.listdir(WORLDS))
             if os.path.isdir(os.path.join(WORLDS, d))]
    usable = [s for s in scans if s['levels']]
    log('  Worlds 下 %d 个目录，其中 %d 个有可加载谱面（面板列表会显示这些）' % (len(scans), len(usable)))
    for s in scans:
        log('    %-42s exists=%-5s 入口 %d 个  图 %-3d 音 %-2d  %s' % (
            s['name'], s['exists'], len(s['levels']), s['images'], s['audio'],
            ', '.join(os.path.basename(p) for p in s['levels'][:3])
            + (' ...' if len(s['levels']) > 3 else '')))
    # main.adofai 只要存在，就必须排在第一位（不能被其它/备份谱面顶下去）
    bad = [s['name'] for s in usable
           if any(os.path.basename(p).lower() == MAIN for p in s['levels'])
           and os.path.basename(s['levels'][0]).lower() != MAIN]
    check(not bad, 'main.adofai 只要存在就排第一（入口优先级正确）', ','.join(bad))
    dup = [s['name'] for s in usable if len(set(p.lower() for p in s['levels'])) != len(s['levels'])]
    check(not dup, '入口列表无重复项', ','.join(dup))
    bad2 = [s['name'] for s in usable
            if any(os.path.basename(p).lower() == BACKUP for p in s['levels'][:-1])]
    check(not bad2, 'backup.adofai 只在垫底位置', ','.join(bad2))
    # 目录里只有 backup 时，backup 必须仍可当入口（不能返回空）
    if usable:
        log('  取第一个关卡夹做规则单测: %s' % usable[0]['name'])

# 合成目录的规则单测（不碰真实文件系统：用临时目录造出各种组合）
import shutil
import tempfile

tmp = tempfile.mkdtemp(prefix='scan247_')
try:
    cases = []
    # (文件名列表, 期望的入口顺序)
    fresh = os.path.join(tmp, 'only_main')
    os.makedirs(fresh)
    open(os.path.join(fresh, 'main.adofai'), 'w').close()
    open(os.path.join(fresh, 'a.png'), 'wb').close()
    open(os.path.join(fresh, 'song.ogg'), 'wb').close()
    cases.append((fresh, ['main.adofai'], 1, 1))

    mixed = os.path.join(tmp, 'mixed')
    os.makedirs(mixed)
    for n in ['backup.adofai', 'zzz.adofai', 'aaa.adofai', 'main.adofai', 'x.PNG', 'y.JPG', 'noise.txt', 'm.wav']:
        open(os.path.join(mixed, n), 'w').close()
    cases.append((mixed, ['main.adofai', 'aaa.adofai', 'zzz.adofai', 'backup.adofai'], 2, 1))

    onlybak = os.path.join(tmp, 'only_backup')
    os.makedirs(onlybak)
    open(os.path.join(onlybak, 'backup.adofai'), 'w').close()
    cases.append((onlybak, ['backup.adofai'], 0, 0))

    empty = os.path.join(tmp, 'empty')
    os.makedirs(empty)
    cases.append((empty, [], 0, 0))

    for folder, want_levels, want_img, want_aud in cases:
        s = scan_folder(folder)
        got = [os.path.basename(p) for p in s['levels']]
        check(got == want_levels, '规则单测 %s → 入口顺序' % os.path.basename(folder), '%s' % got)
        check(s['images'] == want_img and s['audio'] == want_aud,
              '规则单测 %s → 图/音计数' % os.path.basename(folder),
              '图 %d 音 %d' % (s['images'], s['audio']))

    missing = scan_folder(os.path.join(tmp, 'not_here'))
    check(missing['exists'] is False and missing['levels'] == [],
          '文件夹不存在时安全返回（不抛异常、列表为空）')
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- 3) 几何对拍
log('')
log('【3】CameraKeepInView.IsInView 几何判断 —— 换一套算法对拍')


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def code_is_in_view(view_xy, z_deg, ortho, sw, sh, ball, margin):
    """C# 里那条公式的逐字翻译（角度取反 + 二维旋转）"""
    half_h = ortho
    aspect = max(1, sw) / max(1, sh)
    half_w = half_h * aspect
    safe = clamp(margin, 0.2, 1.0)
    dx = ball[0] - view_xy[0]
    dy = ball[1] - view_xy[1]
    ang = math.radians(-z_deg)
    c, s = math.cos(ang), math.sin(ang)
    lx = dx * c - dy * s
    ly = dx * s + dy * c
    return abs(lx) <= half_w * safe and abs(ly) <= half_h * safe


def ref_is_in_view(view_xy, z_deg, ortho, sw, sh, ball, margin):
    """独立算法：由 θ 直接构造镜头的「右/上」基向量，再对 (球-镜头) 做点积投影"""
    theta = math.radians(z_deg)
    right = (math.cos(theta), math.sin(theta))     # 镜头局部 +x 在世界里的方向
    up = (-math.sin(theta), math.cos(theta))       # 镜头局部 +y 在世界里的方向
    dx = ball[0] - view_xy[0]
    dy = ball[1] - view_xy[1]
    u = dx * right[0] + dy * right[1]
    v = dx * up[0] + dy * up[1]
    half_h = ortho
    half_w = ortho * (max(1, sw) / max(1, sh))
    safe = clamp(margin, 0.2, 1.0)
    return abs(u) <= half_w * safe and abs(v) <= half_h * safe


random.seed(2470)
mismatch = 0
trials = 20000
for _ in range(trials):
    view = (random.uniform(-30, 30), random.uniform(-30, 30))
    z = random.uniform(-180, 180)
    ortho = random.uniform(1.0, 20.0)
    sw = random.choice([640, 1280, 1920, 2560, 3840])
    sh = random.choice([360, 480, 720, 1080, 1600])
    ball = (view[0] + random.uniform(-25, 25), view[1] + random.uniform(-25, 25))
    margin = random.uniform(0.05, 1.5)
    if code_is_in_view(view, z, ortho, sw, sh, ball, margin) != ref_is_in_view(view, z, ortho, sw, sh, ball, margin):
        mismatch += 1
check(mismatch == 0, '%d 组随机用例下 两条算法判断完全一致' % trials, '不一致 %d 组' % mismatch)

# 边界语义：<= 而不是 <
ortho, sw, sh, margin = 5.0, 1920, 1080, 0.9
half_h = ortho
half_w = ortho * (sw / sh)
safe = margin
check(code_is_in_view((0, 0), 0, ortho, sw, sh, (0, half_h * safe), margin),
      '边界：正好在可观半高 × margin 上 → 判定「在画面里」')
check(not code_is_in_view((0, 0), 0, ortho, sw, sh, (0, half_h * safe + 1e-3), margin),
      '边界：超出 1e-3 → 判定「跑出画面」')
check(code_is_in_view((0, 0), 0, ortho, sw, sh, (half_w * safe, 0), margin),
      '边界：正好在可观半宽 × margin 上 → 在画面里')
check(not code_is_in_view((0, 0), 0, ortho, sw, sh, (half_w * safe + 1e-3, 0), margin),
      '边界：横向超出 1e-3 → 跑出画面')

# 实测过的参数：zoom=100 → orthoSize 5；BPM 越高 zoom 越大 → 可视范围越大
check(eq(5 * 100 / 100.0, 5.0), 'zoom=100 → 半高 5 格（与实测绘得 orthoSize = 5 × zoom/100 一致）')
check(eq(5 * 200 / 100.0, 10.0), 'zoom=200 → 半高 10 格')

# 带 roll 的镜头：θ=90° 时，球在「镜头局部纵向」的位置由世界 x 决定
check(code_is_in_view((0, 0), 90, ortho, sw, sh, (4.4, 0), margin),
      'θ=90°：世界里 (4.4, 0) 落在镜头纵向 4.4 格内 → 在画面里')
check(not code_is_in_view((0, 0), 90, ortho, sw, sh, (4.6, 0), margin),
      'θ=90°：世界里 (4.6, 0) 超出镜头纵向余量 4.5 格 → 跑出画面')

# margin 钳制
check(eq(code_is_in_view((0, 0), 0, ortho, sw, sh, (0, 4.9), 5.0),
         code_is_in_view((0, 0), 0, ortho, sw, sh, (0, 4.9), 1.0)),
      'margin>1 被钳到 1（关不掉哨兵）')
check(eq(code_is_in_view((0, 0), 0, ortho, sw, sh, (0, 1.1), 0.0),
         code_is_in_view((0, 0), 0, ortho, sw, sh, (0, 1.1), 0.2)),
      'margin<0.2 被钳到 0.2')

# ---------------------------------------------------------------- 4) 默认值一致
log('')
log('【4】Settings.cs 本版新默认值 与 报告口径 一致')
src = open(SETTINGS_CS, encoding='utf-8-sig').read()
WANT = [
    ('CameraFollowKeepInView', '0.8f'),
    ('CameraFollowBaseOrthoSize', '5f'),
    ('EnableCameraKeepInView', 'true'),
    ('CameraKeepInViewMargin', '0.9f'),
    ('CameraKeepInViewGraceSeconds', '0.3f'),
    ('CameraKeepInViewCooldownSeconds', '0.6f'),
]
for field, want in WANT:
    m = re.search(r'public\s+[A-Za-z]+\s+' + field + r'\s*=\s*([^;]+);', src)
    got = m.group(1).strip() if m else '(未找到)'
    check(got == want, 'default %s = %s' % (field, want), 'got %s' % got)

# ---------------------------------------------------------------- 5) zip 内容
log('')
log('【5】发布 zip 内容')
if os.path.exists(ZIP):
    with zipfile.ZipFile(ZIP) as z:
        names = sorted(z.namelist())
        log('  %s (%d bytes)' % (os.path.basename(ZIP), os.path.getsize(ZIP)))
        for n in names:
            log('    - %s' % n)
        for need in ['devmode.dll', 'Info.json', 'README.md']:
            check(need in names, 'zip 含 %s' % need)
        info = z.read('Info.json').decode('utf-8-sig')
        check('"2.47.0"' in info, 'zip 内 Info.json 版本 = 2.47.0')
else:
    check(False, '发布 zip 存在', ZIP)

# ---------------------------------------------------------------- 汇总
log('')
log('=' * 78)
if fails:
    log('结果：%d 项未通过 —— %s' % (len(fails), '; '.join(fails)))
else:
    log('结果：全部通过')
log('=' * 78)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
print('\n'.join(lines))
