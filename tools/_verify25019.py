# -*- coding: utf-8 -*-
"""v2.50.19 部署校验：新符号(UTF-8 标识符) + 新字符串字面量(UTF-16LE) + built==deployed SHA256。"""
import hashlib, glob, os, sys

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
dep = os.path.join(GAME, "devmode.dll")
built = glob.glob(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist\devmode\devmode.dll")[0]

dep_b = open(dep, "rb").read()
built_b = open(built, "rb").read()

def u8(s): return s.encode("utf-8")
def u16(s): return s.encode("utf-16-le")

checks = [
    # 标识符（#Strings 堆，UTF-8）
    ("字段 RegionRegularizeDefaultOffMigrated", u8("RegionRegularizeDefaultOffMigrated"), True),
    # 字符串字面量（#US 堆，UTF-16LE）——注释不进 dll，断言必须用运行时字面量
    ("迁移日志串（已把「圆弧重铺」默认关闭）", u16("已把「圆弧重铺」默认关闭"), True),
    ("面板：圆弧重铺（默认关）", u16("圆弧重铺（默认关）"), True),
    ("面板：要节奏和音乐严格对齐就别开", u16("要节奏和音乐严格对齐就别开"), True),
    ("结果消息：这几段的对拍会相对音乐偏移", u16("这几段的对拍会相对音乐偏移"), True),
    # 旧谎言文案必须已移除（结尾 0x00 终止符一起搜，避免前缀误伤）
    ("旧文案「格数 / 节拍 / 前后衔接逐格精确不变」应已删除", u16("格数 / 节拍 / 前后衔接逐格精确不变") + b"\x00", False),
    ("旧文案「每格节拍一个不动」应已删除", u16("每格节拍一个不动") + b"\x00", False),
]

ok = True
for name, pat, want in checks:
    hit = pat in dep_b
    good = (hit == want)
    ok &= good
    print(("PASS " if good else "FAIL ") + name + (" [FOUND]" if hit else " [missing]"))

h1 = hashlib.sha256(built_b).hexdigest()
h2 = hashlib.sha256(dep_b).hexdigest()
print(("PASS " if h1 == h2 else "FAIL ") + "built==deployed SHA256 " + h1[:16])
ok &= (h1 == h2)
print("ALL PASS" if ok else "HAS FAILURES")
sys.exit(0 if ok else 1)
