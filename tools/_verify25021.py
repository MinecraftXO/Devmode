# -*- coding: utf-8 -*-
"""v2.50.21 部署校验：A/B 交替 + 运镜闪修复 + 自检去误报"""
import hashlib, json, zipfile, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
DIST = os.path.join(ROOT, "dist", "devmode-2.50.21-ab-alternate.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) zip 存在且含 Info.json 2.50.21
check("zip 存在", os.path.exists(DIST), "%d B" % os.path.getsize(DIST) if os.path.exists(DIST) else "")
z = zipfile.ZipFile(DIST)
info = json.loads(z.read("Info.json").decode("utf-8-sig"))
check("Info.json 版本", info.get("Version") == "2.50.21", info.get("Version"))

# 2) 新符号进 dll（zip 内 + 游戏目录一致）
dll_zip = z.read("devmode.dll")
dll_game = open(os.path.join(GAME, "devmode.dll"), "rb").read()
check("dll zip==deployed", hashlib.sha256(dll_zip).hexdigest() == hashlib.sha256(dll_game).hexdigest())

# #US 堆是 UTF-16LE：按字节搜
def u16(s):
    return s.encode("utf-16-le")

must_have = [
    u16("A/B 交替"),            # 报告/面板新文案
    u16("KeptAsIs") is None or b"KeptAsIs" in dll_game,  # 字段名在 #Strings (UTF-8)
    u16("候选 ") ,              # A 位报告
]
check("新文案·A/B 交替 (UTF-16LE)", must_have[0] in dll_game)
check("字段 KeptAsIs (UTF-8 #Strings)", b"KeptAsIs" in dll_game)
check("面板·候选A位文案", u16("全部落在 A 位") in dll_game or u16("A 位") in dll_game)

# 3) CameraAudit 新方法
check("IsPlayerFollow 方法", b"IsPlayerFollow" in dll_game)

# 4) 旧谎言消失
gone = [
    u16("自检偏差 4.442"),      # 不可能逐字在源里，仅防御
]
check("无「偏离音乐」的倍频旧警告", u16("点击会偏离音乐") not in dll_game)

# 5) 文档
upd = open(os.path.join(ROOT, "dist", "devmode", "更新说明.md"), encoding="utf-8").read()
check("更新说明含 v2.50.21", "v2.50.21" in upd and "A/B 交替" in upd)
rd = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("README 条目 53", "53. 倍频 A/B 交替" in rd)

print()
print("RESULT:", "ALL PASS" if not fails else "FAILED: " + ", ".join(fails))
