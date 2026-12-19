# -*- coding: utf-8 -*-
"""部署校验（v2.42.0）：清 UMM 缓存 + 以字节子序列确认新符号真的进了 dll。

中文串在元数据 #US 堆里是 UTF-16LE，类名/成员名在 #Strings 堆里是 UTF-8 ——
用字节子序列查找（先 Read-bytes 再 in 判断），不要用整串 Unicode/UTF-8 解码后 IndexOf（偏移可能错位）。
"""
import os, sys, glob

GAME = r'D:\steam\steamapps\common\A Dance of Fire and Ice'
MOD = os.path.join(GAME, 'Mods', 'devmode')

# (标签, 编码, 期望文本)
WANT = [
    ('后台开始', 'u16', '轨道整理已在后台开始'),
    ('整理完成', 'u16', '轨道整理完成：'),
    ('未改动', 'u16', '轨道整理未改动：'),
    ('开局不设视角', 'u16', '开局不设视角、从第 '),
    ('迁移下限', 'u16', '已把跟球运镜的视角下限从旧默认值 50 迁移到 125'),
    ('清理空夹', 'u16', '已清理这次创建但没写成功的空关卡夹'),
    ('兜底谱面', 'u16', '已写出兜底谱面'),
    ('类LevelUntangler', 'u8', 'LevelUntangler'),
    ('TickUntangleJob', 'u8', 'TickUntangleJob'),
    ('FinishUntangleJob', 'u8', 'FinishUntangleJob'),
    ('ReplaceAngleData', 'u8', 'ReplaceAngleData'),
    ('CollectEventFloors', 'u8', 'CollectEventFloors'),
    ('CopyAssets', 'u8', 'CopyAssets'),
    ('设置EnableTrackUntangle', 'u8', 'EnableTrackUntangle'),
    ('设置UntangleMaxSeconds', 'u8', 'UntangleMaxSeconds'),
    ('设置CameraFollowZoomWaitFirstSpeed', 'u8', 'CameraFollowZoomWaitFirstSpeed'),
    ('设置CameraFollowZoomMinMigrated', 'u8', 'CameraFollowZoomMinMigrated'),
    ('旧串应已消失(已排队重载)', 'u16', '已排队重载'),
]

def main():
    dll = os.path.join(MOD, 'devmode.dll')
    if not os.path.exists(dll):
        print('FAIL: 找不到 ' + dll)
        return 1
    print('dll = %s  (%d bytes)' % (dll, os.path.getsize(dll)))
    data = open(dll, 'rb').read()
    ok = 0
    bad = []
    for label, enc, text in WANT:
        if enc == 'u16':
            needle = text.encode('utf-16-le')
            hit = needle in data
            if label.startswith('旧串应已消失'):
                hit = not hit
        else:
            hit = text.encode('utf-8') in data
        print('  %-38s %s' % (label, 'HIT' if hit else 'MISS'))
        if hit:
            ok += 1
        else:
            bad.append(label)

    print('=== UMM 缓存 ===')
    caches = glob.glob(os.path.join(MOD, 'devmode.dll.*.cache'))
    for c in caches:
        try:
            os.remove(c)
            print('  已删 ' + os.path.basename(c))
        except Exception as e:
            print('  删不掉 %s: %s' % (c, e))
    if not caches:
        print('  无缓存残留')

    print('RESULT %d/%d' % (ok, len(WANT)))
    if bad:
        print('MISSING: ' + ', '.join(bad))
        return 1
    print('PASS: 新符号全部命中')
    return 0

if __name__ == '__main__':
    sys.exit(main())
