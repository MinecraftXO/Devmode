# -*- coding: utf-8 -*-
"""v2.50.93 校验：场景手摆演出 → 官方事件（六类新增映射 + 两类明确不写）。

断言分七组：
  1. 六类新映射都在，且各写官方键（不是自定义键）；
  2. 单位换算坐实：ffxJerkCam 的 zoom = size / camsizenormal × 100、ffxSpriteRotate 的 time<0 按拍、
     ffxFlash 五个 flashstyle 分支；
  3. ffxSpeed / ffxPulseMag 必须**不写事件**（否定断言），并从「未映射」直方图摘到单独的「无对应字段」桶；
  4. 顺序断言：camNormalSize 在 AddType("ffxJerkCam" 之前、诊断块在映射块之后；
  5. 不回退：v2.50.40 / 2.50.55 的旧映射仍在；
  6. 版本与产物：Info.json 2.50.93、dll / zip 体积与哈希、zip 六件、三处六件 SHA256 全等；
  7. 文档三件：更新说明小节、README 条目 127、交付报告 0/A/B/C/D 与真实哈希。
"""
import hashlib
import io
import os
import sys
import zipfile

ROOT = os.getcwd()
PASS = 0
FAIL = []


def read(path):
    with io.open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def check(name, cond):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name)


def between(text, start, end):
    a = text.find(start)
    if a < 0:
        return ""
    b = text.find(end, a + len(start))
    if b < 0:
        return text[a + len(start):]
    return text[a + len(start):b]


def sha(data):
    return hashlib.sha256(data).hexdigest()


ffx = read(os.path.join("src", "SceneFfxEventExporter.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))
report = read("交付报告-v2.50.93.md")

# ---------- 1. 六类新映射 ----------
pairs = [
    ('ffxFlash', 'Flash'),
    ('ffxJerkCam', 'MoveCamera'),
    ('ffxCamRestore', 'MoveCamera'),
    ('ffxHueSpriteTween', 'MoveDecorations'),
    ('ffxFadeIn', 'MoveDecorations'),
    ('ffxSpriteRotate', 'MoveDecorations'),
]
for comp, event in pairs:
    check("映射：AddType(\"%s\", \"%s\") 存在" % (comp, event),
          'AddType("%s", "%s"' % (comp, event) in ffx)

check("映射：白名单已收录新六类",
      all('"%s"' % c in between(ffx, "var mappedNames = new HashSet<string>", "var noEventNames")
          for c, _ in pairs))

# ---------- 2. 单位换算 ----------
normal_fn = between(ffx, "private static float ReadCameraNormalSize()", "private static UnityEngine.Color ReadColor(")
check("换算：ReadCameraNormalSize 存在", bool(normal_fn))
check("换算：读的是 scrCamera.camsizenormal",
      'AccessTools.Field(camType, "camsizenormal")' in normal_fn)
check("换算：拿不到时退回 5f（默认正交尺寸）", "return 5f;" in normal_fn)

jerk = between(ffx, 'AddType("ffxJerkCam"', 'AddType("ffxCamRestore"')
check("换算：jerk 用 size / camNormalSize × 100 得 zoom",
      'size / camNormalSize * 100f' in jerk)
check("换算：jerk 写 relativeTo=Player（ViewObjectInstant 对准球）",
      '"\\"relativeTo\\":\\"Player\\""' in jerk or 'relativeTo' in jerk and 'Player' in jerk)
check("换算：jerk 只在 shouldSkewAngle 时写 rotation",
      'ReadBool(component, "shouldSkewAngle", false)' in jerk and '\\"rotation\\":5' in jerk)

rotate = between(ffx, 'AddType("ffxSpriteRotate"', 'AddType("ffxShakeScreenPlus"')
check("换算：spriteRotate 的 time<0 按拍（-time），>0 走秒→拍",
      "time < 0f ? -time : BeatsFromSeconds(time, component, bpm)" in rotate)
check("换算：spriteRotate 用 angleDegrees.z 当 rotationOffset",
      'ReadVector3(component, "angleDegrees")' in rotate and '\\"rotationOffset\\":' in rotate)

flash = between(ffx, 'AddType("ffxFlash"', 'AddType("ffxJerkCam"')
for style in ("StayBlack", "Kill", "Reverse", "FlashEx"):
    check("Flash：覆盖 flashstyle=%s 分支" % style, '"%s"' % style in flash)
check("Flash：默认分支 color→透明", '"endOpacity\\":0' in flash or 'endOpacity\\":0' in flash)
check("Flash：时长取 timeInCrotchets（本就是拍，不再换算）",
      'ReadFloat(component, "timeInCrotchets")' in flash)

# ---------- 3. 两类明确不写 ----------
check("否定：没有 AddType(\"ffxSpeed\"", 'AddType("ffxSpeed"' not in ffx)
check("否定：没有 AddType(\"ffxPulseMag\"", 'AddType("ffxPulseMag"' not in ffx)
check("否定：整个文件不写 SetSpeed 事件（ffxSpeed 不是轨道速度）",
      '"SetSpeed"' not in ffx)
check("否定：不用 ShakeScreen 顶替 ffxPulseMag",
      'AddType("ffxPulseMag", "ShakeScreen"' not in ffx)
check("诊断：noEventNames 收 ffxSpeed 与 ffxPulseMag",
      'new HashSet<string> { "ffxSpeed", "ffxPulseMag" }' in ffx)
check("诊断：直方图循环里先判 noEventNames 再进 unmapped",
      'if (noEventNames.Contains(typeName))' in ffx
      and ffx.index('if (noEventNames.Contains(typeName))') < ffx.index('unmapped[typeName] = (unmapped.TryGetValue'))
check("诊断：单独一条「没有对应字段」日志",
      "官方事件里没有对应字段" in ffx)

# ---------- 4. 顺序 ----------
check("顺序：camNormalSize 先声明后用于 AddType(\"ffxJerkCam\")",
      0 <= ffx.index("float camNormalSize = ReadCameraNormalSize();") < ffx.index('AddType("ffxJerkCam"'))
check("顺序：新映射块在旧「ffxFadeInPlus」块之后、诊断块之前",
      ffx.index('AddType("ffxFadeInPlus"') < ffx.index('AddType("ffxFlash"')
      < ffx.index("v2.50.44 诊断"))

# ---------- 5. 不回退 ----------
for comp, event in [('ffxCameraPlus', 'MoveCamera'), ('ffxMoveFloorPlus', 'MoveTrack'),
                    ('ffxSpriteMove', 'MoveDecorations'), ('ffxMoveDecorationsPlus', 'MoveDecorations'),
                    ('ffxFlashPlus', 'Flash'), ('ffxSetFilterPlus', 'SetFilter')]:
    check("不回退：%s → %s 仍在" % (comp, event),
          'AddType("%s", "%s"' % (comp, event) in ffx)
check("不回退：v2.50.55 的 tag 定位链路仍在",
      "TryResolveTargetTagsDetailed" in ffx and "SkipSpriteDecor" in ffx)

# ---------- 6. 版本与产物 ----------
check("版本：Info.json 是 2.50.93", '"Version": "2.50.93"' in info)
check("版本：Info.json 保持 CRLF 9 处",
      io.open("Info.json", "rb").read().count(b"\r\n") == 9)

dll_rel = os.path.join("dist", "devmode", "devmode.dll")
zip_rel = "dist/devmode-2.50.93-update.zip"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

check("产物：dist/devmode/devmode.dll 存在", os.path.exists(os.path.join(ROOT, dll_rel)))
check("产物：zip 存在", os.path.exists(os.path.join(ROOT, zip_rel)))

dll_bytes = open(os.path.join(ROOT, dll_rel), "rb").read()
dll_sha = sha(dll_bytes)
zip_bytes = open(os.path.join(ROOT, zip_rel), "rb").read()
zip_sha = sha(zip_bytes)
dll_size = len(dll_bytes)
zip_size = len(zip_bytes)

six = ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]
with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
    names = sorted(n.replace("\\", "/") for n in zf.namelist() if not n.endswith("/"))
    check("产物：zip 恰好六件", names == sorted(six))
    check("产物：zip 内 Info.json 是 2.50.93",
          b'"Version": "2.50.93"' in zf.read("Info.json"))
    check("产物：zip 内 README 含条目 127", "127. **" in zf.read("README.md").decode("utf-8"))
    check("产物：zip 内更新说明含 v2.50.93 小节",
          "## v2.50.93" in zf.read("更新说明.md").decode("utf-8"))

# 三处六件哈希全等
if os.path.isdir(GAME):
    for name in six:
        a = os.path.join(ROOT, "dist", "devmode", name)
        b = os.path.join(GAME, name)
        ok = os.path.exists(a) and os.path.exists(b) and sha(open(a, "rb").read()) == sha(open(b, "rb").read())
        check("部署：%s 与 dist 一致" % name, ok)
    with zipfile.ZipFile(os.path.join(ROOT, zip_rel)) as zf:
        for name in six:
            ok = sha(zf.read(name)) == sha(open(os.path.join(ROOT, "dist", "devmode", name), "rb").read())
            check("zip：%s 与 dist 逐字节相同" % name, ok)

# ---------- 7. 文档 ----------
check("文档：更新说明标题写最新 v2.50.93", "（最新 v2.50.93）" in note)
check("文档：更新说明有 v2.50.93 小节", "## v2.50.93" in note)
check("文档：更新说明写明 4 条 → 约 59 条", "4 条 → 约 59 条" in note)
check("文档：更新说明列出两类不翻译", "ffxSpeed" in note and "ffxPulseMag" in note)

check("文档：README 条目 127 存在且仅 1 次", readme.count("127. **") == 1)
check("文档：README 条目 127 是手摆脚本那条",
      "场景里手摆的演出脚本" in readme)
check("文档：README 仍在 126 条之后（末行是本条）",
      readme.rstrip().split("\n")[-1].lstrip().startswith("**教训：诊断直方图要区分"))

check("文档：报告标题是 v2.50.93 版", "# devmode v2.50.93 交付报告" in report)
check("文档：报告 0/A/B/C/D 五节齐全且各 1 次",
      report.count("## 0. 本版在做什么") == 1
      and report.count("## A. 上一版回顾") == 1
      and report.count("## B. 上一版回顾") == 1
      and report.count("## C. 上一版回顾") == 1
      and report.count("## D. 上一版回顾") == 1)
check("文档：报告不再有 v2.50.88 那一节（已移出窗口）",
      "## D. 上一版回顾：面板后面的东西透上来" not in report)
check("文档：报告第 6 节写成 127 条", "**127 条**" in report)
check("文档：报告第 0.3 节有六类映射表",
      "ffxJerkCam" in report and "camsizenormal" in report)
check("文档：报告写明两类宁可不写", "两类宁可不写" in report)
check("文档：报告校验表含 _verify2593.py",
      "_verify2593.py" in report)
check("文档：报告校验表里没有残留 PENDING", "PENDING" not in report)

check("报告：dll 体积与真实一致", "{:,}".format(dll_size) in report)
check("报告：dll SHA 与真实一致", dll_sha in report)
check("报告：zip 体积与真实一致", "{:,}".format(zip_size) in report)
check("报告：zip SHA 与真实一致", zip_sha in report)

# ---------- 汇总 ----------
print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
if FAIL:
    print("失败 %d 项：" % len(FAIL))
    for f in FAIL:
        print("  - " + f)
    sys.exit(1)
