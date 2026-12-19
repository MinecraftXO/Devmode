# -*- coding: utf-8 -*-
import json
W = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
raw = open(W,'rb').read().decode('utf-8-sig', errors='replace')
d = json.loads(raw, strict=False)
print("顶层键:", list(d.keys()))
print()
for k in ('bpm','offset','song','artist','author','difficulty','version','legacySpriteTiles','pathData','angleData'):
    v = d.get(k, '<缺失>')
    if k in ('angleData','pathData') and isinstance(v, list):
        print("  %-24s len=%d 前5=%s" % (k, len(v), v[:5]))
    elif isinstance(v,str) and len(v)>60:
        print("  %-24s %r..." % (k, v[:60]))
    else:
        print("  %-24s %r" % (k, v))
