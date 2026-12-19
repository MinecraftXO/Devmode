# -*- coding: utf-8 -*-
"""v2.50.40 部署校验：场景烘焙官谱常见 ffx 组件 → 事件第一批。

校验部署到游戏 Mods/devmode/devmode.dll 的那份 dll：
- 字符串字面量（#US 堆，UTF-16LE 字节模式）
- 类型/成员名（#Strings 堆，UTF-8 字节模式）
并比对 built == deployed 的 SHA256。
"""
import hashlib
import glob
import os
import sys

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
BUILT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "dist", "devmode", "devmode.dll")

# (描述, 字节模式)
U16_CHECKS = [
    ("JSON: tileOffset 键", '"tileOffset"'.encode("utf-16-le")),
    ("JSON: hitsoundVolume 键", '"hitsoundVolume"'.encode("utf-16-le")),
    ("JSON: disableOthers 键", '"disableOthers"'.encode("utf-16-le")),
    ("JSON: startOpacity 键", '"startOpacity"'.encode("utf-16-le")),
    ("JSON: plane Foreground", "Foreground".encode("utf-16-le")),
    ("组件: ffxCheckpoint", "ffxCheckpoint".encode("utf-16-le")),
    ("组件: ffxSetFilterPlus", "ffxSetFilterPlus".encode("utf-16-le")),
    ("组件: ffxFlashPlus", "ffxFlashPlus".encode("utf-16-le")),
    ("状态: 已从场景组件还原", "已从场景组件还原 ".encode("utf-16-le")),
    ("日志: ffx 映射", "ffx 事件映射".encode("utf-16-le")),
    ("v2.50.39 文案保留: 场景烘焙型", "场景烘焙型".encode("utf-16-le")),
]

U8_CHECKS = [
    ("类 SceneFfxEventExporter", b"SceneFfxEventExporter"),
    ("方法 AddFfxEvents", b"AddFfxEvents"),
    ("方法 AppendDuration", b"AppendDuration"),
    ("方法 ReadConductorBpm", b"ReadConductorBpm"),
    ("v2.50.39 方法保留: TryLoadInternalLevelJson", b"TryLoadInternalLevelJson"),
]


def main() -> int:
    ok = True
    deployed = open(DEPLOYED, "rb").read()
    built = open(BUILT, "rb").read()

    print("== 字符串字面量（UTF-16LE）==")
    for desc, needle in U16_CHECKS:
        pos = deployed.find(needle)
        hit = pos >= 0
        ok = ok and hit
        print(f"  [{'FOUND' if hit else 'MISSING'}] {'OK ' if hit else 'FAIL'} {desc}"
              + (f" @ {pos}" if hit else ""))

    print("== 符号（UTF-8）==")
    for desc, needle in U8_CHECKS:
        pos = deployed.find(needle)
        hit = pos >= 0
        ok = ok and hit
        print(f"  [{'FOUND' if hit else 'MISSING'}] {'OK ' if hit else 'FAIL'} {desc}")

    h1 = hashlib.sha256(built).hexdigest()
    h2 = hashlib.sha256(deployed).hexdigest()
    same = h1 == h2
    ok = ok and same
    print(f"== SHA256 built==deployed: {'YES' if same else 'NO'} ==")
    print(f"  built    {h1}")
    print(f"  deployed {h2}")

    caches = glob.glob(os.path.join(GAME, "Mods", "devmode", "devmode.dll.*.cache"))
    if caches:
        print(f"  WARN: {len(caches)} 个 UMM 缓存残留（游戏开着会重建，重启后清）")
    else:
        print("  缓存干净")

    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
