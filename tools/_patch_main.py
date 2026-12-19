# -*- coding: utf-8 -*-
"""一次性补丁：把 Main.cs 里丢失的「区间解析 + 传入转换器」补上。"""
import io

PATH = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\src\Main.cs"

OLD = ("\t\t\tSystem.Collections.Generic.List<float> anglesBefore = GameBindings.GetAngleData(liveLevelData);\n"
       "\t\t\tint tileCountBefore = anglesBefore == null ? -1 : anglesBefore.Count;\n"
       "\t\t\tPlanetConverter.Result result = PlanetConverter.Convert(liveLevelData, fromPlanets, toPlanets,\n"
       "\t\t\t\tSettings.PlanetConvertSnapToLattice, Settings.PlanetConvertPreserveRepeats);")

NEW = ("\t\t\tSystem.Collections.Generic.List<float> anglesBefore = GameBindings.GetAngleData(liveLevelData);\n"
       "\t\t\tint tileCountBefore = anglesBefore == null ? -1 : anglesBefore.Count;\n"
       "\t\t\tstring rangeNote;\n"
       "\t\t\tSystem.Collections.Generic.List<PlanetRange.Range> ranges = PlanetRange.Parse(\n"
       "\t\t\t\tSettings.PlanetConvertRanges, toPlanets, out rangeNote);\n"
       "\t\t\tPlanetConverter.Result result = PlanetConverter.Convert(liveLevelData, fromPlanets, toPlanets,\n"
       "\t\t\t\tSettings.PlanetConvertSnapToLattice, Settings.PlanetConvertPreserveRepeats, ranges);")

with io.open(PATH, "r", encoding="utf-8-sig") as fh:
    text = fh.read()

n = text.count(OLD)
out = []
if n != 1:
    out.append("FAIL 命中 %d 次（应为 1）→ 不写盘" % n)
else:
    text = text.replace(OLD, NEW, 1)
    with io.open(PATH, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    out.append("ok 已写盘：%s（%d 字符）" % (PATH, len(text)))

res = "\n".join(out)
io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_patch_main_log.txt", "w", encoding="utf-8").write(res)
print(res.encode("utf-8", "replace").decode("ascii", "replace"))
