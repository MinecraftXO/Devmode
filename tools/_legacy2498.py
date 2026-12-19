# -*- coding: utf-8 -*-
"""工坊谱面「读不到 angleData」普查（v2.49.8）。

判定即游戏 LevelData.LoadLevel 的原始逻辑（反编译 167692-167740）：
    isOldLevel = (version < 5) ? true : (dict 里有 legacySpriteTiles 且为 true)
    有 pathData  -> isOldLevel ? angleData 清成 0 格 : angleData = Migrate(pathData)
    无 pathData  -> 读 dict["angleData"]
所以「游戏加载后 angleData 为 0 格」= 有 pathData 且 isOldLevel —— 这才是模组报
「无法读取 angleData」的那批。legacySpriteTiles 就是 isOldLevel 本身（EncodeToDictionary 167647）。
"""
import io
import json
import os
import re
import sys
from collections import Counter

WORKSHOP = r"D:\steam\steamapps\workshop\content\977950"


def load(path):
    raw = io.open(path, "rb").read()
    text = re.sub(r',(\s*[}\]])', r'\1', raw.decode("utf-8-sig"))
    return json.loads(text, strict=False)


def fields_by_regex(path):
    """严格 JSON 解析不了时的兜底：只在文本里找本次普查需要的几个字段。
    谱面里 song 等字符串可以含裸换行（游戏用的是放宽的解析器），Python 的 json 会直接拒绝，
    但「有没有 pathData / angleData、version 多少、legacySpriteTiles 真假」用正则足够可靠。"""
    text = io.open(path, "rb").read().decode("utf-8-sig", errors="replace")
    version_match = re.search(r'"version"\s*:\s*(-?\d+)', text)
    legacy_match = re.search(r'"legacySpriteTiles"\s*:\s*(true|false)', text)
    path_match = re.search(r'"pathData"\s*:\s*"([^"]*)"', text)
    angle_match = re.search(r'"angleData"\s*:\s*\[(.*?)\]', text, re.S)
    title_match = re.search(r'"song"\s*:\s*"([^"]*)"', text)
    return {
        "version": int(version_match.group(1)) if version_match else 0,
        "legacySpriteTiles": (legacy_match.group(1) == "true") if legacy_match else None,
        "pathData": path_match.group(1) if path_match else "",
        "angleData": angle_match.group(1).strip() if angle_match else "",
        "song": title_match.group(1) if title_match else "",
    }


def read_level(path):
    """返回 (version, legacy_flag, pathData长度, angleData格数, song, 解析方式)。"""
    try:
        level = load(path)
        settings = level.get("settings", {}) or {}
        angle = level.get("angleData") or []
        return (settings.get("version", 0), settings.get("legacySpriteTiles"),
                len(level.get("pathData") or ""), len(angle), settings.get("song") or "", "json")
    except Exception:
        fields = fields_by_regex(path)
        angle_count = len(fields["angleData"].split(",")) if fields["angleData"] else 0
        return (fields["version"], fields["legacySpriteTiles"], len(fields["pathData"]),
                angle_count, fields["song"], "regex")


def main():
    rows = []
    for folder in sorted(os.listdir(WORKSHOP)):
        main_path = os.path.join(WORKSHOP, folder, "main.adofai")
        if not os.path.exists(main_path):
            continue
        version, legacy_flag, path_len, angle_count, song, how = read_level(main_path)
        flag = bool(legacy_flag)
        is_old = version < 5 or (version >= 5 and flag)
        has_path = path_len > 0
        has_angle = angle_count > 0
        broken = has_path and is_old
        song = re.sub(r"<[^>]*>", "", str(song)).replace("\n", " ")
        why = []
        if version < 5:
            why.append("version=%d<5" % version)
        if version >= 5 and flag:
            why.append("legacySpriteTiles=true")
        if not has_path and not has_angle:
            why.append("既无 pathData 也无 angleData")
        rows.append((folder, version, flag, has_path, has_angle, broken, how,
                     ("+".join(why) if why else "ok") + "|" + song))

    print("工坊谱面总数：%d" % len(rows))
    print("version 分布：%s" % dict(sorted(Counter(r[1] for r in rows).items())))
    print("legacySpriteTiles：true=%d  false=%d"
          % (sum(1 for r in rows if r[2]), sum(1 for r in rows if not r[2])))
    print("有 pathData：%d    有 angleData：%d" % (sum(1 for r in rows if r[3]), sum(1 for r in rows if r[4])))
    print("解析方式：%s" % dict(Counter(r[6] for r in rows)))

    old = [r for r in rows if r[5]]
    print("")
    print("=== 游戏加载后 angleData = 0 格（模组必报「无法读取 angleData」）：%d 张 ===" % len(old))
    by_v = Counter("version<5" if r[1] < 5 else "version>=5+legacySpriteTiles" for r in old)
    for key, value in sorted(by_v.items()):
        print("  %-30s %d" % (key, value))
    for folder, version, flag, has_path, has_angle, broken, how, note in old:
        print("   %-12s v%-3s legacy=%-5s %s" % (folder, version, flag, note.split("|", 1)[-1][:52]))

    neither = [r for r in rows if not r[3] and not r[4]]
    if neither:
        print("")
        print("=== 既没 pathData 也没 angleData：%d 张 ===" % len(neither))
        for folder, version, flag, has_path, has_angle, broken, how, note in neither:
            print("   %-12s v%-3s %s" % (folder, version, note.split("|", 1)[-1][:52]))

    print("")
    print("可用换算的谱面：%d / %d" % (len(rows) - len(old) - len(neither), len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
