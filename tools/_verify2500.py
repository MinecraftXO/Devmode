# -*- coding: utf-8 -*-
"""v2.50.0 部署校验：确认部署到游戏目录的 devmode.dll 真的带上了本次两组改动。

用法：python tools/_verify2500.py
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
    for built in BUILT_CANDIDATES:
        if os.path.exists(built):
            print("built    : %s -> %s" % (built, sha256(built)))
            print("built == deployed : %s" % (sha256(built) == sha256(DEPLOYED)))
            break

    # (名称, 类型, 说明)  type: 'm' = 成员名(UTF-8) / 's' = 字符串字面量(UTF-16LE) / 'x' = 精确字面量(带终止符)
    checks = [
        # --- 一、大面积 + 高透明度的装饰 -> visible=false ---
        ("DecorationHider", "m", "装饰隐藏模块"),
        ("CollectOpacityTargets", "m", "收集 MoveDecorations 的不透明度目标"),
        ("PeakOpacity", "m", "取「峰值不透明度」（不是初始值）"),
        ("AreaTiles", "m", "按像素 × scale 折算覆盖面积"),
        ("FindPixelArea", "m", "在多目录里找图片"),
        ("ReadPixelArea", "m", "只读 PNG 文件头拿尺寸"),
        ("FormatArea", "m", "面积文案（6×6 格）"),
        ("GetLevelDecorations", "m", "读顶层 decorations 容器"),
        ("SetDecorationVisible", "m", "写 LevelEvent.visible 字段"),
        ("IsDecorationVisible", "m", "读 LevelEvent.visible 字段"),
        ("levelDataDecorationsField", "m", "decorations 字段绑定"),
        ("levelEventVisibleField", "m", "visible 字段绑定"),
        ("EnableHideLargeFaintDecos", "m", "设置项：装饰隐藏"),
        ("DecoHideMinAreaTiles", "m", "设置项：面积门槛"),
        ("DecoHideMaxOpacity", "m", "设置项：不透明度门槛"),
        ("装饰隐藏：", "s", "结果提示语"),
        ("大面积 + 高透明度的装饰写成「隐藏」", "s", "面板文案"),
        ("峰值不透明度", "s", "峰值口径的说明"),
        ("面积 = 图片像素宽 × 高 × |scaleX| × |scaleY| ÷ 1e8", "s", "面积公式的面板说明"),
        # --- 二、方块移动时镜头整体平移 ---
        ("CameraTrackMoveFollow", "m", "运行时跟方块平移模块"),
        ("CameraTrackMoveFollowPatch", "m", "scrCamera.LateUpdate 补丁"),
        ("TryGetTrackMoveOffset", "m", "算位移 transform.position - startPos - offsetPos"),
        ("CameraFollowsBall", "m", "已在跟球就不重复补的判据"),
        ("FindBallFloor", "m", "取球所在格"),
        ("AppliedOffset", "m", "当前施加的平移量"),
        ("AppliedFrames", "m", "生效帧数"),
        ("EnableCameraTrackMoveFollow", "m", "设置项：跟方块平移"),
        ("CameraTrackMoveSmoothSeconds", "m", "设置项：平滑时间常数"),
        ("CameraTrackMoveDeadZone", "m", "设置项：死区"),
        ("方块移动跟镜头：", "s", "运行日志文案"),
        ("方块移动就带着镜头一起走", "s", "面板文案：跟方块"),
        ("MoveTrack", "s", "只补计时特效 MoveTrack"),
        ("PositionTrack", "s", "PositionTrack 不补（静态烘焙）"),
        ("LateUpdate", "x", "补丁挂在 scrCamera.LateUpdate（精确匹配）"),
        ("lastUsedMovementType", "s", "游戏自己的跟球判据字段"),
        ("currfloor", "s", "球所在格字段"),
        ("offsetPos", "s", "静态烘焙偏移字段"),
        # --- 回归守卫：v2.49.9 的两组改动必须还在 ---
        ("TrackDensityAnimator", "m", "轨道密度模块"),
        ("AnimateTrack", "s", "轨道出现/消失事件名（不是 Hide）"),
        ("ComputeTiles", "m", "走格几何导出"),
        ("LeadOffset", "m", "沿轨道方向的前瞻偏移"),
        ("AuthorHoldFactor", "m", "作者演出后的放宽倍率"),
        ("CameraRespectAuthor", "m", "保留作者演出的设置项"),
        ("保留作者演出", "s", "面板文案"),
        ("EnsureAngleData", "m", "旧格式谱面迁移入口"),
        ("IsAuthorCameraInCharge", "m", "运行时判定作者演出"),
        ("IsFramingCamera", "m", "作者演出判据"),
        ("IsWorkshopPath", "m", "创意工坊不就地改写"),
        # --- 回归守卫：v2.49.9 的 limit 夹紧（防「空档过大 N 处 → 补插 0 个」自相矛盾） ---
        ("Clamp", "m", "阈值夹紧辅助"),
    ]

    failed = 0
    for name, kind, note in checks:
        if kind == "m":
            hit = utf8_member(data, name)
        elif kind == "x":
            hit = utf16_exact(data, name)
        else:
            hit = utf16_literal(data, name)
        print("%-5s %-40s %s" % ("OK" if hit else "MISS", name, note))
        if not hit:
            failed += 1

    # 反向断言：v2.49.8 那条「只看不改」的旧文案必须已经消失（语义改了，文案不能留着）。
    stale = utf16_literal(data, "只看不改")
    print("%-5s %-40s %s" % ("GONE" if not stale else "STILL", "只看不改", "v2.49.8 旧语义文案应已移除"))
    if stale:
        failed += 1

    # 反向断言：装饰隐藏**不能**把 visible 同时写进 data 字典（Encode 会重复 Add 同一个 key 直接抛异常）。
    # 具体写法无法从字面量判定，这里守住「只改字段」这件事在文档/注释里被写清楚。
    doc = utf16_literal(data, "只改字段、不写 data")
    print("%-5s %-40s %s" % ("GONE" if not doc else "STILL", "只改字段、不写 data",
                             "该说明只该在源码注释里，注释不进 dll —— 若命中说明被人误写进了字符串"))
    if doc:
        failed += 1

    print("---- %s ----" % ("全部通过" if failed == 0 else ("%d 项未通过" % failed)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
