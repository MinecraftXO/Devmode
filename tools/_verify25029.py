# -*- coding: utf-8 -*-
"""v2.50.29 校验：恢复的四个基础页选项 + 三球区删掉的四个选项"""
import io, os, sys

OK = []
BAD = []

def check(name, cond, detail=""):
    (OK if cond else BAD).append(name + (" " + detail if detail and not cond else ""))

GAME = r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode"
PROJ = r"C:/Users/miden/Documents/ChatGPT/冰与火devmod"

# 1) 部署版本
info = io.open(os.path.join(GAME, "Info.json"), "r", encoding="utf-8-sig").read()
check("deployed version 2.50.29", '"2.50.29"' in info)

# 2) DLL 中文字面量（#US 堆 = UTF-16LE）
raw = open(os.path.join(GAME, "devmode.dll"), "rb").read()

def u16(s):
    return s.encode("utf-16-le")

# 恢复的基础页选项
for lit in ["旧版自动播放", "开启 Debug", "修改右上角游戏标题", "愚人节：方块", "愚人节：漩涡",
            "立方体模式，仅视觉", "轨道螺旋方向反转"]:
    check("dll restored literal: " + lit, u16(lit) in raw)

# 3) 源码层面确认三球区四个选项不再出现在面板绘制里
main_src = io.open(os.path.join(PROJ, "src/Main.cs"), "r", encoding="utf-8").read()
# 面板 Toggle 调用必须不存在（字段/管线逻辑仍可用）
check("panel: no 圆弧重铺 toggle", 'Toggle(Settings.EnableRegionRegularize' not in main_src)
check("panel: no TrackUntangle toggle", 'Toggle(Settings.EnableTrackUntangle' not in main_src)
check("panel: no CameraAdaptLayout toggle", 'Toggle(Settings.CameraAdaptLayout' not in main_src)
check("panel: no AuthorPerfFollowBall toggle", 'Toggle(Settings.AuthorPerfFollowBall' not in main_src)
check("panel: no UntangleMirrorOnly toggle", 'Toggle(Settings.UntangleMirrorOnly' not in main_src)
# 但管线仍在（功能没删）
check("pipeline: TrackUntangle still wired", "Settings.EnableTrackUntangle && tileCountAfter" in main_src)
check("pipeline: UntangleMirrorOnly still wired", "MirrorOnly = Settings.UntangleMirrorOnly" in main_src)

# 4) dll 功能符号仍在（面板隐藏 ≠ 功能删除）
for sym in [b"EnableRegionRegularize", b"EnableTrackUntangle", b"CameraAdaptLayout",
            b"AuthorPerfFollowBall", b"UntangleMirrorOnly"]:
    check("dll symbol kept: " + sym.decode(), sym in raw)

# 5) 产物存在
z = os.path.join(PROJ, "dist", "devmode-2.50.29-panel-restore.zip")
check("artifact zip exists", os.path.exists(z), z)
if os.path.exists(z):
    check("artifact size sane", os.path.getsize(z) > 150000, str(os.path.getsize(z)) + " B")

print("PASS %d / FAIL %d" % (len(OK), len(BAD)))
for b in BAD:
    print("FAIL:", b)
sys.exit(1 if BAD else 0)
