# -*- coding: utf-8 -*-
"""一次性补丁：给离线宿主接上 PlanetRange 自测入口，并把 PlanetRange.cs 编进宿主。"""
import io

HARNESS_DIR = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tests\untangle-harness"

JOBS = [
    (HARNESS_DIR + r"\Program.cs",
     "    private static int Main(string[] args)\n    {\n        string input = null;",
     "    private static int Main(string[] args)\n    {\n"
     "        if (args.Length > 0 && args[0] == \"--planetrange-selftest\")\n        {\n"
     "            return PlanetRangeTest.Run();\n        }\n\n        string input = null;"),
    (HARNESS_DIR + r"\UntangleHarness.csproj",
     "    <Compile Include=\"..\\..\\src\\LevelUntangler.cs\" />",
     "    <Compile Include=\"..\\..\\src\\LevelUntangler.cs\" />\n"
     "    <Compile Include=\"..\\..\\src\\PlanetRange.cs\" />"),
]

out = []
ok = True
for path, old, new in JOBS:
    with io.open(path, "r", encoding="utf-8-sig") as fh:
        text = fh.read()
    n = text.count(old)
    if n != 1:
        out.append("FAIL %s 命中 %d 次（应为 1）" % (path, n))
        ok = False
        continue
    text = text.replace(old, new, 1)
    with io.open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    out.append("ok   %s 已写盘" % path)

res = "\n".join(out)
io.open(HARNESS_DIR + r"\_patch_harness_log.txt", "w", encoding="utf-8").write(res)
print(res.encode("utf-8", "replace").decode("ascii", "replace"))
