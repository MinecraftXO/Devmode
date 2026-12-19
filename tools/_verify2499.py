# -*- coding: utf-8 -*-
"""v2.49.9 部署校验：确认部署到游戏目录的 devmode.dll 真的带上了本次两组改动。

用法：python tools/_verify2499.py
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
BUILT = os.path.join(ROOT, "bin", "Release", "devmode.dll")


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
    if os.path.exists(BUILT):
        same = sha256(BUILT) == sha256(DEPLOYED)
        print("built    : %s" % sha256(BUILT))
        print("built == deployed : %s" % same)

    # (名称, 类型, 说明)  type: 'm' = 成员名(UTF-8) / 's' = 字符串字面量(UTF-16LE) / 'x' = 精确字面量(带终止符)
    checks = [
        # --- 一、轨道密度 -> AnimateTrack 出现 / 消失事件 ---
        ("TrackDensityAnimator", "m", "轨道密度模块"),
        ("FindDenseRuns", "m", "密区检测（纯几何）"),
        ("DenseRun", "m", "密区结构"),
        ("AnimateTrack", "s", "事件名（注意不是 Hide）"),
        ("trackDisappearAnimation", "s", "消失动画字段"),
        ("trackAnimation", "s", "出现动画字段"),
        ("beatsBehind", "s", "落后拍数"),
        ("Fade", "x", "默认动画类型（精确匹配）"),
        ("None", "x", "出区关闭动画（精确匹配）"),
        ("轨道出现/消失：", "s", "结果提示语"),
        ("整张跳过（不与作者打架）", "s", "作者已有轨道动画时跳过"),
        ("EnableTrackDensityAnim", "m", "设置项"),
        ("TrackAnimRadius", "m", "设置项：判定半径"),
        ("TrackAnimMinCrowd", "m", "设置项：密格门槛"),
        ("TrackAnimMinRun", "m", "设置项：最短段长"),
        ("TrackAnimAppear", "m", "设置项：出现动画"),
        ("TrackAnimDisappear", "m", "设置项：消失动画"),
        # --- 二、运镜：保留作者演出 + 补满空档 + 沿轨道方向前瞻 ---
        ("ComputeTiles", "m", "走格几何导出"),
        ("LeadOffset", "m", "沿轨道方向的前瞻偏移"),
        ("Authorial", "m", "作者演出计数"),
        ("AuthorHoldFactor", "m", "作者演出后的放宽倍率"),
        ("LeadApplied", "m", "做了前瞻偏移的事件数"),
        ("LeadNote", "m", "前瞻偏移的说明文案"),
        ("CameraAuditAuthorHold", "m", "设置项"),
        ("CameraFollowLeadOffset", "m", "设置项：前瞻格数"),
        ("CameraFollowLeadLookahead", "m", "设置项：取方向看前方多少格"),
        ("CameraFollowLeadMaxRatio", "m", "设置项：偏移上限比例"),
        ("沿球前方", "s", "跟随事件前瞻提示语"),
        ("保留作者演出", "s", "面板文案"),
        ("沿球前方的轨道方向做了前瞻偏移", "s", "体检结果里的前瞻计数"),
        # 保留：v2.49.8 起沿用的关键实现（回归守卫，确保没被这次改动碰掉）
        ("EnsureAngleData", "m", "旧格式谱面迁移入口"),
        ("IsAuthorCameraInCharge", "m", "运行时判定作者演出"),
        ("IsFramingCamera", "m", "作者演出判据"),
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
        print("%-5s %-32s %s" % ("OK" if hit else "MISS", name, note))
        if not hit:
            failed += 1

    # 反向断言：v2.49.8 那条「只看不改」的旧文案必须已经消失（语义改了，文案不能留着）。
    stale = utf16_literal(data, "只看不改")
    print("%-5s %-32s %s" % ("GONE" if not stale else "STILL", "只看不改", "v2.49.8 旧语义文案应已移除"))
    if stale:
        failed += 1

    print("---- %s ----" % ("全部通过" if failed == 0 else ("%d 项未通过" % failed)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
