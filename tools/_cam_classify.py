# -*- coding: utf-8 -*-
# 分清每张成品里的 MoveCamera 到底是「模组生成的跟球运镜」还是「作者的运镜」。
# 判据：模组生成的跟随事件 = relativeTo=="Player" 且 position==[0,0] 且无 rotation 且 ease=="Linear"。
import io, json, os

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_cam_classify.txt"

NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球", "CE-TX Dramatic Entrance!_三球",
         "6J-X_三球", "BJ-X_三球"]

lines = []
lines.append("%-32s %6s %6s %8s %8s %8s %8s %10s" % (
    "关卡", "格数", "运镜", "生成式", "Player", "Tile", "无rel", "带rotation"))
detail = []
for name in NAMES:
    path = os.path.join(WORLDS, name, "main.adofai")
    if not os.path.isfile(path):
        lines.append("%-32s 缺文件" % name)
        continue
    with io.open(path, "r", encoding="utf-8-sig") as f:
        lv = json.load(f)
    angles = lv.get("angleData") or []
    cams = [a for a in (lv.get("actions") or []) if a.get("eventType") == "MoveCamera"]
    gen = [a for a in cams if a.get("relativeTo") == "Player"
           and isinstance(a.get("position"), list) and a["position"] == [0, 0]
           and not a.get("rotation") and str(a.get("ease", "")) == "Linear"]
    player = [a for a in cams if a.get("relativeTo") == "Player"]
    tile = [a for a in cams if a.get("relativeTo") == "Tile"]
    none = [a for a in cams if not a.get("relativeTo")]
    rot = [a for a in cams if a.get("rotation")]
    lines.append("%-32s %6d %6d %8d %8d %8d %8d %10d" % (
        name, len(angles), len(cams), len(gen), len(player), len(tile), len(none), len(rot)))
    if cams:
        floors = sorted([a.get("floor") for a in cams if isinstance(a.get("floor"), int)])
        gaps = [b - a for a, b in zip(floors, floors[1:])] if len(floors) > 1 else []
        zooms = sorted(set([a.get("zoom") for a in cams if isinstance(a.get("zoom"), (int, float))]))
        detail.append("  %s: floor %s..%s 共 %d；间距 min=%s max=%s；zoom 取值 %s"
                      % (name, floors[0], floors[-1], len(floors),
                         min(gaps) if gaps else "-", max(gaps) if gaps else "-",
                         zooms[:8] if zooms else "无"))

with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(lines + [""] + detail) + "\n")
print("written")
