# -*- coding: utf-8 -*-
# v2.50.64 校验：UMM 面板字体预热（打开设置面板更快）——
#   预热实现、字符集与源码一致、Main 接线、v2.50.63/62/61 断言回归、部署一致性、zip、UMM 缓存
import glob
import hashlib
import importlib.util
import json
import os
import re
import sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.64-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.64", info.get("Version") == "2.50.64", info.get("Version"))
check("Info.json 无误加小写 version 键", "version" not in info)

# 2) 新文件存在
prewarmer_path = os.path.join(PROJ, "src", "UmmFontPrewarmer.cs")
chars_path = os.path.join(PROJ, "src", "UmmFontPrewarmChars.cs")
check("UmmFontPrewarmer.cs 存在", os.path.exists(prewarmer_path))
check("UmmFontPrewarmChars.cs 存在", os.path.exists(chars_path))
pw = open(prewarmer_path, encoding="utf-8").read() if os.path.exists(prewarmer_path) else ""
cf = open(chars_path, encoding="utf-8").read() if os.path.exists(chars_path) else ""

# 3) 预热实现断言
check("读 UMM 用的全局字体（GUI.skin.font）", "GUI.skin.font" in pw)
check("字体变更自动重预热（引用比较）", "ReferenceEquals(font, prewarmedFont)" in pw)
check("分帧预热调用正确",
      "font.RequestCharactersInTexture(chunk, 0, FontStyle.Normal);" in pw)
check("每帧批量常量 48", "private const int CharsPerFrame = 48;" in pw)
check("面板开着时让位（不抢帧）",
      "Main.LastUmmGuiRealtime < PanelActiveSeconds" in pw)
check("预热完成写日志（可验证）", "UMM 面板字体预热完成" in pw)
check("根因注释带上 UMM 反编译锚点",
      "CreateDynamicFontFromOSFont" in pw and "ScaleGUI" in pw and "mDefaultFont" in pw)
check("只在 Repaint 阶段做", "current.type != EventType.Repaint" in pw)

# 4) 字符集：拿生成脚本的逻辑重扫一遍源码对账（防「改了文案没重跑生成脚本」）
spec = importlib.util.spec_from_file_location(
    "gen_prewarm", os.path.join(PROJ, "tools", "_gen_umm_prewarm_chars.py"))
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

chars = set()
for path in sorted(glob.glob(os.path.join(PROJ, "src", "*.cs"))):
    if os.path.basename(path) == "UmmFontPrewarmChars.cs":
        continue
    text = open(path, encoding="utf-8", errors="replace").read()
    for m in gen.LITERAL.finditer(text):
        for ch in gen.unescape(m.group(1)):
            if ch in gen.WHITESPACE or ord(ch) < 0x20:
                continue
            chars.add(ch)
expected = "".join(sorted(chars, key=ord))

matched = re.search(r'"((?:[^"\\]|\\.)*)";', cf, re.S)
actual = gen.unescape(matched.group(1)) if matched else ""
check("字符集与源码一致（改了面板文案要重跑生成脚本）", actual == expected,
      "文件 %d 字 / 源码 %d 字" % (len(actual), len(expected)))
check("字符集规模 >= 700", len(actual) >= 700, str(len(actual)))
for probe in ("面板", "三球", "轨道", "换算", "设置", "镜头"):
    check("字符集含「" + probe + "」", all(c in actual for c in probe))
check("字符集剔除空白（空格/换行不占字形）",
      not any(c in actual for c in " \t\r\n"))

# 5) Main.cs 接线
main_src = open(os.path.join(PROJ, "src", "Main.cs"), encoding="utf-8").read()
check("Main 挂载预热组件", 'val5.AddComponent<UmmFontPrewarmer>();' in main_src
      and '"devmode_UmmFontPrewarmer"' in main_src)
check("Main 暴露面板绘制时间戳",
      "internal static float LastUmmGuiRealtime => lastUmmGuiRealtime;" in main_src)
check("打开耗时统计已加（可前后对比）",
      "UMM 面板打开前 4 次绘制合计" in main_src)

# 6) v2.50.63 断言回归（镜头位移基线 = transform − startPos）
fmf_src = open(os.path.join(PROJ, "src", "CameraTrackMoveFollow.cs"), encoding="utf-8").read()
eg_src = open(os.path.join(PROJ, "src", "CameraEdgeGuard.cs"), encoding="utf-8").read()
check("跟镜头基线 = transform − start（v2.50.63）",
      "offset = new Vector2(current.x - start.x, current.y - start.y);" in fmf_src)
check("跟镜头/贴边缓和 offsetPosField 已删",
      "offsetPosField" not in fmf_src and "offsetPosField" not in eg_src)

# 7) v2.50.62/61 断言回归
fe_src = open(os.path.join(PROJ, "src", "SceneFloorEventExporter.cs"), encoding="utf-8").read()
check("MoveTrack 覆盖扫描 + 覆盖格跳过 + 非整齐丢弃（v2.50.62）",
      'AccessTools.TypeByName("ffxMoveFloorPlus")' in fe_src
      and "moveTrackCovered.Add(i);" in fe_src
      and "positionTrackSkippedByMoveTrack++" in fe_src
      and "positionTrackSkippedUntidy++" in fe_src)
ff_src = open(os.path.join(PROJ, "src", "SceneFfxEventExporter.cs"), encoding="utf-8").read()
check("移动装饰 skip 细分仍在（v2.50.61）", "TryResolveTargetTagsDetailed" in ff_src
      and ff_src.count("SkipSpriteDecor(component,") == 3)
gb_src = open(os.path.join(PROJ, "src", "GameBindings.cs"), encoding="utf-8").read()
check("背景色反读仍在（v2.50.61）", 'AccessTools.Field(cameraType, "Bgcamstatic")' in gb_src)

# 8) 部署一致性
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()
proj_dll = os.path.join(PROJ, "dist", "devmode", "devmode.dll")
game_dll = os.path.join(GAME, DLL_REL)
check("游戏目录 dll 与 dist 一致", sha(proj_dll) == sha(game_dll),
      "sha256=" + sha(game_dll)[:16].upper() + "...")

# 9) zip 存在 + 内含更新说明的版本条目
if os.path.exists(ZIP):
    import zipfile
    h = hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper()
    print("zip:", ZIP)
    print("zip SHA256:", h, "size:", os.path.getsize(ZIP))
    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        notes = [n for n in names if n.endswith("更新说明.md")]
        if notes:
            text = z.read(notes[0]).decode("utf-8", "replace")
            check("zip 内更新说明含 v2.50.64", "2.50.64" in text)
        else:
            check("zip 含更新说明.md", False, str(names))
else:
    check("zip 存在", False, ZIP)

# 10) UMM 缓存
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")

print()
if fails:
    print("FAIL 项：", fails)
    sys.exit(1)
print("ALL PASS")
