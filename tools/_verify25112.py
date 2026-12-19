#!/usr/bin/env python3
# v2.50.112 验收：自定义球贴图 / 游戏更新探针 / 事件覆盖率面板。
# A. 源码结构：字段、面板固定控件、补丁落点、还原路径、共享映射集合、版本文档
# B. 离线模型：11 帧图集构造、贴图三记录状态机、更新差异计数、覆盖率行排序
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (("  [" + detail + "]") if detail and not cond else ""))
    if not cond:
        fails.append(name)


def read(rel):
    p = os.path.join(ROOT, rel)
    return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""


settings = read("src/Settings.cs")
main = read("src/Main.cs")
pvt = read("src/PlanetVisualTweaks.cs")
probe = read("src/GameUpdateProbe.cs")
coverage = read("src/FfxCoverage.cs")
exporter = read("src/SceneFfxEventExporter.cs")
info = read("Info.json")
notes = read("docs/更新说明.md")
readme = read("README.md")

print("--- A. 源码结构 ---")
# A1 设置字段
for field, decl in [
    ("EnableCustomBallTexture", r"\bbool EnableCustomBallTexture;"),
    ("CustomBallTexturePath", r"\bstring CustomBallTexturePath = \"\";"),
]:
    check("settings: " + field, re.search(decl, settings) is not None)

# A2 面板：三项功能的控件恒定绘制
check("panel: ball texture switch", "Settings.EnableCustomBallTexture = UmmTheme.Switch" in main)
check("panel: ball texture path field", "Settings.CustomBallTexturePath = GUILayout.TextField" in main)
check("panel: ball visual card count", '"球外观（去球环 / 大小 / 透明度 / 贴图）", "5 项"' in main)
check("panel: update probe card", 'CardGroup("sys.updateprobe"' in main)
check("panel: update probe buttons", main.count("GameUpdateProbe.") >= 3)
check("panel: update probe fixed rows", "GameUpdateProbe.LastLines.Length" in main)
check("panel: ffx coverage card", 'CardGroup("sys.ffxcoverage"' in main)
check("panel: ffx coverage fixed rows", "FfxCoverage.LastRows.Length" in main)

# A3 贴图落点与还原
check("texture: frame count 11", "PlanetFrames = 11" in pvt)
check("texture: reflection LoadImage", "typeof(ImageConversion).GetMethod(\"LoadImage\"" in pvt)
check("texture: no Span overload", "src.LoadImage(" not in pvt)
check("texture: atlas tiled", "Array.Copy(px, 0, dst, f * px.Length, px.Length)" in pvt)
check("texture: hide flags", "HideFlags.HideAndDontSave" in pvt)
check("texture: property is Texture", "texProp.PropertyType != typeof(Texture)" in pvt)
check("texture: original recorded", "textureOriginals[spriteObj] = current" in pvt)
check("texture: writer recorded", "textureWriters[spriteObj]" in pvt)
check("texture: skip same value", "if (current != customAtlas)" in pvt)
check("texture: OFF triggers restore", "prevCustomTextureOn && !newTexture" in pvt)
check("texture: RestoreAll writes original", "kv.Value(original);" in pvt)
check("texture: caches cleared", "textureWriters.Clear();" in pvt and "textureOriginals.Clear();" in pvt)
check("texture: reload on path change", "string.Equals(customLoadedPath, customTexturePath" in pvt)
check("texture: hook still two patches", pvt.count("[HarmonyPatch]") >= 2 and "ApplyCustomTexture(renderer, t)" in pvt)

# A4 更新探针：只读、基线路径、游戏根目录
check("probe: baseline file name", "game_update_baseline.txt" in probe)
check("probe: capture and check", "internal static string Capture()" in probe and "internal static string Check()" in probe)
check("probe: hash", "SHA256.Create()" in probe)
check("probe: game root via Application.dataPath", "Directory.GetParent(Application.dataPath)" in probe)
check("probe: baseline write only", probe.count("File.WriteAllText") == 1 and "File.WriteAllText(baseline" in probe)
check("probe: catalog glob", "catalog_*.json" in probe)
check("probe: bundle glob", "*.bundle" in probe)
check("probe: initialized from mod path", "GameUpdateProbe.Initialize(modEntry.Path)" in main)

# A5 事件覆盖率：共享集合、排序、固定行
check("coverage: shared mapped names", "internal static readonly HashSet<string> MappedNames" in coverage)
check("coverage: shared no-event names", "NoEventNames = new HashSet<string>" in coverage)
check("coverage: targets dictionary", "ffxCameraPlus\", \"MoveCamera\"" in coverage)
check("coverage: scan and log", "internal static void Scan()" in coverage and "internal static void LogSummary()" in coverage)
check("coverage: fixed six rows", "new string[] { \"\", \"\", \"\", \"\", \"\", \"\" }" in coverage)
check("coverage: exporter reuses set", "var mappedNames = FfxCoverage.MappedNames;" in exporter)
check("coverage: exporter reuses no-event", "var noEventNames = FfxCoverage.NoEventNames;" in exporter)
check("coverage: no local mapped set left", "var mappedNames = new HashSet<string>" not in exporter)

# A6 版本文档
check("version: Info.json", '"Version": "2.50.112"' in info)
check("version: update notes", "最新 v2.50.112" in notes)
check("version: v2.50.112 section", "## v2.50.112" in notes)
check("docs: README three entries", all(x in readme for x in ["144. ", "145. ", "146. "]))

print("--- B. 离线模型 ---")
# B1 图集：单帧横向复制 11 份；已是图集原样用
def build_atlas(w, h, frames=11):
    if w >= h * frames:
        return w, h, w * h
    return w * frames, h, w * h * frames

for w, h, expect in [(64, 64, (704, 64, 64 * 64 * 11)), (704, 64, (704, 64, 704 * 64)), (128, 128, (1408, 128, 128 * 128 * 11))]:
    check("atlas: %dx%d" % (w, h), build_atlas(w, h) == expect, str(build_atlas(w, h)))

# B2 贴图状态机：游戏重写不污染基准；关掉还原到最初的游戏贴图；再开采纳还原值为新基准
class TextureState:
    def __init__(self):
        self.original = None
        self.game_value = None
        self.on = False

    def configure(self, on):
        if self.on and not on:
            self.restore()
        self.on = on

    def tick(self, game_value, custom):
        self.game_value = game_value
        if not self.on:
            return game_value
        if self.original is None:
            self.original = game_value
        return custom

    def restore(self):
        if self.original is not None:
            self.game_value = self.original
        self.original = None

st = TextureState()
t0, t1, custom = "tex_planetBlue", "tex_planetRed", "custom_atlas"
st.configure(True)
r1 = st.tick(t0, custom)
check("texture model: applied", r1 == custom and st.original == t0)
r2 = st.tick(t1, custom)
check("texture model: game rewrite keeps baseline", r2 == custom and st.original == t0)
st.configure(False)
r3 = st.tick(st.game_value, custom)
check("texture model: OFF restores original", r3 == t0, r3)
st.configure(True)
r4 = st.tick(t0, custom)
check("texture model: re-ON adopts restored baseline", r4 == custom and st.original == t0)
r5 = st.tick(custom, custom)
check("texture model: no accumulation", r5 == custom and st.original == t0)

# B3 更新探针：变动/新增/缺失计数与明细顺序
before = {"a.dll": "h1", "b.assets": "h2", "c.json": "h3", "d.bundle": "h4"}
after = {"a.dll": "h9", "b.assets": "h2", "c.json": "h3", "e.bundle": "h5"}
changed = sorted(k for k in before if k in after and before[k] != after[k])
added = sorted(k for k in after if k not in before)
removed = sorted(k for k in before if k not in after)
detail = ["变动 " + x for x in changed] + ["新增 " + x for x in added] + ["缺失 " + x for x in removed]
check("probe model: changed count", changed == ["a.dll"], str(changed))
check("probe model: added count", added == ["e.bundle"], str(added))
check("probe model: removed count", removed == ["d.bundle"], str(removed))
check("probe model: detail order", detail == ["变动 a.dll", "新增 e.bundle", "缺失 d.bundle"], str(detail))
check("probe model: five fixed rows", (detail + [""] * 5)[:5] == ["变动 a.dll", "新增 e.bundle", "缺失 d.bundle", "", ""])

# B4 覆盖率：未映射优先、无对应事件次之、已映射垫底；固定 6 行
rows = [
    {"rank": 2, "text": "已映射 ffxCameraPlus ×5 → MoveCamera"},
    {"rank": 1, "text": "无对应事件 ffxSpeed ×3（官方事件无此字段）"},
    {"rank": 0, "text": "未映射 ffxFogPlus ×2（原因：尚无映射规则）"},
    {"rank": 2, "text": "已映射 ffxFlashPlus ×7 → Flash"},
]
rows.sort(key=lambda r: (r["rank"], r["text"]))
check("coverage model: unmapped first", rows[0]["rank"] == 0, str([r["rank"] for r in rows]))
check("coverage model: no-event second", rows[1]["rank"] == 1)
check("coverage model: fixed six rows", ([r["text"] for r in rows] + [""] * 6)[:6][-1] == "")

print("--- RESULT ---")
if fails:
    print("FAILED " + str(len(fails)) + ": " + ", ".join(fails))
    raise SystemExit(1)
print("ALL PASS")
