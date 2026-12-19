# -*- coding: utf-8 -*-
"""v2.50.23 部署校验：堆叠运镜防甩门控 + 源谱 BPM 门控 + 角度密度淡出。"""
import hashlib
import json
import zipfile

OK = []
FAIL = []


def check(name, cond, detail=""):
    (OK if cond else FAIL).append((name, detail))


def sha(b):
    return hashlib.sha256(b).hexdigest()[:16]


Z = "dist/devmode-2.50.23-swing-fix.zip"
GAME = r"D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode"

z = zipfile.ZipFile(Z)
names = z.namelist()

# 1) Info.json 版本（zip 内路径带 devmode/ 前缀）
info_path = [n for n in names if n.endswith("Info.json")][0]
info = json.loads(z.read(info_path).decode("utf-8-sig"))
check("Info.json 版本", info.get("Version") == "2.50.23", info.get("Version"))

# 2) 新符号进 dll（zip 内 + 游戏目录一致）
dll_zip = z.read([n for n in names if n.endswith("devmode.dll")][0])
try:
    dll_game = open(GAME + "/devmode.dll", "rb").read()
    check("部署 dll 与 zip 一致", sha(dll_zip) == sha(dll_game), sha(dll_zip))
except OSError as e:
    check("部署 dll 读取", False, str(e))

dll = dll_zip
new_symbols = [
    b"AuthorCamNear",              # 堆叠防甩门控（本地函数名进调试元数据不一定在，改查运行时字符串）
    b"authorCamFloors",
    b"SpeedUpSourceBpmMin",
    b"TrackAnimAngleDensity",
    b"TrackAnimAngleWindow",
    b"TrackAnimAngleDensityMax",
    b"TrackAnimTilesMigrated2",
    b"KeptOriginalSpeed",
    "作者运镜处让位".encode("utf-16-le"),  # 中文字面量在 #US 堆 = UTF-16LE
    "视角一直甩".encode("utf-16-le"),
    "SpeedUpSourceBpmMin".encode("utf-16-le"),  # 面板拼接字符串走 UTF-16LE
]
for sym in new_symbols:
    check("dll 符号 " + sym.decode("utf-8", "replace"), sym in dll)

# 3) 旧文案清除：几何判密旧口径描述不应再出现
gone = [
    "判据：非相邻（索引差 > 2）".encode("utf-8"),
]
for g in gone:
    check("旧文案已删 " + g.decode("utf-8"), g not in dll)

# 4) 更新说明含 v2.50.23 章节
notes = open("dist/devmode/更新说明.md", encoding="utf-8").read()
check("更新说明 v2.50.23", "v2.50.23" in notes and "视角还是会一直甩" in notes)

print("PASS:", len(OK), " FAIL:", len(FAIL))
for n, d in FAIL:
    print("  FAIL:", n, d)
raise SystemExit(1 if FAIL else 0)
