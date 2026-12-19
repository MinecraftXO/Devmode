# -*- coding: utf-8 -*-
"""把 v2.47.0 的新符号检查追加进 tools/verify_deploy.ps1（保持 UTF-8 BOM，保住里面的中文）。"""
import io
import os
import traceback

P = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\verify_deploy.ps1'
STATUS = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_patchvd247_status.txt'


def main():
    raw = open(P, 'rb').read()
    text = raw.decode('utf-8-sig')

    ADD = """  ,@{ name = 'v2.47 CN 从文件夹加载关卡'; bytes = $utf16.GetBytes('从文件夹加载关卡') }
  ,@{ name = 'v2.47 CN 先把文件夹建好';   bytes = $utf16.GetBytes('先把文件夹建好') }
  ,@{ name = 'v2.47 CN 加载该文件夹里的谱面'; bytes = $utf16.GetBytes('加载该文件夹里的谱面') }
  ,@{ name = 'v2.47 CN 刷新 Worlds 关卡夹列表'; bytes = $utf16.GetBytes('刷新 Worlds 关卡夹列表') }
  ,@{ name = 'v2.47 CN 球跑出画面就把镜头拉回球'; bytes = $utf16.GetBytes('球跑出画面就把镜头拉回球') }
  ,@{ name = 'v2.47 CN 已把镜头拉回球';   bytes = $utf16.GetBytes('已把镜头拉回球') }
  ,@{ name = 'v2.47 CN 这个文件夹里没有 .adofai 谱面'; bytes = $utf16.GetBytes('这个文件夹里没有 .adofai 谱面：') }
  ,@{ name = 'v2.47 method LoadLevelFromFolder'; bytes = $utf8.GetBytes('LoadLevelFromFolder') }
  ,@{ name = 'v2.47 method EnsureLoadFolderList'; bytes = $utf8.GetBytes('EnsureLoadFolderList') }
  ,@{ name = 'v2.47 method ScanFolder';          bytes = $utf8.GetBytes('ScanFolder') }
  ,@{ name = 'v2.47 nested class FolderScan';    bytes = $utf8.GetBytes('FolderScan') }
  ,@{ name = 'v2.47 field LoadLevelFolderPath';  bytes = $utf8.GetBytes('LoadLevelFolderPath') }
  ,@{ name = 'v2.47 field EnableCameraKeepInView'; bytes = $utf8.GetBytes('EnableCameraKeepInView') }
  ,@{ name = 'v2.47 field CameraKeepInViewMargin'; bytes = $utf8.GetBytes('CameraKeepInViewMargin') }
  ,@{ name = 'v2.47 field CameraFollowKeepInView'; bytes = $utf8.GetBytes('CameraFollowKeepInView') }
  ,@{ name = 'v2.47 class CameraKeepInView';     bytes = $utf8.GetBytes('CameraKeepInView') }
  ,@{ name = 'v2.47 method IsInView';            bytes = $utf8.GetBytes('IsInView') }
  ,@{ name = 'v2.47 patch CameraKeepInViewPatch'; bytes = $utf8.GetBytes('CameraKeepInViewPatch') }
  ,@{ name = 'v2.47 反射名 UpdateFollowCam';     bytes = $utf16.GetBytes('UpdateFollowCam') }
  ,@{ name = 'v2.47 未误删 RdInputWentDownBlockPatch'; bytes = $utf8.GetBytes('RdInputWentDownBlockPatch') }
"""

    nl = '\r\n' if '\r\n' in text else '\n'
    marker = nl + ')' + nl + 'foreach ($c in $checks)'
    if text.count(marker) != 1:
        raise RuntimeError('marker 出现 %d 次 (nl=%r)' % (text.count(marker), nl))
    if 'v2.47 method ScanFolder' in text:
        return 'ALREADY PATCHED'
    add = nl.join(ADD.split('\n'))
    text = text.replace(marker, nl + add + ')' + nl + 'foreach ($c in $checks)')
    open(P, 'wb').write(b'\xef\xbb\xbf' + text.encode('utf-8'))
    return 'PATCHED, %d bytes (nl=%r)' % (os.path.getsize(P), nl)


try:
    msg = main()
except Exception:
    msg = 'ERROR\n' + traceback.format_exc()

open(STATUS, 'w', encoding='utf-8').write(msg)
print(msg)

