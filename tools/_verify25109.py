"""v2.50.109 静态验收：XP 世界用 XO 资源进入，且保留 XP-1 关卡 ID。"""
import hashlib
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


src = read("src/HiddenWorldResourceRedirect.cs")
launcher = read("src/HiddenWorldLauncher.cs")
main = read("src/Main.cs")
info = json.loads(read("Info.json"))
notes = read("docs/更新说明.md")
readme = read("README.md")

check("version Info.json", info["Version"] == "2.50.109", info["Version"])
check("redirect constants", 'VirtualWorld = "XP"' in src and 'DonorWorld = "XO"' in src)
for method in ("LoadAndPlayLevel", "FindOrLoadAudioClip", "LoadTexture", "UpdateVideo"):
    check("patch " + method, '"' + method + '"' in src)
check("scnGame target", 'FindMethod("scnGame", "LoadAndPlayLevel", 1)' in src)
check("audio target", 'FindMethod("AudioManager", "FindOrLoadAudioClip", 3)' in src)
check("texture target", 'FindMethod("TextureManager", "LoadTexture", 3)' in src)
check("video target", 'FindMethod("scnGame", "UpdateVideo", 0)' in src)
check("no generic Resources.Load patch", "MakeGenericMethod" not in src
      and "typeof(Resources)" not in src)
check("global swap uses GCS field", 'gcs.GetField("internalLevelName"' in src)
check("global restored", "GlobalSwapPostfix" in src and "savedInternalName" in src)
check("fail closed", "installed = count >= 2" in src and "XP 入口禁用" in src)
check("probe suppression", "internal static bool Suppressed" in src
      and "HiddenWorldResourceRedirect.Suppressed = true" in launcher
      and "HiddenWorldResourceRedirect.Suppressed = previous" in launcher)
check("XP launch branch", 'target.World == HiddenWorldResourceRedirect.VirtualWorld' in launcher)
check("XP id preserved", 'CallEnterLevel(target.Id)' in launcher)
check("XP status honest", "这不是原始 XP 官谱" in launcher)
check("XP panel label", 'HiddenWorldResourceRedirect.DonorWorld + " 资源）"' in main)
check("XP card title", '"隐藏世界入口（XP 可进入）"' in main)
check("install called", "HiddenWorldResourceRedirect.Install(harmony)" in main)
check("notes heading", notes.startswith("# devmode 更新说明（最新 v2.50.109）"))
check("notes section", "## v2.50.109 新增：XP 世界可实际进入" in notes)
check("README item 141", "141. **世界入口存在，不等于资源存在" in readme)

dist_info_path = os.path.join(ROOT, "dist", "devmode", "Info.json")
dist_info = json.loads(read("dist/devmode/Info.json")) if os.path.isfile(dist_info_path) else {}
check("version dist", dist_info.get("Version") == "2.50.109", dist_info.get("Version", "missing"))

dist = os.path.join(ROOT, "dist", "devmode")
for name in ("devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"):
    check("dist " + name, os.path.isfile(os.path.join(dist, name)))
deployed = os.path.join(GAME, "Mods", "devmode", "devmode.dll")
check("deployed dll exists", os.path.isfile(deployed))
if os.path.isfile(deployed) and os.path.isfile(os.path.join(dist, "devmode.dll")):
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
