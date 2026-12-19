# -*- coding: utf-8 -*-
"""v2.50.43 部署校验：Tile 数组格式修复（startTile/endTile 必须是 [N,"Start"] 不是 "(N,Start)"）。
dll 层面：确认旧字符串拼接字面量消失、新字面量在；产物层面：扫描 Worlds 下提取产物无坏格式残留。"""
import hashlib, os, json

dll = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
data = open(dll, 'rb').read()
print("size", len(data), "sha256", hashlib.sha256(data).hexdigest().upper())

# 旧格式拼接字面量 "(,Start)" 相关片段（UTF-16LE）
old1 = '(,Start)'.encode('utf-16-le')
old2 = ',Start)'.encode('utf-16-le')
new = ',"Start"]'.encode('utf-16-le')
checks = [
    ("old '(,Start)' gone", old1 not in data),
    ("old ',Start)' gone  ", old2 not in data),
    ("new ',”Start”]' present", new in data),
]
miss = 0
for name, ok in checks:
    miss += (not ok)
    print(("OK " if ok else "MISS"), name)

# 产物扫描
worlds = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
bad_total = 0
for d in sorted(os.listdir(worlds)):
    p = os.path.join(worlds, d, "main.adofai")
    if os.path.isfile(p):
        raw = open(p, encoding='utf-8-sig', errors='ignore').read()
        n = raw.count('"startTile":"(') + raw.count('"endTile":"(')
        if n:
            bad_total += n
            print("BAD product:", d, n)
print("products bad tiles:", bad_total)
print("RESULT:", "PASS" if miss == 0 and bad_total == 0 else "FAIL")
