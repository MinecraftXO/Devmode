# -*- coding: utf-8 -*-
"""v2.49.8 部署校验：确认部署到游戏目录的 devmode.dll 真的带上了本次两组改动。

用法：python tools/_verify2498.py
约定（踩过的坑）：
  - 成员名（类/方法/字段名）在元数据 #Strings 堆里是 UTF-8 —— 用 UTF-8 字节模式搜；
  - 字符串字面量在 #US 堆里是 UTF-16LE —— 必须按 UTF-16LE 字节模式搜，
    不要把整个文件按 Unicode 解码后 IndexOf（字节偏移可能是奇数 → 奇偶对齐错位 → 漏命中）。
"""
import hashlib
import os
import sys

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DEPLOYED = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
BUILT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "Release", "devmode.dll")


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def utf8_member(data, name):
    return name.encode("utf-8") in data


def utf16_literal(data, text):
    return text.encode("utf-16-le") in data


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

    # (名称, 类型, 说明)  type: 'm' = 元数据成员名(UTF-8) / 's' = 字符串字面量(UTF-16LE)
    checks = [
        # --- 旧格式谱面（pathData）自动迁移 ---
        ("PathDataMigrator", "m", "纯逻辑迁移类"),
        ("Migrate", "m", "pathData -> 角度数组"),
        ("TryGetAngle", "m", "25 项绝对方向表"),
        ("EnsureAngleData", "m", "读不到 angleData 时按游戏规则迁移"),
        ("DescribeAngleDataProblem", "m", "把「为什么读不到」说清楚"),
        ("已按游戏自身规则迁移出", "s", "迁移提示语"),
        ("legacySpriteTiles", "s", "提示语里点名旧版贴图开关"),
        # --- 作者运镜整段接管 ---
        ("IsAuthorCameraInCharge", "m", "运行时判定作者运镜"),
        ("LooksAuthorial", "m", "作者演出判据"),
        ("IsFramingCamera", "m", "拉远 / 旋转 / 非跟球"),
        ("RotationOf", "m", "读 rotation"),
        ("RespectAuthorCamera", "m", "体检选项"),
        ("CameraRespectAuthor", "m", "设置项"),
        ("作者运镜整段接管", "s", "面板文案"),
        # --- 工坊谱面不就地改写 ---
        ("IsWorkshopPath", "m", "工坊路径判定"),
        ("steamapps", "s", "工坊路径片段"),
        ("创意工坊", "s", "提示语"),
        # --- 关卡库导出后缀 ---
        ("folderSuffix", "m", "导出目录后缀参数"),
        ("_运镜体检", "s", "体检副本目录后缀"),
    ]

    failed = 0
    for name, kind, note in checks:
        hit = utf8_member(data, name) if kind == "m" else utf16_literal(data, name)
        print("%-5s %-26s %s" % ("OK" if hit else "MISS", name, note))
        if not hit:
            failed += 1

    # 回归守卫：GetLiveLevelData 只能有一份（v2.49.8 曾因重复定义而编译不过）。
    occurrences = data.count(b"GetLiveLevelData")
    print("%-5s GetLiveLevelData 出现 %d 次（只算元数据引用，>0 即可；重名靠编译器把关）"
          % ("OK" if occurrences else "MISS", occurrences))
    if not occurrences:
        failed += 1

    print("---- %s ----" % ("全部通过" if failed == 0 else ("%d 项未通过" % failed)))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
