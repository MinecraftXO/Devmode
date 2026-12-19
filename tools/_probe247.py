# -*- coding: utf-8 -*-
import os

W = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds'
MAIN = 'main.adofai'
BACKUP = 'backup.adofai'
IMAGE_EXT = {'.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp'}
AUDIO_EXT = {'.ogg', '.wav', '.mp3', '.flac', '.m4a', '.aiff'}
out = []


def scan_folder(folder):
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


for d in sorted(os.listdir(W)):
    p = os.path.join(W, d)
    if not os.path.isdir(p):
        out.append('%-42s [FILE]' % d)
        continue
    s = scan_folder(p)
    out.append('%-42s isdir=%s isfile(main)=%s n_levels=%d img=%d aud=%d' % (
        d, os.path.isdir(p), os.path.isfile(os.path.join(p, MAIN)), len(s['levels']), s['images'], s['audio']))
    for lv in s['levels']:
        out.append('        -> ' + os.path.basename(lv))

open(r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_probe247.txt', 'w', encoding='utf-8').write('\n'.join(out))
