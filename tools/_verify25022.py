# -*- coding: utf-8 -*-
"""v2.50.22 部署校验：导出 zip 弹「另存为」对话框"""
import hashlib, json, zipfile, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
DIST = os.path.join(ROOT, "dist", "devmode-2.50.22-save-dialog.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("  " + detail if detail else ""))
    if not ok:
        fails.append(name)

check("zip 存在", os.path.exists(DIST), "%d B" % os.path.getsize(DIST) if os.path.exists(DIST) else "")
z = zipfile.ZipFile(DIST)
info = json.loads(z.read("Info.json").decode("utf-8-sig"))
check("Info.json 版本", info.get("Version") == "2.50.22", info.get("Version"))

dll_zip = z.read("devmode.dll")
dll_game = open(os.path.join(GAME, "devmode.dll"), "rb").read()
check("dll zip==deployed", hashlib.sha256(dll_zip).hexdigest() == hashlib.sha256(dll_game).hexdigest())

def u16(s):
    return s.encode("utf-16-le")
def u8(s):
    return s.encode("utf-8")

# 新符号：类型名/方法名（UTF-8 #Strings）+ 字符串字面量（UTF-16LE #US）
check("SaveFileDialog 类型 (UTF-8)", u8("SaveFileDialog") in dll_game)
check("GetSaveFileNameW P/Invoke 名 (UTF-8)", u8("GetSaveFileNameW") in dll_game)
check("comdlg32.dll (UTF-8)", u8("comdlg32.dll") in dll_game)
check("对话框标题字面量 (UTF-16LE)", u16("导出关卡 zip —— 选择保存位置") in dll_game)
check("默认文件名后缀 (UTF-16LE)", u16("_pack.zip") in dll_game)
check("取消提示 (UTF-16LE)", u16("已取消导出") in dll_game)
check("面板按钮新文案 (UTF-16LE)", u16("弹窗选保存位置") in dll_game)

upd = open(os.path.join(ROOT, "dist", "devmode", "更新说明.md"), encoding="utf-8").read()
check("更新说明含 v2.50.22", "v2.50.22" in upd and "另存为" in upd)
rd = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
check("README 条目 54", "54. 导出 zip 弹「另存为」" in rd)

print()
print("RESULT:", "ALL PASS" if not fails else "FAILED: " + ", ".join(fails))
