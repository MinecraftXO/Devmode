# -*- coding: utf-8 -*-
"""v2.50.1 部署校验。

本版两件事：
  一、**angleOffset 必须跟着 BPM 倍率缩放**（根因修复）。它是「以度表示的格内时刻」
      （180° = 1 拍，游戏 ApplyEventsToFloors 反编译 23228-23273），不是空间偏移。
      漏掉它 → 所有带 angleOffset 的事件在换算后晚 1/rate 倍生效（2→3 球即慢 1.5 倍），
      表现为：歌词框（CT-X_word_*.png 那些 5×7 的图）在错误时刻处于错误大小、动作/特效错位、
      以及作者用 MoveTrack + opacity:0 + angleOffset 隐藏的轨道「赖着不走」。
  二、「作者没设过消失的大面积装饰 → 模组自己隐藏」（规则二）。

用法：python tools/_verify2501.py
约定（踩过的坑）：
  - 成员名（类/方法/字段名）在元数据 #Strings 堆里是 UTF-8 —— 用 UTF-8 字节模式搜；
  - 字符串字面量在 #US 堆里是 UTF-16LE —— 必须按 UTF-16LE 字节模式搜，
    不要把整个文件按 Unicode 解码后 IndexOf（字节偏移可能是奇数 → 奇偶对齐错位 → 漏命中）；
  - **短字面量要把结尾的 0x00 终止符一起当 needle**，否则 "Fade" 会命中 "FadeOut" 之类。
"""
import hashlib
import os
import sys

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILT_CANDIDATES = [
    os.path.join(ROOT, "bin", "Release", "devmode.dll"),
    os.path.join(ROOT, "dist", "devmode", "devmode.dll"),
]


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def utf8_member(data, name):
    return name.encode("utf-8") in data


def utf16_literal(data, text):
    return text.encode("utf-16-le") in data


def utf16_exact(data, text):
    """精确字面量：连结尾 0x00 终止符一起匹配，避免短词命中更长的名字。"""
    return text.encode("utf-16-le") + b"\x00" in data


def main():
    if not os.path.exists(DEPLOYED):
        print("FAIL 部署文件不存在: " + DEPLOYED)
        return 1

    with open(DEPLOYED, "rb") as handle:
        data = handle.read()

    print("deployed : %s (%d bytes)" % (DEPLOYED, len(data)))
    print("sha256   : %s" % sha256(DEPLOYED))
    matched = False
    for built in BUILT_CANDIDATES:
        if os.path.exists(built):
            print("built    : %s (%d bytes) -> %s" % (built, os.path.getsize(built), sha256(built)))
            same = sha256(built) == sha256(DEPLOYED)
            print("built == deployed : %s" % same)
            matched = same
            break

    # (名称, 类型, 说明)  type: 'm' = 成员名(UTF-8) / 's' = 字符串字面量(UTF-16LE) / 'x' = 精确字面量(带终止符)
    checks = [
        # --- 一、angleOffset 随倍率缩放（根因修复）---
        ("ScaledAngleOffsets", "m", "结果里新增：换算过格内时刻的事件数"),
        ("scaledAngleOffsets", "m", "换算会话里的计数器"),
        ("格内时刻 angleOffset ", "s", "换算消息里的报告文案"),
        ("未换算会让动作、特效、歌词框与音乐错位", "s", "为什么要换算的说明"),
        ("GetActionDouble", "m", "读事件字段（用于判定 angleOffset 是否非零）"),
        ("MultiplierKeys", "m", "时间量缩放表"),
        # --- 二、规则二：作者没设过消失的大面积装饰 → 自己隐藏 ---
        ("CollectMoveDecorationInfo", "m", "一次遍历 MoveDecorations 收集峰值 + 作者覆盖的 tag"),
        ("TagCovered", "m", "这条装饰作者动过没有"),
        ("touchedTags", "m", "作者控制过的 tag 集合"),
        ("hasTaglessEvent", "m", "存在空 tag（对所有装饰生效）的事件"),
        ("HideUntouched", "m", "Options：启用规则二"),
        ("HiddenUntouched", "m", "结果：按规则二隐藏的数量"),
        ("HiddenTransparentLarge", "m", "结果：按规则一隐藏的数量"),
        ("HideDecosAuthorNeverTouched", "m", "设置项：作者没设过就自己隐藏"),
        ("作者从未用任何事件控制过", "s", "规则二的结果文案"),
        # --- 回归守卫：规则一（v2.50.0）必须还在 ---
        ("DecorationHider", "m", "装饰隐藏模块"),
        ("PeakOpacity", "m", "取「峰值不透明度」（不是初始值）"),
        ("AreaTiles", "m", "按像素 × scale 折算覆盖面积"),
        ("ReadPixelArea", "m", "只读 PNG 文件头拿尺寸"),
        ("GetLevelDecorations", "m", "读顶层 decorations 容器"),
        ("SetDecorationVisible", "m", "写 LevelEvent.visible 字段"),
        ("EnableHideLargeFaintDecos", "m", "设置项：装饰隐藏"),
        ("DecoHideMinAreaTiles", "m", "设置项：面积门槛"),
        ("DecoHideMaxOpacity", "m", "设置项：不透明度门槛"),
        # --- 回归守卫：方块移动跟镜头（v2.50.0）---
        ("CameraTrackMoveFollow", "m", "运行时跟方块平移模块"),
        ("CameraTrackMoveFollowPatch", "m", "scrCamera.LateUpdate 补丁"),
        ("EnableCameraTrackMoveFollow", "m", "设置项：跟方块平移"),
        ("lastUsedMovementType", "s", "游戏自己的跟球判据字段"),
        # --- 回归守卫：轨道密度 / 运镜（v2.49.x）---
        ("TrackDensityAnimator", "m", "轨道密度模块"),
        ("AnimateTrack", "s", "轨道出现/消失事件名"),
        ("AuthorHoldFactor", "m", "作者演出后的放宽倍率"),
        ("EnsureAngleData", "m", "旧格式谱面迁移入口"),
        ("IsWorkshopPath", "m", "创意工坊不就地改写"),
    ]

    failed = 0
    for name, kind, note in checks:
        if kind == "m":
            hit = utf8_member(data, name)
        elif kind == "x":
            hit = utf16_exact(data, name)
        else:
            hit = utf16_literal(data, name)
        print("%-5s %-46s %s" % ("OK" if hit else "MISS", name, note))
        if not hit:
            failed += 1

    if not matched:
        print("MISS  built == deployed")
        failed += 1

    # 反向断言 1：v2.50.0 的 CollectOpacityTargets 已改名为 CollectMoveDecorationInfo，
    # 旧名字不该还在（留着说明有人回退了实现）。
    stale = utf8_member(data, "CollectOpacityTargets")
    print("%-5s %-46s %s" % ("GONE" if not stale else "STILL", "CollectOpacityTargets",
                             "v2.50.0 旧方法名应已改名"))
    if stale:
        failed += 1

    # 反向断言 2：装饰隐藏不能把 visible 同时写进 data 字典（Encode 会重复 Add 同一 key 直接抛异常）。
    # 「只改字段、不写 data」这句只该出现在源码注释里；注释不进 dll，命中即说明被误写成了字符串。
    doc = utf16_literal(data, "只改字段、不写 data")
    print("%-5s %-46s %s" % ("GONE" if not doc else "STILL", "只改字段、不写 data",
                             "只在源码注释里，不应作为字符串进入 dll"))
    if doc:
        failed += 1

    print("---- %s ----" % ("全部通过" if failed == 0 else ("%d 项未通过" % failed)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
