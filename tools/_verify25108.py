"""v2.50.108 静态验收：隐藏世界入口的探测 / 替身 / 面板控件数约束。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"

checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


src = read("src/HiddenWorldLauncher.cs")
main = read("src/Main.cs")
info = json.loads(read("Info.json"))
dist_info = json.loads(read("dist/devmode/Info.json"))
notes = read("docs/更新说明.md")
readme = read("README.md")

for world in ("T6-1", "XP-1", "1EX-1"):
    check("target " + world, '"' + world + '"' in src)
check("fallback id", 'FallbackId = "1-1"' in src)
check("native path probe", 'InternalLevels/" + target.World + "/sub1' in src)
check("native EnterLevel", 'AccessTools.Method(controllerType, "EnterLevel"' in src)
check("probe cache", "probeCache" in src and "HasRealChartCached" in src)
check("refresh only on click", "RefreshProbe" in src and "probeCache[i] = null" in src)
check("explicit substitution wording", "替身谱面" in src and "不是新官谱" in src)
check("fail open", "catch (Exception" in src)
check("panel card", 'CardGroup("basic.hiddenworld"' in main)
card = main.split('CardGroup("basic.hiddenworld"', 1)[1].split("UmmTheme.EndCard();", 1)[0]
check("constant controls", "hiddenIndex < HiddenWorldLauncher.Targets.Length" in card
      and card.count("GUILayout.Button(") == 2  # 一个在 3 次循环里，一个重探
      and "GUI.enabled" not in card)
check("panel status line", "GUILayout.Label(HiddenWorldLauncher.Status" in main)
check("version Info.json", info["Version"] == "2.50.108", info["Version"])
check("version dist", dist_info["Version"] == "2.50.108", dist_info["Version"])
check("notes heading", notes.startswith("# devmode 更新说明（最新 v2.50.108）"))
check("README item 140", "140. **「世界条目存在」不等于" in readme)

dist = os.path.join(ROOT, "dist", "devmode")
for name in ("devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"):
    check("dist " + name, os.path.isfile(os.path.join(dist, name)))
deployed = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
check("deployed dll exists", os.path.isfile(deployed))
if os.path.isfile(deployed) and os.path.isfile(os.path.join(dist, "devmode.dll")):
    import hashlib

    def sha(p):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()

    a = sha(deployed)
    b = sha(os.path.join(dist, "devmode.dll"))
    check("deployed == dist", a == b, a[:12] + " / " + b[:12])

failed = [c for c in checks if not c[1]]
for name, ok, detail in checks:
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
print("\n%d/%d PASS" % (len(checks) - len(failed), len(checks)))
sys.exit(1 if failed else 0)
