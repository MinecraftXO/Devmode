# -*- coding: utf-8 -*-
"""把 verify_deploy.ps1 里那条过期的字符串检查（'未变 已生成跟球运镜' 早已改文案，永远 missing）
换成当前真实存在的文案，避免每次校验都有一条无意义的 missing。"""
import os
import traceback

P = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\verify_deploy.ps1'
STATUS = r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_patchvd247b_status.txt'

TRY = [
    ("@{ name = 'old string 未变 已生成跟球运镜'; bytes = $utf16.GetBytes('未变 已生成跟球运镜') }",
     "@{ name = 'v2.47 跟球运镜报告文案';        bytes = $utf16.GetBytes('已生成跟球运镜：接管') }"),
]


def main():
    text = open(P, 'rb').read().decode('utf-8-sig')
    done = []
    for old, new in TRY:
        if new.split("'")[1] in text:
            done.append('already: ' + new.split("'")[1])
            continue
        if old not in text:
            raise RuntimeError('找不到待替换行: ' + old)
        text = text.replace(old, new)
        done.append('replaced -> ' + new.split("'")[1])
    open(P, 'wb').write(b'\xef\xbb\xbf' + text.encode('utf-8'))
    return 'OK %d bytes\n' % os.path.getsize(P) + '\n'.join(done)


try:
    msg = main()
except Exception:
    msg = 'ERROR\n' + traceback.format_exc()
open(STATUS, 'w', encoding='utf-8').write(msg)
print(msg)
