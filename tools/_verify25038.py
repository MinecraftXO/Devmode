# -*- coding: utf-8 -*-
"""v2.50.38 部署校验：官谱提取 -> Worlds 正式关卡（不再是时间戳副本）。

校验部署到游戏 Mods/devmode/devmode.dll 的那份 dll：
- 字符串字面量（#US 堆，UTF-16LE 字节模式）
- 类型/成员名（#Strings 堆，UTF-8 字节模式）
并比对 built == deployed 的 SHA256。
"""
import hashlib
import glob
import os
import sys

GAME = r"D:\steam\steamappss\common\A Dance of Fire and Ice"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
BUILT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "dist", "devmode", "devmode.dll")

# (描述, 字节模式)
U16_CHECKS = [
    ("新按钮文案", "把当前官谱提取成关卡库关卡并打开编辑".encode("utf-16-le")),
    ("状态: 已提取到关卡库", "已提取到关卡库 Worlds\\".encode("utf-16-le")),
    ("状态: 提取到关卡库失败", "提取到关卡库失败".encode("utf-16-le")),
    ("状态: 不再是可提取的官谱场景", "当前不是可提取的官谱场景，未提取。".encode("utf-16-le")),
    ("旧文案已删: 打开当前特殊官谱编辑副本", "打开当前特殊官谱 / 新宇宙基础谱面编辑副本".encode("utf-16-le")),
    ("暂存目录名保留", "OfficialEditorCopies".encode("utf-16-le")),
    ("日志: 装饰隐藏", "个装饰覆盖面积".encode("utf-16-le")),
]

U8_CHECKS = [
    ("类型 Main", b"Main"),
    ("类型 OfficialEditorService", b"OfficialEditorService"),
    ("类型 LevelAssets", b"LevelAssets"),
    ("方法 MarkNextLevelAsCustom", b"MarkNextLevelAsCustom"),
    ("方法 ExportWorld", b"ExportWorld"),
    ("方法 OpenCurrentSceneOfficialLevel", b"OpenCurrentSceneOfficialLevel"),
    ("类型 InternalLevelExporter", b"InternalLevelExporter"),
]


def find(needle: bytes, haystack: bytes) -> int:
    return haystack.find(needle)


def main() -> int:
    ok = True
    deployed = open(DEPLOYED, "rb").read()
    built = open(BUILT, "rb").read()

    print("== 字符串字面量（UTF-16LE）==")
    for desc, needle in U16_CHECKS:
        pos = find(needle, deployed)
        hit = pos >= 0
        # 「旧文案已删」类的反断言：命中=FAIL
        expect_absent = desc.startswith("旧文案已删")
        good = (not hit) if expect_absent else hit
        ok = ok and good
        print(f"  [{'FOUND' if hit else 'MISSING'}] {'OK ' if good else 'FAIL'} {desc}"
              + (f" @ {pos}" if hit else ""))

    print("== 符号（UTF-8）==")
    for desc, needle in U8_CHECKS:
        pos = find(needle, deployed)
        hit = pos >= 0
        ok = ok and hit
        print(f"  [{'FOUND' if hit else 'MISSING'}] {'OK ' if good or hit else 'FAIL'} {desc}")

    h1 = hashlib.sha256(built).hexdigest()
    h2 = hashlib.sha256(deployed).hexdigest()
    same = h1 == h2
    ok = ok and same
    print(f"== SHA256 built==deployed: {'YES' if same else 'NO'} ==")
    print(f"  built    {h1}")
    print(f"  deployed {h2}")

    # 缓存检查：devmode.dll.*.cache 不应残留
    caches = glob.glob(os.path.join(GAME, "Mods", "devmode", "devmode.dll.*.cache"))
    if caches:
        print(f"  WARN: {len(caches)} 个 UMM 缓存残留（游戏开着会重建，重启后清）")
    else:
        print("  缓存干净")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
