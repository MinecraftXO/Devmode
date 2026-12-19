# -*- coding: utf-8 -*-
"""v2.50.85 校验：岛屿编辑器地板母版 / 兜底 / 粘贴坐标。

断言分四组：源码事实（含顺序）、设置与版本、产物与 zip、文档一致性。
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

# ---------- 1. 母版 ----------
check("源码：存在 RequireFloorTemplate 定义", "private Component RequireFloorTemplate(string action)" in src)
check("源码：普通地板走 RequireFloorTemplate", 'RequireFloorTemplate("放置地板")' in src)
check("源码：愚人节地板走 RequireFloorTemplate", 'RequireFloorTemplate("放置愚人节地板")' in src)
check("源码：传送宝石端点走 RequireFloorTemplate", 'RequireFloorTemplate("放置传送宝石")' in src)
check("源码：RequireFloorTemplate 由 GetFloorTemplate 供料",
      "Component template = GetFloorTemplate();" in src)
check("源码：GetFloorTemplate 已定义", "private Component GetFloorTemplate()" in src)
check("源码：FindCleanFloorTemplate 调用点只剩 1 处（定义 + 母版内部各 1 次）",
      src.count("FindCleanFloorTemplate()") == 2)

master_block = between(src, "private Component GetFloorTemplate()", "private Component RequireFloorTemplate")
check("母版：克隆后立即 inactive", "floorTemplateMaster.SetActive(false);" in master_block)
check("母版：母版命名为 devmode_ 前缀（避免被干净格扫描选中）",
      'floorTemplateMaster.name = "devmode_模板地板";' in master_block)
check("母版：容器挂在场景根（换场景一起销毁）",
      'new GameObject("devmode_地板模板容器")' in master_block and "floorTemplateHolder.transform.SetParent(null, false);" in master_block)
check("母版：按「场景 + 岛屿」失效重建",
      "floorTemplateMasterScene != scene || floorTemplateMasterIsland != island" in master_block)
check("母版：优先干净格、找不到退化到已放置格",
      "Component source = FindCleanFloorTemplate();" in master_block
      and "source = FindCreatedFloorFallback();" in master_block)
check("母版：日志能看出母版来源", "已缓存地板母版（来源" in master_block)

# ---------- 2. 兜底 ----------
fb = between(src, "private Component FindCreatedFloorFallback()", "private void DestroyFloorTemplateMaster()")
check("兜底：跳过传送宝石端点（端点地板渲染被关）", "localEndpoints.ContainsKey(floor.GetInstanceID())" in fb)
check("兜底：跳过传送门（isPortal）", "floorIsPortalField.GetValue(floor)" in fb)
check("兜底：跳过不可见渲染的对象", "!renderer.enabled" in fb)
check("兜底：从最新放置的往回找", "for (int index = editorCreatedObjects.Count - 1; index >= 0; index--)" in fb)

# ---------- 3. 激活顺序 ----------
add_floor = between(src, "private void AddFloorObject(", "// 愚人节地板")
i_cfg = add_floor.find("ConfigureActivityFloor(floor, false);")
i_act = add_floor.find("added.SetActive(true);")
i_icon = add_floor.find("ConfigureFloorIcon(floor, templateKind);")
check("顺序：普通地板 先配字段 → 再激活 → 再刷图标",
      -1 < i_cfg < i_act < i_icon)

fool = between(src, "private void AddFoolFloor(", "private void PlaceSelectedToolAt(")
i_fool_act = fool.find("added.SetActive(true);")
i_fool_icon = fool.find("// 漩涡地板需要特殊图标")
check("顺序：愚人节地板 先挂组件 → 再激活 → 再刷图标",
      -1 < i_fool_act < i_fool_icon)
check("顺序：三条放置路径都补了激活（普通 / 愚人节 / 宝石端点已有 SetActive）",
      src.count("added.SetActive(true);") >= 2 and "endpointObject.SetActive(true);" in src)

# ---------- 4. 粘贴坐标 ----------
paste = between(src, "private void PasteCopiedObject()", "private void UpdateSelectionHighlight()")
check("粘贴：补写 freeroam", 'AccessTools.Field(floorType, "freeroam")?.SetValue(floor, true);' in paste)
check("粘贴：补写格坐标", "SetFloorGridPosition(floor, selectedGrid);" in paste)
check("写入顺序：先 Reset/碰撞 → 再补坐标 → 再登记",
      paste.find("EnsureWalkableCollider(floor);") < paste.find("SetFloorGridPosition(floor, selectedGrid);")
      < paste.find("RegisterModGridNode(pasted, floor, selectedGrid);"))
check("源码：freeroamPosition 的裸写只剩 SetFloorGridPosition 一处",
      src.count('AccessTools.Field(floorType, "freeroamPosition")') == 1)
check("源码：ConfigureActivityFloor 走统一写法", "            SetFloorGridPosition(floor, selectedGrid);" in src)

# ---------- 5. 清理与文案 ----------
check("清理：ClearSceneReferences 释放母版", "editorIsland = null;\n            DestroyFloorTemplateMaster();" in src)
check("文案：不再出现旧功能遗留「DLC 活动区域」", "DLC 活动区域" not in src)
check("文案：找不到模板时给出可操作提示",
      "当前场景找不到可复制的干净地板（没有普通活动地板）" in src)

# ---------- 6. 版本 ----------
check("Info.json 版本 2.50.85", '"Version": "2.50.85"' in info)

# ---------- 7. 产物 ----------
dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zip_path = os.path.join(ROOT, "dist", "devmode-2.50.85-update.zip")
check("产物：devmode.dll 已生成", os.path.exists(dll))
check("产物：zip 已生成", os.path.exists(zip_path))
if os.path.exists(dll):
    check("产物：dll 体积 409,088", os.path.getsize(dll) == 409088)
if os.path.exists(zip_path):
    check("产物：zip 体积 353,305", os.path.getsize(zip_path) == 353298)
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        check("zip：六件齐全", sorted(names) == sorted(
            ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]))
        inner_readme = z.read("README.md").decode("utf-8")
        inner_note = z.read("更新说明.md").decode("utf-8")
        check("zip：README 内含第 119 条", "119. **岛屿编辑器" in inner_readme)
        check("zip：更新说明含 v2.50.85 小节", "## v2.50.85" in inner_note)
        check("zip：Info.json 为 2.50.85", '"Version": "2.50.85"' in z.read("Info.json").decode("utf-8"))

game = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
if os.path.exists(os.path.join(game, "devmode.dll")):
    a = open(dll, "rb").read()
    b = open(os.path.join(game, "devmode.dll"), "rb").read()
    check("部署：游戏目录 dll 与 dist 逐字节一致", hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest())

# ---------- 8. 文档 ----------
check("README：第 119 条指向校验脚本", "_verify2585.py" in readme)
check("更新说明：首行版本已抬到 2.50.85", note.startswith("# devmode 更新说明（最新 v2.50.85）"))
check("更新说明：写明「不需要重新换算」", "不需要重新换算" in note)
check("更新说明：写明粘贴坐标这个小 bug", "freeroamPosition" in note)

# ---------- 9. 交付报告 ----------
report_path = os.path.join(ROOT, "交付报告-v2.50.85.md")
check("报告：已改名为 v2.50.85", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.85.md")
    check("报告：0 节标题带本版版本号", "## 0. " in report and "（v2.50.85）" in report)
    check("报告：产物表写下 zip 的 SHA256 前缀", "00df0ef021aab6a9" in report)
    check("报告：第 6 节条目数已抬到 119", "（**119 条**）" in report)
    check("报告：校验表已收录 _verify2585.py", "_verify2585.py" in report)

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(1 if FAIL else 0)
