# -*- coding: utf-8 -*-
"""v2.50.16 校验：运镜缓动全线自然化（InOutQuad）。"""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_BUILT = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
DLL_DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
ZIP_PATH = os.path.join(ROOT, "dist", "devmode-2.50.16-update.zip")

results = []


def check(name, ok):
    results.append((name, bool(ok)))


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


info = open(os.path.join(ROOT, "Info.json"), encoding="utf-8-sig").read()
check("Info.json 版本 = 2.50.16", '"Version": "2.50.16"' in info)

# 源码断言（注释/局部量不进 dll）
for path, needle, name in [
    ("src/CameraAudit.cs", 'internal string TransitionEase = "InOutQuad";', "CameraAudit 过渡缓动 InOutQuad"),
    ("src/TrackDensityAnimator.cs", '{ "ease", "InOutQuad" },', "堆叠运镜缓动 InOutQuad"),
    ("src/PlanetConverter.cs", 'GameBindings.SetActionValue(action, "ease", "InOutQuad");', "彻底跟球回锚缓动 InOutQuad"),
    ("src/CameraFollowGenerator.cs", '{ "ease", "InOutQuad" },', "换算期跟球周期事件缓动 InOutQuad"),
]:
    src = open(os.path.join(ROOT, path), encoding="utf-8").read()
    check(name, needle in src)
# 旧的 Linear MoveCamera 缓动只应剩 floor0 初始化一处（duration=0，瞬时接管，缓动无意义）
src_cag = open(os.path.join(ROOT, "src", "CameraFollowGenerator.cs"), encoding="utf-8").read()
check("CameraFollowGenerator ease 共 2 处", src_cag.count('"ease"') == 2)
check("CameraFollowGenerator 仅剩初始化一处 Linear", src_cag.count('"ease", "Linear"') == 1)

# dll：InOutQuad 字面量（#US 堆 UTF-16LE）
raw = open(DLL_BUILT, "rb").read()
check("dll UTF-16LE 字面量 InOutQuad", "InOutQuad".encode("utf-16-le") in raw)

check("built == deployed (SHA256)", sha256(DLL_BUILT) == sha256(DLL_DEPLOYED))
check("更新包存在", os.path.exists(ZIP_PATH))

fails = [n for n, ok in results if not ok]
for n, ok in results:
    print(("PASS " if ok else "FAIL ") + n)
print("===", "ALL PASS" if not fails else str(len(fails)) + " FAIL")
raise SystemExit(0 if not fails else 1)
