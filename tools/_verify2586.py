# -*- coding: utf-8 -*-
"""v2.50.86 校验：岛屿编辑器放置格「踩不上去」——落地白名单 + 落点基准。

断言分六组：落地判定（源码事实）、落点基准、传送/清理、版本与产物、文档、报告。
顺序类断言一律用 index 比较，不用「字符串存在」糊过去。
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


src = read(os.path.join("src", "IslandManager.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

# ---------- 1. 落地白名单（freeroam 标志） ----------
cfg = between(src, "private void ConfigureActivityFloor(", "private void ConfigurePortalFloor(")
check("源码：ConfigureActivityFloor 不再硬写 freeroam=true",
      'floorFreeroamField.SetValue(floor, true);' not in cfg)
check("源码：ConfigureActivityFloor 不再把 freeroamGenerated 写死 false",
      '"freeroamGenerated")?.SetValue(floor, false)' not in cfg)
check("源码：ConfigureActivityFloor 走 NormalizeFreeroamFlags",
      "NormalizeFreeroamFlags(floor, true);" in cfg)

norm = between(src, "private void NormalizeFreeroamFlags(", "private void EnsureFreeroamRegion(")
check("白名单：两者都 false 时直接返回（普通地块天然放行）",
      "if (!freeroam && !generated)" in norm and "return;" in norm)
check("白名单：只有 fr && !gen（区域锚点）才补 generated",
      "if (freeroam && !generated)" in norm
      and "floorFreeroamGeneratedField?.SetValue(floor, true);" in norm)
check("白名单：补完校验 freeroamRegion", "EnsureFreeroamRegion(floor);" in norm)
check("白名单：region 越界时归到第 0 区",
      "floorFreeroamRegionField.SetValue(floor, 0);" in between(src, "private void EnsureFreeroamRegion(", "private int CountFreeroamAreas("))
check("白名单：区域数量从 ADOBase.lm.listFreeroam 取（取不到返回 0，不抛）",
      'AccessTools.Field(levelMakerType, "listFreeroam")' in src
      and "catch\n            {\n                return 0;" in src)

# 三处入口都走它：配置 / 每帧守护 / 粘贴
check("入口：每帧守护也补一次（老格不用重放）",
      src.count("NormalizeFreeroamFlags(floor, false);") == 1)
paste = between(src, "private void PasteCopiedObject()", "private void UpdateSelectionHighlight()")
check("入口：粘贴走 NormalizeFreeroamFlags",
      "NormalizeFreeroamFlags(floor, true);" in paste)
check("入口：三处入口合计 ≥3 次调用", src.count("NormalizeFreeroamFlags(floor,") >= 3)
check("负向：全项目不再有裸写 freeroam=true 的放置路径",
      'AccessTools.Field(floorType, "freeroam")?.SetValue(floor, true);' not in src)

# ---------- 2. 落点基准（startPos） ----------
sync = between(src, "private void SyncFloorAnchor(", "// v2.50.86：落地判定只认")
check("落点：startPos 同步成当前世界坐标", "floorStartPosField?.SetValue(floor, transform.position);" in sync)
check("落点：startRot / tweenRot 一并同步",
      "floorStartRotField?.SetValue(floor, rotation);" in sync
      and "floorTweenRotField?.SetValue(floor, rotation);" in sync)
check("落点：刻意不调 UpdateAngle（会把 legacy 地板 sprite 刷成箭头）",
      "UpdateAngle" not in sync and "floorUpdateAngleMethod" not in src)
grid = between(src, "private void SetFloorGridPosition(", "// v2.50.86：落地时游戏直接")
check("落点：写格坐标时顺带 SyncFloorAnchor",
      grid.find('"freeroamPosition"') < grid.find("SyncFloorAnchor(floor);"))
check("落点：freeroamPosition 的裸写仍只有 1 处",
      src.count('AccessTools.Field(floorType, "freeroamPosition")') == 1)
check("落点：字段绑定齐（startPos / startRot / tweenRot / freeroamGenerated / freeroamRegion）",
      all(('"' + n + '"') in src for n in ("startPos", "startRot", "tweenRot", "freeroamGenerated", "freeroamRegion")))

# ---------- 3. 传送与清理 ----------
mv = between(src, "private void MovePlanetToFloor(", "private void ReturnToPreviousIsland(")
check("传送：优先走游戏自带的 MovePlanet（末尾重建公转）", "planetMoveMethod.Invoke(planet," in mv)
check("传送：调用在直写位置之前（失败才退回）",
      -1 < mv.find("planetMoveMethod.Invoke(planet,") < mv.find("planet.transform.position = new Vector3("))
check("传送：直写路径仍保留 currfloor 兜底",
      "planetCurrentFloorField.SetValue(planet, floor);" in mv)

clear = between(src, "private void ClearSceneReferences()", "private static string DrawText(")
check("清理：换场景清 modGridNodes", "modGridNodes.Clear();" in clear)
check("清理：换场景清 modNodesByFloor", "modNodesByFloor.Clear();" in clear)

# ---------- 4. 版本与产物 ----------
check("Info.json 版本 2.50.86", '"Version": "2.50.86"' in info)

dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zip_path = os.path.join(ROOT, "dist", "devmode-2.50.86-update.zip")
check("产物：devmode.dll 已生成", os.path.exists(dll))
check("产物：zip 已生成", os.path.exists(zip_path))
if os.path.exists(dll):
    check("产物：dll 体积 410,624", os.path.getsize(dll) == 410624)
if os.path.exists(zip_path):
    check("产物：zip 体积 356,003", os.path.getsize(zip_path) == 356003)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        check("zip：六件齐全", sorted(names) == sorted(
            ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]))
        inner_readme = z.read("README.md").decode("utf-8")
        inner_note = z.read("更新说明.md").decode("utf-8")
        check("zip：README 内含第 120 条", "120. **岛屿编辑器的放置格" in inner_readme)
        check("zip：更新说明含 v2.50.86 小节", "## v2.50.86" in inner_note)
        check("zip：Info.json 为 2.50.86", '"Version": "2.50.86"' in z.read("Info.json").decode("utf-8"))
        check("zip：LICENSE / NOTICE 与根目录逐字节一致",
              hashlib.sha256(z.read("LICENSE")).hexdigest() == hashlib.sha256(open(os.path.join(ROOT, "LICENSE"), "rb").read()).hexdigest()
              and hashlib.sha256(z.read("NOTICE")).hexdigest() == hashlib.sha256(open(os.path.join(ROOT, "NOTICE"), "rb").read()).hexdigest())

game = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
if os.path.exists(os.path.join(game, "devmode.dll")):
    a = open(dll, "rb").read()
    b = open(os.path.join(game, "devmode.dll"), "rb").read()
    check("部署：游戏目录 dll 与 dist 逐字节一致", hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest())
    check("部署：游戏目录文档与 dist 逐字节一致",
          all(hashlib.sha256(open(os.path.join(game, n), "rb").read()).hexdigest()
              == hashlib.sha256(open(os.path.join(ROOT, "dist", "devmode", n), "rb").read()).hexdigest()
              for n in ("README.md", "更新说明.md", "Info.json", "LICENSE", "NOTICE")))

# ---------- 5. 文档 ----------
check("README：第 120 条指向校验脚本", "_verify2586.py" in readme)
check("README：写明真因是落地白名单（反编译 20880）", "20880" in readme)
check("README：写明 startPos 这条", "21619" in readme)
check("更新说明：首行版本已抬到 2.50.86", note.startswith("# devmode 更新说明（最新 v2.50.86）"))
check("更新说明：写明「不用重新换算」", "不用重新换算" in note)
check("更新说明：写明老格不用重放", "老格不用重放" in note)

# ---------- 6. 交付报告 ----------
report_path = os.path.join(ROOT, "交付报告-v2.50.86.md")
check("报告：已改名为 v2.50.86", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.86.md")
    check("报告：0 节标题带本版版本号", "（v2.50.86）" in report)
    check("报告：第 6 节条目数已抬到 120", "（**120 条**）" in report)
    check("报告：校验表已收录 _verify2586.py", "_verify2586.py" in report)

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(1 if FAIL else 0)
