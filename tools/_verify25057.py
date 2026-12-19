# -*- coding: utf-8 -*-
# v2.50.57 校验：版本号、#Strings 符号（新页签/掉帧修复）、#US UTF-16LE 字面量
#（面板文案）、源码回归断言、部署一致性、zip SHA256、zip 内文档版本戳、UMM 缓存
import hashlib, json, os, sys

PROJ = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL_REL = r"Mods\devmode\devmode.dll"
ZIP = os.path.join(PROJ, "dist", "devmode-2.50.57-update.zip")

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
    if not ok:
        fails.append(name)

# 1) Info.json 版本
info = json.load(open(os.path.join(PROJ, "Info.json"), encoding="utf-8-sig"))
check("Info.json 版本=2.50.57", info.get("Version") == "2.50.57", info.get("Version"))

def read_dll(path):
    return open(path, "rb").read()

proj_dll = read_dll(os.path.join(PROJ, "dist", "devmode", "devmode.dll"))
game_dll = read_dll(os.path.join(GAME, DLL_REL))

# 2) #US 堆 UTF-16LE 字面量（新页签名 + 面板文案 + 总开关提示）
def has_utf16(blob, s):
    return s.encode("utf-16-le") in blob

for lit in (
    "5. 三球",
    "三球 / 换算功能受「1. 基础」页【自定义玩法总开关】控制，先去基础页打开它。",
    "那些开关在「5. 三球」页",
):
    check("#US 含 %r" % lit, has_utf16(proj_dll, lit))

# 3) 源码回归断言（掉帧修复关键行为）
gt_src = open(os.path.join(PROJ, "src", "GameTitleOverride.cs"), encoding="utf-8").read()
check("TMP 写入有值判断（值变了才写）",
      "if (current != title)" in gt_src)
check("全扫降频 3s",
      "Time.unscaledTime + 3f" in gt_src)
check("高频轻复核只碰已命中（VerifyAndReapply 存在）",
      "VerifyAndReapply" in gt_src)
check("TMP PropertyInfo 静态缓存",
      "private static PropertyInfo tmpTextProperty" in gt_src
      and "ResolveTmpProperty" in gt_src)
check("无每轮 GetProperty（旧式 property = tmpType.GetProperty 已移除）",
      "PropertyInfo property = tmpType.GetProperty" not in gt_src)
main_src = open(os.path.join(PROJ, "src", "Main.cs"), encoding="utf-8").read()
check("PanelTabs 含 5. 三球", '"5. 三球"' in main_src)
check("panelTab == 4 分支存在", "if (panelTab == 4)" in main_src)
check("基础页签已无换算区块（EnableRegionSpeedUp 移出 panelTab==0 段）",
      main_src.find('if (panelTab == 0)') < main_src.find('EnableRegionSpeedUp = GUILayout.Toggle')
      and main_src.find('if (panelTab == 4)') < main_src.find('EnableRegionSpeedUp = GUILayout.Toggle'))

# 4) 部署一致性
check("游戏目录 dll 与 dist 一致",
      hashlib.sha256(proj_dll).hexdigest() == hashlib.sha256(game_dll).hexdigest(),
      "sha256=" + hashlib.sha256(game_dll).hexdigest()[:16].upper() + "...")

# 5) zip 存在 + sha256
if os.path.exists(ZIP):
    h = hashlib.sha256(open(ZIP, "rb").read()).hexdigest().upper()
    print("zip:", ZIP)
    print("zip SHA256:", h, "size:", os.path.getsize(ZIP))
else:
    check("zip 存在", False, ZIP)

# 6) 部署目录 UMM 缓存残留（游戏在跑时出现新缓存 = 本次会话加载 dll 的正常产物）
cache_dir = os.path.join(GAME, r"Mods\devmode")
caches = [f for f in os.listdir(cache_dir) if f.startswith("devmode.dll.") and f.endswith(".cache")]
print("UMM 缓存文件:", caches if caches else "无")
game_running = False
try:
    # 中文系统 tasklist 输出是 GBK，按 bytes 收再判
    import subprocess
    tl = subprocess.run(["tasklist", "/FI", "IMAGENAME eq A Dance of Fire and Ice.exe"],
                        capture_output=True).stdout or b""
    game_running = b"A Dance of Fire and Ice" in tl
except Exception:
    pass
if caches and game_running:
    print("游戏正在运行 ⇒ 缓存是本次会话加载 dll 的正常产物（退出时自清），不算残留。")
elif caches:
    check("无残留 UMM 缓存", False, "游戏未运行仍有缓存，可手清")
else:
    check("无残留 UMM 缓存", True)

# 7) 更新说明已进 zip 且带新版本内容
import zipfile
try:
    zf = zipfile.ZipFile(ZIP)
    names = zf.namelist()
    check("zip 含 更新说明.md", any(n.endswith("更新说明.md") for n in names))
    body = None
    for n in names:
        if n.endswith("更新说明.md"):
            body = zf.read(n).decode("utf-8")
    check("zip 内更新说明含 v2.50.57", body is not None and "v2.50.57" in body)
    check("zip 内更新说明含 三球专页", body is not None and "三球」页签" in body)
    check("zip 内更新说明含 掉帧", body is not None and "掉帧" in body)
except Exception as e:
    check("zip 读取", False, repr(e))

# 8) 部署目录 Info.json 也应是 2.50.57（build 部署复制）
try:
    deployed_info = json.load(open(os.path.join(GAME, r"Mods\devmode\Info.json"), encoding="utf-8-sig"))
    check("部署 Info.json 版本=2.50.57", deployed_info.get("Version") == "2.50.57", deployed_info.get("Version"))
except Exception as e:
    check("部署 Info.json 读取", False, repr(e))

print()
print("== 结果:", "全部 PASS" if not fails else "FAIL: " + ", ".join(fails))
sys.exit(1 if fails else 0)
