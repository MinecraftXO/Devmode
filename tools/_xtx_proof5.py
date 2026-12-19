# -*- coding: utf-8 -*-
import json
W = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds/XT-X/main.adofai"
d = json.loads(open(W,'rb').read().decode('utf-8-sig', errors='replace'), strict=False)
print("settings:", json.dumps(d['settings'], ensure_ascii=False)[:600])
pd = d['pathData']
print("pathData len:", len(pd))
from collections import Counter
print("字符分布:", Counter(pd).most_common())
